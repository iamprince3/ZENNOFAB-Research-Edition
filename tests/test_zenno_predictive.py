"""ZENNO 5.0 scientific verification and API tests for Predictive Intelligence."""

import os
from tempfile import TemporaryDirectory
import unittest

from fastapi.testclient import TestClient

from bess.battery import BatterySpec
from bess.digital_twin import generate_synthetic_vit_profile
from bess.dispatch import Tariff
from bess.grid import GridLimits
from bess.predictive import (
    analyze_battery_anomalies,
    evaluate_ai_trust,
    evaluate_prediction_to_decision,
    run_counterfactual_studio,
    run_forecasting_lab,
)
from bess.synthetic import synthetic_day
from zenno.api import create_app


class PredictiveScientificUnitTests(unittest.TestCase):
    def test_causal_forecasting_lab_prevents_leakage_and_enforces_history_guards(self):
        prof, _ = synthetic_day(60)
        # Expand to 96h synthetic periodic load + solar to test 24h forecast & 168h guard
        load96 = list(prof.load_kw) * 4
        stamps96 = [f"2026-12-{1 + i // 24:02d}T{i % 24:02d}:00:00+00:00" for i in range(96)]
        fc = run_forecasting_lab(
            load96,
            stamps96,
            target="load_kw",
            horizon_hours=24,
            interval_minutes=60,
            provenance="SYNTHETIC_BENCHMARK",
        )
        self.assertGreaterEqual(len(fc["models"]), 5)
        self.assertEqual(len(fc["point_forecast"]), 24)
        self.assertEqual(len(fc["pi_90_lower"]), 24)
        for lo, pt, hi in zip(fc["pi_90_lower"], fc["point_forecast"], fc["pi_90_upper"]):
            self.assertLessEqual(lo, pt + 1e-6)
            self.assertLessEqual(pt, hi + 1e-6)
        self.assertIn(
            fc["trust"]["trust_state"],
            ("Supported", "Limited evidence", "High uncertainty", "Outside validated domain"),
        )

        # Short 24h series must reject 168h forecasting rather than inventing history
        with self.assertRaises(ValueError):
            run_forecasting_lab(
                prof.load_kw,
                [t.isoformat() for t in prof.timestamps],
                target="load_kw",
                horizon_hours=168,
                interval_minutes=60,
            )

        # Shift trigger in AI Trust Engine
        shifted = [40.0] * 48 + [120.0] * 24
        trust = evaluate_ai_trust(
            shifted,
            horizon_steps=6,
            interval_minutes=60,
            validation_errors=[2.0, 2.5, 3.0, 4.0],
            pi_observed_coverage=0.90,
            provenance="MEASURED",
        )
        self.assertEqual(trust["trust_state"], "Outside validated domain")

    def test_anomaly_detection_flags_synthetic_spike_without_claiming_fault(self):
        vit = generate_synthetic_vit_profile("HPPC Pulse", duration_s=300, dt_s=5.0)
        v_mod = list(vit["voltage_v"])
        t_mod = list(vit["temperature_c"])
        idx = len(v_mod) // 2
        v_mod[idx] -= 0.25
        for j in range(idx, min(len(t_mod), idx + 6)):
            t_mod[j] += 6.0

        res = analyze_battery_anomalies(
            vit["time_s"],
            vit["true_current_a"],
            v_mod,
            t_mod,
            provenance="SYNTHETIC_VIT_ANOMALY_BENCHMARK",
        )
        self.assertGreaterEqual(res["summary"]["total_flagged_steps"], 1)
        self.assertIn("NOT confirmed physical cell faults", res["diagnostic_disclaimer"])

    def test_counterfactual_and_prediction_to_decision_replay(self):
        prof, _ = synthetic_day(60)
        bat = BatterySpec(100, 25, 25, 0.9, 0.8, 0.8, 0.1, 0.9)
        gl = GridLimits(75.0, 25.0)
        tf = Tariff((7.0,) * len(prof.timestamps), 2.0, 35.0, 18000.0, "INR")

        cf = run_counterfactual_studio(prof, bat, 0.5, gl, tf)
        self.assertGreaterEqual(len(cf["scenarios"]), 4)
        self.assertTrue(any(s["feasible"] for s in cf["scenarios"]))

        p2d = evaluate_prediction_to_decision(prof, bat, 0.5, gl, tf)
        self.assertTrue(p2d["oracle"]["feasible"])
        self.assertGreaterEqual(len(p2d["strategies"]), 4)
        self.assertIn("paradox_detected", p2d)


class PredictiveApiGatingAndVersioningTests(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self._old_db = os.environ.get("ZENNO_DB_PATH")
        os.environ["ZENNO_DB_PATH"] = os.path.join(self._tmp.name, "zenno5.sqlite3")
        self.client = TestClient(create_app())

    def tearDown(self):
        if self._old_db is None:
            os.environ.pop("ZENNO_DB_PATH", None)
        else:
            os.environ["ZENNO_DB_PATH"] = self._old_db
        self._tmp.cleanup()

    def test_edition_gating_model_versioning_promotion_and_exports(self):
        reg = self.client.post("/api/auth/local/profiles", json={"display_name": "Prince Kumar", "organization": "ZENNO"})
        self.assertEqual(reg.status_code, 200)
        token = reg.json()["session_token"]
        self.client.headers.update({"Authorization": f"Bearer {token}"})

        # BASIC must block predictive counterfactual/forecast/decision
        p_basic = self.client.post("/api/projects", json={"name": "Pred Test", "edition": "BASIC"})
        pid = p_basic.json()["project"]["id"]
        # Upload a 48h site_energy CSV via /datasets/import so multi-step forecasting has sufficient history
        csv_lines = ["start_utc,load_kw,solar_kw,battery_power_kw"]
        for i in range(48):
            h = i % 24
            day = 1 + i // 24
            ld = 50.0 + 18.0 * (1 if 9 <= h <= 19 else 0) + (i % 3)
            pv = 45.0 if 9 <= h <= 16 else 0.0
            csv_lines.append(f"2026-12-{day:02d}T{h:02d}:00:00Z,{ld},{pv},0.0")
        imp = self.client.post(
            f"/api/projects/{pid}/datasets/import",
            data={"dataset_name": "Site 48h", "dataset_kind": "site_energy", "interval_minutes": "60", "confirm_save": "true"},
            files={"file": ("site48h.csv", "\n".join(csv_lines).encode("utf-8"), "text/csv")},
        )
        self.assertEqual(imp.status_code, 200, imp.text)
        ds_id = imp.json()["dataset"]["id"]

        self.assertEqual(self.client.post(f"/api/projects/{pid}/predictive/counterfactual", json={"dataset_id": ds_id}).status_code, 403)
        self.assertEqual(self.client.post(f"/api/projects/{pid}/predictive/forecast", json={"dataset_id": ds_id}).status_code, 403)

        # PRO unlocks counterfactual, keeps forecast/decision 403
        self.client.patch(
            f"/api/projects/{pid}",
            json={
                "edition": "PRO",
                "battery_config": {
                    "enabled": True,
                    "nominal_energy_kwh": 100.0,
                    "max_charge_kw": 25.0,
                    "max_discharge_kw": 25.0,
                    "charge_efficiency": 0.90,
                    "discharge_efficiency": 0.80,
                    "soh": 0.80,
                    "min_soc": 0.10,
                    "max_soc": 0.90,
                    "initial_soc": 0.50,
                },
                "grid_config": {"max_import_kw": 75.0, "max_export_kw": 25.0},
            },
        )
        cf_res = self.client.post(f"/api/projects/{pid}/predictive/counterfactual", json={"dataset_id": ds_id})
        self.assertEqual(cf_res.status_code, 200)
        self.assertEqual(self.client.post(f"/api/projects/{pid}/predictive/decision-impact", json={"dataset_id": ds_id}).status_code, 403)

        # ULTRA PRO unlocks forecast/anomaly/decision/retrain, keeps promotion 403
        self.client.patch(f"/api/projects/{pid}", json={"edition": "ULTRA PRO"})
        self.assertEqual(self.client.post(f"/api/projects/{pid}/predictive/forecast", json={"dataset_id": ds_id, "horizon_hours": 6}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/projects/{pid}/predictive/anomaly", json={"inject_synthetic_anomaly": True}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/projects/{pid}/predictive/decision-impact", json={"dataset_id": ds_id}).status_code, 200)

        retrain = self.client.post(f"/api/projects/{pid}/predictive/models/retrain", json={"dataset_id": ds_id, "target": "load_kw", "horizon_hours": 6})
        self.assertEqual(retrain.status_code, 200)
        cand_id = retrain.json()["candidate"]["id"]
        self.assertEqual(retrain.json()["candidate"]["status"], "candidate")
        self.assertFalse(retrain.json()["candidate"]["auto_promoted"])

        # Promotion locked in ULTRA PRO
        self.assertEqual(self.client.post(f"/api/projects/{pid}/predictive/models/{cand_id}/promote", json={"user_confirmed": True}).status_code, 403)

        # ULTRA PRO MAX enforces explicit user_confirmed=true before promoting (and unlocks presentation PPTX + XLSX export)
        self.client.patch(f"/api/projects/{pid}", json={"edition": "ULTRA PRO MAX"})
        self.assertEqual(self.client.post(f"/api/projects/{pid}/predictive/models/{cand_id}/promote", json={"user_confirmed": False}).status_code, 400)
        prom = self.client.post(f"/api/projects/{pid}/predictive/models/{cand_id}/promote", json={"user_confirmed": True})
        self.assertEqual(prom.status_code, 200)
        self.assertEqual(prom.json()["status"], "promoted")

        # Export includes Predictive Intel sheet & slide
        rep = self.client.post(f"/api/projects/{pid}/reports", json={"title": "Pred Deck", "mode": "presentation", "style": "Technical Engineering"})
        self.assertEqual(rep.status_code, 200)
        rid = rep.json()["report"]["id"]
        titles = [s["title"] for s in rep.json()["slides"]]
        self.assertIn("Predictive Intelligence & Decision Impact", titles)
        xlsx = self.client.get(f"/api/projects/{pid}/reports/{rid}/download?format=xlsx")
        self.assertEqual(xlsx.status_code, 200)
        pptx = self.client.get(f"/api/projects/{pid}/reports/{rid}/download?format=pptx")
        self.assertEqual(pptx.status_code, 200)
