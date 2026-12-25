"""ZENNO 8.0 Enterprise Energy Intelligence & Scientific Benchmark Acceptance Tests (Section 49)."""

import os
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient

from bess.synthetic import synthetic_day
from bess.validation_lab import run_benchmark_suite
from zenno import api, db


class Zenno8EnterpriseAndBenchmarkTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._db_path = Path(self._tmp.name) / "zenno8_test.sqlite3"
        self._old_db = os.environ.get("ZENNO_DB_PATH")
        os.environ["ZENNO_DB_PATH"] = str(self._db_path)
        db.init_db(self._db_path)
        self.client = TestClient(api.create_app())
        resp = self.client.post(
            "/api/auth/local/profiles",
            json={"display_name": "Prince Kumar", "organization": "ZENNO Enterprise", "role_title": "Lead Architect"},
        )
        self.assertEqual(resp.status_code, 200)
        self.user_id = resp.json()["user"]["id"]
        p = self.client.post(
            "/api/projects",
            json={"name": "Enterprise Multi-Site", "site_name": "Pune Plant", "location": "India", "edition": "ULTRA PRO MAX"},
        )
        self.assertEqual(p.status_code, 200)
        self.pid = p.json()["project"]["id"]
        self.client.patch(
            f"/api/projects/{self.pid}",
            json={
                "battery_config": {
                    "enabled": True, "nominal_energy_kwh": 100.0, "max_charge_kw": 25.0, "max_discharge_kw": 25.0,
                    "charge_efficiency": 0.90, "discharge_efficiency": 0.80, "soh": 0.80, "min_soc": 0.10, "max_soc": 0.90, "initial_soc": 0.50,
                },
                "grid_config": {"max_import_kw": 120.0, "max_export_kw": 60.0},
            },
        )

    def tearDown(self):
        if self._old_db is None:
            os.environ.pop("ZENNO_DB_PATH", None)
        else:
            os.environ["ZENNO_DB_PATH"] = self._old_db
        self._tmp.cleanup()

    def _upload_site_csv(self):
        prof, sched = synthetic_day(60)
        lines = ["start_utc,load_kw,solar_kw,battery_power_kw"]
        for ts, lkw, skw, bkw in zip(prof.timestamps, prof.load_kw, prof.solar_kw, sched):
            lines.append(f"{ts.isoformat()},{lkw},{skw},{bkw}")
        res = self.client.post(
            f"/api/projects/{self.pid}/datasets/import",
            files={"file": ("site24h.csv", "\n".join(lines).encode("utf-8"), "text/csv")},
            data={"dataset_name": "Metered Profile 24h", "dataset_kind": "site_energy", "interval_minutes": "60", "confirm_save": "true"},
        )
        self.assertEqual(res.status_code, 200)
        return res.json()["dataset"]["id"]

    def test_canonical_benchmarks_independent_scipy_and_network_dispatch(self):
        bench = run_benchmark_suite()
        self.assertIn("Passed", bench["suite_status"])
        by_id = {c["benchmark_id"]: c for c in bench["cases"]}
        for cid in ("analytical_2bus", "wscc_case9", "ieee_33bus"):
            self.assertTrue(by_id[cid]["converged_nr"])
            self.assertTrue(by_id[cid]["converged_scipy_ref"])
            self.assertLessEqual(by_id[cid]["max_vm_diff_vs_scipy_pu"], 1e-6)
        self.assertAlmostEqual(by_id["wscc_case9"]["min_v_pu"], 0.99563, places=4)
        self.assertAlmostEqual(by_id["ieee_33bus"]["min_v_pu"], 0.91309, places=4)

        b_api = self.client.get("/api/benchmarks/power-systems", params={"project_id": self.pid})
        self.assertEqual(b_api.status_code, 200)
        self.assertIn("Passed", b_api.json()["suite_status"])

        # Section 36: omitting dataset_id without explicit synthetic consent returns 400
        self.assertEqual(self.client.post(f"/api/projects/{self.pid}/research/timeseries-network", json={}).status_code, 400)
        ts_net = self.client.post(f"/api/projects/{self.pid}/research/timeseries-network", json={"allow_synthetic_benchmark": True})
        self.assertEqual(ts_net.status_code, 200, ts_net.text)
        res_ts = ts_net.json()["analysis"]["result"]
        self.assertEqual(res_ts["converged_steps"], res_ts["steps"])

        nc = self.client.post(f"/api/projects/{self.pid}/research/network-constrained-dispatch", json={"allow_synthetic_benchmark": True})
        self.assertEqual(nc.status_code, 200, nc.text)
        self.assertTrue(nc.json()["analysis"]["result"]["accepted_by_ac_verification"])

    def test_multisite_assets_replay_experiments_manifest_reports_and_rbac(self):
        ds_id = self._upload_site_csv()

        # 1. Create modeled and measured sites + verify S01 explicit dataset assignment & carbon disclosure
        s1_unassigned = self.client.post(f"/api/projects/{self.pid}/enterprise/sites", json={"name": "Pune Unassigned", "data_mode": "measured"}).json()["site"]
        cmp_unassigned = self.client.get(f"/api/projects/{self.pid}/enterprise/sites/compare").json()
        self.assertEqual(cmp_unassigned["comparisons"][0]["status"], "unresolved_dataset")
        s1 = self.client.patch(
            f"/api/projects/{self.pid}/enterprise/sites/{s1_unassigned['id']}/dataset",
            json={"dataset_id": ds_id, "production_period_hours": 24.0, "production_period_label": "daily_24h", "annual_production_units": 1200.0},
        ).json()["site"]
        s2 = self.client.post(f"/api/projects/{self.pid}/enterprise/sites", json={"name": "Chennai Depot B", "data_mode": "modeled", "dataset_id": ds_id, "annual_production_units": 900.0, "production_period_hours": 24.0}).json()["site"]
        cmp_res = self.client.get(f"/api/projects/{self.pid}/enterprise/sites/compare")
        self.assertEqual(cmp_res.status_code, 200)
        cmp_data = cmp_res.json()
        self.assertEqual(cmp_data["sites_compared"], 2)
        self.assertGreater(len(cmp_data["warnings"]), 0)
        self.assertIn("NOT eligible as verified carbon credits", cmp_data["comparisons"][0]["emissions"]["non_certification_notice"])

        # 2. Asset Registry versioning
        ast1 = self.client.post(
            f"/api/projects/{self.pid}/enterprise/assets",
            json={"site_id": s1["id"], "name": "LFP Container 1", "asset_type": "battery_container", "rated_kw": 50.0, "rated_kwh": 200.0},
        ).json()["asset"]
        self.assertEqual(ast1["version_num"], 1)
        ast2 = self.client.post(
            f"/api/projects/{self.pid}/enterprise/assets",
            json={"asset_id": ast1["id"], "name": "LFP Container 1 Rev", "asset_type": "battery_container", "rated_kw": 60.0, "rated_kwh": 200.0},
        ).json()["asset"]
        self.assertEqual(ast2["version_num"], 2)

        # 3. Recorded historical replay
        rep_r = self.client.post(f"/api/projects/{self.pid}/enterprise/recorded-replay/{ds_id}")
        self.assertEqual(rep_r.status_code, 200)
        self.assertIn("NOT Live Telemetry", rep_r.json()["replay_mode"])

        # 4. Research Studio budget approval guard + execution + deduplication + reproducibility manifest
        unapproved = self.client.post(
            f"/api/projects/{self.pid}/enterprise/experiments",
            json={"title": "Large Sweep", "question": "Sensitivity", "budget_limit": 24, "approved_by_user": False},
        )
        self.assertEqual(unapproved.status_code, 403)

        exp = self.client.post(
            f"/api/projects/{self.pid}/enterprise/experiments",
            json={"title": "Capacity Sweep", "question": "Cost vs kWh?", "strategy_type": "grid_search", "dataset_id": ds_id, "budget_limit": 6, "seed": 810},
        )
        self.assertEqual(exp.status_code, 200, exp.text)
        manifest = exp.json()["experiment"]["manifest"]
        self.assertEqual(manifest["random_seed"], 810)
        self.assertIn("load_lag1_autocorrelation", exp.json()["experiment"]["summary"])

        dup = self.client.post(
            f"/api/projects/{self.pid}/enterprise/experiments",
            json={"title": "Capacity Sweep", "question": "Cost vs kWh?", "strategy_type": "grid_search", "dataset_id": ds_id, "budget_limit": 6, "seed": 810},
        ).json()["experiment"]
        self.assertTrue(dup["deduplicated"])

        # 5. Enterprise Command Center + Public Data & Twin Comparison Lab
        cc = self.client.get("/api/enterprise/command-center", params={"project_id": self.pid}).json()
        self.assertEqual(cc["counts"]["sites"], 2)
        self.assertEqual(cc["counts"]["assets"], 1)
        pda = self.client.get("/api/research/public-data-audit").json()
        self.assertEqual(len(pda["digital_twin_comparison"]["models"]), 3)

        # 6. Time-series network + Report XLSX (Sheet 12) + PPTX
        self.client.post(f"/api/projects/{self.pid}/research/timeseries-network", json={"dataset_id": ds_id})
        rep = self.client.post(f"/api/projects/{self.pid}/reports", json={"title": "Enterprise Report", "mode": "presentation", "style": "Executive Summary"}).json()["report"]
        self.assertEqual(self.client.get(f"/api/projects/{self.pid}/reports/{rep['id']}/download?format=xlsx").status_code, 200)
        self.assertEqual(self.client.get(f"/api/projects/{self.pid}/reports/{rep['id']}/download?format=pptx").status_code, 200)

        # 7. Audit log + RBAC Viewer restriction (server-side 403 enforcement)
        aud = self.client.get("/api/enterprise/audit", params={"project_id": self.pid})
        self.assertEqual(aud.status_code, 200)
        self.assertGreater(len(aud.json()["audit_events"]), 0)

        role_patch = self.client.patch("/api/enterprise/rbac/role", json={"target_user_id": self.user_id, "rbac_role": "viewer"})
        self.assertEqual(role_patch.status_code, 200)
        blocked_create = self.client.post("/api/projects", json={"name": "Viewer Should Fail"})
        self.assertEqual(blocked_create.status_code, 403)
        blocked_aud = self.client.get("/api/enterprise/audit")
        self.assertEqual(blocked_aud.status_code, 403)
