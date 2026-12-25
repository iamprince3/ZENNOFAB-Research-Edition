"""Independent optimization calculations, uncertainty separation and UI assertions."""
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json
import socket
import unittest

from bess.battery import BatterySpec
from bess.degradation import LinearAgingModel
from bess.dispatch import Tariff
from bess.forecast import Forecast, Uncertainty
from bess.grid import GridLimits
from bess.risk import Plan, replay_plan
from bess.robust import S4, RobustSettings, design_set, robust_dispatch
from bess.robust_experiment import Selection, evaluate_robust, export_robust, load_robust, tradeoff
from examples.uncertainty_benchmark import benchmark


def two_intervals(load, rates, energy=0, grid=GridLimits()):
    case, original = benchmark().prepare()
    p = replace(original.profiles, timestamps=original.profiles.timestamps[:2],
                load_kw=load, solar_kw=(0,0))
    case = replace(case, profiles=p, grid_limits=grid, initial_energy_kwh=energy,
                   battery=BatterySpec(10,10,10))
    return case, Forecast(p,Tariff(rates,0,0,0), LinearAgingModel(0,0))


class RobustInputsTests(unittest.TestCase):
    def test_invalid_risk_and_tradeoff_common_denominator(self):
        for settings in (dict(confidence=1),dict(reserve_kwh=-1),dict(tail_weight=1.1),
                         dict(charge_headroom_kw=float("nan")),dict(objective="CVaR minimax")):
            with self.subTest(settings=settings),self.assertRaises(ValueError):
                RobustSettings(**settings)
        with self.assertRaises(ValueError):
            Selection(min_feasibility=1.1)
        a = dict(feasible=True,operating_cost=2)
        b = dict(feasible=True,operating_cost=3)
        rows = [dict(results={"A":a,"B":b}), dict(results={"A":a,"B":dict(feasible=False)})]
        result = tradeoff(rows,("A","B"),.8)
        self.assertEqual(result["A"]["common_priced"],1)
        self.assertEqual(result["B"]["attempted"],2)
        self.assertTrue(result["A"]["nondominated"])
        self.assertFalse(result["B"]["nondominated"])
        self.assertIsNone(result["B"]["expected_cost"])
        rows[0]["results"]["Oracle"] = dict(feasible=True,operating_cost=0)
        rows[1]["results"]["Oracle"] = dict(feasible=True,operating_cost=0)
        result = tradeoff(rows,("A","B","Oracle"),.8,references=("Oracle",))
        self.assertTrue(result["A"]["nondominated"])
        self.assertFalse(result["Oracle"]["nondominated"])


@unittest.skipUnless(find_spec("scipy"),"SciPy unavailable")
class RobustOptimizationTests(unittest.TestCase):
    def test_hand_minimax_uses_one_shared_schedule(self):
        case, f = two_intervals((0,10),(.1,.5))
        alternate = replace(f,tariff=replace(f.tariff,buy=(.5,.1)))
        run = robust_dispatch(case,(("A",f),("B",alternate)))
        # Bills for shifting x kWh are 5-0.4x and 1+0.4x. Equal at x=5.
        self.assertEqual(run["status"],"Certified optimum")
        self.assertEqual(run["power_kw"],(-5,5))
        self.assertAlmostEqual(run["objective_value"],3)
        for _, scenario in (("A",f),("B",alternate)):
            row = replay_plan(case,scenario,Plan("shared", run["power_kw"]))
            self.assertTrue(row["feasible"])
            self.assertAlmostEqual(row["residual_kwh"],0)
            self.assertAlmostEqual(row["terminal_deviation_kwh"],0)

    def test_fractional_tail_objective_matches_independent_costs(self):
        case, f = two_intervals((0,10),(.1,.5))
        b = replace(f,tariff=replace(f.tariff,buy=(.5,.1)))
        scenarios = (("A1",f),("A2",f),("B",b))
        settings = RobustSettings(objective="mean_cvar",confidence=.5,tail_weight=.25)
        run = robust_dispatch(case,scenarios,settings)
        # Costs [1,1,5] give mean 7/3 and upper 1.5-observation average 11/3.
        self.assertEqual(run["power_kw"],(-10,10))
        self.assertAlmostEqual(run["design"]["mean"],7/3)
        self.assertAlmostEqual(run["design"]["cvar"],11/3)
        self.assertAlmostEqual(run["objective_value"],8/3)
        cautious = robust_dispatch(case,scenarios,replace(settings,tail_weight=.75))
        self.assertEqual(cautious["power_kw"],(-5,5))

    def test_hand_reserve_grid_and_directional_headroom(self):
        case,f = two_intervals((8,0),(.5,.1),10,GridLimits.zero_export(8))
        scenarios = (("A",f),)
        # Replacing one discharged kWh later saves USD 0.40. Each bound limits x.
        for settings, expected in (
            (RobustSettings(),8),
            (RobustSettings(reserve_kwh=5),5),
            (RobustSettings(charge_headroom_kw=6),4),
            (RobustSettings(discharge_headroom_kw=7),3),
            (RobustSettings(import_headroom_kw=2),6),
        ):
            with self.subTest(settings=settings):
                run = robust_dispatch(case,scenarios,settings)
                self.assertEqual(run["power_kw"],(expected,-expected))
                self.assertAlmostEqual(run["objective_value"],4-.4*expected)
                ledger = replay_plan(case,f,Plan("probe",run["power_kw"]))
                self.assertAlmostEqual(ledger["terminal_deviation_kwh"],0)

    def test_export_credit_and_peak_are_settled_without_simultaneous_exchange(self):
        case,f = two_intervals((1,6),(.2,.5),0,GridLimits(8,2))
        f = replace(f,profiles=replace(f.profiles,solar_kw=(10,0)),
                    tariff=Tariff((.2,.5),.1,.5,0))
        # Site PV exceeds total load by 3 kWh. Moving 7–8 kWh allows all
        # 3 kWh to export across the two capped intervals, with zero imports.
        run = robust_dispatch(case,(("A",f),))
        charge, discharge = run["power_kw"]
        self.assertAlmostEqual(charge, -discharge)
        self.assertGreaterEqual(discharge, 7-1e-9)
        self.assertLessEqual(discharge, 8+1e-9)
        self.assertAlmostEqual(run["objective_value"],-.3)
        self.assertAlmostEqual(run["design_audits"][0]["peak_kw"],0)

    def test_joint_infeasibility_and_solver_failure_are_unpriced(self):
        case,f = two_intervals((0,10),(.1,.5),0,GridLimits.zero_export(5))
        b = replace(f,profiles=replace(f.profiles,load_kw=(0,30)))
        run = robust_dispatch(case,(("Nominal",f),("Adverse",b)))
        self.assertIsNone(run["power_kw"])
        self.assertIn("Infeasible",run["status"])
        with patch("scipy.optimize.milp",return_value=SimpleNamespace(status=1,success=False,message="time limit")):
            run = robust_dispatch(case,(("Nominal",f),))
        self.assertIsNone(run["power_kw"])
        self.assertIn("time limit",run["status"])
        impossible_reserve = robust_dispatch(case,(("Nominal",f),),RobustSettings(reserve_kwh=1))
        self.assertIn("reserve",impossible_reserve["status"])

    def test_held_out_seed_cannot_change_schedule_or_design(self):
        cfg = benchmark(3)
        r,_ = evaluate_robust(cfg)
        other,_ = evaluate_robust(replace(cfg,uncertainty=replace(cfg.uncertainty,seed=81)))
        self.assertEqual(r["designs"],other["designs"])
        self.assertEqual(r["design_scenarios"],other["design_scenarios"])
        self.assertNotEqual(r["scenarios"][0]["load_kw"],other["scenarios"][0]["load_kw"])
        self.assertNotEqual(r["recommendation"]["pilot_seed"],cfg.uncertainty.seed)
        self.assertEqual(r["recommendation"]["status"],"Unavailable")
        replay,_ = evaluate_robust(*load_robust(export_robust(r)))
        self.assertEqual(export_robust(r),export_robust(replay))

    def test_inside_and_outside_are_distinguished(self):
        cfg = replace(benchmark(2),uncertainty=Uncertainty(count=2,solar_sigma=0,load_sigma=0,
                      aging_sigma=0,temperature_sigma=0))
        report,_ = evaluate_robust(cfg)
        self.assertEqual(report["robust_in_design_count"],2)
        self.assertFalse(report["scenarios"][-1]["results"][S4]["in_design_set"])
        self.assertFalse(report["scenarios"][-1]["results"][S4]["feasible"])
        self.assertTrue(all(audit["residual_kwh"]<1e-7 for audit in report["designs"][S4]["design_audits"]))


@unittest.skipUnless(all(find_spec(x) for x in ("scipy","plotly","streamlit")),"UI dependencies unavailable")
class RobustAppTests(unittest.TestCase):
    def test_offline_strategy_matrix_and_chart_use_report(self):
        from streamlit.testing.v1 import AppTest
        with (patch.object(socket.socket,"connect",side_effect=AssertionError("network")),
              patch.object(socket.socket,"connect_ex",side_effect=AssertionError("network"))):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"),default_timeout=40).run()
            app.selectbox[0].set_value("Normal").run()
            app.button(key="navigate-Robust Optimization Laboratory").click().run()
            self.assertFalse(app.get("download_button"))
            next(w for w in app.number_input if w.label=="Monte Carlo draws").set_value(2)
            next(w for w in app.button if w.label=="Run robust comparison").click().run()
            self.assertFalse(app.exception)
            _, report, _ = app.session_state.robust_report
            expected = report["robust_summary"][S4]
            metric = next(m.value for m in app.metric if m.label=="S4 feasible draws")
            self.assertEqual(metric,f"{expected['feasible']}/{expected['attempted']}")
            data = json.loads(app.get("plotly_chart")[0].proto.spec)["data"]
            series = next(item for item in data if item["name"]==S4)
            self.assertEqual(series["x"],[expected["common_cost"]["mean"]])
            self.assertTrue(app.get("download_button"))
