from csv import DictReader
from dataclasses import replace
from io import StringIO
import socket
import unittest
from unittest.mock import patch

from bess import GridLimits, simulate
from bess.experiment import DIAGNOSTIC, WITHHELD, comparison_deltas, default_inputs, run_experiment, scenario_names
from bess.reporting import case_summary, interval_rows, render_csv, render_html
from bess.version import VERSION


class ReleaseTests(unittest.TestCase):
    def test_default_run_matches_engine_and_hand_calculated_site_totals(self):
        run = run_experiment(default_inputs())
        expected = simulate(run.scenario.profiles, battery=run.inputs.battery,
                            initial_energy_kwh=40, battery_power_kw=run.scenario.battery_power_kw)
        self.assertEqual(run.scheduled, expected)
        self.assertEqual(run.baseline.totals.grid_import_kwh, 900)
        self.assertAlmostEqual(run.scheduled.totals.grid_import_kwh, 892.8)
        self.assertEqual(run.scheduled_performance.horizon.grid_peak_demand_kw, 60)
        displayed = {item.key: item.value for item in case_summary(run.scheduled, run.scheduled_performance)}
        self.assertAlmostEqual(displayed["conversion_loss"], 2.8)
        self.assertAlmostEqual(displayed["battery_throughput"], 18)
        self.assertAlmostEqual(displayed["balance_residual"], 0, delta=1e-12)

    def test_all_industrial_cases_at_both_cadences_have_matched_limits(self):
        names = scenario_names()[1:]
        self.assertEqual(len(names), 8)
        for name in names:
            for minutes in (60, 15):
                with self.subTest(name=name, minutes=minutes):
                    run = run_experiment(default_inputs(name, minutes))
                    self.assertEqual(len(run.scheduled.intervals), 4 * 60 // minutes)
                    self.assertEqual(run.baseline.grid_limits, run.scheduled.grid_limits)
                    self.assertAlmostEqual(run.baseline.totals.balance_residual_kwh, 0, delta=1e-12)
                    self.assertAlmostEqual(run.scheduled.totals.balance_residual_kwh, 0, delta=1e-12)
                    if name in ("Limited import", "Infeasible discharge"):
                        self.assertIsNone(comparison_deltas(run))
                    else:
                        self.assertIsNotNone(comparison_deltas(run))

    def test_explicit_configuration_uses_soc_as_fraction_of_available_capacity(self):
        inputs = default_inputs("Zero export", 15)
        battery = replace(inputs.battery, nominal_energy_kwh=120, soh=0.75)
        run = run_experiment(replace(inputs, battery=battery, initial_soc=0.4,
                                     grid_limits=GridLimits.zero_export(max_import_kw=60)))
        self.assertEqual(run.scenario.initial_energy_kwh, 36)
        self.assertEqual(run.scheduled.soc_history[0][1], 0.4)
        self.assertEqual(run.baseline.totals.unserved_load_kwh, 10)
        self.assertEqual(run.scheduled.totals.grid_export_kwh, 0)
        self.assertIsNone(comparison_deltas(run))

    def test_invalid_inputs_and_battery_schedule_fail_clearly(self):
        inputs = default_inputs()
        for invalid in (None, float("nan"), 0.95):
            with self.subTest(initial_soc=invalid), self.assertRaisesRegex(ValueError, "Initial SOC"):
                run_experiment(replace(inputs, initial_soc=invalid))
        with self.assertRaisesRegex(ValueError, "battery schedule.*power"):
            run_experiment(replace(inputs, battery=replace(inputs.battery, max_charge_kw=5)))
        with self.assertRaisesRegex(ValueError, "Unknown synthetic scenario"):
            run_experiment(replace(inputs, scenario="unknown"))

    def test_offline_experiment_and_exports_repeat_byte_for_byte(self):
        inputs = default_inputs("Zero export", 15)
        with (
            patch.object(socket.socket, "connect", side_effect=AssertionError("network access attempted")),
            patch.object(socket.socket, "connect_ex", side_effect=AssertionError("network access attempted")),
        ):
            first = run_experiment(inputs)
            second = run_experiment(inputs)
            self.assertEqual(first, second)
            self.assertEqual(render_csv(first), render_csv(second))
            self.assertEqual(render_html(first), render_html(second))
        self.assertNotIn("<script", render_html(first))
        self.assertNotIn('src="http', render_html(first))

    def test_exports_capture_settings_ledger_and_gated_comparison(self):
        run = run_experiment(default_inputs("Zero export", 15))
        csv = list(DictReader(StringIO(render_csv(run))))

        def item(section, key, case=""):
            return next(row for row in csv if (row["section"], row["quantity"], row["case"])
                        == (section, key, case))

        self.assertEqual(item("metadata", "version")["value"], VERSION)
        self.assertIn("Synthetic", item("metadata", "data_source")["value"])
        self.assertEqual(item("input", "max_export")["value"], "0.0")
        self.assertEqual(item("summary", "curtailed_solar", "Scheduled")["value"], "50.0")
        self.assertEqual(item("comparison", "curtailed_solar_kwh", "Scheduled minus baseline")["value"], "-20.0")
        self.assertEqual(sum(row["section"] == "interval" and row["quantity"] == "load_kw" for row in csv), 32)
        self.assertEqual(interval_rows(run, run.scheduled)[4]["battery_request_kw"], -20)
        html = render_html(run)
        self.assertIn("Solar curtailment", html)
        self.assertIn("Data source", html)
        self.assertIn("View interval ledger", html)

    def test_infeasible_exports_label_diagnostics_and_omit_benefit_quantities(self):
        for name, key in (("Limited import", "unserved_load_kwh"),
                          ("Infeasible discharge", "unallocated_surplus_kwh")):
            with self.subTest(name=name):
                run = run_experiment(default_inputs(name, 60))
                self.assertFalse(run.comparable)
                csv = list(DictReader(StringIO(render_csv(run))))
                self.assertFalse(any(row["section"] == "comparison" for row in csv))
                flagged = [row for row in csv if row["section"] == "violation" and row["quantity"] == key]
                self.assertEqual(len(flagged), 1)
                self.assertEqual(float(flagged[0]["value"]), 10)
                html = render_html(run)
                self.assertIn(DIAGNOSTIC, html)
                self.assertIn(WITHHELD, html)
                self.assertNotIn("Scheduled minus baseline", html)


if __name__ == "__main__":
    unittest.main()
