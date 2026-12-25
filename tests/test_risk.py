"""Analytical tariff and paired forecast validation, including the live UI binding."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from importlib.util import find_spec
import json
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

from bess.dispatch import STRATEGIES, Tariff, settle
from bess.forecast import Uncertainty, realized_scenarios
from bess.grid import GridLimits
from bess.profiles import EnergyProfiles
from bess.risk import IDLE, NO_BATTERY, ORACLE, Plan, distribution, plan_dispatch, replay_plan
from bess.risk_experiment import MSEDCL, export_json, load_config
from bess.simulation import simulate
from bess.tariffs import msedcl_ht_industry
from examples.uncertainty_benchmark import benchmark


def zero_error():
    return Uncertainty(count=2, solar_sigma=0, load_sigma=0, aging_sigma=0,
                       temperature_sigma=0, price_sigma=0)


class TariffTests(unittest.TestCase):
    def test_half_hour_split_and_power_factor(self):
        # 11:00 UTC means 16:30 IST. 8 kWh becomes 10 kVAh at 0.8 PF.
        utc = datetime(2026, 12, 4, 11, tzinfo=timezone.utc)
        p = EnergyProfiles((utc,), timedelta(hours=1), (8,), (0,))
        tariff = msedcl_ht_industry(p, power_factor=.8, replacement_inr=18000)
        expected = 5*(8.44*.75+.81) + 5*(8.44*1.2+.81)
        row = settle(simulate(p), tariff)
        self.assertEqual(row["currency"], "INR")
        self.assertAlmostEqual(row["total"], expected)
        self.assertEqual(row["demand_cost"], 0)

    def test_season_and_effective_dates(self):
        p = EnergyProfiles((datetime(2026, 4, 1, 4, tzinfo=timezone.utc),),
                           timedelta(minutes=15), (4,), (0,))
        tariff = msedcl_ht_industry(p, power_factor=1, replacement_inr=0)
        self.assertAlmostEqual(settle(simulate(p), tariff)["total"], 8.44*.85+.81)
        for bad in (replace(p, timestamps=(p.timestamps[0]-timedelta(days=1),)),
                    replace(p, timestamps=(datetime(2027, 3, 31, 18, 29, tzinfo=timezone.utc),))):
            with self.assertRaisesRegex(ValueError, "FY 2026"):
                msedcl_ht_industry(bad, power_factor=1, replacement_inr=0)
        with self.assertRaises(ValueError):
            Tariff((1,), currency="EUR")
        with self.assertRaises(ValueError):
            msedcl_ht_industry(p, power_factor=0, replacement_inr=0)

    def test_upper_tail_fractional_weight(self):
        row = distribution((1, 2, 3, 4), .625)
        self.assertEqual(row["mean"], 2.5)
        self.assertEqual(row["var"], 3)
        self.assertAlmostEqual(row["cvar"], (4+.5*3)/1.5)
        self.assertEqual(distribution((-2,))["cvar"], -2)
        self.assertIsNone(distribution(()))


@unittest.skipUnless(find_spec("scipy"), "SciPy unavailable")
class ForecastTests(unittest.TestCase):
    def test_zero_error_and_portable_replay(self):
        config = replace(benchmark(), uncertainty=zero_error())
        a = config.run()
        self.assertTrue(all(r["rmse"] == 0 for r in a["forecast_errors"].values()))
        for row in a["scenarios"][:2]:
            for strategy in STRATEGIES:
                self.assertAlmostEqual(row["results"][strategy]["unexpected_cost"], 0)
                self.assertAlmostEqual(row["results"][strategy]["operating_cost"],
                                       row["results"][ORACLE+strategy]["operating_cost"])
        text = export_json(a)
        self.assertEqual(text, export_json(load_config(text).run()))

    def test_bias_bounds_and_seed(self):
        _, forecast = benchmark().prepare()
        u = replace(zero_error(), solar_bias=-.5, load_bias=.25)
        draw = next(realized_scenarios(forecast,u))[1]
        self.assertEqual(draw.profiles.solar_kw, tuple(x*.5 for x in forecast.profiles.solar_kw))
        self.assertEqual(draw.profiles.load_kw, tuple(x*1.25 for x in forecast.profiles.load_kw))
        wild = Uncertainty(count=10, load_sigma=2, solar_sigma=2, price_sigma=2)
        scenarios = list(realized_scenarios(forecast,wild))
        self.assertEqual(scenarios, list(realized_scenarios(forecast,wild)))
        for _, actual in scenarios:
            self.assertGreaterEqual(min(actual.profiles.load_kw+actual.profiles.solar_kw), 0)
            self.assertGreaterEqual(min(actual.tariff.buy), actual.tariff.sell)
        self.assertTrue(all(s == 0 for s in scenarios[-3][1].profiles.solar_kw))
        self.assertEqual(scenarios[-2][1].profiles.load_kw[2], 120)

    def test_plan_has_no_realization_input(self):
        a = benchmark(3)
        base = a.run()
        alt = replace(a, uncertainty=replace(a.uncertainty, seed=23)).run()
        self.assertEqual(base["plans"], alt["plans"])
        self.assertNotEqual(base["scenarios"][0]["load_kw"], alt["scenarios"][0]["load_kw"])
        case, forecast = a.prepare()
        contaminated = replace(case, profiles=replace(case.profiles, load_kw=(999,)*4))
        self.assertEqual(plan_dispatch(case, forecast), plan_dispatch(contaminated, forecast))

    def test_idle_calendar_and_infeasible_stresses(self):
        config = replace(benchmark(), uncertainty=zero_error())
        result = config.run()
        normal = result["scenarios"][0]["results"]
        idle, none = normal[IDLE], normal[NO_BATTERY]
        self.assertAlmostEqual(idle["calendar_cost"], 200*100*.02*(.5+.4)*4/8760)
        self.assertEqual(idle["cycle_cost"], 0)
        self.assertAlmostEqual(idle["operating_cost"], none["operating_cost"])
        self.assertGreater(idle["installed_total"], none["installed_total"])
        combined = result["scenarios"][-1]["results"]
        self.assertNotIn("operating_cost", combined[STRATEGIES[2]])
        self.assertAlmostEqual(combined[STRATEGIES[2]]["unserved_load_kwh"], 15)
        self.assertFalse(combined[ORACLE+STRATEGIES[2]]["feasible"])
        self.assertEqual(result["summary"][STRATEGIES[2]]["attempted"], 2)

    def test_terminal_inventory_is_checked_without_repair(self):
        case, forecast = benchmark().prepare()
        row = replay_plan(case, forecast, Plan("Deliberately open", (0,0,0,5)))
        self.assertFalse(row["feasible"])
        self.assertEqual(row["terminal_deviation_kwh"], -6.25)
        self.assertNotIn("operating_cost",row)

    def test_rupee_report_has_replayable_tariff(self):
        config = replace(benchmark(), uncertainty=zero_error(), grid=GridLimits(), tariff_kind=MSEDCL,
                         replacement=18000)
        report = config.run()
        self.assertEqual(report["currency"], "INR")
        self.assertIn("Excludes monthly demand", report["billing_scope"])
        self.assertEqual(report["summary"][STRATEGIES[2]]["feasible"], 2)
        self.assertTrue(all(row["currency"]=="INR" for row in report["scenarios"][0]["results"].values()))


@unittest.skipUnless(all(find_spec(x) for x in ("streamlit", "scipy", "plotly")), "UI stack unavailable")
class RiskAppTests(unittest.TestCase):
    def test_offline_ui_matches_frozen_plan_and_realized_data(self):
        from streamlit.testing.v1 import AppTest

        with (patch.object(socket.socket, "connect", side_effect=AssertionError("network")),
              patch.object(socket.socket, "connect_ex", side_effect=AssertionError("network"))):
            app = AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"), default_timeout=30).run()
            app.selectbox[0].set_value("Normal").run()
            app.button(key="navigate-Uncertainty and Stress Testing").click().run()
            self.assertFalse(app.get("download_button"))
            next(x for x in app.number_input if x.label=="Monte Carlo draws").set_value(2)
            next(x for x in app.button if x.label=="Run uncertainty experiment").click().run()
            self.assertFalse(app.exception)
            _, report = app.session_state.risk_report
            option = next(x.value for x in app.selectbox if x.label=="Challenge realization")
            scenario = next(r for r in report["scenarios"] if r["name"] == option)
            chart = json.loads(app.get("plotly_chart")[-1].proto.spec)["data"]
            self.assertEqual(chart[1]["y"], list(scenario["load_kw"]))
            self.assertEqual(chart[4]["y"], list(report["plans"][STRATEGIES[0]].power_kw))
            self.assertTrue(app.get("download_button"))
