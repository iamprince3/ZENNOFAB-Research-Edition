"""Verification tests for ZENNO 4.0 Battery Digital Twin: ECM/thermal physics, causal EKF/UKF, param ID & API."""

from io import BytesIO
import json
from math import exp
import os
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient
import openpyxl
from pptx import Presentation

from bess.digital_twin import (
    ECMParams,
    ThermalParams,
    compare_soc_estimators,
    generate_synthetic_vit_profile,
    identify_ecm_parameters,
    ocv_and_slope,
    run_twin_degradation_link,
    simulate_ecm_thermal,
    step_ecm_thermal,
)
from zenno import api, db


class DigitalTwinPhysicsAndEstimationTests(unittest.TestCase):
    def test_analytical_rc_step_response_and_thermal_energy_conservation(self):
        # Exact analytical 1RC step relaxation from v1=0 under constant discharge I=50A over dt=10s
        # v1_exact(t) = I * R1 * (1 - exp(-t / (R1*C1)))
        ecm = ECMParams(
            model_type="1RC", chemistry="LFP", nominal_capacity_ah=100.0, soh=1.0,
            coulombic_efficiency=1.0, r0_ohm=0.015, r1_ohm=0.020, c1_farad=1000.0,
            r0_temp_coeff_per_k=0.0,
        )
        therm = ThermalParams(c_th_j_per_k=1000.0, r_th_k_per_w=2.0, ambient_temp_c=25.0, initial_temp_c=25.0)
        step_out = step_ecm_thermal(0.5, 0.0, 0.0, 25.0, 50.0, 10.0, ecm, therm)
        v1_exact = 50.0 * 0.020 * (1.0 - exp(-10.0 / 20.0))
        self.assertAlmostEqual(step_out["v1_next"], v1_exact, places=12)
        self.assertAlmostEqual(step_out["thermal_residual_j"], 0.0, places=12)
        # Positive discharge current reduces SOC & drops terminal V below OCV
        self.assertLess(step_out["soc_next"], 0.5)
        self.assertLess(step_out["terminal_voltage_v"], step_out["ocv_v"])

        # Strict thermal conservation over multi-step dynamic drive & OCV monotonicity check
        for s in (0.0, 0.1, 0.3, 0.5, 0.7, 0.9, 1.0):
            _, slope = ocv_and_slope(s, "LFP")
            self.assertGreater(slope, 0.0)
            _, slope_nmc = ocv_and_slope(s, "NMC")
            self.assertGreater(slope_nmc, 0.0)

        sim = simulate_ecm_thermal(
            [0.0, 10.0, 20.0, 30.0, 40.0],
            [0.0, 60.0, 60.0, 0.0, -40.0],
            ecm,
            therm,
            initial_soc=0.60,
        )
        bal = sim["summary"]["total_heat_gen_kj"] - sim["summary"]["stored_thermal_delta_kj"] - sim["summary"]["heat_rejected_kj"]
        self.assertAlmostEqual(bal, 0.0, places=4)
        self.assertFalse(sim["soc_bounds_violated"])

    def test_causal_ekf_ukf_converge_against_biased_cc_without_future_leakage(self):
        ecm = ECMParams(model_type="1RC", chemistry="NMC", nominal_capacity_ah=50.0, r0_ohm=0.018, r1_ohm=0.015, c1_farad=1400.0)
        therm = ThermalParams()
        gen = generate_synthetic_vit_profile(
            "HPPC Pulse", duration_s=1500, dt_s=5.0, ecm=ecm, thermal=therm,
            initial_soc=0.75, voltage_noise_mv=3.0, current_bias_a=1.5, seed=77,
        )
        # Deliberately feed wrong initial guess 52% vs 75% true SOC + 1.5A sensor bias
        comp = compare_soc_estimators(
            gen["time_s"], gen["current_a"], gen["voltage_v"], gen["temperature_c"],
            ecm, initial_soc_guess=0.52, true_soc=gen["true_soc"],
        )
        cc = comp["estimators"]["Coulomb Counting"]
        ekf = comp["estimators"]["Extended Kalman Filter (EKF)"]
        ukf = comp["estimators"]["Unscented Kalman Filter (UKF)"]

        self.assertTrue(ekf["psd_stable"])
        self.assertTrue(ukf["psd_stable"])
        # EKF & UKF recover SOC much more accurately than biased open-loop CC
        self.assertLess(ekf["soc_metrics"]["rmse_pp"], cc["soc_metrics"]["rmse_pp"] * 0.4)
        self.assertLess(ukf["soc_metrics"]["rmse_pp"], cc["soc_metrics"]["rmse_pp"] * 0.4)

        # Strict causality test: mutating telemetry after k_cut must leave EKF/UKF estimates <= k_cut bit-identical
        k_cut = 40
        v_mut = list(gen["voltage_v"])
        i_mut = list(gen["current_a"])
        for j in range(k_cut + 1, len(v_mut)):
            v_mut[j] += 0.35
            i_mut[j] -= 25.0
        comp_mut = compare_soc_estimators(
            gen["time_s"], i_mut, v_mut, gen["temperature_c"],
            ecm, initial_soc_guess=0.52, true_soc=gen["true_soc"],
        )
        self.assertEqual(
            ekf["soc"][: k_cut + 1],
            comp_mut["estimators"]["Extended Kalman Filter (EKF)"]["soc"][: k_cut + 1],
        )
        self.assertEqual(
            ukf["soc"][: k_cut + 1],
            comp_mut["estimators"]["Unscented Kalman Filter (UKF)"]["soc"][: k_cut + 1],
        )

    def test_parameter_identification_recovers_truth_and_rejects_flat_current(self):
        true_ecm = ECMParams(model_type="1RC", chemistry="NMC", nominal_capacity_ah=100.0, r0_ohm=0.022, r1_ohm=0.016, c1_farad=1600.0)
        gen = generate_synthetic_vit_profile(
            "HPPC Pulse", duration_s=1200, dt_s=5.0, ecm=true_ecm,
            initial_soc=0.70, voltage_noise_mv=2.0, current_bias_a=0.0, seed=19,
        )
        # Note: pass noiseless true current with noisy voltage so ID tests voltage model recovery cleanly
        ident = identify_ecm_parameters(
            gen["time_s"], gen["true_current_a"], gen["voltage_v"], gen["temperature_c"],
            nominal_capacity_ah=100.0, chemistry="NMC", initial_soc=0.70, fit_fraction=0.70, model_type="1RC",
        )
        self.assertTrue(ident["converged"])
        ip = ident["identified_params"]
        self.assertAlmostEqual(ip["r0_ohm"], 0.022, delta=0.002)
        self.assertAlmostEqual(ip["r1_ohm"], 0.016, delta=0.004)
        self.assertLess(ident["holdout_metrics"]["rmse_mv"], 6.0)

        # Reject unidentifiable constant-current excitation
        flat_t = [i * 5.0 for i in range(40)]
        flat_i = [10.0] * 40
        flat_v = [3.30] * 40
        flat_temp = [25.0] * 40
        with self.assertRaises(ValueError):
            identify_ecm_parameters(flat_t, flat_i, flat_v, flat_temp)

        # Degradation stress link sanity check
        sim = simulate_ecm_thermal(gen["time_s"], gen["true_current_a"], true_ecm, ThermalParams(), initial_soc=0.70)
        deg = run_twin_degradation_link(sim)
        self.assertGreater(deg["efc_per_run"], 0.0)
        self.assertLess(deg["projected_year1_soh_pct"], 100.0)


class DigitalTwinApiGatingImportAndExportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = os.environ.get("ZENNO_DB_PATH")
        self._db_path = Path(self._tmp.name) / "twin_test.sqlite3"
        os.environ["ZENNO_DB_PATH"] = str(self._db_path)
        db.init_db(self._db_path)
        self.client = TestClient(api.create_app())
        prof = self.client.post("/api/auth/local/profiles", json={"display_name": "Digital Twin Lead"}).json()
        self.headers = {"Authorization": f"Bearer {prof['session_token']}"}
        self.pid = self.client.post(
            "/api/projects",
            headers=self.headers,
            json={"name": "ZENNOFAB Pack Twin", "site_name": "Test Lab", "edition": "PRO"},
        ).json()["project"]["id"]

    def tearDown(self):
        if self._old_db is None:
            os.environ.pop("ZENNO_DB_PATH", None)
        else:
            os.environ["ZENNO_DB_PATH"] = self._old_db
        self._tmp.cleanup()

    def test_edition_gating_vit_upload_validation_audit_and_reports(self):
        # Download Digital Twin templates
        for kind, fmt in (("battery_telemetry_vit", "csv"), ("battery_model_params", "json")):
            tr = self.client.get(f"/api/templates/{kind}?format={fmt}")
            self.assertEqual(tr.status_code, 200)
            if fmt == "json":
                self.assertIn("rows", json.loads(tr.content.decode("utf-8")))

        # PRO is blocked (403) from Digital Twin endpoints
        self.assertEqual(
            self.client.post(f"/api/projects/{self.pid}/digital-twin/simulate", headers=self.headers, json={}).status_code,
            403,
        )

        # ULTRA PRO unlocks simulate, validation-status, and soc-estimate, but blocks identify (403)
        self.client.patch(f"/api/projects/{self.pid}", headers=self.headers, json={"edition": "ULTRA PRO"})
        vstat = self.client.get(f"/api/projects/{self.pid}/digital-twin/validation-status", headers=self.headers)
        self.assertEqual(vstat.status_code, 200)
        self.assertEqual(vstat.json()["validation_tier"], "simulation_verified_only")

        # Upload battery_telemetry_vit CSV (built from template download!)
        vit_csv = self.client.get("/api/templates/battery_telemetry_vit?format=csv").content
        imp = self.client.post(
            f"/api/projects/{self.pid}/datasets/import",
            headers=self.headers,
            files={"file": ("sample_vit.csv", vit_csv, "text/csv")},
            data={"dataset_name": "Sample HPPC Telemetry", "dataset_kind": "battery_telemetry_vit", "confirm_save": "true"},
        )
        self.assertEqual(imp.status_code, 200, imp.text)
        vit_ds_id = imp.json()["dataset"]["id"]

        vstat2 = self.client.get(f"/api/projects/{self.pid}/digital-twin/validation-status", headers=self.headers).json()
        self.assertEqual(vstat2["validation_tier"], "measured_telemetry_loaded")

        r_sim = self.client.post(
            f"/api/projects/{self.pid}/digital-twin/simulate",
            headers=self.headers,
            json={"dataset_id": vit_ds_id},
        )
        self.assertEqual(r_sim.status_code, 200)
        self.assertIn("temperature_c", r_sim.json()["analysis"]["result"])

        r_soc = self.client.post(
            f"/api/projects/{self.pid}/digital-twin/soc-estimate",
            headers=self.headers,
            json={"dataset_id": vit_ds_id, "initial_soc_guess": 0.55},
        )
        self.assertEqual(r_soc.status_code, 200)
        self.assertIn("Unscented Kalman Filter (UKF)", r_soc.json()["analysis"]["result"]["estimators"])

        # ULTRA PRO blocked from parameter ID (403)
        self.assertEqual(
            self.client.post(f"/api/projects/{self.pid}/digital-twin/identify", headers=self.headers, json={"dataset_id": vit_ds_id}).status_code,
            403,
        )

        # ULTRA PRO MAX unlocks parameter identification + degradation link + XLSX Sheet 9 & PPTX slide
        self.client.patch(f"/api/projects/{self.pid}", headers=self.headers, json={"edition": "ULTRA PRO MAX"})
        r_sim2 = self.client.post(
            f"/api/projects/{self.pid}/digital-twin/simulate",
            headers=self.headers,
            json={"include_degradation_link": True},
        )
        self.assertEqual(r_sim2.status_code, 200)
        self.assertIsNotNone(r_sim2.json()["analysis"]["result"]["degradation_link"])

        r_id = self.client.post(
            f"/api/projects/{self.pid}/digital-twin/identify",
            headers=self.headers,
            json={"duration_s": 900, "dt_s": 5.0},
        )
        self.assertEqual(r_id.status_code, 200)
        self.assertTrue(r_id.json()["analysis"]["result"]["converged"])

        rpt = self.client.post(
            f"/api/projects/{self.pid}/reports",
            headers=self.headers,
            json={"title": "Digital Twin Audit Deck", "mode": "presentation", "style": "Technical Engineering"},
        ).json()
        rid = rpt["report"]["id"]
        wb = openpyxl.load_workbook(BytesIO(self.client.get(f"/api/projects/{self.pid}/reports/{rid}/download?format=xlsx", headers=self.headers).content))
        self.assertIn("Digital Twin", wb.sheetnames)
        wb.close()

        prs = Presentation(BytesIO(self.client.get(f"/api/projects/{self.pid}/reports/{rid}/download?format=pptx", headers=self.headers).content))
        titles = [sh.text.strip() for sl in prs.slides for sh in sl.shapes if getattr(sh, "has_text_frame", False)]
        self.assertTrue(any("Battery Digital Twin" in t for t in titles))


if __name__ == "__main__":
    unittest.main()
