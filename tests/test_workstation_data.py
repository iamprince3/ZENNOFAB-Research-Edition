import unittest

from bess.experiment import default_inputs
from bess.studio import studio_case
from bess.workstation_data import balanced_schedule, interval_flow, manual_site_csv


class WorkstationInputAndFlow(unittest.TestCase):
    def test_manual_entry_uses_the_same_ledger_and_preserves_battery_direction(self):
        payload = manual_site_csv((
            ("2026-12-04T10:00:00+00:00", 10, 12, -4),
            ("2026-12-04T10:15:00+00:00", 8, 0, 2.88),
        ), 15)
        replay = studio_case(default_inputs("Normal", 15), payload).replay().scheduled
        charging, discharging = map(interval_flow, replay.intervals)
        self.assertTrue(balanced_schedule(replay))
        self.assertEqual((charging.solar_kw, charging.grid_import_kw, charging.battery_charge_kw), (12, 2, 4))
        self.assertEqual(discharging.battery_discharge_kw, 2.88)
        self.assertAlmostEqual(discharging.end_soc, .4)

    def test_infeasible_diagnostic_does_not_show_supplied_charge_or_reachable_soc(self):
        replay = studio_case(default_inputs("Infeasible discharge")).replay().scheduled
        interval = next(row for row in replay.intervals if not row.feasible)
        display = interval_flow(interval)
        self.assertTrue(display.balance_ok)
        self.assertFalse(balanced_schedule(replay))
        self.assertIsNone(display.battery_discharge_kw)
        self.assertIsNone(display.end_soc)
        self.assertGreater(display.unallocated_surplus_kwh, 0)

    def test_missing_data_rejected_instead_of_replaced_with_a_sample(self):
        with self.assertRaisesRegex(ValueError, "no intervals"):
            manual_site_csv((), 15)
