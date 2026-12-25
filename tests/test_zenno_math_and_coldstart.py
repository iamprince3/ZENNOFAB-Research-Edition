from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from fastapi.testclient import TestClient

from bess.battery import BatterySpec
from bess.grid import GridLimits
from bess.profiles import EnergyProfiles
from bess.simulation import simulate
from zenno import api, auth, db


class ZennoMathColdStartAndSecurityTests(unittest.TestCase):
    def test_isolated_cold_start_imports_all_bess_and_zenno_modules(self):
        root = Path(__file__).resolve().parents[1]
        script = """
import importlib, pkgutil, sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd()))
import bess, zenno
from bess.capabilities import DEMO_WORKSPACES
from bess.studio import decode_studio
import zenno.api
assert set(DEMO_WORKSPACES) == set(bess.capabilities.PROFILES)
assert callable(decode_studio)
for pkg in (bess, zenno):
    for mod in pkgutil.iter_modules(pkg.__path__):
        importlib.import_module(f"{pkg.__name__}.{mod.name}")
print("COLD_START_OK")
"""
        res = subprocess.run([sys.executable, "-I", "-c", script], cwd=root, capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("COLD_START_OK", res.stdout)

    def test_offline_spa_bundle_contains_no_external_cdns_and_serves_locally(self):
        root = Path(__file__).resolve().parents[1]
        index_html = root / "frontend" / "dist" / "index.html"
        self.assertTrue(index_html.is_file(), "frontend/dist/index.html must be built for offline execution")
        html_text = index_html.read_text(encoding="utf-8")
        self.assertIn("ZENNO", html_text)
        self.assertNotIn("https://", html_text)
        self.assertNotIn("http://", html_text)

        client = TestClient(api.create_app())
        r = client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("ZENNO", r.text)

        # Verify ZENNOFAB version metadata, favicon, and 20s soundtrack asset are served cleanly offline.
        ver = client.get("/api/version").json()
        self.assertEqual(ver["zenno_version"], "10.0.0")
        self.assertEqual(ver["product"], "ZENNOFAB")
        fav = client.get("/favicon.svg")
        self.assertEqual(fav.status_code, 200)
        self.assertIn("svg", fav.text.lower())
        wav = client.get("/audio/zenno-intro-20s.wav")
        self.assertEqual(wav.status_code, 200)
        self.assertTrue(wav.content.startswith(b"RIFF"))
        # Path traversal attempts must never escape frontend/dist or read backend source files.
        for bad_path in ("/assets/../../zenno/api.py", "/assets/%2e%2e/%2e%2e/zenno/api.py"):
            trav = client.get(bad_path)
            self.assertEqual(trav.status_code, 404)
            self.assertNotIn("def create_app", trav.text)

        # Verify restored 4-tier ZENNOFAB editions & strict lower-tier cleanliness across 13 canonical nav sections.
        ed_payload = client.get("/api/editions").json()
        self.assertEqual(ed_payload["order"], ["BASIC", "PRO", "ULTRA PRO", "ULTRA PRO MAX"])
        eds = ed_payload["editions"]
        for ed_id, spec in eds.items():
            self.assertIn("simulation", spec["nav_sections"], f"simulation missing in {ed_id}")
            self.assertIn("reports", spec["nav_sections"], f"reports missing in {ed_id}")
            self.assertIn("settings", spec["nav_sections"], f"settings missing in {ed_id}")
            if ed_id in ("PRO", "ULTRA PRO", "ULTRA PRO MAX"):
                self.assertIn("copilot", spec["nav_sections"], f"copilot missing in {ed_id}")
            else:
                self.assertNotIn("copilot", spec["nav_sections"], f"copilot should be hidden in {ed_id}")
            if ed_id in ("ULTRA PRO", "ULTRA PRO MAX"):
                self.assertIn("predictive", spec["nav_sections"], f"predictive missing in {ed_id}")
                self.assertIn("digital_twin", spec["nav_sections"], f"digital_twin missing in {ed_id}")
            else:
                self.assertNotIn("predictive", spec["nav_sections"], f"predictive should be hidden in {ed_id}")
                self.assertNotIn("digital_twin", spec["nav_sections"], f"digital_twin should be hidden in {ed_id}")
            if ed_id == "ULTRA PRO MAX":
                self.assertIn("research", spec["nav_sections"])
                self.assertEqual(len(spec["nav_sections"]), 13)
            else:
                self.assertNotIn("research", spec["nav_sections"])

    def test_expired_session_rejected_and_api_matches_direct_bess_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "math_test.sqlite3"
            old_db = os.environ.get("ZENNO_DB_PATH")
            os.environ["ZENNO_DB_PATH"] = str(db_path)
            try:
                db.init_db(db_path)
                client = TestClient(api.create_app())
                prof = client.post("/api/auth/local/profiles", json={"display_name": "Math Verifier"}).json()
                token = prof["session_token"]
                hdr = {"Authorization": f"Bearer {token}"}

                # Force session expiry in SQLite and verify immediate 401 rejection.
                past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
                with db.connect(db_path) as conn:
                    conn.execute("UPDATE sessions SET expires_at = ?", (past,))
                self.assertEqual(client.get("/api/projects", headers=hdr).status_code, 401)

                # Fresh login and independent numerical conservation check.
                prof2 = client.post("/api/auth/local/login", json={"user_id": prof["user"]["id"]}).json()
                hdr2 = {"Authorization": f"Bearer {prof2['session_token']}"}
                pid = client.post("/api/projects", headers=hdr2, json={"name": "Conservation Check"}).json()["project"]["id"]
                client.patch(
                    f"/api/projects/{pid}",
                    headers=hdr2,
                    json={
                        "battery_config": {
                            "enabled": True,
                            "nominal_energy_kwh": 100.0,
                            "max_charge_kw": 25.0,
                            "max_discharge_kw": 25.0,
                            "charge_efficiency": 0.9,
                            "discharge_efficiency": 0.8,
                            "soh": 0.8,
                            "min_soc": 0.1,
                            "max_soc": 0.9,
                            "initial_soc": 0.5,
                            "temperature_c": 25.0,
                            "replacement_inr_per_kwh": 18000.0,
                        },
                        "grid_config": {"max_import_kw": 60.0, "max_export_kw": 0.0},
                    },
                )
                rows = [
                    {"start_utc": "2026-12-04T10:00:00Z", "load_kw": 30, "solar_kw": 50, "battery_power_kw": -10},
                    {"start_utc": "2026-12-04T11:00:00Z", "load_kw": 65, "solar_kw": 5, "battery_power_kw": 7.2},
                ]
                ds = client.post(
                    f"/api/projects/{pid}/datasets/manual",
                    headers=hdr2,
                    json={"name": "Two Hour Fixture", "interval_minutes": 60, "rows": rows},
                ).json()["dataset"]
                sim_res = client.post(
                    f"/api/projects/{pid}/simulate",
                    headers=hdr2,
                    json={"dataset_id": ds["id"]},
                ).json()["analysis"]["result"]

                # Direct bess.simulation check.
                t0 = datetime(2026, 12, 4, 10, tzinfo=timezone.utc)
                direct = simulate(
                    EnergyProfiles([t0, t0 + timedelta(hours=1)], timedelta(hours=1), [30, 65], [50, 5]),
                    battery=BatterySpec(100, 25, 25, 0.9, 0.8, 0.8, 0.1, 0.9),
                    initial_energy_kwh=40.0,
                    battery_power_kw=[-10.0, 7.2],
                    grid_limits=GridLimits(60.0, 0.0),
                )
                sched_map = {q["key"]: q["value"] for q in sim_res["scheduled_summary"]}
                self.assertAlmostEqual(sched_map["grid_import"], direct.totals.grid_import_kwh, places=10)
                self.assertAlmostEqual(sched_map["curtailed_solar"], direct.totals.curtailed_solar_kwh, places=10)
                self.assertAlmostEqual(sched_map["conversion_loss"], direct.totals.battery_loss_kwh, places=10)
                self.assertAlmostEqual(sched_map["balance_residual"], direct.totals.balance_residual_kwh, places=12)
            finally:
                if old_db is None:
                    os.environ.pop("ZENNO_DB_PATH", None)
                else:
                    os.environ["ZENNO_DB_PATH"] = old_db


if __name__ == "__main__":
    unittest.main()
