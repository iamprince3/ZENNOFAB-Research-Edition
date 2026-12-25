"""Replay AC site power profiles and account for energy at the utility meter."""

from dataclasses import dataclass
from datetime import datetime
from math import fsum
from typing import Optional, Sequence

from .battery import BatterySpec, StepResult, step
from .grid import GridLimits, _settle_exchange
from .profiles import EnergyProfiles, _power_values


@dataclass(frozen=True)
class ConstraintViolation:
    """One interval whose requested site flows cannot be supplied or placed."""

    start: datetime
    end: datetime
    unserved_load_kwh: float
    unserved_battery_charge_kwh: float
    unallocated_surplus_kwh: float


@dataclass(frozen=True)
class IntervalResult:
    """Site energies over one interval, with the corresponding battery step."""

    start: datetime
    end: datetime
    load_kwh: float
    solar_kwh: float
    grid_import_kwh: float
    grid_export_kwh: float
    battery_power_kw: float
    battery: Optional[StepResult]
    curtailed_solar_kwh: float = 0.0
    unserved_load_kwh: float = 0.0
    unserved_battery_charge_kwh: float = 0.0
    unallocated_surplus_kwh: float = 0.0

    @property
    def duration_h(self) -> float:
        return (self.end - self.start).total_seconds() / 3600

    @property
    def feasible(self) -> bool:
        return not (self.unserved_load_kwh or self.unserved_battery_charge_kwh
                    or self.unallocated_surplus_kwh)

    @property
    def balance_residual_kwh(self) -> float:
        """Supply minus demand, conversion loss and change in stored energy."""
        return _site_residual(
            self.solar_kwh, self.grid_import_kwh, self.load_kwh, self.grid_export_kwh,
            self.battery.loss_kwh if self.battery else 0.0,
            self.battery.final_energy_kwh - self.battery.initial_energy_kwh
            if self.battery else 0.0,
            self.curtailed_solar_kwh, self.unserved_load_kwh,
            self.unserved_battery_charge_kwh, self.unallocated_surplus_kwh,
        )


@dataclass(frozen=True)
class EnergyTotals:
    """All site energy totals for the simulated horizon, in kWh."""

    load_kwh: float
    solar_kwh: float
    grid_import_kwh: float
    grid_export_kwh: float
    battery_loss_kwh: float
    stored_energy_change_kwh: float
    curtailed_solar_kwh: float = 0.0
    unserved_load_kwh: float = 0.0
    unserved_battery_charge_kwh: float = 0.0
    unallocated_surplus_kwh: float = 0.0

    @property
    def served_load_kwh(self) -> float:
        return self.load_kwh - self.unserved_load_kwh

    @property
    def solar_used_kwh(self) -> float:
        """Available solar admitted to the AC site, including any export."""
        return self.solar_kwh - self.curtailed_solar_kwh

    @property
    def renewable_utilization(self) -> Optional[float]:
        """Non-curtailed solar share, or None if there was no solar available."""
        return self.solar_used_kwh / self.solar_kwh if self.solar_kwh else None

    @property
    def balance_residual_kwh(self) -> float:
        return _site_residual(
            self.solar_kwh, self.grid_import_kwh, self.load_kwh, self.grid_export_kwh,
            self.battery_loss_kwh, self.stored_energy_change_kwh,
            self.curtailed_solar_kwh, self.unserved_load_kwh,
            self.unserved_battery_charge_kwh, self.unallocated_surplus_kwh,
        )


@dataclass(frozen=True)
class SimulationResult:
    """Interval ledger, horizon totals and time-stamped SOC fractions."""

    intervals: tuple[IntervalResult, ...]
    totals: EnergyTotals
    soc_history: tuple[tuple[datetime, float], ...]
    battery_spec: Optional[BatterySpec] = None
    grid_limits: GridLimits = GridLimits()

    @property
    def feasible(self) -> bool:
        """Whether the requested schedule can be supplied and balanced at the site."""
        return all(row.feasible for row in self.intervals)

    @property
    def violations(self) -> tuple[ConstraintViolation, ...]:
        """Return the shortfall or excess for each violating interval."""
        return tuple(
            ConstraintViolation(
                row.start, row.end, row.unserved_load_kwh,
                row.unserved_battery_charge_kwh, row.unallocated_surplus_kwh,
            )
            for row in self.intervals if not row.feasible
        )


def _site_residual(
    solar: float, grid_import: float, load: float, grid_export: float,
    loss: float, stored_change: float,
    curtailed: float, unserved_load: float, unserved_charge: float, unallocated: float,
) -> float:
    return fsum((
        solar, -load, grid_import, -grid_export, -loss, -stored_change,
        -curtailed, unserved_load, unserved_charge, -unallocated,
    ))


def simulate(
    profiles: EnergyProfiles,
    *,
    battery: Optional[BatterySpec] = None,
    initial_energy_kwh: Optional[float] = None,
    battery_power_kw: Optional[Sequence[float]] = None,
    grid_limits: GridLimits = GridLimits(),
) -> SimulationResult:
    """Run the no-battery baseline or replay a supplied battery power schedule.

    Positive scheduled power discharges the battery into the site. Negative
    power charges it from the site. Grid violations are returned in the
    ledger, and battery power or SOC violations raise a timestamped error.
    An infeasible site's battery ledger is a replay of the requested schedule.
    """
    count = len(profiles.timestamps)
    if not isinstance(grid_limits, GridLimits):
        raise ValueError("grid_limits must be a GridLimits instance")
    if battery is None:
        if initial_energy_kwh is not None or battery_power_kw is not None:
            raise ValueError("initial energy and battery power require a battery specification")
        schedule = (0.0,) * count
        energy = 0.0
    else:
        if initial_energy_kwh is None or battery_power_kw is None:
            raise ValueError("a battery requires initial_energy_kwh and battery_power_kw")
        schedule = _power_values("battery_power_kw", battery_power_kw, count, allow_negative=True)
        energy = initial_energy_kwh

    hours = profiles.interval.total_seconds() / 3600
    records = []
    soc_history = []
    starting_energy = energy
    for start, load_kw, solar_kw, power_kw in zip(
        profiles.timestamps, profiles.load_kw, profiles.solar_kw, schedule
    ):
        end = start + profiles.interval
        transfer = None
        if battery is not None:
            try:
                transfer = step(battery, energy, power_kw, hours)
            except ValueError as exc:
                raise ValueError(f"battery schedule at {start.isoformat()}: {exc}") from exc
            if not soc_history:
                soc_history.append((start, battery.soc_at_energy(energy)))
            energy = transfer.final_energy_kwh
            soc_history.append((end, transfer.soc))

        load_kwh = load_kw * hours
        solar_kwh = solar_kw * hours
        try:
            exchange = _settle_exchange(
                grid_limits, hours, load_kwh, solar_kwh,
                transfer.grid_import_kwh if transfer else 0.0,
                transfer.grid_export_kwh if transfer else 0.0,
            )
        except (OverflowError, ValueError) as exc:
            raise ValueError(f"site energy is outside the numeric range at {start.isoformat()}") from exc
        records.append(IntervalResult(
            start=start,
            end=end,
            load_kwh=load_kwh,
            solar_kwh=solar_kwh,
            grid_import_kwh=exchange.imported_kwh,
            grid_export_kwh=exchange.exported_kwh,
            battery_power_kw=power_kw,
            battery=transfer,
            curtailed_solar_kwh=exchange.curtailed_solar_kwh,
            unserved_load_kwh=exchange.unserved_load_kwh,
            unserved_battery_charge_kwh=exchange.unserved_battery_charge_kwh,
            unallocated_surplus_kwh=exchange.unallocated_surplus_kwh,
        ))

    try:
        totals = EnergyTotals(
            load_kwh=fsum(row.load_kwh for row in records),
            solar_kwh=fsum(row.solar_kwh for row in records),
            grid_import_kwh=fsum(row.grid_import_kwh for row in records),
            grid_export_kwh=fsum(row.grid_export_kwh for row in records),
            battery_loss_kwh=fsum(row.battery.loss_kwh for row in records if row.battery),
            stored_energy_change_kwh=energy - starting_energy,
            curtailed_solar_kwh=fsum(row.curtailed_solar_kwh for row in records),
            unserved_load_kwh=fsum(row.unserved_load_kwh for row in records),
            unserved_battery_charge_kwh=fsum(row.unserved_battery_charge_kwh for row in records),
            unallocated_surplus_kwh=fsum(row.unallocated_surplus_kwh for row in records),
        )
    except OverflowError as exc:
        raise ValueError("site energy totals are outside the numeric range") from exc
    return SimulationResult(
        tuple(records), totals, tuple(soc_history), battery_spec=battery, grid_limits=grid_limits,
    )
