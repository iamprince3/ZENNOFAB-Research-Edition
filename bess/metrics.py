"""Derive utilization metrics from the battery and utility energy ledgers."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import groupby
from math import fsum, ulp
from typing import Iterator, Optional

from .battery import BatterySpec, _require_finite
from .simulation import IntervalResult, SimulationResult


def depth_of_discharge(soc: float) -> float:
    """Return the fraction of available full-charge energy currently depleted."""
    _require_finite("soc", soc)
    if not 0 <= soc <= 1:
        raise ValueError("soc must be in [0, 1]")
    return 1.0 - soc


def nominal_energy_rates(spec: BatterySpec, ac_power_kw: float) -> tuple[float, float]:
    """Return directional AC power per nominal kWh as (charge, discharge) in h^-1."""
    spec._validate_power(ac_power_kw)
    magnitude = abs(ac_power_kw) / spec.nominal_energy_kwh
    _require_finite("nominal energy rate", magnitude)
    return (magnitude, 0.0) if ac_power_kw < 0 else (0.0, magnitude)


@dataclass(frozen=True)
class IntervalRates:
    """Directional AC and internal rates for an interval, in inverse hours."""

    start: datetime
    charge_per_h: float
    discharge_per_h: float
    battery_charge_per_h: float = 0.0
    battery_discharge_per_h: float = 0.0

    @property
    def ac_charge_per_h(self) -> float:
        return self.charge_per_h

    @property
    def ac_discharge_per_h(self) -> float:
        return self.discharge_per_h


def _interval_rates(spec: BatterySpec, row: IntervalResult) -> IntervalRates:
    ac_charge, ac_discharge = nominal_energy_rates(spec, row.battery_power_kw)
    internal_charge = (row.battery.battery_charge_kwh / row.duration_h) / spec.nominal_energy_kwh
    internal_discharge = (row.battery.battery_discharge_kwh / row.duration_h) / spec.nominal_energy_kwh
    _require_finite("battery-side charge rate", internal_charge)
    _require_finite("battery-side discharge rate", internal_discharge)
    return IntervalRates(row.start, ac_charge, ac_discharge, internal_charge, internal_discharge)


@dataclass(frozen=True)
class BatteryMetrics:
    """Energy movement, operating activity and SOC for one reporting period."""

    nominal_energy_kwh: float
    available_energy_kwh: float
    operating_window_kwh: float
    initial_soc: float
    final_soc: float
    min_soc: float
    max_soc: float
    ac_charge_kwh: float
    ac_discharge_kwh: float
    ac_throughput_kwh: float
    battery_charge_kwh: float
    battery_discharge_kwh: float
    battery_throughput_kwh: float
    conversion_loss_kwh: float
    active_hours: float
    utilization_fraction: float
    peak_charge_per_h: float
    peak_discharge_per_h: float
    equivalent_full_cycles: float
    round_trip_efficiency: Optional[float]
    peak_battery_charge_per_h: float = 0.0
    peak_battery_discharge_per_h: float = 0.0

    @property
    def peak_ac_charge_per_h(self) -> float:
        return self.peak_charge_per_h

    @property
    def peak_ac_discharge_per_h(self) -> float:
        return self.peak_discharge_per_h

    @property
    def max_depth_of_discharge(self) -> float:
        return depth_of_discharge(self.min_soc)

    @property
    def soc_swing(self) -> float:
        """Difference between the highest and lowest SOC in the window."""
        return self.max_soc - self.min_soc


@dataclass(frozen=True)
class PeriodMetrics:
    """Summary for a half-open UTC window, with optional battery metrics."""

    start: datetime
    end: datetime
    covered_hours: float
    grid_peak_demand_kw: float
    battery: Optional[BatteryMetrics]
    feasible: bool = True


@dataclass(frozen=True)
class PerformanceReport:
    horizon: PeriodMetrics
    daily: tuple[PeriodMetrics, ...]
    interval_rates: tuple[IntervalRates, ...]


@dataclass(frozen=True)
class _Piece:
    """Share of one constant-power interval assigned to a reporting window."""

    row: IntervalResult
    start: datetime
    end: datetime
    rates: Optional[IntervalRates]

    @property
    def hours(self) -> float:
        return (self.end - self.start).total_seconds() / 3600

    @property
    def fraction(self) -> float:
        return self.hours / self.row.duration_h

    def energy_at(self, time: datetime) -> float:
        """Read an endpoint or interpolate stored energy at a reporting boundary."""
        transfer = self.row.battery
        if time == self.row.start:
            return transfer.initial_energy_kwh
        if time == self.row.end:
            return transfer.final_energy_kwh
        fraction = (time - self.row.start) / (self.row.end - self.row.start)
        change = transfer.final_energy_kwh - transfer.initial_energy_kwh
        return transfer.initial_energy_kwh + fraction * change


def _split_days(pieces: tuple[_Piece, ...]) -> Iterator[_Piece]:
    for piece in pieces:
        start = piece.start
        while start.date() < piece.end.date():
            midnight = start.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
            yield _Piece(piece.row, start, midnight, piece.rates)
            start = midnight
        if start < piece.end:
            yield _Piece(piece.row, start, piece.end, piece.rates)


def _matched_efficiency(
    spec: BatterySpec,
    ac_in: float,
    ac_out: float,
    internal_in: float,
    internal_out: float,
    stored_change: float,
) -> Optional[float]:
    """Return AC efficiency only for nontrivial, inventory-matched operation."""
    resolution = 16 * ulp(spec.available_energy_kwh)
    smallest_transfer = min(internal_in, internal_out)
    if not 0 < ac_out <= ac_in or smallest_transfer <= resolution:
        return None
    tolerance = min(resolution, 1e-9 * smallest_transfer)
    if abs(stored_change) > tolerance or abs(internal_in - internal_out) > tolerance:
        return None
    return ac_out / ac_in


def _summarize_battery(
    pieces: tuple[_Piece, ...], spec: BatterySpec, hours: float, schedule_feasible: bool,
) -> BatteryMetrics:
    stored_start = pieces[0].energy_at(pieces[0].start)
    stored_end = pieces[-1].energy_at(pieces[-1].end)
    states = [stored_start, *(piece.energy_at(piece.end) for piece in pieces)]
    transfers = [(piece.row.battery, piece.fraction) for piece in pieces]
    ac_in = fsum(step.grid_import_kwh * fraction for step, fraction in transfers)
    ac_out = fsum(step.grid_export_kwh * fraction for step, fraction in transfers)
    internal_in = fsum(step.battery_charge_kwh * fraction for step, fraction in transfers)
    internal_out = fsum(step.battery_discharge_kwh * fraction for step, fraction in transfers)
    loss = fsum(step.loss_kwh * fraction for step, fraction in transfers)
    active = fsum(piece.hours for piece in pieces if piece.row.battery_power_kw != 0)
    cycles = internal_out / spec.nominal_energy_kwh
    _require_finite("equivalent full cycles", cycles)
    return BatteryMetrics(
        nominal_energy_kwh=spec.nominal_energy_kwh,
        available_energy_kwh=spec.available_energy_kwh,
        operating_window_kwh=spec.operating_window_kwh,
        initial_soc=spec.soc_at_energy(stored_start),
        final_soc=spec.soc_at_energy(stored_end),
        min_soc=spec.soc_at_energy(min(states)),
        max_soc=spec.soc_at_energy(max(states)),
        ac_charge_kwh=ac_in,
        ac_discharge_kwh=ac_out,
        ac_throughput_kwh=fsum((ac_in, ac_out)),
        battery_charge_kwh=internal_in,
        battery_discharge_kwh=internal_out,
        battery_throughput_kwh=fsum((internal_in, internal_out)),
        conversion_loss_kwh=loss,
        active_hours=active,
        utilization_fraction=active / hours,
        peak_charge_per_h=max(piece.rates.ac_charge_per_h for piece in pieces),
        peak_discharge_per_h=max(piece.rates.ac_discharge_per_h for piece in pieces),
        peak_battery_charge_per_h=max(piece.rates.battery_charge_per_h for piece in pieces),
        peak_battery_discharge_per_h=max(piece.rates.battery_discharge_per_h for piece in pieces),
        equivalent_full_cycles=cycles,
        round_trip_efficiency=_matched_efficiency(
            spec, ac_in, ac_out, internal_in, internal_out, stored_end - stored_start
        ) if schedule_feasible else None,
    )


def _summarize(
    pieces: tuple[_Piece, ...], spec: Optional[BatterySpec], schedule_feasible: bool,
) -> PeriodMetrics:
    hours = fsum(piece.hours for piece in pieces)
    peak = max(piece.row.grid_import_kwh / piece.row.duration_h for piece in pieces)
    _require_finite("grid peak demand", peak)
    battery = _summarize_battery(pieces, spec, hours, schedule_feasible) if spec else None
    return PeriodMetrics(
        pieces[0].start, pieces[-1].end, hours, peak,
        battery, all(piece.row.feasible for piece in pieces),
    )


def analyze(result: SimulationResult) -> PerformanceReport:
    """Summarize a simulated horizon, its UTC days and its interval rates.

    Battery metrics are absent for the no-battery baseline. The calculation
    reads the existing ledgers and does not advance or adjust battery state.
    """
    rows = result.intervals
    spec = result.battery_spec
    if not rows:
        raise ValueError("a simulation result must contain at least one interval")
    if spec is None:
        if any(row.battery is not None for row in rows):
            raise ValueError("battery analysis requires a simulation result with its battery spec")
        rates = ()
    else:
        if any(row.battery is None or row.battery.battery_charge_kwh is None
               or row.battery.battery_discharge_kwh is None for row in rows):
            raise ValueError("battery analysis requires simulated battery-side energy transfers")
        rates = tuple(_interval_rates(spec, row) for row in rows)
    rate_by_start = {rate.start: rate for rate in rates}
    pieces = tuple(_Piece(row, row.start, row.end, rate_by_start.get(row.start)) for row in rows)
    feasible = result.feasible
    try:
        horizon = _summarize(pieces, spec, feasible)
        daily = tuple(_summarize(tuple(group), spec, feasible)
                      for _, group in groupby(_split_days(pieces), key=lambda piece: piece.start.date()))
    except OverflowError as exc:
        raise ValueError("energy metrics are outside the numeric range") from exc
    return PerformanceReport(horizon, daily, rates)
