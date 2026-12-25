from csv import DictReader
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bess import BatterySpec, EnergyProfiles, simulate
from bess.synthetic import synthetic_day
from examples.synthetic_day import write_synthetic_csv


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 12, 4, tzinfo=timezone.utc)
        self.half_hour = timedelta(minutes=30)
        times = tuple(self.start + index * self.half_hour for index in range(3))
        self.profiles = EnergyProfiles(times, self.half_hour, (12, 12, 12), (0, 20, 12))
        self.battery = BatterySpec(
            40, 10, 10, charge_efficiency=0.8, discharge_efficiency=0.5,
            soh=0.75, min_soc=0.2, max_soc=0.8,
        )

    def assertEnergy(self, actual, expected):
        self.assertAlmostEqual(actual, expected, delta=1e-12)

    def assertConserved(self, result):
        for row in result.intervals:
            with self.subTest(start=row.start):
                self.assertEnergy(row.balance_residual_kwh, 0)
                self.assertGreaterEqual(row.grid_import_kwh, 0)
                self.assertGreaterEqual(row.grid_export_kwh, 0)
                self.assertTrue(row.grid_import_kwh == 0 or row.grid_export_kwh == 0)
        total = result.totals
        self.assertEnergy(
            total.solar_kwh + total.grid_import_kwh,
            total.load_kwh + total.grid_export_kwh
            + total.battery_loss_kwh + total.stored_energy_change_kwh,
        )
        self.assertEnergy(total.balance_residual_kwh, 0)

    def test_baseline_keeps_imports_and_exports_separate_across_time(self):
        result = simulate(self.profiles)
        self.assertEqual([row.grid_import_kwh for row in result.intervals], [6, 0, 0])
        self.assertEqual([row.grid_export_kwh for row in result.intervals], [0, 4, 0])
        self.assertEnergy(result.totals.load_kwh, 18)
        self.assertEnergy(result.totals.solar_kwh, 16)
        self.assertEnergy(result.totals.grid_import_kwh, 6)
        self.assertEnergy(result.totals.grid_export_kwh, 4)
        self.assertEnergy(result.totals.battery_loss_kwh, 0)
        self.assertEnergy(result.totals.stored_energy_change_kwh, 0)
        self.assertEqual(result.soc_history, ())
        self.assertTrue(all(row.battery is None for row in result.intervals))
        self.assertConserved(result)

    def test_battery_replays_half_hour_schedule_and_accounts_for_open_cycle(self):
        result = simulate(self.profiles, battery=self.battery, initial_energy_kwh=15,
                          battery_power_kw=(-10, -10, 4))
        self.assertEqual([row.grid_import_kwh for row in result.intervals], [11, 1, 0])
        self.assertEqual([row.grid_export_kwh for row in result.intervals], [0, 0, 2])
        self.assertEqual([row.battery.final_energy_kwh for row in result.intervals], [19, 23, 19])
        self.assertEqual([row.battery.initial_energy_kwh for row in result.intervals], [15, 19, 23])
        self.assertEqual([row.battery.loss_kwh for row in result.intervals], [1, 1, 2])
        self.assertEnergy(result.totals.battery_loss_kwh, 4)
        self.assertEnergy(result.totals.stored_energy_change_kwh, 4)
        self.assertEqual(
            result.soc_history,
            tuple((self.start + index * self.half_hour, energy / 30)
                  for index, energy in enumerate((15, 19, 23, 19))),
        )
        for _, soc in result.soc_history:
            self.assertGreaterEqual(soc, self.battery.min_soc)
            self.assertLessEqual(soc, self.battery.max_soc)
        self.assertConserved(result)

    def test_battery_can_land_on_both_operating_bounds(self):
        result = simulate(
            self.profiles, battery=BatterySpec(20, 20, 20, min_soc=0.25, max_soc=0.75),
            initial_energy_kwh=5, battery_power_kw=(-20, 20, 0),
        )
        self.assertEqual([soc for _, soc in result.soc_history], [0.25, 0.75, 0.25, 0.25])
        self.assertConserved(result)

    def test_minute_level_interval_and_final_boundary(self):
        interval = timedelta(minutes=15)
        profiles = EnergyProfiles((self.start,), interval, (4,), (0,))
        result = simulate(profiles)
        self.assertEnergy(result.totals.grid_import_kwh, 1)
        self.assertEqual(result.intervals[0].end, self.start + interval)
        self.assertConserved(result)

    def test_discharge_offsets_load_before_exporting_to_utility(self):
        profiles = EnergyProfiles((self.start,), self.half_hour, (2,), (0,))
        result = simulate(profiles, battery=self.battery, initial_energy_kwh=15,
                          battery_power_kw=(4,))
        self.assertEnergy(result.totals.grid_import_kwh, 0)
        self.assertEnergy(result.totals.grid_export_kwh, 1)
        self.assertEnergy(result.totals.battery_loss_kwh, 2)
        self.assertEnergy(result.totals.stored_energy_change_kwh, -4)
        self.assertConserved(result)

    def test_rejects_power_bounds_and_reports_the_offending_timestamp(self):
        for power in (-11, 11):
            with self.subTest(power=power), self.assertRaisesRegex(
                ValueError, r"2026-12-04T00:30:00\+00:00.*power.*limit"
            ):
                simulate(self.profiles, battery=self.battery, initial_energy_kwh=15,
                         battery_power_kw=(0, power, 0))

    def test_rejects_soc_bounds_and_initial_energy(self):
        for start_energy, power, message in ((23, -10, "requested step"),
                                             (7, 10, "requested step"),
                                             (5, 0, "initial_energy_kwh")):
            with self.subTest(energy=start_energy, power=power), self.assertRaisesRegex(
                ValueError, f"{message}.*SOC window"
            ):
                simulate(self.profiles, battery=self.battery, initial_energy_kwh=start_energy,
                         battery_power_kw=(power, 0, 0))

    def test_rejects_partial_battery_configuration(self):
        for args in (
            {"battery_power_kw": (0, 0, 0)},
            {"initial_energy_kwh": 15},
            {"battery": self.battery},
            {"battery": self.battery, "initial_energy_kwh": 15},
            {"battery": self.battery, "battery_power_kw": (0, 0, 0)},
        ):
            with self.subTest(args=args), self.assertRaisesRegex(ValueError, "battery"):
                simulate(self.profiles, **args)

    def test_rejects_misaligned_or_missing_dispatch_values(self):
        for schedule, message in (
            ((0, 0), "one per timestamp"), ((0, None, 0), "finite number"),
            ((0, float("nan"), 0), "finite number"), ((0, "10", 0), "finite number"),
        ):
            with self.subTest(schedule=schedule), self.assertRaisesRegex(ValueError, message):
                simulate(self.profiles, battery=self.battery, initial_energy_kwh=15,
                         battery_power_kw=schedule)

    def test_rejects_missing_nonfinite_and_negative_profile_values(self):
        for field in ("load_kw", "solar_kw"):
            for value in (None, "", float("nan"), float("inf"), -1, True):
                with self.subTest(field=field, value=value), self.assertRaisesRegex(
                    ValueError, rf"{field}\[1\]"
                ):
                    replace(self.profiles, **{field: (12, value, 0)})

    def test_rejects_inconsistent_profile_lengths_and_units(self):
        for field in ("load_kw", "solar_kw"):
            for values in ((1, 2), (1, 2, 3, 4), None):
                with self.subTest(field=field, values=values), self.assertRaisesRegex(
                    ValueError, field
                ):
                    replace(self.profiles, **{field: values})
        with self.assertRaisesRegex(ValueError, "power_unit must be 'kW'"):
            replace(self.profiles, power_unit="MW")

    def test_rejects_missing_duplicate_unsorted_gap_and_non_utc_timestamps(self):
        times = self.profiles.timestamps
        for bad_times in (
            (), None, (times[0], None, times[2]), (times[0], times[1], times[1]),
            tuple(reversed(times)), (times[0], times[1], times[2] + self.half_hour),
            (times[0].replace(tzinfo=None), *times[1:]),
            (times[0].astimezone(timezone(timedelta(hours=5, minutes=30))), *times[1:]),
            (times[0].isoformat(), *times[1:]),
        ):
            with self.subTest(timestamps=bad_times), self.assertRaisesRegex(ValueError, "timestamp"):
                replace(self.profiles, timestamps=bad_times)

    def test_rejects_invalid_interval_or_unrepresentable_end(self):
        for interval in (timedelta(0), -self.half_hour, 0.5, None):
            with self.subTest(interval=interval), self.assertRaisesRegex(ValueError, "interval"):
                replace(self.profiles, interval=interval)
        last = datetime.max.replace(tzinfo=timezone.utc)
        with self.assertRaisesRegex(ValueError, "final interval end"):
            EnergyProfiles((last,), self.half_hour, (0,), (0,))

    def test_rejects_unrepresentable_interval_energy_and_horizon_totals(self):
        two_hours = timedelta(hours=2)
        profiles = EnergyProfiles((self.start,), two_hours, (1e308,), (0,))
        with self.assertRaisesRegex(ValueError, "site energy.*numeric range"):
            simulate(profiles)
        hour = timedelta(hours=1)
        times = (self.start, self.start + hour)
        profiles = EnergyProfiles(times, hour, (1e308, 1e308), (0, 0))
        with self.assertRaisesRegex(ValueError, "site energy totals"):
            simulate(profiles)

    def test_profile_values_are_snapshots_of_caller_inputs(self):
        solar = [0, 20, 12]
        profiles = replace(self.profiles, solar_kw=solar)
        solar[1] = 0
        self.assertEqual(profiles.solar_kw, (0, 20, 12))
        self.assertEnergy(simulate(profiles).totals.grid_export_kwh, 4)

    def test_synthetic_day_is_reproducible_and_energy_totals_are_expected(self):
        profiles, dispatch = synthetic_day()
        self.assertEqual((profiles, dispatch), synthetic_day())
        baseline = simulate(profiles)
        spec = BatterySpec(100, 25, 25, 0.9, 0.8, 0.8, 0.1, 0.9)
        result = simulate(profiles, battery=spec, initial_energy_kwh=40,
                          battery_power_kw=dispatch)
        self.assertEqual(len(result.intervals), 24)
        self.assertEqual(len(result.soc_history), 25)
        self.assertEqual(result.intervals[-1].end - result.intervals[0].start, timedelta(days=1))
        for value, expected in (
            (result.totals.load_kwh, 1320), (result.totals.solar_kwh, 480),
            (baseline.totals.grid_import_kwh, 900), (baseline.totals.grid_export_kwh, 60),
            (result.totals.grid_import_kwh, 892.8), (result.totals.grid_export_kwh, 50),
            (result.totals.battery_loss_kwh, 2.8), (result.totals.stored_energy_change_kwh, 0),
        ):
            self.assertEnergy(value, expected)
        self.assertEqual(result.soc_history[0][1], result.soc_history[-1][1])
        self.assertConserved(baseline)
        self.assertConserved(result)

    def test_synthetic_csv_is_labelled_and_reproducible(self):
        with TemporaryDirectory() as temp:
            first = Path(temp) / "first.csv"
            second = Path(temp) / "second.csv"
            write_synthetic_csv(first, *synthetic_day())
            write_synthetic_csv(second, *synthetic_day())
            self.assertEqual(first.read_bytes(), second.read_bytes())
            with first.open(encoding="utf-8", newline="") as stream:
                rows = list(DictReader(stream))
        self.assertEqual(len(rows), 24)
        self.assertTrue(all(row["data_source"] == "synthetic" for row in rows))
        self.assertTrue(all(row["power_unit"] == "kW" for row in rows))
        self.assertEqual(rows[0]["timestamp_utc"], "2026-12-04T00:00:00+00:00")
        self.assertEqual(rows[-1]["timestamp_utc"], "2026-12-04T23:00:00+00:00")
        self.assertEqual(rows[12]["battery_power_kw"], "-10.0")
        self.assertEqual(rows[18]["battery_power_kw"], "7.2")


if __name__ == "__main__":
    unittest.main()
