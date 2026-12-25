from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from bess import BatterySpec, EnergyProfiles, analyze, depth_of_discharge, nominal_energy_rates
from bess import simulate, step
from bess.synthetic import synthetic_day


class BatteryMetricsTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 12, 4, tzinfo=timezone.utc)
        self.spec = BatterySpec(100, 25, 25, 0.9, 0.8, 0.8, 0.1, 0.9)

    def run_schedule(self, schedule, *, minutes=60, start=None, spec=None, initial_energy=40):
        start = self.start if start is None else start
        interval = timedelta(minutes=minutes)
        times = tuple(start + index * interval for index in range(len(schedule)))
        profiles = EnergyProfiles(times, interval, (25,) * len(times), (0,) * len(times))
        return simulate(profiles, battery=self.spec if spec is None else spec,
                        initial_energy_kwh=initial_energy, battery_power_kw=schedule)

    def assertClose(self, actual, expected):
        self.assertAlmostEqual(actual, expected, delta=1e-12)

    def test_capacity_and_soc_at_reduced_soh(self):
        self.assertEqual(self.spec.nominal_energy_kwh, 100)
        self.assertEqual(self.spec.available_energy_kwh, 80)
        self.assertEqual(self.spec.operating_window_kwh, 64)
        self.assertEqual(self.spec.soc_at_energy(40), 0.5)
        self.assertEqual(self.spec.soc_at_energy(0), 0)
        self.assertEqual(self.spec.soc_at_energy(80), 1)
        self.assertClose(depth_of_discharge(0.25), 0.75)
        self.assertClose(depth_of_discharge(1), 0)

    def test_hourly_cycle_matches_hand_calculated_ledger(self):
        result = self.run_schedule((-20, 0, 14.4))
        report = analyze(result)
        battery = report.horizon.battery
        # 20 × 0.9 = 18 in; 14.4 / 0.8 = 18 out; 18 / 100 = 0.18 EFC.
        for actual, expected in (
            (battery.ac_charge_kwh, 20), (battery.ac_discharge_kwh, 14.4),
            (battery.ac_throughput_kwh, 34.4), (battery.battery_charge_kwh, 18),
            (battery.battery_discharge_kwh, 18), (battery.battery_throughput_kwh, 36),
            (battery.conversion_loss_kwh, 5.6), (battery.equivalent_full_cycles, 0.18),
            (battery.initial_soc, 0.5), (battery.final_soc, 0.5),
            (battery.min_soc, 0.5), (battery.max_soc, 0.725),
            (battery.max_depth_of_discharge, 0.5), (battery.soc_swing, 0.225),
            (battery.round_trip_efficiency, 0.72), (battery.active_hours, 2),
            (battery.utilization_fraction, 2 / 3), (report.horizon.grid_peak_demand_kw, 45),
            (report.horizon.covered_hours, 3), (battery.peak_charge_per_h, 0.2),
            (battery.peak_discharge_per_h, 0.144), (result.totals.balance_residual_kwh, 0),
        ):
            self.assertClose(actual, expected)
        self.assertEqual(report.daily, (report.horizon,))
        self.assertEqual(len(report.interval_rates), 3)
        for rate, (charge, discharge) in zip(
            report.interval_rates, ((0.2, 0.0), (0.0, 0.0), (0.0, 0.144))
        ):
            self.assertClose(rate.charge_per_h, charge)
            self.assertClose(rate.discharge_per_h, discharge)

    def test_fifteen_minute_matched_cycle_matches_hourly_energy_totals(self):
        hourly = analyze(self.run_schedule((-20, 14.4))).horizon.battery
        quarterly = analyze(self.run_schedule((-20,) * 4 + (14.4,) * 4, minutes=15)).horizon.battery
        self.assertClose(quarterly.ac_throughput_kwh, hourly.ac_throughput_kwh)
        self.assertClose(quarterly.battery_throughput_kwh, 36)
        self.assertClose(quarterly.equivalent_full_cycles, 0.18)
        self.assertClose(quarterly.round_trip_efficiency, 0.72)
        self.assertClose(quarterly.conversion_loss_kwh, 5.6)
        self.assertClose(quarterly.final_soc, 0.5)

    def test_delivered_charge_is_retained_even_when_subtracting_loss_would_erase_it(self):
        spec = replace(self.spec, charge_efficiency=1e-18)
        transfer = self.run_schedule((-10,), spec=spec).intervals[0].battery
        self.assertEqual(transfer.grid_import_kwh, transfer.loss_kwh)
        self.assertGreater(transfer.battery_charge_kwh, 0)
        self.assertAlmostEqual(transfer.battery_charge_kwh, 1e-17, delta=1e-32)

    def test_fifteen_minute_two_direction_open_cycle_has_no_efficiency(self):
        result = self.run_schedule((-20, 8, 0, 0), minutes=15)
        report = analyze(result)
        battery = report.daily[0].battery
        # 5 AC in adds 4.5 kWh; 2 AC out uses 2.5 kWh. The net increase is 2 kWh.
        for actual, expected in (
            (battery.ac_throughput_kwh, 7), (battery.battery_throughput_kwh, 7),
            (battery.battery_charge_kwh, 4.5), (battery.battery_discharge_kwh, 2.5),
            (battery.final_soc, 42 / 80), (battery.max_soc, 44.5 / 80),
            (battery.conversion_loss_kwh, 1), (battery.equivalent_full_cycles, 0.025),
            (battery.utilization_fraction, 0.5), (report.horizon.grid_peak_demand_kw, 45),
            (result.totals.stored_energy_change_kwh, 2), (result.totals.balance_residual_kwh, 0),
        ):
            self.assertClose(actual, expected)
        self.assertIsNone(battery.round_trip_efficiency)

    def test_one_way_discharge_and_charge_do_not_report_efficiency(self):
        for power in (-10, 8):
            with self.subTest(power=power):
                battery = analyze(self.run_schedule((power,))).horizon.battery
                self.assertIsNone(battery.round_trip_efficiency)
                self.assertGreater(battery.ac_throughput_kwh, 0)
                self.assertClose(battery.equivalent_full_cycles, 0.1 if power > 0 else 0)

    def test_idle_zero_throughput_keeps_soc_and_dod_but_has_no_efficiency(self):
        battery = analyze(self.run_schedule((0, 0))).horizon.battery
        self.assertEqual(battery.min_soc, 0.5)
        self.assertEqual(battery.max_depth_of_discharge, 0.5)
        self.assertEqual(battery.soc_swing, 0)
        self.assertEqual(battery.ac_throughput_kwh, 0)
        self.assertEqual(battery.battery_throughput_kwh, 0)
        self.assertEqual(battery.conversion_loss_kwh, 0)
        self.assertEqual(battery.equivalent_full_cycles, 0)
        self.assertEqual(battery.utilization_fraction, 0)
        self.assertIsNone(battery.round_trip_efficiency)

    def test_nominal_rate_and_cycles_use_nominal_capacity_regardless_of_soh(self):
        for nominal, soh, expected_soc in ((100, 1, 0.4), (100, 0.8, 0.5), (200, 0.5, 0.4)):
            with self.subTest(nominal=nominal, soh=soh):
                spec = replace(self.spec, nominal_energy_kwh=nominal, soh=soh)
                battery = analyze(self.run_schedule((-20, 14.4), spec=spec)).horizon.battery
                self.assertClose(battery.initial_soc, expected_soc)
                self.assertClose(battery.equivalent_full_cycles, 18 / nominal)
                self.assertClose(battery.peak_charge_per_h, 20 / nominal)
                self.assertClose(battery.peak_discharge_per_h, 14.4 / nominal)

    def test_midnight_splits_energy_and_utilization_but_does_not_match_open_days(self):
        result = self.run_schedule((-20, 14.4), minutes=30, start=self.start - timedelta(minutes=15))
        report = analyze(result)
        first, second = report.daily
        self.assertEqual(first.end, self.start)
        self.assertEqual(second.start, self.start)
        self.assertEqual((first.covered_hours, second.covered_hours), (0.25, 0.75))
        self.assertClose(first.battery.final_soc, 44.5 / 80)
        self.assertClose(second.battery.initial_soc, 44.5 / 80)
        self.assertClose(first.battery.ac_charge_kwh, 5)
        self.assertClose(second.battery.ac_charge_kwh, 5)
        self.assertClose(first.battery.conversion_loss_kwh, 0.5)
        self.assertClose(second.battery.conversion_loss_kwh, 2.3)
        self.assertClose(second.battery.equivalent_full_cycles, 0.09)
        self.assertEqual(first.battery.utilization_fraction, 1)
        self.assertEqual(second.battery.utilization_fraction, 1)
        self.assertIsNone(first.battery.round_trip_efficiency)
        self.assertIsNone(second.battery.round_trip_efficiency)
        self.assertClose(report.horizon.battery.round_trip_efficiency, 0.72)

    def test_baseline_grid_peak_uses_interval_average_net_import(self):
        interval = timedelta(minutes=15)
        profiles = EnergyProfiles((self.start, self.start + interval), interval, (20, 35), (30, 5))
        report = analyze(simulate(profiles))
        self.assertEqual(report.horizon.grid_peak_demand_kw, 30)
        self.assertIsNone(report.horizon.battery)
        self.assertIsNone(report.daily[0].battery)
        self.assertEqual(report.interval_rates, ())

    def test_battery_side_ledger_uses_physical_transfer_before_bounds_rounding(self):
        spec = BatterySpec(1, 1, 1, max_soc=0.3)
        transfer = step(spec, 0.1, -0.2, 1)
        self.assertEqual(transfer.final_energy_kwh, 0.3)
        self.assertEqual(transfer.battery_charge_kwh, 0.2)
        self.assertEqual(transfer.battery_discharge_kwh, 0)
        self.assertClose(transfer.balance_residual_kwh, 0)

    def test_unresolved_tiny_cycle_does_not_report_efficiency(self):
        power = 1e-16
        spec = replace(self.spec, charge_efficiency=1, discharge_efficiency=1)
        battery = analyze(self.run_schedule((-power, power), spec=spec)).horizon.battery
        self.assertEqual(battery.battery_discharge_kwh, power)
        self.assertEqual(battery.min_soc, battery.max_soc)
        self.assertIsNone(battery.round_trip_efficiency)

    def test_nominal_rates_and_soc_reject_invalid_inputs(self):
        for value in (float("nan"), float("inf"), -26, 26, True):
            with self.subTest(power=value), self.assertRaises(ValueError):
                nominal_energy_rates(self.spec, value)
        for value in (float("nan"), float("inf"), -0.01, 1.01, True):
            with self.subTest(soc=value), self.assertRaises(ValueError):
                depth_of_discharge(value)
        for value in (float("nan"), float("inf"), -1, 81, True):
            with self.subTest(energy=value), self.assertRaises(ValueError):
                self.spec.soc_at_energy(value)
        with self.assertRaisesRegex(ValueError, "nominal energy rate.*finite"):
            nominal_energy_rates(BatterySpec(1e-310, 1, 1), 1)

    def test_analysis_rejects_missing_ledger_metadata(self):
        result = self.run_schedule((-10,))
        with self.assertRaisesRegex(ValueError, "battery spec"):
            analyze(replace(result, battery_spec=None))
        with self.assertRaisesRegex(ValueError, "at least one interval"):
            analyze(replace(result, intervals=()))
        row = result.intervals[0]
        with self.assertRaisesRegex(ValueError, "battery-side energy transfers"):
            analyze(replace(result, intervals=(replace(row, battery=None),)))

    def test_synthetic_day_is_reproducible(self):
        def run():
            profiles, schedule = synthetic_day()
            return analyze(simulate(profiles, battery=self.spec, initial_energy_kwh=40,
                                    battery_power_kw=schedule))

        report = run()
        self.assertEqual(report, run())
        self.assertEqual(report.daily[0].covered_hours, 24)
        self.assertClose(report.daily[0].battery.utilization_fraction, 2 / 24)
        self.assertClose(report.daily[0].battery.equivalent_full_cycles, 0.09)
        self.assertClose(report.daily[0].battery.round_trip_efficiency, 0.72)


if __name__ == "__main__":
    unittest.main()
