"""Bounded, hypothetical capacity-fade analysis of a completed battery replay."""

from dataclasses import dataclass
from datetime import datetime
from math import ulp
from typing import Optional, Protocol

from .battery import _require_finite
from .simulation import SimulationResult


HOURS_PER_YEAR = 365 * 24
MAX_ADDITIONAL_FADE = 0.10
BASELINE_NAME = "Hypothetical linear baseline"
PUBLISHED_OPTION = "BLAST-Lite LFP (unavailable)"
PUBLISHED_STATUS = (
    "BLAST-Lite 1.1.3 was absent on the verified Windows host and its package metadata excludes "
    "Python 3.14. The cell model and its applicability have not been qualified for these site profiles."
)
PROJECTION_WARNINGS = (
    "The coefficients are hypothetical and uncalibrated. These estimates have no statistical confidence bounds.",
    "The model assumes a uniform effective cell temperature. It does not resolve thermal gradients, "
    "cell variability or pack-level lifetime.",
    "Capacity fade is post-processed. Battery and grid energy flows, SOH used in the replay, "
    "and conversion losses stay as simulated.",
)


@dataclass(frozen=True)
class AgingModelContext:
    """Cumulative exposure at one evaluation point, with SOC as a fraction."""

    elapsed_hours: float
    soc_hours: float
    equivalent_full_cycles: float
    temperature_c: float


class AgingModel(Protocol):
    """Contract for models that map cumulative exposure to separate nominal fade fractions."""

    name: str
    provenance: str

    def validate_temperature(self, temperature_c: float) -> None: ...

    def capacity_fade(self, exposure: AgingModelContext) -> tuple[float, float]: ...


@dataclass(frozen=True)
class LinearAgingModel:
    """Illustrative calendar background plus incremental discharge wear."""

    calendar_loss_per_year: float = 0.02
    cycle_loss_per_efc: float = 0.00004
    calendar_q10: float = 2.0
    calendar_soc_slope: float = 1.0

    name = BASELINE_NAME
    provenance = "Day 06 illustrative sensitivity model. All default coefficients are hypothetical."

    def __post_init__(self) -> None:
        for name in ("calendar_loss_per_year", "cycle_loss_per_efc", "calendar_q10", "calendar_soc_slope"):
            _require_finite(name, getattr(self, name))
        if self.calendar_loss_per_year < 0 or self.cycle_loss_per_efc < 0:
            raise ValueError("Calendar and cycle aging coefficients must be nonnegative.")
        if not 1 <= self.calendar_q10 <= 4:
            raise ValueError("Calendar Q10 must be between 1 and 4.")
        if not 0 <= self.calendar_soc_slope <= 2:
            raise ValueError("Calendar SOC slope must be between 0 and 2.")

    def validate_temperature(self, temperature_c: float) -> None:
        _require_finite("Effective cell temperature", temperature_c)
        if not 10 <= temperature_c <= 40:
            raise ValueError("The hypothetical baseline accepts effective cell temperatures from 10 to 40 °C.")

    def capacity_fade(self, exposure: AgingModelContext) -> tuple[float, float]:
        """Apply the reference rates to weighted elapsed time and discharged EFC."""
        weighted_years = (
            (1 - 0.5 * self.calendar_soc_slope) * exposure.elapsed_hours
            + self.calendar_soc_slope * exposure.soc_hours
        ) / HOURS_PER_YEAR
        temperature_factor = self.calendar_q10 ** ((exposure.temperature_c - 25) / 10)
        return (
            self.calendar_loss_per_year * weighted_years * temperature_factor,
            self.cycle_loss_per_efc * exposure.equivalent_full_cycles,
        )


@dataclass(frozen=True)
class AgingPoint:
    elapsed_hours: float
    battery_charged_kwh: float
    battery_discharged_kwh: float
    equivalent_full_cycles: float
    calendar_loss_fraction: float
    cycle_loss_fraction: float
    capacity_loss_kwh: float
    projected_soh: float
    estimated_cost_usd: Optional[float]

    @property
    def battery_throughput_kwh(self) -> float:
        return self.battery_charged_kwh + self.battery_discharged_kwh


@dataclass(frozen=True)
class AgingSample:
    timestamp: datetime
    soc: float
    cumulative: AgingPoint


@dataclass(frozen=True)
class DegradationResult:
    model_name: str
    provenance: str
    temperature_c: float
    initial_soh: float
    nominal_energy_kwh: float
    replacement_cost_usd_per_kwh: Optional[float]
    history: tuple[AgingSample, ...]
    projection: tuple[AgingPoint, ...]
    warnings: tuple[str, ...]


def analyze_degradation(
    result: SimulationResult,
    model: AgingModel,
    *,
    temperature_c: float = 25.0,
    profile_repetitions: int = 1,
    replacement_cost_usd_per_kwh: Optional[float] = None,
) -> DegradationResult:
    """Read actual modeled internal flows and optionally repeat a closed duty profile.

    The original ledger is immutable. Repetition scales exposure only, assuming
    unchanged conditions, without claiming the faded battery can run the same schedule.
    """
    model.validate_temperature(temperature_c)
    if type(profile_repetitions) is not int or not 1 <= profile_repetitions <= 365:
        raise ValueError("Profile repetitions must be an integer between 1 and 365.")
    if replacement_cost_usd_per_kwh is not None:
        _require_finite("Replacement cost per kWh", replacement_cost_usd_per_kwh)
        if replacement_cost_usd_per_kwh < 0:
            raise ValueError("Replacement cost per kWh must be nonnegative.")
    spec = result.battery_spec
    if spec is None or not result.intervals:
        raise ValueError("Degradation analysis requires a battery simulation.")
    if not result.feasible:
        raise ValueError("Degradation requires a feasible scheduled replay. Grid-infeasible flows are diagnostic.")
    if len(result.soc_history) != len(result.intervals) + 1:
        raise ValueError("Degradation requires complete SOC history at interval boundaries.")
    covered_hours = (result.intervals[-1].end - result.intervals[0].start).total_seconds() / 3600
    if not 0 < covered_hours * profile_repetitions <= HOURS_PER_YEAR:
        raise ValueError("The degradation projection must cover more than zero hours and at most 365 days.")

    def evaluate(hours, soc_hours, charged, discharged):
        """Convert cumulative ledger quantities to fade, projected SOH and cost."""
        efc = discharged / spec.nominal_energy_kwh
        for label, quantity in (
            ("Cumulative battery throughput", charged + discharged), ("Equivalent full cycles", efc),
        ):
            _require_finite(label, quantity)
        calendar, cycle = model.capacity_fade(AgingModelContext(hours, soc_hours, efc, temperature_c))
        for label, fraction in (("Calendar fade", calendar), ("Cycle fade", cycle)):
            _require_finite(label, fraction)
            if fraction < 0:
                raise ValueError(f"{label} must be nonnegative.")
        loss = calendar + cycle
        if loss > MAX_ADDITIONAL_FADE or loss >= spec.soh:
            raise ValueError("Projected fade exceeds the supported range. Reduce the horizon or coefficients.")
        capacity_loss = loss * spec.nominal_energy_kwh
        cost = None
        if replacement_cost_usd_per_kwh is not None:
            cost = capacity_loss * replacement_cost_usd_per_kwh
            _require_finite("Estimated degradation cost", cost)
        return AgingPoint(
            hours, charged, discharged, efc, calendar, cycle, capacity_loss, spec.soh - loss, cost,
        )

    hours = soc_hours = charged = discharged = 0.0
    start_time, previous_soc = result.soc_history[0]
    initial = evaluate(0, 0, 0, 0)
    history = [AgingSample(start_time, previous_soc, initial)]
    for interval, (end_time, soc) in zip(result.intervals, result.soc_history[1:]):
        battery = interval.battery
        if battery is None or battery.battery_charge_kwh is None or battery.battery_discharge_kwh is None:
            raise ValueError("Degradation requires battery-side charge and discharge energies from the ledger.")
        if interval.start != history[-1].timestamp or interval.end != end_time or interval.duration_h <= 0:
            raise ValueError("Degradation requires contiguous intervals aligned to SOC history.")
        for label, quantity in (
            ("Battery-side charge", battery.battery_charge_kwh),
            ("Battery-side discharge", battery.battery_discharge_kwh),
        ):
            _require_finite(label, quantity)
            if quantity < 0:
                raise ValueError(f"{label} must be nonnegative.")
        _require_finite("SOC", previous_soc)
        _require_finite("SOC", soc)
        if not 0 <= previous_soc <= 1 or not 0 <= soc <= 1:
            raise ValueError("SOC samples must be fractions between 0 and 1.")
        hours += interval.duration_h
        soc_hours += interval.duration_h * (previous_soc + soc) / 2
        charged += battery.battery_charge_kwh
        discharged += battery.battery_discharge_kwh
        history.append(AgingSample(end_time, soc, evaluate(hours, soc_hours, charged, discharged)))
        previous_soc = soc

    warnings = PROJECTION_WARNINGS
    if profile_repetitions > 1:
        first_energy = result.intervals[0].battery.initial_energy_kwh
        final_energy = result.intervals[-1].battery.final_energy_kwh
        tolerance = min(16 * ulp(spec.available_energy_kwh), 1e-9 * min(charged, discharged))
        if abs(final_energy - first_energy) > tolerance or abs(charged - discharged) > tolerance:
            raise ValueError("Profile repetition requires matched starting and ending stored energy and internal flows.")
        warnings += ("Repeated exposure assumes the same duty profile and conditions continue. "
                     "Dispatch feasibility is not reassessed as projected capacity changes.",)

    projection = (initial, history[-1].cumulative, *(
        evaluate(hours * count, soc_hours * count, charged * count, discharged * count)
        for count in range(2, profile_repetitions + 1)
    ))
    return DegradationResult(
        model.name, model.provenance, temperature_c, spec.soh, spec.nominal_energy_kwh,
        replacement_cost_usd_per_kwh, tuple(history), projection, warnings,
    )


def rainflow_cycles(soc_series: Sequence[float]) -> list[dict[str, float]]:
    """
    Downing & Socie (1982, Int. J. Fatigue 4(1):31-40) 4-point rainflow cycle-depth extraction
    for SOC histories in [0, 1]. Returns cycle records with {'dod', 'mean_soc', 'count'} (1.0 full, 0.5 half).
    """
    pts = [float(x) for x in soc_series]
    if len(pts) < 2:
        return []
    # Filter extrema (turning points) cleanly while preserving endpoints
    reversals = [pts[0]]
    for i in range(1, len(pts) - 1):
        prev, cur, nxt = pts[i - 1], pts[i], pts[i + 1]
        if (cur - prev) * (nxt - cur) <= 0 and cur != prev:
            reversals.append(cur)
    if pts[-1] != reversals[-1]:
        reversals.append(pts[-1])

    stack: list[float] = []
    cycles: list[dict[str, float]] = []
    for x in reversals:
        stack.append(x)
        while len(stack) >= 4:
            x0, x1, x2, x3 = stack[-4], stack[-3], stack[-2], stack[-1]
            r_outer1 = abs(x1 - x0)
            r_inner = abs(x2 - x1)
            r_outer2 = abs(x3 - x2)
            if r_inner <= r_outer1 + 1e-12 and r_inner <= r_outer2 + 1e-12:
                cycles.append({"dod": round(r_inner, 6), "mean_soc": round(0.5 * (x1 + x2), 6), "count": 1.0})
                del stack[-3:-1]
            else:
                break
    for i in range(len(stack) - 1):
        dod = abs(stack[i + 1] - stack[i])
        if dod > 1e-12:
            cycles.append({"dod": round(dod, 6), "mean_soc": round(0.5 * (stack[i] + stack[i + 1]), 6), "count": 0.5})
    return cycles


def analyze_rainflow_and_arrhenius(
    soc_series: Sequence[float],
    elapsed_hours: float,
    temperature_c: float,
    *,
    cycle_life_at_100pct_dod: float = 4000.0,
    wohler_exponent: float = 1.4,
    arrhenius_prefactor: float = 0.0022,
    activation_energy_j_mol: float = 24500.0,
    time_exponent_b: float = 0.75,
) -> dict[str, Any]:
    """
    Model D2 (Rainflow + Miner damage D = sum(n_i / N_i)) & Model D3 (Arrhenius incremental calendar loss).
    All default coefficients require chemistry-specific calibration before OEM lifetime claims.
    """
    from math import exp

    cycles = rainflow_cycles(soc_series)
    miner_damage = 0.0
    for c in cycles:
        dod = max(1e-4, min(1.0, float(c["dod"])))
        n_life = cycle_life_at_100pct_dod * (dod ** (-wohler_exponent))
        miner_damage += float(c["count"]) / max(1.0, n_life)

    temp_k = float(temperature_c) + 273.15
    gas_r = 8.314462618
    days = max(0.0, float(elapsed_hours) / 24.0)
    cal_loss = arrhenius_prefactor * exp(-activation_energy_j_mol / (gas_r * temp_k)) * (days ** time_exponent_b)
    return {
        "model_version": "D2+D3-rainflow-arrhenius",
        "cycle_count_records": len(cycles),
        "equivalent_full_cycles_rainflow": round(sum(c["count"] * c["dod"] for c in cycles), 6),
        "d_cycle_miner": round(miner_damage, 12),
        "d_calendar_arrhenius": round(cal_loss, 12),
        "total_estimated_fade_fraction": round(miner_damage + cal_loss, 12),
        "cycles_sample": cycles[:25],
        "calibration_disclaimer": "Default Miner Wohler & Arrhenius parameters are generic literature baselines unless fitted to cell aging tests.",
    }

