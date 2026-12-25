"""Permanent verification tests for ZENNOFAB V10 Research Edition (Sections 09, 11, 15, 17-20, 23-28, 33-34)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from bess.assurance import classify_decision_assurance, compute_cvar, wilson_ci
from bess.benchmarks_v10 import run_analytical_fixtures, run_independent_benchmark_suite
from bess.degradation import analyze_rainflow_and_arrhenius
from bess.solar_wind import simulate_pv_ac_kw, simulate_wind_kw
from zenno import api, db, db_models


class ZennoFabV10ResearchTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = os.environ.get("ZENNO_DB_PATH")
        self.db_path = Path(self._tmp.name) / "v10_research.sqlite3"
        os.environ["ZENNO_DB_PATH"] = str(self.db_path)
        db.init_db(self.db_path)
        self.client = TestClient(api.create_app())
        prof = self.client.post("/api/auth/local/profiles", json={"display_name": "V10 Principal Scientist"})
        self.token = prof.json()["session_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}

    def tearDown(self):
        if self._old_db is None:
            os.environ.pop("ZENNO_DB_PATH", None)
        else:
            os.environ["ZENNO_DB_PATH"] = self._old_db
        self._tmp.cleanup()

    def test_analytical_fixtures_benchmarks_d2_d3_and_renewables(self):
        fx = run_analytical_fixtures()
        self.assertTrue(fx["all_passed"], fx)
        self.assertEqual(fx["passed_count"], fx["total_count"])

        bm = run_independent_benchmark_suite()
        self.assertTrue(bm["all_passed"], bm)
        self.assertGreaterEqual(len(bm["benchmarks"]), 5)

        rf = analyze_rainflow_and_arrhenius([0.5, 0.85, 0.25, 0.90, 0.40, 0.50], elapsed_hours=24.0, temperature_c=30.0)
        self.assertGreater(rf["d_cycle_miner"], 0.0)
        self.assertGreater(rf["d_calendar_arrhenius"], 0.0)
        self.assertGreaterEqual(rf["cycle_count_records"], 2)

        pv = simulate_pv_ac_kw([0.0, 500.0, 1000.0, 0.0], [20.0, 28.0, 35.0, 18.0], p_stc_kw=100.0, p_ac_rated_kw=90.0)
        self.assertEqual(pv[0], 0.0)
        self.assertEqual(pv[-1], 0.0)
        self.assertTrue(0.0 < pv[1] < pv[2] <= 90.0)

        wnd = simulate_wind_kw([1.5, 9.0, 28.0], rated_kw=50.0)
        self.assertEqual(wnd[0], 0.0)
        self.assertGreater(wnd[1], 0.0)
        self.assertEqual(wnd[2], 0.0)

    def test_wilson_cvar_and_assurance_hard_gates(self):
        w = wilson_ci(84, 100)
        self.assertAlmostEqual(w["p_hat"], 0.84, places=6)
        self.assertLess(w["low"], 0.84)
        self.assertGreater(w["high"], 0.84)

        cv = compute_cvar([10.0, 20.0, 30.0, 40.0], alpha=0.75)
        self.assertAlmostEqual(cv["expected_cost"], 25.0, places=6)
        self.assertAlmostEqual(cv["cvar_alpha"], 40.0, places=6)

        # Failed hard constraints NEVER receive Accept classification
        rej = classify_decision_assurance(
            feasible_count=9,
            total_count=10,
            costs=[100.0] * 9,
            infeasible_count=1,
            hard_constraint_violations=1,
            data_completeness=1.0,
        )
        self.assertNotEqual(rej["classification"], "Accept for computational review")

        # Insufficient completeness MUST return Insufficient evidence
        ins = classify_decision_assurance(
            feasible_count=10,
            total_count=10,
            costs=[100.0] * 10,
            data_completeness=0.50,
            min_completeness=0.95,
        )
        self.assertEqual(ins["classification"], "Insufficient evidence")

    def test_api_assurance_experiment_snapshots_schema_and_fixture_j_isolation(self):
        # Verify 27-entity SQLAlchemy ORM schema summary
        orm_info = self.client.get("/api/v10/schema-info", headers=self.headers)
        self.assertEqual(orm_info.status_code, 200)
        self.assertGreaterEqual(orm_info.json()["entity_count"], 27)
        self.assertTrue(orm_info.json()["postgresql_ready"])
        orm_engine = db_models.create_orm_schema(f"sqlite:///{(Path(self._tmp.name) / 'orm_test.sqlite3').as_posix()}")
        orm_engine.dispose()

        # Verify V10 Benchmarks API
        b_api = self.client.get("/api/v10/benchmarks", headers=self.headers)
        self.assertEqual(b_api.status_code, 200)
        self.assertTrue(b_api.json()["analytical_fixtures"]["all_passed"])
        self.assertTrue(b_api.json()["independent_benchmarks"]["all_passed"])

        # Fixture J & Snapshot / Assurance / Experiment Workflow
        p1 = self.client.post("/api/projects", headers=self.headers, json={"name": "Plant Alpha", "edition": "ULTRA PRO MAX"}).json()["project"]["id"]
        p2 = self.client.post("/api/projects", headers=self.headers, json={"name": "Plant Beta", "edition": "ULTRA PRO MAX"}).json()["project"]["id"]

        bat_cfg = {
            "battery_config": {
                "enabled": True, "nominal_energy_kwh": 100.0, "max_charge_kw": 25.0, "max_discharge_kw": 25.0,
                "charge_efficiency": 0.95, "discharge_efficiency": 0.90, "soh": 0.95, "min_soc": 0.1, "max_soc": 0.9, "initial_soc": 0.5,
            },
            "grid_config": {"max_import_kw": 120.0, "max_export_kw": 50.0},
        }
        self.client.patch(f"/api/projects/{p1}", headers=self.headers, json=bat_cfg)

        csv_1 = (
            "start_utc,load_kw,solar_kw,battery_power_kw\n"
            + "\n".join(f"2026-01-01T{h:02d}:00:00+00:00,{30 + (h % 6) * 5},{20 if 8 <= h <= 16 else 0},0" for h in range(12))
        ).encode("utf-8")
        ds1 = self.client.post(
            f"/api/projects/{p1}/datasets/import",
            headers=self.headers,
            files={"file": ("p1.csv", csv_1, "text/csv")},
            data={"dataset_name": "Alpha 12h", "dataset_kind": "site_energy", "confirm_save": "true"},
        ).json()["dataset"]["id"]

        # Dispatch includes Section 15 solver_validation + snapshot link
        disp = self.client.post(f"/api/projects/{p1}/dispatch", headers=self.headers, json={"dataset_id": ds1, "horizon": 12})
        self.assertEqual(disp.status_code, 200, disp.text)
        sv = disp.json()["analysis"]["result"]["solver_validation"]
        self.assertEqual(sv["solver_status"], "Optimal")
        self.assertTrue(sv["input_snapshot_id"].startswith("snap_"))

        # Assurance + Multi-Model Disagreement
        as_res = self.client.post(
            f"/api/projects/{p1}/assurance/evaluate",
            headers=self.headers,
            json={"dataset_id": ds1, "scenario_count": 12, "horizon": 12},
        )
        self.assertEqual(as_res.status_code, 200, as_res.text)
        r_a = as_res.json()["analysis"]["result"]
        self.assertIn(r_a["assurance"]["classification"], {"Accept for computational review", "Revise", "Reject", "Insufficient evidence"})
        self.assertIn("model_cost_spread", r_a["multimodel_disagreement"])

        # Controlled 4-Arm Research Experiment
        exp_res = self.client.post(
            f"/api/projects/{p1}/assurance/experiment",
            headers=self.headers,
            json={"dataset_id": ds1, "disturbance": "missing_intervals", "scenario_count": 8, "horizon": 12},
        )
        self.assertEqual(exp_res.status_code, 200, exp_res.text)
        arms = exp_res.json()["analysis"]["result"]["arms"]
        self.assertEqual(set(arms.keys()), {"Method_A", "Method_B", "Method_C", "Method_D"})

        # Sensitivity & Resilience ENS
        sn_res = self.client.post(f"/api/projects/{p1}/assurance/sensitivity", headers=self.headers, json={"dataset_id": ds1})
        self.assertEqual(sn_res.status_code, 200, sn_res.text)
        self.assertIn("resilience", sn_res.json()["analysis"]["result"])

        # Fixture J: Upload unrelated dataset to Project Beta; verify Project Alpha snapshots & analyses stay completely invariant
        snaps_before = self.client.get(f"/api/projects/{p1}/snapshots", headers=self.headers).json()["snapshots"]
        self.client.post(
            f"/api/projects/{p2}/datasets/import",
            headers=self.headers,
            files={"file": ("p2.csv", csv_1, "text/csv")},
            data={"dataset_name": "Beta Unrelated", "dataset_kind": "site_energy", "confirm_save": "true"},
        )
        snaps_after = self.client.get(f"/api/projects/{p1}/snapshots", headers=self.headers).json()["snapshots"]
        self.assertEqual([s["canonical_spec_hash"] for s in snaps_before], [s["canonical_spec_hash"] for s in snaps_after])

    def test_api_completeness_suite_workflow_and_privacy(self):
        p = self.client.post(
            "/api/projects",
            headers=self.headers,
            json={"name": "Completeness Verification Site", "site_name": "Plant C", "edition": "ULTRA PRO MAX"},
        ).json()["project"]
        pid = p["id"]
        self.client.patch(
            f"/api/projects/{pid}",
            headers=self.headers,
            json={
                "battery_config": {
                    "enabled": True, "nominal_energy_kwh": 100.0, "max_charge_kw": 25.0, "max_discharge_kw": 25.0,
                    "charge_efficiency": 0.95, "discharge_efficiency": 0.90, "soh": 0.95, "min_soc": 0.1, "max_soc": 0.9, "initial_soc": 0.5,
                },
                "grid_config": {"max_import_kw": 300.0, "max_export_kw": 100.0},
            },
        )

        csv_ok = (
            "start_utc,load_kw,solar_kw,battery_power_kw\n"
            + "\n".join(f"2026-12-08T{h:02d}:00:00+00:00,{120 + (h % 4) * 15},{40 if 8 <= h <= 16 else 0},0" for h in range(24))
            + "\n"
        ).encode("utf-8")
        imp = self.client.post(
            f"/api/projects/{pid}/datasets/import",
            headers=self.headers,
            files={"file": ("site_c.csv", csv_ok, "text/csv")},
            data={"dataset_name": "Plant C Hourly", "dataset_kind": "site_energy", "confirm_save": "true"},
        )
        self.assertEqual(imp.status_code, 200, imp.text)
        ds_id = imp.json()["dataset"]["id"]

        # Section 03 Model Applicability Checker
        app_ok = self.client.post(
            f"/api/projects/{pid}/applicability-check",
            headers=self.headers,
            json={"model_id": "ac_simulation", "dataset_id": ds_id},
        )
        self.assertEqual(app_ok.status_code, 200, app_ok.text)
        self.assertEqual(app_ok.json()["status"], "Applicable")
        app_missing = self.client.post(
            f"/api/projects/{pid}/applicability-check",
            headers=self.headers,
            json={"model_id": "ac_simulation"},
        ).json()
        self.assertEqual(app_missing["status"], "Insufficient information")

        # Run a simulation to populate snapshot timeline + math debugger
        sim = self.client.post(
            f"/api/projects/{pid}/simulate",
            headers=self.headers,
            json={"dataset_id": ds_id, "horizon": 12},
        )
        self.assertEqual(sim.status_code, 200, sim.text)
        aid = sim.json()["analysis"]["id"]

        # Section 02 Mathematical Debugger
        dbg = self.client.get(f"/api/projects/{pid}/analyses/{aid}/debug", headers=self.headers)
        self.assertEqual(dbg.status_code, 200, dbg.text)
        dbg_data = dbg.json()
        self.assertEqual(dbg_data["analysis_id"], aid)
        self.assertIn("kWh", dbg_data["dimensional_units"])
        self.assertEqual(dbg_data["conservation_residual_kwh"], 0.0)
        self.assertGreater(len(dbg_data["intermediate_rows_sample"]), 0)

        # Section 06 Failure Intelligence Classifier
        diag = self.client.post(
            "/api/v10/diagnose-failure",
            headers=self.headers,
            json={"error_text": "Residual AC conservation mismatch exceeded tolerance", "verification": {"checks": {"residual": {"status": "FAIL"}}}},
        )
        self.assertEqual(diag.status_code, 200, diag.text)
        self.assertEqual(diag.json()["category"], "Energy conservation violation")

        # Section 04 Evidence Library & Section 10 Academy
        ev = self.client.get("/api/v10/evidence-library?q=Rainflow", headers=self.headers)
        self.assertEqual(ev.status_code, 200)
        self.assertTrue(any("R11" == r["id"] for r in ev.json()["references"]))
        ac = self.client.get("/api/v10/academy", headers=self.headers)
        self.assertEqual(ac.status_code, 200)
        self.assertEqual(len(ac.json()["lessons"]), 9)

        # Section 08 Timeline & Snapshot Config Restore
        tl = self.client.get(f"/api/projects/{pid}/timeline", headers=self.headers)
        self.assertEqual(tl.status_code, 200, tl.text)
        timeline = tl.json()["timeline"]
        self.assertGreaterEqual(len(timeline), 1)
        snap_id = timeline[0]["snapshot_id"]
        rst = self.client.post(f"/api/projects/{pid}/snapshots/{snap_id}/restore", headers=self.headers)
        self.assertEqual(rst.status_code, 200, rst.text)
        self.assertIn("untouched", rst.json()["immutable_note"])

        # Section 05 Peer Reviews
        pr_post = self.client.post(
            f"/api/projects/{pid}/peer-reviews",
            headers=self.headers,
            json={"analysis_id": aid, "status": "verified", "comment": "Conservation residual is exactly zero."},
        )
        self.assertEqual(pr_post.status_code, 200, pr_post.text)
        pr_list = self.client.get(f"/api/projects/{pid}/peer-reviews", headers=self.headers).json()["reviews"]
        self.assertEqual(len(pr_list), 1)
        self.assertEqual(pr_list[0]["status"], "verified")

        # Section 12 Secret-Free Feedback Collection (verify zero cookie/secret leakage)
        fb_res = self.client.post(
            "/api/feedback",
            headers=self.headers,
            json={
                "project_id": pid,
                "module": "simulation",
                "category": "numerical_mismatch",
                "severity": "low",
                "expected_behavior": "Zero conservation residual",
                "actual_behavior": "Confirmed exact zero",
                "consent_attach_diagnostics": False,
                "edition": "ULTRA PRO MAX",
                "route": "/simulation",
                "user_agent": "ShouldBeStrippedWithoutConsent",
            },
        )
        self.assertEqual(fb_res.status_code, 200, fb_res.text)
        fb_item = fb_res.json()["feedback"]
        self.assertEqual(json.loads(fb_item["diagnostics_json"]), {})
        fb_list = self.client.get("/api/feedback", headers=self.headers).json()["feedback"]
        self.assertTrue(any(f["id"] == fb_item["id"] for f in fb_list))

        # Section 18 SBOM & Section 20 Honest Readiness Dashboard (no overall %)
        sbom = self.client.get("/api/v10/sbom", headers=self.headers)
        self.assertEqual(sbom.status_code, 200)
        self.assertGreater(len(sbom.json()["python_dependencies"]), 5)
        self.assertGreater(len(sbom.json()["frontend_dependencies"]), 5)
        rd = self.client.get("/api/v10/readiness", headers=self.headers)
        self.assertEqual(rd.status_code, 200)
        self.assertTrue(rd.json()["overall_pct_disallowed"])
        self.assertEqual(len(rd.json()["dimensions"]), 6)

        # Audit Regression: Jobs ledger recorded real completed job & zero fake progress
        jobs = self.client.get(f"/api/projects/{pid}/jobs", headers=self.headers)
        self.assertEqual(jobs.status_code, 200, jobs.text)
        job_list = jobs.json()["jobs"]
        self.assertGreaterEqual(len(job_list), 1)
        self.assertEqual(job_list[0]["status"], "COMPLETED")
        self.assertEqual(job_list[0]["result_analysis_id"], aid)

    def test_audit_edition_migration_public_auth_and_benchmark_disclosure(self):
        # 1. Clean-room comparator disclosure never fakes direct external software execution
        b = run_independent_benchmark_suite()
        self.assertFalse(b["direct_external_library_executed"])
        self.assertEqual(b["comparator_type"], "clean_room_scipy_analytical_reference")

        # 2. Lossless 5-tier -> 4-tier migration on stored DB rows + API input aliases
        from zenno import db, editions
        p_adv = self.client.post("/api/projects", headers=self.headers, json={"name": "Mig Adv", "edition": "ADVANCED"})
        p_ult = self.client.post("/api/projects", headers=self.headers, json={"name": "Mig Ult", "edition": "ULTRA"})
        p_max = self.client.post("/api/projects", headers=self.headers, json={"name": "Mig Max", "edition": "PRO MAX"})
        self.assertEqual(p_adv.json()["project"]["edition"], editions.PRO)
        self.assertEqual(p_ult.json()["project"]["edition"], editions.ULTRA_PRO)
        self.assertEqual(p_max.json()["project"]["edition"], editions.ULTRA_PRO_MAX)
        self.assertEqual(editions.EDITION_ORDER, ("BASIC", "PRO", "ULTRA PRO", "ULTRA PRO MAX"))

        # Insert raw legacy SQLite row and confirm init_db migrates non-destructively
        pid_raw = p_adv.json()["project"]["id"]
        with db.connect() as conn:
            conn.execute("UPDATE projects SET edition = 'ULTRA' WHERE id = ?", (pid_raw,))
        db.init_db()
        reloaded = self.client.get(f"/api/projects/{pid_raw}", headers=self.headers).json()["project"]
        self.assertEqual(reloaded["edition"], "ULTRA PRO")

        # 3. Public hosted mode strictly refuses offline local profile creation/login (403)
        old_pub = os.environ.get("ZENNO_PUBLIC_MODE")
        os.environ["ZENNO_PUBLIC_MODE"] = "1"
        try:
            st = self.client.get("/api/auth/status").json()
            self.assertFalse(st["capabilities"]["local_mode_enabled"])
            self.assertEqual(self.client.get("/api/auth/local/profiles").status_code, 403)
            self.assertEqual(self.client.post("/api/auth/local/profiles", json={"display_name": "Bypass"}).status_code, 403)
        finally:
            if old_pub is None:
                os.environ.pop("ZENNO_PUBLIC_MODE", None)
            else:
                os.environ["ZENNO_PUBLIC_MODE"] = old_pub
