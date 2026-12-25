from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import smtplib
import tempfile
import unittest
from unittest.mock import patch

from docx import Document
from fastapi.testclient import TestClient
import openpyxl
from pptx import Presentation

from zenno import api, auth, db, importer
from zenno.editions import BASIC, PRO, ULTRA_PRO, ULTRA_PRO_MAX


class ZennoPlatformTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_zenno.sqlite3"
        self._old_db = os.environ.get("ZENNO_DB_PATH")
        self._old_smtp = os.environ.get("ZENNO_SMTP_HOST")
        self._old_from = os.environ.get("ZENNO_SMTP_FROM")
        os.environ["ZENNO_DB_PATH"] = str(self.db_path)
        os.environ.pop("ZENNO_SMTP_HOST", None)
        os.environ.pop("ZENNO_SMTP_FROM", None)
        db.init_db(self.db_path)
        self.client = TestClient(api.create_app())

    def tearDown(self):
        if self._old_db is None:
            os.environ.pop("ZENNO_DB_PATH", None)
        else:
            os.environ["ZENNO_DB_PATH"] = self._old_db
        if self._old_smtp is not None:
            os.environ["ZENNO_SMTP_HOST"] = self._old_smtp
        else:
            os.environ.pop("ZENNO_SMTP_HOST", None)
        if self._old_from is not None:
            os.environ["ZENNO_SMTP_FROM"] = self._old_from
        else:
            os.environ.pop("ZENNO_SMTP_FROM", None)
        self.tmp.cleanup()

    def _login_local(self, name="Prince Kumar"):
        r = self.client.post("/api/auth/local/profiles", json={"display_name": name, "role_title": "Engineer"})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        return data["session_token"], {"Authorization": f"Bearer {data['session_token']}"}

    def test_auth_boundaries_isolation_and_online_gating(self):
        # Unauthenticated project listing must fail.
        self.assertEqual(self.client.get("/api/projects").status_code, 401)

        # Online mode must be disabled when SMTP credentials are absent.
        status = self.client.get("/api/auth/status").json()
        self.assertFalse(status["capabilities"]["online_mode_enabled"])
        r_req = self.client.post("/api/auth/online/request", json={"email": "eng@example.com"})
        self.assertEqual(r_req.status_code, 503)

        # Local profile A creates a project; local profile B cannot see or mutate it.
        tok_a, hdr_a = self._login_local("Engineer Alpha")
        _, hdr_b = self._login_local("Engineer Beta")
        prj = self.client.post("/api/projects", headers=hdr_a, json={"name": "Alpha Isolated Site"}).json()["project"]
        self.assertEqual(len(self.client.get("/api/projects", headers=hdr_b).json()["projects"]), 0)
        self.assertEqual(self.client.get(f"/api/projects/{prj['id']}", headers=hdr_b).status_code, 404)

        # Logout revokes session token immediately.
        self.assertEqual(self.client.post("/api/auth/logout", headers=hdr_a).status_code, 200)
        self.assertEqual(self.client.get("/api/projects", headers={"Authorization": f"Bearer {tok_a}"}).status_code, 401)

    def test_online_passwordless_otp_flow_with_smtp_configured(self):
        os.environ["ZENNO_SMTP_HOST"] = "127.0.0.1"
        os.environ["ZENNO_SMTP_PORT"] = "2525"
        os.environ["ZENNO_SMTP_FROM"] = "noreply@zenno.local"
        sent_messages = []

        class FakeSMTP:
            def __init__(self, host, port, timeout=10):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def starttls(self):
                pass

            def send_message(self, msg):
                sent_messages.append(msg.get_content())

        with patch.object(smtplib, "SMTP", FakeSMTP):
            req = self.client.post("/api/auth/online/request", json={"email": "prince@example.com"})
            self.assertEqual(req.status_code, 200, req.text)
            challenge_id = req.json()["challenge_id"]
            self.assertEqual(len(sent_messages), 1)

            # Extract real 6-digit OTP from sent email content.
            import re
            match = re.search(r"verification code is:\s*(\d{6})", sent_messages[0])
            self.assertIsNotNone(match)
            otp = match.group(1)

            # Wrong OTP must fail and not authenticate.
            bad = self.client.post("/api/auth/online/verify", json={"challenge_id": challenge_id, "otp_code": "000000"})
            self.assertEqual(bad.status_code, 401)

            # Correct OTP succeeds with verified online badge.
            good = self.client.post("/api/auth/online/verify", json={"challenge_id": challenge_id, "otp_code": otp})
            self.assertEqual(good.status_code, 200, good.text)
            self.assertTrue(good.json()["identity_verified"])
            self.assertEqual(good.json()["auth_mode"], "online")

    def test_untrusted_imports_templates_and_measurement_adapter(self):
        _, hdr = self._login_local()
        prj = self.client.post("/api/projects", headers=hdr, json={"name": "Import Audit"}).json()["project"]

        # Templates downloadable across formats.
        for kind, fmt in (
            ("site_combined", "csv"),
            ("site_combined", "xlsx"),
            ("battery_config", "json"),
            ("electricity_tariff", "xlsx"),
            ("measurement_record", "csv"),
            ("cell_capacity", "csv"),
            ("experiment_config", "json"),
        ):
            r_tpl = self.client.get(f"/api/templates/{kind}?format={fmt}")
            self.assertEqual(r_tpl.status_code, 200, f"Template failed: {kind} {fmt}")
            self.assertGreater(len(r_tpl.content), 20)

        # Formula injection and .xlsm rejection.
        r_xlsm = self.client.post(
            "/api/imports/inspect",
            headers=hdr,
            files={"file": ("bad.xlsm", b"PK\x03\x04", "application/octet-stream")},
        )
        self.assertEqual(r_xlsm.status_code, 400)

        bad_csv = b"start_utc,load_kw,solar_kw,battery_power_kw\n2026-12-04T09:00:00Z,=CMD(),0,0\n"
        r_formula = self.client.post(
            "/api/imports/inspect",
            headers=hdr,
            files={"file": ("evil.csv", bad_csv, "text/csv")},
        )
        self.assertEqual(r_formula.status_code, 400)

        # Valid XLSX site energy import with custom column names & Watt-to-kW normalization.
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "MeterData"
        ws.append(["time_utc", "plant_load_w", "pv_w", "bess_w"])
        ws.append(["2026-12-04T09:00:00Z", 30000, 0, 0])
        ws.append(["2026-12-04T10:00:00Z", 40000, 50000, -20000])
        ws.append(["2026-12-04T11:00:00Z", 80000, 10000, 14400])
        ws.append(["2026-12-04T12:00:00Z", 50000, 0, 0])
        buf = BytesIO()
        wb.save(buf)
        wb.close()

        mapping = {
            "start_utc": "time_utc",
            "load_kw": "plant_load_w",
            "solar_kw": "pv_w",
            "battery_power_kw": "bess_w",
        }
        r_imp = self.client.post(
            f"/api/projects/{prj['id']}/datasets/import",
            headers=hdr,
            files={"file": ("plant.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={
                "dataset_name": "Plant Real XLSX",
                "dataset_kind": "site_energy",
                "sheet_name": "MeterData",
                "column_mapping_json": json.dumps(mapping),
                "interval_minutes": "60",
                "power_unit": "W",
                "confirm_save": "true",
            },
        )
        self.assertEqual(r_imp.status_code, 200, r_imp.text)
        ds = r_imp.json()["dataset"]
        self.assertEqual(ds["row_count"], 4)

        # Read-only measurement log import & conversion to site energy.
        meas_tpl = self.client.get("/api/templates/measurement_record?format=csv").content
        r_meas = self.client.post(
            f"/api/projects/{prj['id']}/datasets/import",
            headers=hdr,
            files={"file": ("meas.csv", meas_tpl, "text/csv")},
            data={"dataset_name": "Meter Telemetry", "dataset_kind": "measurement_record", "confirm_save": "true"},
        )
        self.assertEqual(r_meas.status_code, 200, r_meas.text)
        m_ds_id = r_meas.json()["dataset"]["id"]
        r_conv = self.client.post(
            f"/api/projects/{prj['id']}/datasets/{m_ds_id}/to-site-energy",
            headers=hdr,
            json={"interval_minutes": 60},
        )
        self.assertEqual(r_conv.status_code, 200, r_conv.text)

    def test_four_editions_real_data_optimization_ml_and_all_exports(self):
        _, hdr = self._login_local()
        prj = self.client.post("/api/projects", headers=hdr, json={"name": "Full Real Workflow", "edition": BASIC}).json()["project"]
        pid = prj["id"]

        # Configure battery & grid limits.
        r_cfg = self.client.patch(
            f"/api/projects/{pid}",
            headers=hdr,
            json={
                "battery_config": {
                    "enabled": True,
                    "nominal_energy_kwh": 100.0,
                    "max_charge_kw": 60.0,
                    "max_discharge_kw": 60.0,
                    "charge_efficiency": 0.9,
                    "discharge_efficiency": 0.8,
                    "soh": 1.0,
                    "min_soc": 0.1,
                    "max_soc": 0.9,
                    "initial_soc": 0.4,
                    "temperature_c": 25.0,
                    "replacement_inr_per_kwh": 18000.0,
                },
                "grid_config": {"max_import_kw": 75.0, "max_export_kw": 0.0},
            },
        )
        self.assertEqual(r_cfg.status_code, 200, r_cfg.text)

        # Enter distinctive real site data (load=33/44/88/55 kW so we can verify real data enters dispatch!).
        manual = {
            "name": "Real Site Custom Loads",
            "interval_minutes": 60,
            "rows": [
                {"start_utc": "2026-12-04T09:00:00Z", "load_kw": 33, "solar_kw": 0, "battery_power_kw": 0},
                {"start_utc": "2026-12-04T10:00:00Z", "load_kw": 44, "solar_kw": 55, "battery_power_kw": -20},
                {"start_utc": "2026-12-04T11:00:00Z", "load_kw": 88, "solar_kw": 12, "battery_power_kw": 14.4},
                {"start_utc": "2026-12-04T12:00:00Z", "load_kw": 55, "solar_kw": 0, "battery_power_kw": 0},
            ],
        }
        ds = self.client.post(f"/api/projects/{pid}/datasets/manual", headers=hdr, json=manual).json()["dataset"]
        ds_id = ds["id"]

        # BASIC: simulation works, optimization/intelligence/xlsx/pptx blocked with 403!
        sim = self.client.post(f"/api/projects/{pid}/simulate", headers=hdr, json={"dataset_id": ds_id})
        self.assertEqual(sim.status_code, 200, sim.text)
        self.assertTrue(sim.json()["analysis"]["feasible"])
        self.assertAlmostEqual(sim.json()["analysis"]["result"]["flows"][0]["load_requested_kw"], 33.0)

        self.assertEqual(self.client.post(f"/api/projects/{pid}/dispatch", headers=hdr, json={"dataset_id": ds_id}).status_code, 403)
        self.assertEqual(self.client.post(f"/api/projects/{pid}/adaptive", headers=hdr, json={"dataset_id": ds_id}).status_code, 403)
        self.assertEqual(
            self.client.post(f"/api/projects/{pid}/reports", headers=hdr, json={"title": "Blocked Detailed", "mode": "detailed"}).status_code,
            403,
        )

        # Switch to PRO -> real-data economic dispatch & degradation succeed!
        self.client.patch(f"/api/projects/{pid}", headers=hdr, json={"edition": PRO})
        disp = self.client.post(f"/api/projects/{pid}/dispatch", headers=hdr, json={"dataset_id": ds_id, "horizon": 4})
        self.assertEqual(disp.status_code, 200, disp.text)
        self.assertEqual(disp.json()["analysis"]["result"]["load_kw"], [33.0, 44.0, 88.0, 55.0])
        self.assertEqual(disp.json()["analysis"]["result"]["currency"], "INR")

        deg = self.client.post(f"/api/projects/{pid}/degradation", headers=hdr, json={"dataset_id": ds_id, "profile_repetitions": 5})
        self.assertEqual(deg.status_code, 200, deg.text)
        self.assertEqual(self.client.post(f"/api/projects/{pid}/adaptive", headers=hdr, json={"dataset_id": ds_id, "count": 5, "horizon": 4}).status_code, 403)

        # Switch to ULTRA PRO -> uncertainty, adaptive, robust & cell ML succeed!
        self.client.patch(f"/api/projects/{pid}", headers=hdr, json={"edition": ULTRA_PRO})
        adp = self.client.post(f"/api/projects/{pid}/adaptive", headers=hdr, json={"dataset_id": ds_id, "count": 5, "horizon": 4})
        self.assertEqual(adp.status_code, 200, adp.text)
        self.assertEqual(adp.json()["analysis"]["result"]["issued"]["load_kw"], [33.0, 44.0, 88.0, 55.0])

        rob = self.client.post(f"/api/projects/{pid}/robust", headers=hdr, json={"dataset_id": ds_id, "count": 5, "horizon": 4})
        self.assertEqual(rob.status_code, 200, rob.text)

        cell_csv = self.client.get("/api/templates/cell_capacity?format=csv").content
        cell_ds = self.client.post(
            f"/api/projects/{pid}/datasets/import",
            headers=hdr,
            files={"file": ("cells.csv", cell_csv, "text/csv")},
            data={"dataset_name": "Sample Cells", "dataset_kind": "cell_capacity", "confirm_save": "true"},
        ).json()["dataset"]
        ml = self.client.post(
            f"/api/projects/{pid}/ml-health",
            headers=hdr,
            json={"dataset_id": cell_ds["id"], "include_hybrid": True},
        )
        self.assertEqual(ml.status_code, 200, ml.text)
        self.assertIn("selected_model", ml.json()["analysis"]["result"])
        self.assertEqual(self.client.post(f"/api/projects/{pid}/scientific-validation", headers=hdr).status_code, 403)

        # Switch to ULTRA PRO MAX -> validation, agent audit, detailed report, presentation PPTX & all exports!
        self.client.patch(f"/api/projects/{pid}", headers=hdr, json={"edition": ULTRA_PRO_MAX})
        val = self.client.post(f"/api/projects/{pid}/scientific-validation", headers=hdr)
        self.assertEqual(val.status_code, 200, val.text)
        self.assertTrue(val.json()["analysis"]["result"]["all_benchmarks_passed"])

        # Agent contract enforces approval and executes read-only.
        self.assertEqual(
            self.client.post(
                f"/api/projects/{pid}/agents/execute",
                headers=hdr,
                json={"agent_id": "zenno-energy-analyst", "tool_name": "audit_simulation_conservation", "user_approved": False},
            ).status_code,
            403,
        )
        ag_ok = self.client.post(
            f"/api/projects/{pid}/agents/execute",
            headers=hdr,
            json={"agent_id": "zenno-energy-analyst", "tool_name": "audit_simulation_conservation", "user_approved": True},
        )
        self.assertEqual(ag_ok.status_code, 200, ag_ok.text)
        self.assertTrue(ag_ok.json()["read_only"])

        # Generate Detailed Report and download CSV, JSON, HTML, PDF, XLSX, DOCX.
        rpt = self.client.post(
            f"/api/projects/{pid}/reports",
            headers=hdr,
            json={"title": "ZENNO Comprehensive Audit", "mode": "detailed", "style": "Technical Engineering"},
        ).json()["report"]
        rid = rpt["id"]

        for fmt in ("csv", "json", "html", "pdf", "xlsx", "docx"):
            dl = self.client.get(f"/api/projects/{pid}/reports/{rid}/download?format={fmt}", headers=hdr)
            self.assertEqual(dl.status_code, 200, f"Download failed for {fmt}")
            if fmt == "pdf":
                self.assertTrue(dl.content.startswith(b"%PDF-"))
            elif fmt == "xlsx":
                wb = openpyxl.load_workbook(BytesIO(dl.content))
                self.assertIn("Project Info", wb.sheetnames)
                self.assertIn("Financial Results", wb.sheetnames)
                wb.close()
            elif fmt == "docx":
                doc = Document(BytesIO(dl.content))
                self.assertGreater(len(doc.paragraphs), 3)

        # Presentation Studio PPTX export and reopen check.
        pres = self.client.post(
            f"/api/projects/{pid}/reports",
            headers=hdr,
            json={"title": "ZENNO Deck", "mode": "presentation", "style": "Competition Presentation"},
        )
        self.assertEqual(pres.status_code, 200, pres.text)
        pres_id = pres.json()["report"]["id"]
        pptx_dl = self.client.get(f"/api/projects/{pid}/reports/{pres_id}/download?format=pptx", headers=hdr)
        self.assertEqual(pptx_dl.status_code, 200)
        prs = Presentation(BytesIO(pptx_dl.content))
        self.assertGreaterEqual(len(prs.slides), 6)

        # AI-ready export strips secrets.
        ai_dl = self.client.post(
            f"/api/projects/{pid}/reports/ai-export",
            headers=hdr,
            json={"sections": ["metadata", "inputs", "results", "limitations"], "format": "json"},
        )
        self.assertEqual(ai_dl.status_code, 200)
        self.assertNotIn("session_token", ai_dl.text)

        # Switch back to BASIC and verify advanced endpoints are blocked again.
        self.client.patch(f"/api/projects/{pid}", headers=hdr, json={"edition": BASIC})
        self.assertEqual(self.client.post(f"/api/projects/{pid}/dispatch", headers=hdr, json={"dataset_id": ds_id}).status_code, 403)
        self.assertEqual(self.client.get(f"/api/projects/{pid}/reports/{pres_id}/download?format=pptx", headers=hdr).status_code, 403)

        # Restart simulation: new FastAPI app instance against same SQLite retains user, project, datasets, and analyses.
        restarted_client = TestClient(api.create_app())
        reloaded = restarted_client.get(f"/api/projects/{pid}", headers=hdr)
        self.assertEqual(reloaded.status_code, 200)
        self.assertEqual(reloaded.json()["project"]["name"], "Full Real Workflow")
        self.assertGreaterEqual(len(reloaded.json()["analyses"]), 6)

    def test_billing_spreadsheet_requires_manual_confirmation_and_no_synthetic_fill(self):
        _, hdr = self._login_local()
        prj = self.client.post("/api/projects", headers=hdr, json={"name": "Billing Sheet Test", "edition": PRO}).json()["project"]
        pid = prj["id"]
        # CSV billing sheet missing export_credit and demand_charge intentionally.
        sheet = b"period_label,import_rate_inr_kwh\nOffPeak,6.5\nPeak,11.5\n"
        r_imp = self.client.post(
            f"/api/projects/{pid}/datasets/import",
            headers=hdr,
            files={"file": ("bill.csv", sheet, "text/csv")},
            data={"dataset_name": "Plant Bill", "dataset_kind": "tariff_sheet", "confirm_save": "true"},
        )
        self.assertEqual(r_imp.status_code, 200, r_imp.text)
        ds = r_imp.json()["dataset"]
        self.assertTrue(ds["validation"]["requires_manual_confirmation"])
        self.assertIn("export_credit_inr_kwh", ds["validation"]["missing_optional_fields"])
        # Confirm=false must reject applying tariff.
        r_reject = self.client.post(
            f"/api/projects/{pid}/datasets/confirm-tariff",
            headers=hdr,
            json={"dataset_id": ds["id"], "off_peak": 6.5, "peak": 11.5, "export_credit": 0.0, "demand_charge": 0.0, "confirmed": False},
        )
        self.assertEqual(r_reject.status_code, 400)
        r_ok = self.client.post(
            f"/api/projects/{pid}/datasets/confirm-tariff",
            headers=hdr,
            json={"dataset_id": ds["id"], "off_peak": 6.5, "peak": 11.5, "export_credit": 1.5, "demand_charge": 40.0, "confirmed": True},
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.json()["project"]["tariff_config"]["off_peak"], 6.5)


if __name__ == "__main__":
    unittest.main()
