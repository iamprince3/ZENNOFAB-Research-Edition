from dataclasses import replace
from math import isclose
import unittest

from bess import BatterySpec, step


class BatteryBalanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.spec = BatterySpec(100.0, 30.0, 25.0, 0.9, 0.8, 0.8, 0.1, 0.9)

    def assertEnergy(self, actual: float, expected: float) -> None:
        self.assertTrue(isclose(actual, expected, rel_tol=0, abs_tol=1e-12),
                        f"{actual!r} kWh differs from {expected!r} kWh")

    def test_charge_with_half_hour_timestep(self) -> None:
        result = step(self.spec, 40.0, -20.0, 0.5)
        self.assertEnergy(result.grid_import_kwh, 10.0)
        self.assertEnergy(result.grid_export_kwh, 0.0)
        self.assertEnergy(result.final_energy_kwh, 49.0)
        self.assertEnergy(result.loss_kwh, 1.0)
        self.assertAlmostEqual(result.soc, 0.6125, places=12)

    def test_discharge_efficiency_divides_metered_energy(self) -> None:
        result = step(self.spec, 40.0, 16.0, 1.0)
        self.assertEnergy(result.grid_import_kwh, 0.0)
        self.assertEnergy(result.grid_export_kwh, 16.0)
        self.assertEnergy(result.final_energy_kwh, 20.0)
        self.assertEnergy(result.loss_kwh, 4.0)
        self.assertAlmostEqual(result.soc, 0.25, places=12)

    def test_idle_preserves_energy(self) -> None:
        result = step(self.spec, 40.0, 0.0, 10.0)
        self.assertEnergy(result.final_energy_kwh, 40.0)
        self.assertEnergy(result.grid_import_kwh, 0.0)
        self.assertEnergy(result.grid_export_kwh, 0.0)
        self.assertEnergy(result.loss_kwh, 0.0)
        self.assertAlmostEqual(result.soc, 0.5, places=12)

    def test_soh_sets_available_capacity_and_operating_window(self) -> None:
        fresh = replace(self.spec, soh=1.0)
        self.assertEnergy(self.spec.available_energy_kwh, 80.0)
        self.assertEnergy(self.spec.min_energy_kwh, 8.0)
        self.assertEnergy(self.spec.max_energy_kwh, 72.0)
        self.assertAlmostEqual(step(fresh, 40.0, 0.0, 1.0).soc, 0.4, places=12)
        self.assertAlmostEqual(step(self.spec, 40.0, 0.0, 1.0).soc, 0.5, places=12)
        with self.assertRaisesRegex(ValueError, "initial_energy"):
            step(self.spec, 73.0, -1.0, 1.0)

    def test_soc_endpoints_are_inclusive(self) -> None:
        full = step(self.spec, 63.0, -10.0, 1.0)
        empty = step(self.spec, 18.0, 8.0, 1.0)
        self.assertEnergy(full.final_energy_kwh, 72.0)
        self.assertEnergy(empty.final_energy_kwh, 8.0)
        self.assertAlmostEqual(full.soc, 0.9, places=12)
        self.assertAlmostEqual(empty.soc, 0.1, places=12)

    def test_roundoff_at_soc_bound_is_accepted(self) -> None:
        spec = BatterySpec(1.0, 1.0, 1.0, max_soc=0.3)
        self.assertEqual(step(spec, 0.1, -0.2, 1.0).final_energy_kwh, 0.3)

    def test_rejects_infeasible_soc_steps(self) -> None:
        for energy, power in ((71.0, -10.0), (9.0, 10.0), (7.0, -10.0)):
            with self.subTest(energy=energy, power=power), self.assertRaisesRegex(
                ValueError, "SOC window"
            ):
                step(self.spec, energy, power, 1.0)

    def test_ac_power_limits_are_directional(self) -> None:
        step(self.spec, 40.0, -30.0, 0.5)
        step(self.spec, 40.0, 25.0, 0.5)
        for power in (-30.1, 25.1):
            with self.subTest(power=power), self.assertRaisesRegex(ValueError, "limit"):
                step(self.spec, 40.0, power, 0.5)

    def test_ideal_efficiency_is_lossless(self) -> None:
        spec = BatterySpec(100.0, 25.0, 25.0)
        charged = step(spec, 40.0, -25.0, 1.0)
        discharged = step(spec, charged.final_energy_kwh, 25.0, 1.0)
        self.assertEnergy(charged.final_energy_kwh, 65.0)
        self.assertEnergy(discharged.final_energy_kwh, 40.0)
        self.assertEnergy(charged.loss_kwh, 0.0)
        self.assertEnergy(discharged.loss_kwh, 0.0)

    def test_round_trip_efficiency_and_cumulative_conservation(self) -> None:
        initial = energy = 40.0
        results = []
        for power in (-20.0, 0.0, 14.4):
            result = step(self.spec, energy, power, 1.0)
            self.assertEnergy(result.balance_residual_kwh, 0.0)
            self.assertGreaterEqual(result.loss_kwh, 0.0)
            self.assertEnergy(
                energy + result.grid_import_kwh,
                result.final_energy_kwh + result.grid_export_kwh + result.loss_kwh,
            )
            results.append(result)
            energy = result.final_energy_kwh

        imported = sum(result.grid_import_kwh for result in results)
        exported = sum(result.grid_export_kwh for result in results)
        losses = sum(result.loss_kwh for result in results)
        self.assertEnergy(energy, initial)
        self.assertEnergy(imported - exported, losses)
        self.assertEnergy(losses, 5.6)
        self.assertAlmostEqual(exported / imported, 0.72, places=12)

    def test_rejects_invalid_specification(self) -> None:
        invalid_fields = (
            ("nominal_energy_kwh", 0), ("max_charge_kw", -1),
            ("max_discharge_kw", float("inf")), ("soh", 0), ("soh", 1.1),
            ("charge_efficiency", 1.1), ("discharge_efficiency", 0),
            ("charge_efficiency", float("nan")), ("min_soc", -0.1),
            ("max_soc", 1.1), ("max_soc", 0.1), ("soh", True),
        )
        for name, value in invalid_fields:
            with self.subTest(name=name, value=value), self.assertRaises(ValueError):
                replace(self.spec, **{name: value})

    def test_rejects_invalid_inputs_and_overflow(self) -> None:
        cases = (
            (float("nan"), 0.0, 1.0), (40.0, float("inf"), 1.0),
            (40.0, 0.0, 0.0), (40.0, 0.0, -1.0), (40.0, 0.0, float("nan")),
            (40.0, 0.0, "1.0"), (40.0, -20.0, 1e308),
        )
        for energy, power, duration in cases:
            with self.subTest(energy=energy, power=power, duration=duration):
                with self.assertRaises(ValueError):
                    step(self.spec, energy, power, duration)


if __name__ == "__main__":
    unittest.main()
