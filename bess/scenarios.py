"""Deterministic synthetic industrial operating cases and paired baselines."""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Optional

from .battery import BatterySpec
from .grid import GridLimits
from .profiles import EnergyProfiles
from .simulation import SimulationResult, simulate


@dataclass(frozen=True)
class OperatingScenario:
    name: str
    profiles: EnergyProfiles
    grid_limits: GridLimits
    battery: Optional[BatterySpec] = None
    initial_energy_kwh: Optional[float] = None
    battery_power_kw: Optional[tuple[float, ...]] = None


@dataclass(frozen=True)
class ScenarioComparison:
    name: str
    baseline: SimulationResult
    scheduled: SimulationResult


def compare_scenario(scenario: OperatingScenario) -> ScenarioComparison:
    """Run the requested case and its no-battery baseline under identical grid limits."""
    baseline = simulate(scenario.profiles, grid_limits=scenario.grid_limits)
    scheduled = simulate(
        scenario.profiles, grid_limits=scenario.grid_limits,
        battery=scenario.battery, initial_energy_kwh=scenario.initial_energy_kwh,
        battery_power_kw=scenario.battery_power_kw,
    )
    return ScenarioComparison(scenario.name, baseline, scheduled)


def industrial_scenarios(interval_minutes: int = 60) -> tuple[OperatingScenario, ...]:
    """Build eight four-hour synthetic cases at hourly or 15-minute resolution."""
    if type(interval_minutes) is not int or interval_minutes not in (15, 60):
        raise ValueError("scenario interval_minutes must be 15 or 60")
    interval = timedelta(minutes=interval_minutes)
    repeats = 60 // interval_minutes
    start = datetime(2026, 12, 4, 9, tzinfo=timezone.utc)
    times = tuple(start + index * interval for index in range(4 * repeats))

    def sampled(hourly: tuple[float, ...]) -> tuple[float, ...]:
        """Hold each hourly power constant across its samples."""
        return tuple(value for value in hourly for _ in range(repeats))

    load = sampled((30, 40, 80, 50))
    normal_profiles = EnergyProfiles(times, interval, load, sampled((0, 50, 10, 0)))
    surplus_profiles = replace(normal_profiles, solar_kw=sampled((0, 110, 10, 0)))
    spec = BatterySpec(100, 60, 60, 0.9, 0.8, min_soc=0.1, max_soc=0.9)
    regular = OperatingScenario(
        "Normal", normal_profiles, GridLimits(), spec, 40.0, sampled((0, -20, 14.4, 0)),
    )
    excess = replace(regular, name="Excess solar", profiles=surplus_profiles,
                     grid_limits=GridLimits(max_export_kw=20))
    zero = replace(excess, name="Zero export", grid_limits=GridLimits.zero_export())
    return (
        regular,
        excess,
        zero,
        replace(zero, name="Limited import", grid_limits=GridLimits.zero_export(max_import_kw=60)),
        replace(zero, name="Peak demand", battery_power_kw=sampled((0, -30, 21.6, 0))),
        replace(zero, name="Reduced SOH", battery=replace(spec, soh=0.6), initial_energy_kwh=30),
        OperatingScenario("Battery unavailable", surplus_profiles, zero.grid_limits),
        replace(zero, name="Infeasible discharge", initial_energy_kwh=80,
                battery_power_kw=sampled((0, 50, 0, 0))),
    )
