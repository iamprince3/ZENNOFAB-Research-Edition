from datetime import datetime, timedelta, timezone
import unittest

from bess import BatterySpec, EnergyProfiles, GridLimits, analyze, simulate
from bess.scenarios import compare_scenario, industrial_scenarios


class OperatingConstraintTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 12, 4, 9, tzinfo=timezone.utc)
        self.battery = BatterySpec(100, 60, 60, 0.9, 0.8)

    def profiles(self, load, solar, minutes=60):
        interval = timedelta(minutes=minutes)
        timestamps = tuple(self.start + index * interval for index in range(len(load)))
        return EnergyProfiles(timestamps, interval, load, solar)

    def assertClose(self, actual, expected):
        self.assertAlmostEqual(actual, expected, delta=1e-12)

    def assertConserved(self, result):
        for row in result.intervals:
            self.assertClose(row.balance_residual_kwh, 0)
            self.assertGreaterEqual(row.grid_import_kwh, 0)
            self.assertGreaterEqual(row.grid_export_kwh, 0)
            self.assertTrue(row.grid_import_kwh == 0 or row.grid_export_kwh == 0)
            self.assertLessEqual(row.curtailed_solar_kwh, row.solar_kwh)
            self.assertLessEqual(row.unserved_load_kwh, row.load_kwh)
            limits = result.grid_limits
            if limits.max_import_kw is not None:
                self.assertLessEqual(row.grid_import_kwh, limits.max_import_kw * row.duration_h)
            if limits.max_export_kw is not None:
                self.assertLessEqual(row.grid_export_kwh, limits.max_export_kw * row.duration_h)
        self.assertClose(result.totals.balance_residual_kwh, 0)

    def test_default_grid_behavior_equals_explicit_unrestricted(self):
        profiles = self.profiles((30, 40), (0, 100))
        legacy = simulate(profiles)
        self.assertEqual(legacy, simulate(profiles, grid_limits=GridLimits()))
        self.assertEqual(legacy.totals.grid_import_kwh, 30)
        self.assertEqual(legacy.totals.grid_export_kwh, 60)
        self.assertEqual(legacy.totals.curtailed_solar_kwh, 0)
        self.assertTrue(legacy.feasible)
        self.assertEqual(legacy.violations, ())

    def test_hourly_export_limit_and_curtailment_use_only_remaining_solar(self):
        profiles = self.profiles((40,), (110,))
        limits = GridLimits(max_export_kw=20)
        baseline = simulate(profiles, grid_limits=limits)
        scheduled = simulate(profiles, grid_limits=limits, battery=self.battery,
                             initial_energy_kwh=40, battery_power_kw=(-20,))
        for run, curtailed in ((baseline, 50), (scheduled, 30)):
            self.assertTrue(run.feasible)
            self.assertEqual(run.totals.grid_export_kwh, 20)
            self.assertEqual(run.totals.curtailed_solar_kwh, curtailed)
            self.assertEqual(run.totals.solar_used_kwh, 110 - curtailed)
            self.assertClose(run.totals.renewable_utilization, (110 - curtailed) / 110)
            self.assertConserved(run)
        self.assertEqual(scheduled.intervals[0].battery_power_kw, -20)
        self.assertEqual(scheduled.totals.stored_energy_change_kwh, 18)

    def test_zero_export_does_not_auto_charge_an_idle_battery(self):
        result = simulate(self.profiles((40,), (110,), 15), grid_limits=GridLimits.zero_export(),
                          battery=self.battery, initial_energy_kwh=40, battery_power_kw=(0,))
        self.assertTrue(result.feasible)
        self.assertEqual(result.totals.grid_export_kwh, 0)
        self.assertEqual(result.totals.curtailed_solar_kwh, 17.5)
        self.assertEqual(result.totals.solar_used_kwh, 10)
        self.assertEqual(result.soc_history[-1][1], 0.4)
        self.assertConserved(result)

    def test_quarter_hour_import_limit_reports_unserved_load(self):
        profiles = self.profiles((80,), (10,), 15)
        result = simulate(profiles, grid_limits=GridLimits.zero_export(max_import_kw=60))
        self.assertFalse(result.feasible)
        self.assertEqual(result.totals.grid_import_kwh, 15)
        self.assertEqual(result.totals.unserved_load_kwh, 2.5)
        self.assertEqual(result.totals.served_load_kwh, 17.5)
        self.assertEqual(result.violations[0].start, self.start)
        self.assertEqual(result.violations[0].end, self.start + timedelta(minutes=15))
        self.assertEqual(result.violations[0].unserved_load_kwh, 2.5)
        self.assertEqual(analyze(result).horizon.grid_peak_demand_kw, 60)
        self.assertFalse(analyze(result).horizon.feasible)
        self.assertConserved(result)

    def test_charge_shortfall_is_separate_from_load_and_suppresses_efficiency(self):
        profiles = self.profiles((40, 40), (0, 0))
        limits = GridLimits(max_import_kw=50)
        result = simulate(profiles, grid_limits=limits, battery=self.battery,
                          initial_energy_kwh=40, battery_power_kw=(-20, 14.4))
        self.assertFalse(result.feasible)
        self.assertEqual(result.totals.unserved_load_kwh, 0)
        self.assertEqual(result.totals.served_load_kwh, 80)
        self.assertEqual(result.totals.unserved_battery_charge_kwh, 10)
        self.assertEqual(result.intervals[0].battery_power_kw, -20)
        self.assertEqual(result.intervals[0].battery.grid_import_kwh, 20)
        self.assertEqual(result.soc_history[-1][1], 0.4)  # Requested trajectory only.
        self.assertIsNone(analyze(result).horizon.battery.round_trip_efficiency)
        self.assertIsNone(analyze(result).daily[0].battery.round_trip_efficiency)
        self.assertConserved(result)

    def test_insufficient_grid_can_leave_both_load_and_charge_unserved(self):
        result = simulate(self.profiles((40,), (5,)), grid_limits=GridLimits(max_import_kw=20),
                          battery=self.battery, initial_energy_kwh=40, battery_power_kw=(-10,))
        self.assertFalse(result.feasible)
        self.assertEqual(result.violations[0].unserved_load_kwh, 15)
        self.assertEqual(result.violations[0].unserved_battery_charge_kwh, 10)
        self.assertEqual(result.totals.served_load_kwh, 25)
        self.assertConserved(result)

    def test_excess_battery_discharge_is_reported_only_after_available_pv_is_curtailed(self):
        for minutes in (60, 15):
            with self.subTest(minutes=minutes):
                result = simulate(
                    self.profiles((40,), (110,), minutes), grid_limits=GridLimits.zero_export(),
                    battery=self.battery, initial_energy_kwh=80, battery_power_kw=(50,),
                )
                hours = minutes / 60
                self.assertFalse(result.feasible)
                self.assertEqual(result.totals.curtailed_solar_kwh, 110 * hours)
                self.assertEqual(result.totals.unallocated_surplus_kwh, 10 * hours)
                self.assertEqual(result.violations[0].unallocated_surplus_kwh, 10 * hours)
                self.assertEqual(result.totals.grid_export_kwh, 0)
                self.assertEqual(result.intervals[0].battery_power_kw, 50)
                self.assertConserved(result)

    def test_export_cap_without_solar_cannot_curtail_battery_discharge(self):
        result = simulate(self.profiles((0,), (0,)), grid_limits=GridLimits(max_export_kw=5),
                          battery=self.battery, initial_energy_kwh=40, battery_power_kw=(8,))
        self.assertFalse(result.feasible)
        self.assertEqual(result.totals.curtailed_solar_kwh, 0)
        self.assertEqual(result.totals.unallocated_surplus_kwh, 3)
        self.assertEqual(result.totals.grid_export_kwh, 5)
        self.assertIsNone(result.totals.renewable_utilization)
        self.assertConserved(result)

    def test_zero_import_and_export_with_enough_onsite_solar(self):
        result = simulate(self.profiles((40,), (60,)), grid_limits=GridLimits(0, 0))
        self.assertTrue(result.feasible)
        self.assertEqual(result.totals.served_load_kwh, 40)
        self.assertEqual(result.totals.curtailed_solar_kwh, 20)
        self.assertEqual(result.totals.grid_import_kwh, 0)
        self.assertEqual(result.totals.grid_export_kwh, 0)
        self.assertConserved(result)

    def test_rejects_invalid_limits_and_grid_argument(self):
        for field in ("max_import_kw", "max_export_kw"):
            for value in (-1, float("nan"), float("inf"), -float("inf"), "20", True):
                with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, field):
                    GridLimits(**{field: value})
        with self.assertRaisesRegex(ValueError, "GridLimits"):
            simulate(self.profiles((0,), (0,)), grid_limits={"max_export_kw": 0})

    def test_battery_power_and_soc_limits_still_reject_invalid_schedules(self):
        profiles = self.profiles((20,), (100,))
        for power, expected in ((-61, "power.*limit"), (-20, "SOC window")):
            with self.subTest(power=power), self.assertRaisesRegex(ValueError, expected):
                simulate(profiles, grid_limits=GridLimits.zero_export(),
                         battery=self.battery, initial_energy_kwh=95, battery_power_kw=(power,))

    def test_float_roundoff_does_not_violate_an_exact_import_boundary(self):
        result = simulate(
            self.profiles((0.1,), (0,)), battery=self.battery, initial_energy_kwh=40,
            battery_power_kw=(-0.2,), grid_limits=GridLimits(max_import_kw=0.3),
        )
        self.assertTrue(result.feasible)
        self.assertEqual(result.totals.grid_import_kwh, 0.3)
        self.assertConserved(result)

    def test_battery_side_rates_use_internal_power_and_nominal_energy(self):
        spec = BatterySpec(100, 60, 60, 0.9, 0.8, soh=0.6)
        result = simulate(self.profiles((40, 40), (100, 0), 15),
                          grid_limits=GridLimits.zero_export(), battery=spec,
                          initial_energy_kwh=30, battery_power_kw=(-20, 14.4))
        report = analyze(result)
        charge, discharge = report.interval_rates
        battery = report.horizon.battery
        for actual, expected in (
            (charge.ac_charge_per_h, 0.2), (charge.battery_charge_per_h, 0.18),
            (discharge.ac_discharge_per_h, 0.144), (discharge.battery_discharge_per_h, 0.18),
            (battery.peak_ac_charge_per_h, 0.2), (battery.peak_battery_charge_per_h, 0.18),
            (battery.peak_ac_discharge_per_h, 0.144), (battery.peak_battery_discharge_per_h, 0.18),
            (battery.max_depth_of_discharge, 0.5), (battery.soc_swing, 0.075),
        ):
            self.assertClose(actual, expected)

    def test_scenarios_are_reproducible_and_match_manual_comparison_at_both_cadences(self):
        # Columns represent baseline and scheduled (import, export, curtailed, peak).
        expectations = (
            ((150, 10, 0, 70), (145.6, 0, 0, 55.6)),
            ((150, 20, 50, 70), (135.6, 20, 30, 55.6)),
            ((150, 0, 70, 70), (135.6, 0, 50, 55.6)),
            ((140, 0, 70, 60), (135.6, 0, 50, 55.6)),
            ((150, 0, 70, 70), (128.4, 0, 40, 50)),
            ((150, 0, 70, 70), (135.6, 0, 50, 55.6)),
            ((150, 0, 70, 70), (150, 0, 70, 70)),
            ((150, 0, 70, 70), (150, 0, 110, 70)),
        )
        for minutes in (60, 15):
            scenarios = industrial_scenarios(minutes)
            self.assertEqual(scenarios, industrial_scenarios(minutes))
            self.assertEqual(len(scenarios), len(expectations))
            for scenario, expected in zip(scenarios, expectations):
                with self.subTest(minutes=minutes, scenario=scenario.name):
                    comparison = compare_scenario(scenario)
                    self.assertEqual(comparison, compare_scenario(scenario))
                    for run, values in zip((comparison.baseline, comparison.scheduled), expected):
                        self.assertEqual(run.grid_limits, scenario.grid_limits)
                        self.assertConserved(run)
                        totals = run.totals
                        actual = (totals.grid_import_kwh, totals.grid_export_kwh,
                                  totals.curtailed_solar_kwh, analyze(run).horizon.grid_peak_demand_kw)
                        for metric, expected_value in zip(actual, values):
                            self.assertClose(metric, expected_value)
                    self.assertEqual(comparison.baseline.feasible, scenario.name != "Limited import")
                    self.assertEqual(comparison.scheduled.feasible, scenario.name != "Infeasible discharge")
                    if scenario.name == "Battery unavailable":
                        self.assertEqual(comparison.scheduled, comparison.baseline)
                    if scenario.name == "Reduced SOH":
                        self.assertClose(analyze(comparison.scheduled).horizon.battery.max_soc, 0.8)
                    if scenario.name in ("Limited import", "Infeasible discharge"):
                        run = comparison.baseline if scenario.name == "Limited import" else comparison.scheduled
                        self.assertEqual(len(run.violations), 60 // minutes)


if __name__ == "__main__":
    unittest.main()
