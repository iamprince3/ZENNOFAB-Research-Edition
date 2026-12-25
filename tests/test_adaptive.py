"""Independent checks of causal dispatch, engineering state and paired risk."""
from dataclasses import replace
from datetime import timedelta
from importlib.util import find_spec
import json
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

from bess.adaptive import ADAPTIVE, Observation, adaptive_dispatch, diagnose, revise
from bess.battery import BatterySpec
from bess.degradation import LinearAgingModel
from bess.dispatch import Tariff
from bess.forecast import Forecast, Uncertainty
from bess.grid import GridLimits
from bess.reliability import (FROZEN, ORACLE, POLICIES, AdaptiveSettings, compare, evaluate_adaptive,
                              export_adaptive, load_adaptive)
from examples.uncertainty_benchmark import benchmark


def fixture(load, rates, *, demand=0, limits=GridLimits()):
    case, issued = benchmark().prepare()
    p = replace(issued.profiles, timestamps=issued.profiles.timestamps[:len(load)], load_kw=load,
                solar_kw=(0,)*len(load))
    case = replace(case, profiles=p, battery=BatterySpec(10,10,10), initial_energy_kwh=0, grid_limits=limits)
    forecast = Forecast(p, Tariff(rates, 0, demand, 200), LinearAgingModel())
    return case, forecast


class CausalAndPairedTests(unittest.TestCase):
    def test_meter_is_unavailable_before_end_and_updates_only_remaining_forecast(self):
        _, forecast = fixture((4, 8, 12), (.1,.2,.3))
        utc = forecast.profiles.timestamps
        with self.assertRaisesRegex(ValueError, "completed-interval"):
            revise(forecast, [Observation(utc[1]+timedelta(seconds=1), 5, 0, .2)], 1)
        with self.assertRaisesRegex(ValueError, "completed-interval"):
            revise(forecast, [Observation(utc[1], 5, 0, .2)], 0)
        issued = revise(forecast, [Observation(utc[1], 5, 0, .2)], 1)
        self.assertEqual(issued.profiles.timestamps, utc[1:])
        self.assertEqual(issued.profiles.load_kw, (10,15))
        self.assertEqual(issued.tariff.buy, (.4,.6))

    def test_recovery_and_cost_denominators_are_paired(self):
        priced = lambda value: dict(feasible=True, operating_cost=value)
        failed = dict(feasible=False)
        cases = [(priced(15), priced(12)), (failed, priced(20)), (priced(2), failed), (failed, failed)]
        rows = [dict(results=dict.fromkeys(POLICIES, failed) | {FROZEN:f, ADAPTIVE:a}) for f,a in cases]
        summary = compare(rows)
        p = summary["pairing"]
        self.assertEqual((p["paired_costs"],p["recovered"],p["worsened"]), (1,1,1))
        self.assertEqual(p["recovery_rate"], .5)
        self.assertEqual(p["improvement"]["mean"], 3)
        self.assertEqual(p["adaptive_loss"]["cvar"], -3)
        self.assertEqual(summary["strategies"][ADAPTIVE]["conditional_cost"]["mean"], 16)
        self.assertIsNone(summary["strategies"][ADAPTIVE]["mean_operating_cost"])
        self.assertIsNone(compare(rows[:1])["pairing"]["recovery_rate"])

    def test_structured_shortfalls_and_cost(self):
        case, f = fixture((10,10), (.1,.2))
        row = dict(feasible=False, terminal_deviation_kwh=1, violations=[
            dict(utc=f.profiles.timestamps[0].isoformat(), unserved_load_kwh=3.0,
                 unserved_charge_kwh=2.0, unallocated_surplus_kwh=0),
            dict(utc=f.profiles.timestamps[1].isoformat(), unserved_load_kwh=0,
                 unserved_charge_kwh=0, unallocated_surplus_kwh=1.0)])
        events = {r["code"]:r for r in diagnose(case, f, row)}
        self.assertEqual(len(events), 6)
        self.assertEqual(events["grid_import"]["magnitude"], 5)
        self.assertEqual(events["grid_export"]["magnitude"], 1)
        self.assertEqual(events["terminal_soc"]["unit"], "kWh")
        self.assertEqual(diagnose(case,f,dict(feasible=True,operating_cost=15),1,10)[0]["code"], "cost_overrun")


@unittest.skipUnless(find_spec("scipy"), "SciPy unavailable")
class RollingTests(unittest.TestCase):
    def test_hand_calculated_arbitrage_continuity_and_terminal(self):
        case, forecast = fixture((0,10), (.1,.5))
        run, timing = adaptive_dispatch(case, forecast, forecast)
        self.assertTrue(run["feasible"])
        states = run["trace"]
        self.assertAlmostEqual(states[0]["power_kw"], -10)
        self.assertAlmostEqual(states[0]["requested_end_kwh"], 10)
        self.assertAlmostEqual(states[1]["initial_energy_kwh"], 10)
        self.assertAlmostEqual(states[1]["power_kw"], 10)
        self.assertAlmostEqual(run["total"], 1)
        self.assertAlmostEqual(run["terminal_deviation_kwh"], 0)
        self.assertAlmostEqual(run["residual_kwh"], 0)
        self.assertEqual(len(timing), 2)

    def test_hand_calculated_sunk_peak(self):
        case, forecast = fixture((10,0,8), (.2,.2,.2), demand=1)
        run, _ = adaptive_dispatch(case, forecast, forecast)
        # The first load sets a 10 kW peak. Later cycling cannot reduce that bill.
        self.assertEqual([x["power_kw"] for x in run["trace"]], [0,0,0])
        self.assertEqual([x["prior_peak_kw"] for x in run["trace"]], [0,10,10])
        self.assertAlmostEqual(run["operating_cost"], .2*18+10)
        self.assertAlmostEqual(run["terminal_deviation_kwh"], 0)

    def test_future_realized_mutation_cannot_change_earlier_decisions(self):
        case, f = fixture((3,4,10), (.1,.2,.5))
        other = replace(f, profiles=replace(f.profiles, load_kw=(3,4,20)))
        a,_ = adaptive_dispatch(case,f,f)
        b,_ = adaptive_dispatch(case,f,other)
        self.assertEqual(a["revision_history"], b["revision_history"])
        self.assertEqual([r["power_kw"] for r in a["trace"]], [r["power_kw"] for r in b["trace"]])
        c,_ = adaptive_dispatch(case,f,f,update_every=2)
        self.assertEqual([r["start_index"] for r in c["revision_history"]], [0,2])

    def test_solver_failure_fallback_and_unreachable_end(self):
        case, f = fixture((0,10), (.1,.5))
        with patch("bess.adaptive._optimize", side_effect=RuntimeError("solver unavailable")):
            row,_ = adaptive_dispatch(case,f,f)
        self.assertTrue(row["feasible"])
        self.assertEqual(row["events"][0]["local_alternative"], "Idle to horizon end")
        bad = replace(case,grid_limits=GridLimits.zero_export(0))
        row,_ = adaptive_dispatch(bad,f,f)
        self.assertFalse(row["feasible"])
        self.assertFalse(row["trace"])
        self.assertIn("unreachable", row["events"][0]["code"])

    def test_seeded_suite_replay_and_structured_oracle_failure(self):
        cfg = benchmark(3)
        a,_ = evaluate_adaptive(cfg,AdaptiveSettings())
        again,_ = evaluate_adaptive(*load_adaptive(export_adaptive(a)))
        self.assertEqual(export_adaptive(a), export_adaptive(again))
        combined = a["scenarios"][-1]["results"]
        self.assertFalse(combined[ORACLE]["feasible"])
        self.assertEqual(combined[ORACLE]["events"][0]["code"],"solver_infeasible")
        self.assertNotIn("operating_cost", combined[ADAPTIVE])
        self.assertLess(len(combined[ADAPTIVE]["trace"]), 4)
        self.assertTrue(all(case["results"][ADAPTIVE].get("regret",0)>=0 for case in a["scenarios"]))


@unittest.skipUnless(all(find_spec(x) for x in ("scipy","streamlit","plotly")), "UI dependencies unavailable")
class AdaptiveAppTests(unittest.TestCase):
    def test_offline_challenge_displays_realized_and_frozen_backend_values(self):
        from streamlit.testing.v1 import AppTest

        with (patch.object(socket.socket, "connect", side_effect=AssertionError("network attempted")),
              patch.object(socket.socket, "connect_ex", side_effect=AssertionError("network attempted"))):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"), default_timeout=40).run()
            app.selectbox[0].set_value("Normal").run()
            app.button(key="navigate-Adaptive Decision Laboratory").click().run()
            self.assertFalse(app.get("download_button"))
            next(w for w in app.number_input if w.label=="Monte Carlo draws").set_value(2)
            next(w for w in app.button if w.label=="Run adaptive comparison").click().run()
            self.assertFalse(app.exception)
            _, report, _ = app.session_state.adaptive_report
            row = report["scenarios"][-3]
            chart = json.loads(app.get("plotly_chart")[-2].proto.spec)["data"]
            self.assertEqual(chart[1]["y"], list(row["load_kw"]))
            self.assertEqual(chart[4]["y"], list(report["plans"][FROZEN]["power_kw"]))
            self.assertTrue(app.get("download_button"))
