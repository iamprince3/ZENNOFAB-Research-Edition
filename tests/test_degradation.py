from dataclasses import replace
from datetime import datetime, timedelta, timezone
from importlib.util import find_spec
import json
from pathlib import Path
import unittest

from bess import BatterySpec, EnergyProfiles, simulate
from bess.degradation import PUBLISHED_OPTION, LinearAgingModel, analyze_degradation
from bess.experiment import default_inputs, run_experiment


class DegradationTests(unittest.TestCase):
    def setUp(self):
        self.spec = BatterySpec(100, 25, 25, 0.9, 0.8, 0.8, 0.1, 0.9)
        self.now = datetime(2026, 12, 4, tzinfo=timezone.utc)

    def replay(self, powers, *, hours=1, energy=40):
        interval = timedelta(hours=hours)
        return simulate(EnergyProfiles(
            tuple(self.now + interval * i for i in range(len(powers))),
            interval, (25,) * len(powers), (0,) * len(powers),
        ), battery=self.spec, initial_energy_kwh=energy, battery_power_kw=powers)

    def test_idle_calendar_aging_with_reduced_initial_soh(self):
        report = analyze_degradation(self.replay((0,), hours=24), LinearAgingModel(),
                                     temperature_c=25, profile_repetitions=30)
        final = report.projection[-1]
        self.assertEqual(report.history[0].cumulative.projected_soh, 0.8)
        self.assertEqual(report.history[-1].soc, 0.5)
        self.assertEqual(final.battery_throughput_kwh, 0)
        self.assertEqual(final.cycle_loss_fraction, 0)
        self.assertAlmostEqual(final.calendar_loss_fraction, 0.02 * 30 / 365)
        self.assertAlmostEqual(final.projected_soh, 0.8 - 0.02 * 30 / 365)

    def test_zero_coefficients_preserve_soh_but_keep_throughput(self):
        final = analyze_degradation(self.replay((-10, 7.2)), LinearAgingModel(0, 0)).projection[-1]
        self.assertAlmostEqual(final.battery_throughput_kwh, 18)
        self.assertAlmostEqual(final.equivalent_full_cycles, 0.09)
        self.assertEqual(final.projected_soh, 0.8)
        self.assertEqual(final.capacity_loss_kwh, 0)
        self.assertIsNone(final.estimated_cost_usd)

    def test_internal_transfer_uses_discharge_once_and_leaves_conversion_loss_untouched(self):
        replay = self.replay((-10, 7.2))
        before = replay.soc_history, replay.battery_spec, replay.totals, replay.intervals
        report = analyze_degradation(replay, LinearAgingModel(0, 0.02), replacement_cost_usd_per_kwh=200)
        self.assertEqual(before, (replay.soc_history, replay.battery_spec, replay.totals, replay.intervals))
        charged_sample = report.history[1].cumulative
        final = report.history[2].cumulative
        self.assertEqual(charged_sample.battery_charged_kwh, 9)
        self.assertEqual(charged_sample.cycle_loss_fraction, 0)
        self.assertAlmostEqual(final.battery_discharged_kwh, 9)
        self.assertAlmostEqual(final.equivalent_full_cycles, 9 / 100)
        self.assertAlmostEqual(final.capacity_loss_kwh, 0.18)
        self.assertAlmostEqual(final.estimated_cost_usd, 36)
        self.assertAlmostEqual(replay.totals.battery_loss_kwh, 2.8)
        self.assertAlmostEqual(replay.totals.balance_residual_kwh, 0, delta=1e-12)

    def test_calendar_q10_and_soc_weight_match_hand_calculation(self):
        idle = self.replay((0,), hours=24, energy=60)
        model = LinearAgingModel(calendar_loss_per_year=0.0365, calendar_q10=2, calendar_soc_slope=1)
        cold = analyze_degradation(idle, model, temperature_c=25).projection[-1]
        warm = analyze_degradation(idle, model, temperature_c=35).projection[-1]
        self.assertAlmostEqual(cold.calendar_loss_fraction, (0.0365 / 365) * 1.25)
        self.assertAlmostEqual(warm.calendar_loss_fraction, 2 * cold.calendar_loss_fraction)
        self.assertEqual(warm.cycle_loss_fraction, cold.cycle_loss_fraction)

    def test_repeated_projection_is_reproducible_and_monotone(self):
        replay = run_experiment(default_inputs()).scheduled

        def project():
            return analyze_degradation(replay, LinearAgingModel(), profile_repetitions=30,
                                       replacement_cost_usd_per_kwh=200)

        report = project()
        self.assertEqual(report, project())
        self.assertEqual(len(report.projection), 31)
        self.assertIn("uncalibrated", report.warnings[0])
        self.assertIn("not reassessed", report.warnings[-1])
        losses = [point.capacity_loss_kwh for point in report.projection]
        self.assertTrue(all(before < after for before, after in zip(losses, losses[1:])))
        final = report.projection[-1]
        self.assertAlmostEqual(final.calendar_loss_fraction, 30 * 0.02 * 24.675 / 8760)
        self.assertAlmostEqual(final.cycle_loss_fraction, 0.000108)
        self.assertAlmostEqual(final.battery_throughput_kwh, 540)
        self.assertAlmostEqual(final.estimated_cost_usd, 35.9613698630)

    def test_hourly_and_quarter_hour_duty_use_the_same_exposure(self):
        def run(minutes):
            result = run_experiment(default_inputs(minutes=minutes)).scheduled
            return analyze_degradation(result, LinearAgingModel(), profile_repetitions=10)

        hour, quarter = run(60), run(15)
        self.assertEqual((len(hour.history), len(quarter.history)), (25, 97))
        self.assertAlmostEqual(hour.projection[-1].calendar_loss_fraction,
                               quarter.projection[-1].calendar_loss_fraction, delta=1e-12)
        self.assertAlmostEqual(hour.projection[-1].battery_throughput_kwh,
                               quarter.projection[-1].battery_throughput_kwh, delta=1e-12)

    def test_open_profile_can_be_analyzed_once_but_cannot_repeat(self):
        replay = self.replay((-10,))
        report = analyze_degradation(replay, LinearAgingModel())
        self.assertEqual(report.projection[-1].equivalent_full_cycles, 0)
        with self.assertRaisesRegex(ValueError, "matched starting and ending"):
            analyze_degradation(replay, LinearAgingModel(), profile_repetitions=2)

    def test_infeasible_missing_and_unavailable_battery_are_rejected(self):
        infeasible = run_experiment(default_inputs("Infeasible discharge")).scheduled
        unavailable = run_experiment(default_inputs("Battery unavailable")).scheduled
        for result, message in ((infeasible, "feasible scheduled"), (unavailable, "battery simulation"),
                                (replace(self.replay((0,)), soc_history=()), "complete SOC")):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                analyze_degradation(result, LinearAgingModel())

    def test_rejects_invalid_and_nonfinite_coefficients(self):
        for params in (
            {"calendar_loss_per_year": -0.01}, {"calendar_loss_per_year": float("nan")},
            {"cycle_loss_per_efc": float("inf")}, {"cycle_loss_per_efc": True},
            {"calendar_q10": 0.9}, {"calendar_q10": float("-inf")}, {"calendar_soc_slope": 2.01},
        ):
            with self.subTest(params=params), self.assertRaises(ValueError):
                LinearAgingModel(**params)

    def test_rejects_unsupported_environment_horizon_and_fade(self):
        result = self.replay((0,), hours=48)
        for options, message in (
            ({"temperature_c": 9.9}, "10 to 40"), ({"temperature_c": 40.1}, "10 to 40"),
            ({"temperature_c": float("nan")}, "finite"),
            ({"profile_repetitions": True}, "integer"), ({"profile_repetitions": 366}, "integer"),
            ({"profile_repetitions": 200}, "365 days"), ({"replacement_cost_usd_per_kwh": -1}, "nonnegative"),
            ({"replacement_cost_usd_per_kwh": float("inf")}, "finite"),
        ):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, message):
                analyze_degradation(result, LinearAgingModel(), **options)
        with self.assertRaisesRegex(ValueError, "fade exceeds"):
            analyze_degradation(result, LinearAgingModel(calendar_loss_per_year=20))


@unittest.skipUnless(find_spec("streamlit") and find_spec("plotly"), "UI dependencies are not installed")
class DegradationAppTests(unittest.TestCase):
    def launch_lab(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=30).run()
        app.button_group(key="edition").set_value("Basic").run()
        app.button(key="navigate-Data Center").click().run()
        next(item for item in app.button if item.label == "Apply profile demo").click().run()
        app.button_group(key="edition").set_value("Pro").run()
        app.button(key="navigate-Battery Degradation Laboratory").click()
        app.run()
        self.assertFalse(app.exception)
        return app

    def test_projected_soh_and_throughput_chart_match_engine(self):
        app = self.launch_lab()
        next(widget for widget in app.number_input if widget.label == "Profile repetitions").set_value(30)
        next(widget for widget in app.button if widget.label == "Estimate degradation").click()
        app.run()
        self.assertFalse(app.exception)
        expected = analyze_degradation(app.session_state.experiment.scheduled, LinearAgingModel(),
                                       profile_repetitions=30)
        metrics = {metric.label: metric.value for metric in app.metric}
        self.assertEqual(metrics["Projected SOH"], f"{expected.projection[-1].projected_soh:.5%}")
        self.assertEqual(metrics["Equivalent full cycles"], "2.7")
        figures = [json.loads(chart.proto.spec) for chart in app.get("plotly_chart")]
        expected_soh = [100 * sample.cumulative.projected_soh for sample in expected.history]
        expected_soh.extend(100 * point.projected_soh for point in expected.projection[2:])
        self.assertEqual(figures[0]["data"][0]["y"], expected_soh)
        self.assertEqual(figures[2]["data"][0]["y"],
                         [sample.cumulative.battery_charged_kwh for sample in expected.history])

    def test_rejected_temperature_and_published_option_render_no_projection(self):
        app = self.launch_lab()
        next(widget for widget in app.number_input if widget.label == "Effective cell temperature (°C)").set_value(50.0)
        next(widget for widget in app.button if widget.label == "Estimate degradation").click()
        app.run()
        self.assertFalse(app.exception)
        self.assertIn("10 to 40", app.error[0].value)
        self.assertFalse(app.get("plotly_chart"))
        next(widget for widget in app.selectbox if widget.label == "Aging model").set_value(PUBLISHED_OPTION)
        app.run()
        self.assertFalse(app.exception)
        self.assertIn("excludes Python 3.14", app.warning[0].value)
        self.assertFalse(app.get("plotly_chart"))


if __name__ == "__main__":
    unittest.main()
