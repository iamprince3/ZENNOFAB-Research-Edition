import json
import socket
import unittest
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from bess.battery import BatterySpec
from bess.dispatch import STRATEGIES, Tariff, dispatch, idle_alternative, time_tariff
from bess.dispatch_report import experiment_record, report_json
from bess.experiment import scenario_template
from examples.dispatch_benchmarks import benchmarks


def two_hours():
    case = scenario_template("Normal", 60)
    profiles = replace(case.profiles, timestamps=case.profiles.timestamps[:2],
                       load_kw=(0, 10), solar_kw=(0, 0))
    return replace(case, profiles=profiles, battery=BatterySpec(10, 10, 10), initial_energy_kwh=0)


@unittest.skipUnless(find_spec("scipy"), "SciPy optimizer unavailable")
class DispatchTests(unittest.TestCase):
    def test_hand_optimum_arbitrage_and_wear(self):
        case = two_hours()
        tariff = Tariff((.1, .5), 0, 0, 200)
        _, base, runs = dispatch(case, tariff, 0)
        self.assertEqual(base["bill_usd"], 5)
        for name in STRATEGIES[1:]:
            run = runs[name]
            costs = run["costs"]
            self.assertAlmostEqual(costs["bill_usd"], 1)
            self.assertAlmostEqual(costs["efc"], 1)
            # One full discharge, 2 h at 50% mean SOC, 10 kWh rated.
            wear = 200*10*(.00004+.02*2/8760)
            self.assertAlmostEqual(costs["net_usd"], 4-wear)
            self.assertIn("+4.000000", idle_alternative(case, tariff, 0, STRATEGIES[1], 0, runs[STRATEGIES[1]]))

    def test_demand_peak_matches_continuous_optimum(self):
        _, base, runs = dispatch(two_hours(), Tariff((.2,.2), 0, 3, 0), 0)
        self.assertEqual(base["bill_usd"], 32)
        # min max(x,10-x) occurs at x=5 and energy cost stays at USD 2.
        for name in STRATEGIES[1:]:
            costs = runs[name]["costs"]
            self.assertAlmostEqual(costs["demand_usd"], 15)
            self.assertAlmostEqual(costs["bill_usd"], 17)

    def test_benchmark_feasibility_and_conservation(self):
        for label, case, tariff, target in benchmarks():
            baseline, base, runs = dispatch(case, tariff, target)
            self.assertEqual(base is None, label in ("Infeasible", "Limited import"))
            for name, run in runs.items():
                with self.subTest(label=label, strategy=name):
                    if label == "Infeasible":
                        self.assertIn("infeasible", run["status"].lower())
                        self.assertNotIn("costs", run)
                        continue
                    replay, costs = run["replay"], run["costs"]
                    self.assertTrue(replay.feasible)
                    self.assertAlmostEqual(replay.soc_history[-1][1], target)
                    self.assertAlmostEqual(costs["residual_kwh"], 0)
                    if base is None:
                        self.assertIsNone(costs["net_usd"])
                    for row in replay.intervals:
                        self.assertLessEqual(case.battery.min_soc, row.battery.soc)
                        self.assertLessEqual(row.battery.soc, case.battery.max_soc)
                        self.assertLessEqual(-case.battery.max_charge_kw, row.battery_power_kw)
                        self.assertLessEqual(row.battery_power_kw, case.battery.max_discharge_kw)
                        self.assertEqual(row.grid_import_kwh*row.grid_export_kwh, 0)
                        self.assertEqual(row.battery.grid_import_kwh*row.battery.grid_export_kwh, 0)
                        for value, cap in ((row.grid_import_kwh, case.grid_limits.max_import_kw),
                                           (row.grid_export_kwh, case.grid_limits.max_export_kw)):
                            if cap is not None:
                                self.assertLessEqual(value, cap*row.duration_h+1e-8)

    def test_high_wear_reverses_tradeoff(self):
        _, case, prices, target = next(x for x in benchmarks() if x[0]=="High wear")
        runs = dispatch(case, prices, target)[2]
        s2, s3 = [runs[name]["costs"] for name in STRATEGIES[1:]]
        self.assertGreater(s3["bill_usd"], s2["bill_usd"])
        self.assertGreater(s3["net_usd"], s2["net_usd"])
        self.assertLess(s3["efc"], s2["efc"])

    def test_quarter_hour_and_export_reproducibility(self):
        case = scenario_template("Excess solar", 15)
        tariff = time_tariff(case.profiles, .1, .5, 11, 13, .04, .5, 200)
        def record():
            return experiment_record(case, tariff, .4, dispatch(case, tariff, .4))
        first = record()
        self.assertEqual(report_json(first), report_json(record()))
        self.assertAlmostEqual(first["baseline"]["costs"]["export_revenue_usd"], .8)
        costs = first["strategies"][STRATEGIES[1]]["costs"]
        self.assertAlmostEqual(costs["bill_usd"], 62.28)

    def test_unmatched_endpoint_suppresses_savings(self):
        for run in dispatch(two_hours(), Tariff((.1,.5)), .5)[2].values():
            self.assertAlmostEqual(run["replay"].soc_history[-1][1], .5)
            self.assertIsNone(run["costs"]["net_usd"])

    def test_solver_timeout_or_missing_runtime(self):
        from types import SimpleNamespace
        for options in (dict(return_value=SimpleNamespace(success=False, status=1, message="time limit")),
                        dict(side_effect=OSError("runtime unavailable"))):
            with patch("scipy.optimize.milp", **options):
                runs = dispatch(two_hours(), Tariff((.1,.5)), 0)[2]
                self.assertIn("costs", runs[STRATEGIES[0]])
                for name in STRATEGIES[1:]:
                    self.assertNotIn("costs", runs[name])

    def test_infeasible_idle_alternative_and_zero_cycling(self):
        _, case, prices, target = next(x for x in benchmarks() if x[0]=="Limited import")
        run = dispatch(case, prices, target)[2][STRATEGIES[1]]
        self.assertIn("infeasible", idle_alternative(case, prices, target, STRATEGIES[1], 2, run))
        _, case, prices, target = next(x for x in benchmarks() if x[0]=="No economic benefit")
        for name, run in dispatch(case, prices, target)[2].items():
            if name in STRATEGIES[1:]:
                self.assertEqual(run["costs"]["efc"], 0)
                self.assertLess(run["costs"]["net_usd"], 0)

    def test_invalid_settings(self):
        for action in (lambda: Tariff((float("nan"),)), lambda: Tariff((.1,),.2),
                       lambda: Tariff((.1,), demand=-1), lambda: Tariff((.1,), replacement=float("inf")),
                       lambda: dispatch(two_hours(), Tariff((.1,)), .5),
                       lambda: dispatch(two_hours(), Tariff((.1,.5)), float("nan")),
                       lambda: dispatch(two_hours(), Tariff((.1,.5)), 0, ())):
            with self.assertRaises(ValueError):
                action()


@unittest.skipUnless(all(find_spec(x) for x in ("streamlit","plotly","scipy")), "UI stack unavailable")
class DispatchAppTests(unittest.TestCase):
    def test_offline_demo_and_stale_results(self):
        from streamlit.testing.v1 import AppTest
        with patch.object(socket.socket, "connect", side_effect=AssertionError("external connection")):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"), default_timeout=45).run()
            app.button(key="navigate-Data Center").click().run()
            next(x for x in app.button if x.label=="Apply profile demo").click().run()
            app.button(key="navigate-Economic Optimization Laboratory").click().run()
            next(x for x in app.selectbox if x.label=="Dispatch tariff").set_value("Custom USD").run()
            self.assertFalse(app.get("download_button"))
            next(x for x in app.button if x.label=="Run dispatch comparison").click().run()
            self.assertFalse(app.exception)
            (_, outcome) = app.session_state.dispatch_result
            self.assertEqual(app.metric[0].value, f"${outcome[1]['bill_usd']:,.2f}")
            run = outcome[2][STRATEGIES[0]]["replay"]
            ys = json.loads(app.get("plotly_chart")[1].proto.spec)["data"][0]["y"]
            self.assertEqual(ys, [100*s for _,s in run.soc_history])
            self.assertTrue(app.get("download_button"))
            next(x for x in app.number_input if x.label=="Export credit (USD/kWh)").set_value(.99).run()
            self.assertTrue(app.error)
            self.assertFalse(app.get("download_button"))
