"""Verification tests for ZENNO 3.0 Energy Planning Intelligence: sizing, DCF, Pareto, sensitivity, API & exports."""

from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import unittest

from fastapi.testclient import TestClient
import openpyxl
from pptx import Presentation

from bess.battery import BatterySpec
from bess.dispatch import time_tariff
from bess.finance import synthetic_prices
from bess.grid import GridLimits
from bess.planning import (
    LifecycleAssumptions,
    SizingObjective,
    compare_configurations,
    compute_cashflow_metrics,
    evaluate_lifecycle,
    optimize_capacity_pareto,
    run_sensitivity_analysis,
    size_battery,
)
from bess.profiles import EnergyProfiles
from bess.simulation import simulate
from bess.synthetic import synthetic_day
from zenno import api, db


def _make_timestamps(n: int, dt_minutes: int = 60):
    t0 = datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc)
    return tuple(t0 + timedelta(minutes=dt_minutes * i) for i in range(n))


class PlanningScientificUnitTests(unittest.TestCase):
    def test_hand_calculated_sizing_tiers_and_reserve(self):
        # 4-interval profile: peak net load = 80 kW (load 90 - solar 10), target = 60 kW -> excess 20 kW * 1h / 0.8 = 25 kWh usable.
        # Add reserve = 7 kWh -> required usable = 32 kWh.
        # SOC [0.10, 0.90] (usable_frac = 0.80) -> available = 32 / 0.80 = 40 kWh.
        # SOH = 0.80 -> nominal = 40 / 0.80 = 50 kWh.
        stamps = _make_timestamps(4, 60)
        profiles = EnergyProfiles(
            stamps,
            timedelta(hours=1),
            (30.0, 40.0, 90.0, 40.0),
            (0.0, 50.0, 10.0, 0.0),
        )
        obj = SizingObjective(
            peak_demand_target_kw=60.0,
            backup_hours=0.0,
            solar_surplus_capture_fraction=0.0,
            reserve_kwh=7.0,
            soh=0.80,
            min_soc=0.10,
            max_soc=0.90,
            initial_soc=0.50,
            charge_efficiency=0.90,
            discharge_efficiency=0.80,
            max_c_rate_charge=1.0,
            max_c_rate_discharge=1.0,
            min_duration_hours=1.0,
        )
        res = size_battery(profiles, obj, GridLimits(max_import_kw=90.0, max_export_kw=0.0))
        self.assertAlmostEqual(res["components"]["peak_shave_usable_kwh"], 25.0, places=3)
        self.assertAlmostEqual(res["usable_energy_kwh"], 32.0, places=3)
        self.assertAlmostEqual(res["available_energy_kwh"], 40.0, places=3)
        self.assertAlmostEqual(res["nominal_energy_kwh"], 50.0, places=3)
        self.assertAlmostEqual(res["usable_after_reserve_kwh"], 25.0, places=3)
        self.assertTrue(res["ledger_verification"]["scheduled_feasible"])
        self.assertLessEqual(res["ledger_verification"]["balance_residual_kwh"], 1e-12)

    def test_zero_battery_sufficient_and_infeasible_tight_grid_detection(self):
        stamps = _make_timestamps(4, 60)
        profiles = EnergyProfiles(stamps, timedelta(hours=1), (20.0, 20.0, 20.0, 20.0), (5.0, 5.0, 5.0, 5.0))
        zero_obj = SizingObjective(peak_demand_target_kw=50.0, backup_hours=0.0, reserve_kwh=0.0)
        z_res = size_battery(profiles, zero_obj, GridLimits())
        self.assertFalse(z_res["recommended"])
        self.assertEqual(z_res["sizing_status"], "zero_battery_sufficient")
        self.assertEqual(z_res["nominal_energy_kwh"], 0.0)

        # Infeasible grid limit tighter than target & baseline unserved load
        inf_obj = SizingObjective(peak_demand_target_kw=12.0, backup_hours=0.0)
        inf_res = size_battery(profiles, inf_obj, GridLimits(max_import_kw=10.0, max_export_kw=0.0))
        self.assertFalse(inf_res["ledger_verification"]["baseline_feasible"])
        self.assertTrue(len(inf_res["infeasibility_diagnostics"]) >= 1)

    def test_hand_calculated_dcf_npv_irr_payback_lcos_and_guards(self):
        # Known discrete cash flow: CAPEX = 1000 INR; constant savings = 500, OM = 100 -> CF_t = +400 for 4 years at r = 10%
        # Discount factor sum (t=1..4 at 0.10) = 1/1.1 + 1/1.21 + 1/1.331 + 1/1.4641 = 3.1698654463...
        # NPV = -1000 + 400 * 3.1698654463 = 267.946... -> 267.95 INR
        # Simple payback: Cum CF at t=2 is -200, t=3 is +200 -> 2.500 yr
        # Zero sign-change cash flow -> never achieves payback & IRR unavailable
        out = compute_cashflow_metrics(
            capex=1000.0,
            yearly_net_savings=[500.0, 500.0, 500.0, 500.0],
            yearly_om=[100.0, 100.0, 100.0, 100.0],
            yearly_replacement=[0.0, 0.0, 0.0, 0.0],
            yearly_residual=[0.0, 0.0, 0.0, 0.0],
            yearly_discharged_kwh=[100.0, 100.0, 100.0, 100.0],
            yearly_charging_cost=[50.0, 50.0, 50.0, 50.0],
            discount_rate=0.10,
        )
        self.assertAlmostEqual(out["npv"], 267.95, places=2)
        self.assertAlmostEqual(out["simple_payback_years"], 2.5, places=3)
        self.assertEqual(out["irr_status"], "unique_real_irr")
        # At IRR = 21.862%, -1000 + 400 * sum(1/(1+r)^t) = 0
        self.assertAlmostEqual(out["irr_pct"], 21.862, places=1)
        # Discounted storage cost = 1000 + 150 * 3.169865 = 1475.48; discounted kWh = 316.9865 -> LCOS ~ 4.6547
        self.assertAlmostEqual(out["lcos_per_kwh"], 4.6547, places=3)

        # Negative / never-payback cash flow & zero discharge guard
        never = compute_cashflow_metrics(
            capex=10_000.0,
            yearly_net_savings=[100.0, 100.0, 100.0],
            yearly_om=[200.0, 200.0, 200.0],
            yearly_replacement=[0.0, 0.0, 0.0],
            yearly_residual=[0.0, 0.0, 0.0],
            yearly_discharged_kwh=[0.0, 0.0, 0.0],
            yearly_charging_cost=[0.0, 0.0, 0.0],
            discount_rate=0.10,
        )
        self.assertIsNone(never["irr_pct"])
        self.assertIsNone(never["simple_payback_years"])
        self.assertEqual(never["simple_payback_status"], "never_achieves_payback")
        self.assertIsNone(never["lcos_per_kwh"])
        self.assertEqual(never["lcos_status"], "unavailable_zero_discharge")

        # Anti-double-counting guard
        with self.assertRaises(ValueError):
            LifecycleAssumptions(replacement_year=10, include_degradation_wear_in_cashflow=True)

        # Strict minimum window extrapolation rejection on 4-hour clip
        stamps = _make_timestamps(4, 60)
        p4 = EnergyProfiles(stamps, timedelta(hours=1), (30.0, 30.0, 30.0, 30.0), (0.0, 0.0, 0.0, 0.0))
        rep4 = simulate(p4)
        tar4 = time_tariff(p4, 7.0, 12.0, 11, 13, 2.0, 35.0, 18000.0, currency="INR")
        with self.assertRaises(ValueError):
            evaluate_lifecycle(rep4, rep4, tar4, None, 0.0, LifecycleAssumptions(require_min_window_hours=24.0))

    def test_solar_beats_solar_plus_expensive_battery_and_pareto_exhaustiveness(self):
        profiles, _ = synthetic_day(60)
        p = synthetic_prices("INR")
        tariff = time_tariff(profiles, p.off_peak, p.peak, 11, 13, p.export, p.demand, p.replacement, currency="INR")
        spec = BatterySpec(200.0, 50.0, 50.0, 0.90, 0.85, soh=0.80, min_soc=0.10, max_soc=0.90)
        # Expensive battery CAPEX where Solar only must outperform Solar + Battery
        assumptions = LifecycleAssumptions(
            currency="INR",
            battery_capex_per_kwh=45_000.0,
            pcs_capex_per_kw=8_000.0,
            solar_capex_per_kwp=35_000.0,
            analysis_horizon_years=10,
            replacement_year=8,
        )
        comp = compare_configurations(profiles, spec, 0.50, GridLimits(max_import_kw=90.0), tariff, assumptions, solar_kwp=40.0)
        by_name = {c["configuration"]: c for c in comp["configurations"]}
        self.assertTrue(all(by_name[k]["feasible"] for k in ("Grid only", "Solar only", "Battery only", "Solar + Battery")))
        self.assertLess(comp["marginal_battery_npv_over_solar"], 0.0)
        self.assertEqual(comp["recommended_by_npv"], "Solar only")

        # Exhaustive Pareto check against naive pairwise dominance over same grid
        pareto = optimize_capacity_pareto(
            profiles,
            GridLimits(max_import_kw=90.0),
            tariff,
            assumptions,
            candidate_energy_kwh=[0.0, 50.0, 100.0, 150.0],
            candidate_solar_scales=[1.0],
            base_solar_kwp=40.0,
        )
        self.assertGreaterEqual(pareto["pareto_count"], 1)
        # Verify no feasible candidate strictly dominates any Pareto frontier member across all 4 objectives
        feasible = [c for c in pareto["candidates"] if c["feasible"]]
        for front in pareto["pareto_frontier"]:
            fv = (
                front["lifecycle"]["annualized_total_system_cost"],
                front["grid_import_kwh"],
                front["peak_import_kw"],
                front["equivalent_full_cycles"],
            )
            for other in feasible:
                if other["candidate_id"] == front["candidate_id"]:
                    continue
                ov = (
                    other["lifecycle"]["annualized_total_system_cost"],
                    other["grid_import_kwh"],
                    other["peak_import_kw"],
                    other["equivalent_full_cycles"],
                )
                dom = all(a <= b + 1e-9 for a, b in zip(ov, fv)) and any(a < b - 1e-9 for a, b in zip(ov, fv))
                self.assertFalse(dom, f"{other['candidate_id']} wrongly dominates Pareto point {front['candidate_id']}")

        sens = run_sensitivity_analysis(profiles, spec, 0.50, GridLimits(max_import_kw=90.0), tariff, assumptions, solar_kwp=40.0)
        self.assertGreater(sens["scenarios"]["Optimistic"]["npv"], sens["scenarios"]["Base"]["npv"])
        self.assertLess(sens["scenarios"]["Pessimistic"]["npv"], sens["scenarios"]["Base"]["npv"])
        # Tornado sorted descending by swing_npv
        swings = [r["swing_npv"] for r in sens["tornado"]]
        self.assertEqual(swings, sorted(swings, reverse=True))


class PlanningApiGatingAndExportTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_db = os.environ.get("ZENNO_DB_PATH")
        self._db_path = Path(self._tmp.name) / "planning_test.sqlite3"
        os.environ["ZENNO_DB_PATH"] = str(self._db_path)
        db.init_db(self._db_path)
        self.client = TestClient(api.create_app())
        prof = self.client.post("/api/auth/local/profiles", json={"display_name": "Planning Engineer"}).json()
        self.headers = {"Authorization": f"Bearer {prof['session_token']}"}
        self.pid = self.client.post(
            "/api/projects",
            headers=self.headers,
            json={"name": "ZENNO 3.0 Factory", "site_name": "Nashik Plant", "edition": "BASIC"},
        ).json()["project"]["id"]
        self.client.patch(
            f"/api/projects/{self.pid}",
            headers=self.headers,
            json={
                "battery_config": {
                    "enabled": True,
                    "nominal_energy_kwh": 100.0,
                    "max_charge_kw": 25.0,
                    "max_discharge_kw": 25.0,
                    "charge_efficiency": 0.90,
                    "discharge_efficiency": 0.85,
                    "soh": 0.80,
                    "min_soc": 0.10,
                    "max_soc": 0.90,
                    "initial_soc": 0.50,
                },
                "grid_config": {"max_import_kw": 90.0, "max_export_kw": 20.0},
            },
        )
        ds_resp = self.client.post(
            f"/api/projects/{self.pid}/datasets/synthetic-demo",
            headers=self.headers,
            json={"scenario_name": "Normal", "interval_minutes": 60, "include_battery_preset": False},
        ).json()
        self.ds_id = ds_resp["dataset"]["id"]

    def tearDown(self):
        if self._old_db is None:
            os.environ.pop("ZENNO_DB_PATH", None)
        else:
            os.environ["ZENNO_DB_PATH"] = self._old_db
        self._tmp.cleanup()

    def test_edition_gating_templates_parity_and_planning_reports(self):
        # Downloadable planning templates in CSV, XLSX, JSON
        for kind, fmt in (
            ("planning_site_profile", "csv"),
            ("economic_assumptions", "xlsx"),
            ("economic_assumptions", "json"),
        ):
            tr = self.client.get(f"/api/templates/{kind}?format={fmt}")
            self.assertEqual(tr.status_code, 200)
            if fmt == "json":
                self.assertIn("rows", json.loads(tr.content.decode("utf-8")))

        # BASIC allows sizing, forbids configs & pareto
        r_size = self.client.post(
            f"/api/projects/{self.pid}/planning/size",
            headers=self.headers,
            json={"dataset_id": self.ds_id, "peak_demand_target_kw": 55.0, "backup_hours": 1.0, "reserve_kwh": 4.0},
        )
        self.assertEqual(r_size.status_code, 200)
        self.assertIn("nominal_energy_kwh", r_size.json()["analysis"]["result"])
        self.assertEqual(
            self.client.post(f"/api/projects/{self.pid}/planning/configs", headers=self.headers, json={"dataset_id": self.ds_id}).status_code,
            403,
        )

        # PRO allows configs, forbids pareto/sensitivity
        self.client.patch(f"/api/projects/{self.pid}", headers=self.headers, json={"edition": "PRO"})
        r_cfg = self.client.post(
            f"/api/projects/{self.pid}/planning/configs",
            headers=self.headers,
            json={"dataset_id": self.ds_id, "solar_kwp": 35.0},
        )
        self.assertEqual(r_cfg.status_code, 200)
        self.assertEqual(len(r_cfg.json()["analysis"]["result"]["configurations"]), 4)
        self.assertEqual(
            self.client.post(f"/api/projects/{self.pid}/planning/pareto", headers=self.headers, json={"dataset_id": self.ds_id}).status_code,
            403,
        )

        # ULTRA PRO MAX unlocks pareto, sensitivity, detailed XLSX & PPTX planning integration
        self.client.patch(f"/api/projects/{self.pid}", headers=self.headers, json={"edition": "ULTRA PRO MAX"})
        r_par = self.client.post(
            f"/api/projects/{self.pid}/planning/pareto",
            headers=self.headers,
            json={"dataset_id": self.ds_id, "candidate_energy_kwh": [0.0, 50.0, 100.0], "candidate_solar_scales": [1.0], "base_solar_kwp": 35.0},
        )
        self.assertEqual(r_par.status_code, 200)
        self.assertGreaterEqual(r_par.json()["analysis"]["result"]["pareto_count"], 1)

        r_sen = self.client.post(
            f"/api/projects/{self.pid}/planning/sensitivity",
            headers=self.headers,
            json={"dataset_id": self.ds_id, "solar_kwp": 35.0},
        )
        self.assertEqual(r_sen.status_code, 200)
        self.assertEqual(len(r_sen.json()["analysis"]["result"]["tornado"]), 6)

        # Exceeding candidate CPU budget returns clear 400
        self.assertEqual(
            self.client.post(
                f"/api/projects/{self.pid}/planning/pareto",
                headers=self.headers,
                json={
                    "dataset_id": self.ds_id,
                    "candidate_energy_kwh": [0, 10, 20, 30, 40, 50, 60, 70, 80, 90],
                    "candidate_power_kw": [10, 20, 30, 40, 50],
                    "candidate_solar_scales": [0.5, 1.0],
                },
            ).status_code,
            400,
        )

        # Presentation report includes Energy Planning sheet in XLSX and Planning slide in PPTX
        rpt = self.client.post(
            f"/api/projects/{self.pid}/reports",
            headers=self.headers,
            json={"title": "Planning Release Check", "mode": "presentation", "style": "Technical Engineering"},
        ).json()
        rid = rpt["report"]["id"]
        xlsx = self.client.get(f"/api/projects/{self.pid}/reports/{rid}/download?format=xlsx", headers=self.headers)
        self.assertEqual(xlsx.status_code, 200)
        wb = openpyxl.load_workbook(BytesIO(xlsx.content))
        self.assertIn("Energy Planning", wb.sheetnames)
        wb.close()

        pptx = self.client.get(f"/api/projects/{self.pid}/reports/{rid}/download?format=pptx", headers=self.headers)
        self.assertEqual(pptx.status_code, 200)
        prs = Presentation(BytesIO(pptx.content))
        slide_titles = [
            sh.text.strip()
            for sl in prs.slides
            for sh in sl.shapes
            if getattr(sh, "has_text_frame", False)
        ]
        self.assertTrue(any("Energy Planning" in t for t in slide_titles))


if __name__ == "__main__":
    unittest.main()
