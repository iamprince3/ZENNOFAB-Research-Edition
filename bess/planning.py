"""ZENNO 3.0 Energy Planning Intelligence: sizing, solar+BESS comparison, INR lifecycle economics, Pareto & sensitivity."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from math import isfinite, sqrt
from time import perf_counter
from typing import Any, Optional, Sequence

from scipy.optimize import brentq

from .battery import BatterySpec, _require_finite
from .degradation import LinearAgingModel, analyze_degradation
from .dispatch import STRATEGIES, TOL, Tariff, dispatch, settle, time_tariff
from .experiment import stored_energy_at_soc
from .finance import money, synthetic_prices
from .grid import GridLimits
from .metrics import analyze
from .profiles import EnergyProfiles
from .scenarios import OperatingScenario
from .simulation import SimulationResult, simulate

HOURS_PER_YEAR = 8760.0
PLANNING_SCOPE_NOTE = (
    "Research and engineering decision-support sizing & lifecycle model; assumes representative duty cycles, "
    "deterministic tariff escalation, and AC energy ledger constraints — not investment advice or utility billing certification."
)


def _check_positive(name: str, val: float) -> float:
    _require_finite(name, val)
    if val <= 0:
        raise ValueError(f"{name} must be strictly positive.")
    return float(val)


def _check_nonnegative(name: str, val: float) -> float:
    _require_finite(name, val)
    if val < 0:
        raise ValueError(f"{name} must be nonnegative.")
    return float(val)


@dataclass(frozen=True)
class SizingObjective:
    peak_demand_target_kw: Optional[float] = None
    backup_hours: float = 0.0
    critical_load_kw: Optional[float] = None
    solar_surplus_capture_fraction: float = 0.0
    reserve_kwh: float = 0.0
    soh: float = 0.80
    min_soc: float = 0.10
    max_soc: float = 0.90
    initial_soc: float = 0.50
    charge_efficiency: float = 0.90
    discharge_efficiency: float = 0.85
    max_c_rate_charge: float = 1.0
    max_c_rate_discharge: float = 1.0
    min_duration_hours: float = 1.0

    def __post_init__(self) -> None:
        if self.peak_demand_target_kw is not None:
            _check_nonnegative("Peak demand target (kW)", self.peak_demand_target_kw)
        _check_nonnegative("Backup duration (hours)", self.backup_hours)
        if self.critical_load_kw is not None:
            _check_nonnegative("Critical load (kW)", self.critical_load_kw)
        _check_nonnegative("Solar surplus capture fraction", self.solar_surplus_capture_fraction)
        if self.solar_surplus_capture_fraction > 1.0:
            raise ValueError("Solar surplus capture fraction must be between 0 and 1.")
        _check_nonnegative("Reserve energy (kWh)", self.reserve_kwh)
        _check_positive("SOH", self.soh)
        if self.soh > 1.0:
            raise ValueError("SOH must not exceed 1.0.")
        _check_nonnegative("Min SOC", self.min_soc)
        _check_positive("Max SOC", self.max_soc)
        if not (0.0 <= self.min_soc < self.max_soc <= 1.0):
            raise ValueError("SOC bounds must satisfy 0 <= min_soc < max_soc <= 1.")
        if not (self.min_soc <= self.initial_soc <= self.max_soc):
            raise ValueError("Initial SOC must fall within [min_soc, max_soc].")
        for label, eta in (("Charge efficiency", self.charge_efficiency), ("Discharge efficiency", self.discharge_efficiency)):
            _check_positive(label, eta)
            if eta > 1.0:
                raise ValueError(f"{label} must not exceed 1.0.")
        _check_positive("Max charge C-rate", self.max_c_rate_charge)
        _check_positive("Max discharge C-rate", self.max_c_rate_discharge)
        _check_positive("Min duration (hours)", self.min_duration_hours)


@dataclass(frozen=True)
class LifecycleAssumptions:
    currency: str = "INR"
    battery_capex_per_kwh: float = 18_000.0
    pcs_capex_per_kw: float = 4_500.0
    solar_capex_per_kwp: float = 42_000.0
    fixed_bos_capex: float = 50_000.0
    annual_om_per_kw_yr: float = 450.0
    annual_om_fraction_of_capex: float = 0.015
    analysis_horizon_years: int = 15
    discount_rate: float = 0.10
    tariff_escalation_rate: float = 0.03
    replacement_year: Optional[int] = 10
    replacement_cost_fraction: float = 0.65
    residual_value_fraction: float = 0.0
    include_degradation_wear_in_cashflow: bool = False
    demand_months_per_year: float = 12.0
    require_min_window_hours: float = 0.0

    def __post_init__(self) -> None:
        if self.currency not in ("INR", "USD"):
            raise ValueError("Currency must be INR or USD.")
        for label, val in (
            ("Battery CAPEX/kWh", self.battery_capex_per_kwh),
            ("PCS CAPEX/kW", self.pcs_capex_per_kw),
            ("Solar CAPEX/kWp", self.solar_capex_per_kwp),
            ("Fixed BOS CAPEX", self.fixed_bos_capex),
            ("Annual O&M/kW-yr", self.annual_om_per_kw_yr),
            ("Annual O&M CAPEX fraction", self.annual_om_fraction_of_capex),
            ("Replacement cost fraction", self.replacement_cost_fraction),
            ("Residual value fraction", self.residual_value_fraction),
            ("Demand months/year", self.demand_months_per_year),
            ("Minimum window hours", self.require_min_window_hours),
        ):
            _check_nonnegative(label, val)
        if not (1 <= int(self.analysis_horizon_years) <= 50):
            raise ValueError("Analysis horizon must be between 1 and 50 years.")
        _require_finite("Discount rate", self.discount_rate)
        if self.discount_rate <= -0.95 or self.discount_rate > 2.0:
            raise ValueError("Discount rate must be within (-0.95, 2.0].")
        _require_finite("Tariff escalation rate", self.tariff_escalation_rate)
        if self.tariff_escalation_rate <= -0.5 or self.tariff_escalation_rate > 1.0:
            raise ValueError("Tariff escalation rate must be within (-0.5, 1.0].")
        if self.replacement_year is not None:
            if not (1 <= int(self.replacement_year) <= int(self.analysis_horizon_years)):
                raise ValueError("Replacement year must fall within [1, analysis_horizon_years] or be omitted.")
            if self.include_degradation_wear_in_cashflow:
                raise ValueError(
                    "Anti-double-counting violation: discrete replacement_year CAPEX and modeled wear expense "
                    "cannot both be charged in lifecycle NPV cash flows."
                )


def _default_inr_tariff(profiles: EnergyProfiles) -> Tariff:
    p = synthetic_prices("INR")
    return time_tariff(profiles, p.off_peak, p.peak, 11, 13, p.export, p.demand, p.replacement, currency="INR")


def size_battery(
    profiles: EnergyProfiles,
    objective: SizingObjective,
    grid_limits: Optional[GridLimits] = None,
    tariff: Optional[Tariff] = None,
) -> dict[str, Any]:
    """Analytical + AC-ledger-verified battery energy (kWh) and power (kW) sizing."""
    t0 = perf_counter()
    limits = grid_limits or GridLimits()
    eff_tariff = tariff or _default_inr_tariff(profiles)
    dt_h = profiles.interval.total_seconds() / 3600.0
    n = len(profiles.timestamps)
    if n == 0:
        raise ValueError("Site profile cannot be empty.")

    net_loads = [l - s for l, s in zip(profiles.load_kw, profiles.solar_kw)]
    surpluses = [max(0.0, s - l) for l, s in zip(profiles.load_kw, profiles.solar_kw)]
    max_load = max(profiles.load_kw)
    mean_load = sum(profiles.load_kw) / n
    max_net_load = max(net_loads)

    # 1. Peak-shaving requirement
    peak_shave_power_kw = 0.0
    peak_shave_usable_kwh = 0.0
    if objective.peak_demand_target_kw is not None:
        peak_shave_power_kw = max(0.0, max_net_load - objective.peak_demand_target_kw)
        # Sum contiguous or window excess AC discharge energy above target, converted to internal battery energy.
        excess_ac_kwh = sum(max(0.0, nl - objective.peak_demand_target_kw) * dt_h for nl in net_loads)
        peak_shave_usable_kwh = excess_ac_kwh / objective.discharge_efficiency

    # 2. Backup / outage duration requirement
    assumed_mean_critical = objective.critical_load_kw is None and objective.backup_hours > 0.0
    critical_kw = objective.critical_load_kw if objective.critical_load_kw is not None else (mean_load if objective.backup_hours > 0.0 else 0.0)
    backup_power_kw = critical_kw if objective.backup_hours > 0.0 else 0.0
    backup_usable_kwh = (critical_kw * objective.backup_hours) / objective.discharge_efficiency

    # 3. Solar surplus absorption requirement
    total_surplus_kwh = sum(surpluses) * dt_h
    solar_usable_kwh = total_surplus_kwh * objective.solar_surplus_capture_fraction * objective.charge_efficiency
    solar_charge_kw = max(surpluses) if (objective.solar_surplus_capture_fraction > 0.0 and max(surpluses) > 0.0) else 0.0

    # Combined energy & power targets (three distinct capacity bases)
    usable_window_fraction = objective.max_soc - objective.min_soc
    required_usable_kwh = max(peak_shave_usable_kwh, backup_usable_kwh, solar_usable_kwh) + objective.reserve_kwh
    required_discharge_kw = max(peak_shave_power_kw, backup_power_kw)
    required_charge_kw = max(solar_charge_kw, required_discharge_kw * 0.8 if required_discharge_kw > 0 else 0.0)

    if required_usable_kwh <= 1e-9 and required_discharge_kw <= 1e-9 and required_charge_kw <= 1e-9:
        baseline = simulate(profiles, grid_limits=limits)
        return {
            "recommended": False,
            "sizing_status": "zero_battery_sufficient",
            "reason": "Site load already meets all specified peak, backup, solar-capture, and reserve objectives with zero storage.",
            "nominal_energy_kwh": 0.0,
            "available_energy_kwh": 0.0,
            "usable_energy_kwh": 0.0,
            "reserve_kwh": float(objective.reserve_kwh),
            "charge_power_kw": 0.0,
            "discharge_power_kw": 0.0,
            "usable_after_reserve_kwh": 0.0,
            "components": {
                "peak_shave_usable_kwh": 0.0,
                "backup_usable_kwh": 0.0,
                "solar_capture_usable_kwh": 0.0,
                "reserve_kwh": 0.0,
                "critical_load_kw": round(critical_kw, 4),
                "critical_load_assumed_mean": assumed_mean_critical,
            },
            "ledger_verification": {
                "baseline_feasible": baseline.feasible,
                "scheduled_feasible": baseline.feasible,
                "target_achieved": True,
                "baseline_peak_kw": round(analyze(baseline).horizon.grid_peak_demand_kw, 4),
                "scheduled_peak_kw": round(analyze(baseline).horizon.grid_peak_demand_kw, 4),
                "unserved_load_kwh": round(baseline.totals.unserved_load_kwh, 6),
                "curtailed_solar_kwh": round(baseline.totals.curtailed_solar_kwh, 6),
                "violations": [],
            },
            "infeasibility_diagnostics": [],
            "scope_note": PLANNING_SCOPE_NOTE,
            "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
        }

    # Ensure power and C-rate/duration floors are satisfied consistently
    req_charge_kw = max(required_charge_kw, 1.0 if required_usable_kwh > 0 else 0.0)
    req_discharge_kw = max(required_discharge_kw, 1.0 if required_usable_kwh > 0 else 0.0)

    req_available_kwh = required_usable_kwh / usable_window_fraction
    req_nominal_from_energy = req_available_kwh / objective.soh
    req_nominal_from_c_charge = req_charge_kw / (objective.max_c_rate_charge * objective.soh)
    req_nominal_from_c_discharge = req_discharge_kw / (objective.max_c_rate_discharge * objective.soh)
    req_nominal_from_duration = (max(req_charge_kw, req_discharge_kw) * objective.min_duration_hours) / (usable_window_fraction * objective.soh)

    nominal_energy_kwh = max(req_nominal_from_energy, req_nominal_from_c_charge, req_nominal_from_c_discharge, req_nominal_from_duration)
    available_energy_kwh = nominal_energy_kwh * objective.soh
    usable_energy_kwh = available_energy_kwh * usable_window_fraction
    usable_after_reserve_kwh = max(0.0, usable_energy_kwh - objective.reserve_kwh)

    eff_min_soc = objective.min_soc + (objective.reserve_kwh / available_energy_kwh)
    if eff_min_soc >= objective.max_soc - 1e-6:
        eff_min_soc = max(objective.min_soc, objective.max_soc - 1e-4)
    eff_init_soc = min(objective.max_soc, max(eff_min_soc, objective.initial_soc))

    spec = BatterySpec(
        nominal_energy_kwh=nominal_energy_kwh,
        max_charge_kw=req_charge_kw,
        max_discharge_kw=req_discharge_kw,
        charge_efficiency=objective.charge_efficiency,
        discharge_efficiency=objective.discharge_efficiency,
        soh=objective.soh,
        min_soc=objective.min_soc,
        max_soc=objective.max_soc,
    )
    e_init = stored_energy_at_soc(spec, eff_init_soc)

    # Independent verification through AC dispatch & simulate ledger
    baseline = simulate(profiles, grid_limits=limits)
    diagnostics: list[str] = []
    if limits.max_import_kw is not None and objective.peak_demand_target_kw is not None:
        if limits.max_import_kw < objective.peak_demand_target_kw:
            diagnostics.append(
                f"Grid import cap ({limits.max_import_kw:.2f} kW) is tighter than peak target ({objective.peak_demand_target_kw:.2f} kW)."
            )
    if not baseline.feasible:
        diagnostics.append(
            f"No-battery baseline already violates grid limits ({baseline.totals.unserved_load_kwh:.2f} kWh unserved load)."
        )

    dispatch_spec = BatterySpec(
        nominal_energy_kwh=nominal_energy_kwh,
        max_charge_kw=req_charge_kw,
        max_discharge_kw=req_discharge_kw,
        charge_efficiency=objective.charge_efficiency,
        discharge_efficiency=objective.discharge_efficiency,
        soh=objective.soh,
        min_soc=eff_min_soc,
        max_soc=objective.max_soc,
    )
    case = OperatingScenario(
        name="planning_sizing",
        profiles=profiles,
        grid_limits=limits,
        battery=dispatch_spec,
        initial_energy_kwh=stored_energy_at_soc(dispatch_spec, eff_init_soc),
    )
    _, _, runs = dispatch(case, eff_tariff, eff_init_soc, strategies=(STRATEGIES[1], STRATEGIES[0]))
    selected_run = runs.get(STRATEGIES[1]) if runs.get(STRATEGIES[1], {}).get("replay") else runs.get(STRATEGIES[0], {})

    if selected_run and selected_run.get("replay") is not None:
        replay: SimulationResult = selected_run["replay"]
        # Re-verify under unreserved physical BatterySpec so balance uses physical SOH/SOC bounds.
        powers = tuple(iv.battery_power_kw for iv in replay.intervals)
        verified = simulate(profiles, battery=spec, initial_energy_kwh=e_init, battery_power_kw=powers, grid_limits=limits)
        perf = analyze(verified)
        scheduled_peak = perf.horizon.grid_peak_demand_kw
        scheduled_feasible = verified.feasible
        unserved_load = verified.totals.unserved_load_kwh
        curtailed_solar = verified.totals.curtailed_solar_kwh
        violation_msgs = [
            f"{v.start.isoformat()}: unserved={v.unserved_load_kwh:.2f}, chg_shortfall={v.unserved_battery_charge_kwh:.2f}, surplus={v.unallocated_surplus_kwh:.2f}"
            for v in verified.violations
        ]
        # Verify whether peak target was met cleanly
        target_ok = scheduled_feasible
        if objective.peak_demand_target_kw is not None and scheduled_peak > objective.peak_demand_target_kw + 1e-4:
            target_ok = False
            diagnostics.append(
                f"Peak import ({scheduled_peak:.2f} kW) still exceeds target ({objective.peak_demand_target_kw:.2f} kW) "
                "because terminal SOC parity or grid recharge cap limits deeper sustained discharge."
            )
    else:
        verified = simulate(profiles, battery=spec, initial_energy_kwh=e_init, battery_power_kw=tuple(0.0 for _ in range(n)), grid_limits=limits)
        perf = analyze(verified)
        scheduled_peak = perf.horizon.grid_peak_demand_kw
        scheduled_feasible = False
        unserved_load = verified.totals.unserved_load_kwh
        curtailed_solar = verified.totals.curtailed_solar_kwh
        violation_msgs = [selected_run.get("status", "Dispatch infeasible under reserve & grid constraints")]
        target_ok = False
        diagnostics.append(violation_msgs[0])

    sizing_status = "feasible_verified" if (scheduled_feasible and target_ok) else "infeasible_or_target_missed"
    base_perf = analyze(baseline)
    return {
        "recommended": True,
        "sizing_status": sizing_status,
        "nominal_energy_kwh": round(nominal_energy_kwh, 3),
        "available_energy_kwh": round(available_energy_kwh, 3),
        "usable_energy_kwh": round(usable_energy_kwh, 3),
        "usable_after_reserve_kwh": round(usable_after_reserve_kwh, 3),
        "reserve_kwh": round(objective.reserve_kwh, 3),
        "charge_power_kw": round(req_charge_kw, 3),
        "discharge_power_kw": round(req_discharge_kw, 3),
        "effective_duration_h": round(usable_energy_kwh / max(req_discharge_kw, 1e-9), 3),
        "c_rate_charge": round(req_charge_kw / available_energy_kwh, 3),
        "c_rate_discharge": round(req_discharge_kw / available_energy_kwh, 3),
        "governing_constraint": max(
            [
                ("Peak Shaving Energy", req_nominal_from_energy if peak_shave_usable_kwh == max(peak_shave_usable_kwh, backup_usable_kwh, solar_usable_kwh) else 0.0),
                ("Backup Autonomy", req_nominal_from_energy if backup_usable_kwh == max(peak_shave_usable_kwh, backup_usable_kwh, solar_usable_kwh) else 0.0),
                ("Solar Surplus Capture", req_nominal_from_energy if solar_usable_kwh == max(peak_shave_usable_kwh, backup_usable_kwh, solar_usable_kwh) else 0.0),
                ("Charge C-Rate Limit", req_nominal_from_c_charge),
                ("Discharge C-Rate Limit", req_nominal_from_c_discharge),
                ("Min Duration Floor", req_nominal_from_duration),
            ],
            key=lambda kv: kv[1],
        )[0],
        "components": {
            "peak_shave_usable_kwh": round(peak_shave_usable_kwh, 3),
            "peak_shave_power_kw": round(peak_shave_power_kw, 3),
            "backup_usable_kwh": round(backup_usable_kwh, 3),
            "backup_power_kw": round(backup_power_kw, 3),
            "solar_capture_usable_kwh": round(solar_usable_kwh, 3),
            "solar_charge_kw": round(solar_charge_kw, 3),
            "reserve_kwh": round(objective.reserve_kwh, 3),
            "critical_load_kw": round(critical_kw, 3),
            "critical_load_assumed_mean": assumed_mean_critical,
            "site_peak_load_kw": round(max_load, 3),
            "site_mean_load_kw": round(mean_load, 3),
            "site_max_net_load_kw": round(max_net_load, 3),
            "total_solar_surplus_kwh": round(total_surplus_kwh, 3),
        },
        "ledger_verification": {
            "baseline_feasible": baseline.feasible,
            "scheduled_feasible": scheduled_feasible,
            "target_achieved": target_ok,
            "baseline_peak_kw": round(base_perf.horizon.grid_peak_demand_kw, 3),
            "scheduled_peak_kw": round(scheduled_peak, 3),
            "peak_reduction_kw": round(base_perf.horizon.grid_peak_demand_kw - scheduled_peak, 3),
            "baseline_import_kwh": round(baseline.totals.grid_import_kwh, 3),
            "scheduled_import_kwh": round(verified.totals.grid_import_kwh, 3),
            "unserved_load_kwh": round(unserved_load, 4),
            "curtailed_solar_kwh": round(curtailed_solar, 4),
            "balance_residual_kwh": round(verified.totals.balance_residual_kwh, 12),
            "violations": violation_msgs,
        },
        "infeasibility_diagnostics": diagnostics,
        "scope_note": PLANNING_SCOPE_NOTE,
        "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
    }


def compute_cashflow_metrics(
    capex: float,
    yearly_net_savings: Sequence[float],
    yearly_om: Sequence[float],
    yearly_replacement: Sequence[float],
    yearly_residual: Sequence[float],
    yearly_discharged_kwh: Sequence[float],
    yearly_charging_cost: Sequence[float],
    discount_rate: float,
) -> dict[str, Any]:
    """Exact discrete discounted cash-flow metrics: NPV, IRR (root-verified), simple/discounted payback, LCOS, CRF."""
    _check_nonnegative("CAPEX", capex)
    horizon = len(yearly_net_savings)
    if horizon == 0:
        raise ValueError("Yearly cash-flow series cannot be empty.")
    for seq in (yearly_om, yearly_replacement, yearly_residual, yearly_discharged_kwh, yearly_charging_cost):
        if len(seq) != horizon:
            raise ValueError("All annual series must share the same horizon length.")
    _require_finite("Discount rate", discount_rate)
    if discount_rate <= -0.95:
        raise ValueError("Discount rate must exceed -95%.")

    cfs: list[float] = [-float(capex)]
    rows: list[dict[str, float]] = [
        {
            "year": 0,
            "net_bill_savings": 0.0,
            "om_cost": 0.0,
            "replacement_cost": 0.0,
            "residual_value": 0.0,
            "net_cashflow": -float(capex),
            "discounted_cashflow": -float(capex),
            "cumulative_cashflow": -float(capex),
            "cumulative_discounted_cashflow": -float(capex),
        }
    ]
    cum = -float(capex)
    cum_disc = -float(capex)
    npv_cost_stream = float(capex)
    npv_discharged = 0.0
    npv_storage_cost = float(capex)

    for idx in range(horizon):
        yr = idx + 1
        df = 1.0 / ((1.0 + discount_rate) ** yr)
        sav = float(yearly_net_savings[idx])
        om = float(yearly_om[idx])
        rep = float(yearly_replacement[idx])
        res = float(yearly_residual[idx])
        dis = float(yearly_discharged_kwh[idx])
        chg = float(yearly_charging_cost[idx])
        net_cf = sav - om - rep + res
        disc_cf = net_cf * df
        cum += net_cf
        cum_disc += disc_cf
        cfs.append(net_cf)
        npv_cost_stream += (om + rep - res) * df
        npv_storage_cost += (om + rep + chg - res) * df
        npv_discharged += dis * df
        rows.append(
            {
                "year": yr,
                "net_bill_savings": round(sav, 2),
                "om_cost": round(om, 2),
                "replacement_cost": round(rep, 2),
                "residual_value": round(res, 2),
                "net_cashflow": round(net_cf, 2),
                "discounted_cashflow": round(disc_cf, 2),
                "cumulative_cashflow": round(cum, 2),
                "cumulative_discounted_cashflow": round(cum_disc, 2),
            }
        )

    npv = sum(c / ((1.0 + discount_rate) ** t) for t, c in enumerate(cfs))

    # Root-count safeguarded IRR across [-0.90, 5.0]
    def _npv_at(r: float) -> float:
        return sum(c / ((1.0 + r) ** t) for t, c in enumerate(cfs))

    grid = [-0.90 + (5.90 * k / 240.0) for k in range(241)]
    vals = [_npv_at(g) for g in grid]
    brackets: list[tuple[float, float]] = []
    for k in range(len(grid) - 1):
        v1, v2 = vals[k], vals[k + 1]
        if v1 == 0.0:
            brackets.append((grid[k], grid[k]))
        elif (v1 < 0.0 < v2) or (v1 > 0.0 > v2):
            brackets.append((grid[k], grid[k + 1]))

    cf_signs = [1 if c > 1e-9 else (-1 if c < -1e-9 else 0) for c in cfs if abs(c) > 1e-9]
    cf_sign_changes = sum(1 for a, b in zip(cf_signs, cf_signs[1:]) if a != b)

    irr: Optional[float] = None
    irr_status = "unavailable_no_break_even"
    if capex == 0.0 and all(c >= -1e-9 for c in cfs):
        irr = None
        irr_status = "not_applicable_zero_capex"
    elif cf_sign_changes == 0 or len(brackets) == 0:
        irr = None
        irr_status = "unavailable_no_sign_change"
    elif len(brackets) > 1:
        irr = None
        irr_status = "non_unique_multiple_roots"
    else:
        a, b = brackets[0]
        if a == b:
            irr = a
        else:
            irr = float(brentq(_npv_at, a, b, xtol=1e-9, maxiter=200))
        irr_status = "unique_multiple_year_warn" if cf_sign_changes > 1 else "unique_real_irr"

    def _payback(col: str) -> tuple[Optional[float], str]:
        if capex == 0.0:
            return 0.0, "immediate_zero_capex"
        prev = rows[0][col]
        for row in rows[1:]:
            curr = row[col]
            if curr >= 0.0 and prev < 0.0 and (curr - prev) > 1e-9:
                frac = -prev / (curr - prev)
                # Confirm it does not dip permanently below 0 afterward; if it does, report unrecovered.
                if rows[-1][col] >= -1e-6:
                    return round((row["year"] - 1) + frac, 3), "achieved"
            prev = curr
        return None, "never_achieves_payback"

    simple_pb, simple_pb_status = _payback("cumulative_cashflow")
    disc_pb, disc_pb_status = _payback("cumulative_discounted_cashflow")

    if npv_discharged > 1e-6:
        lcos: Optional[float] = npv_storage_cost / npv_discharged
        lcos_status = "computed"
    else:
        lcos = None
        lcos_status = "unavailable_zero_discharge"

    crf = (
        (discount_rate * ((1.0 + discount_rate) ** horizon)) / (((1.0 + discount_rate) ** horizon) - 1.0)
        if abs(discount_rate) > 1e-9
        else (1.0 / horizon)
    )
    annualized_cost = npv_cost_stream * crf

    return {
        "capex": round(float(capex), 2),
        "npv": round(npv, 2),
        "irr_fraction": None if irr is None else round(irr, 6),
        "irr_pct": None if irr is None else round(irr * 100.0, 3),
        "irr_status": irr_status,
        "simple_payback_years": simple_pb,
        "simple_payback_status": simple_pb_status,
        "discounted_payback_years": disc_pb,
        "discounted_payback_status": disc_pb_status,
        "lcos_per_kwh": None if lcos is None else round(lcos, 4),
        "lcos_status": lcos_status,
        "crf": round(crf, 6),
        "annualized_capex_om_cost": round(annualized_cost, 2),
        "cashflows": rows,
    }


def evaluate_lifecycle(
    baseline_replay: SimulationResult,
    candidate_replay: SimulationResult,
    tariff: Tariff,
    battery: Optional[BatterySpec],
    solar_kwp: float,
    assumptions: LifecycleAssumptions,
) -> dict[str, Any]:
    """Annualize verified ledger settlement and compute full INR lifecycle techno-economics."""
    if not baseline_replay.feasible or not candidate_replay.feasible:
        raise ValueError("Lifecycle financial evaluation requires both feasible baseline and candidate ledgers.")
    if tariff.currency != assumptions.currency:
        raise ValueError(f"Tariff currency ({tariff.currency}) does not match assumptions currency ({assumptions.currency}).")
    _check_nonnegative("Solar capacity (kWp)", solar_kwp)

    n = len(candidate_replay.intervals)
    dt_h = candidate_replay.intervals[0].duration_h
    window_hours = n * dt_h
    if assumptions.require_min_window_hours > 0 and window_hours + 1e-9 < assumptions.require_min_window_hours:
        raise ValueError(
            f"Study window ({window_hours:.2f} h) is shorter than minimum required extrapolation window "
            f"({assumptions.require_min_window_hours:.2f} h)."
        )

    base_s = settle(baseline_replay, tariff)
    cand_s = settle(candidate_replay, tariff)
    energy_scale = HOURS_PER_YEAR / window_hours
    # Annualize energy cleanly across 8760 hours, while pricing monthly peak demand over 12 billing months
    # when window is sub-monthly so a 4-hour clip does not charge demand rate 2,190 times per year.
    demand_mult = assumptions.demand_months_per_year if window_hours < 720.0 else energy_scale

    base_annual_bill = (base_s["import_cost"] - base_s["export_credit"]) * energy_scale + base_s["demand_cost"] * demand_mult
    cand_annual_bill = (cand_s["import_cost"] - cand_s["export_credit"]) * energy_scale + cand_s["demand_cost"] * demand_mult
    yr1_net_savings = base_annual_bill - cand_annual_bill

    e_nom = battery.nominal_energy_kwh if battery else 0.0
    p_rating = max(battery.max_charge_kw, battery.max_discharge_kw) if battery else 0.0
    has_asset = (e_nom > 1e-9) or (solar_kwp > 1e-9)

    batt_capex = e_nom * assumptions.battery_capex_per_kwh
    pcs_capex = p_rating * assumptions.pcs_capex_per_kw
    solar_capex = solar_kwp * assumptions.solar_capex_per_kwp
    bos_capex = assumptions.fixed_bos_capex if has_asset else 0.0
    total_capex = batt_capex + pcs_capex + solar_capex + bos_capex

    annual_om_base = (p_rating + solar_kwp) * assumptions.annual_om_per_kw_yr + total_capex * assumptions.annual_om_fraction_of_capex
    ac_discharge_kwh = sum(iv.battery.grid_export_kwh for iv in candidate_replay.intervals if iv.battery)
    ac_charge_kwh = sum(iv.battery.grid_import_kwh for iv in candidate_replay.intervals if iv.battery)
    yr1_discharged_kwh = ac_discharge_kwh * energy_scale
    avg_import_rate = sum(tariff.buy) / len(tariff.buy)
    yr1_charging_cost = ac_charge_kwh * avg_import_rate * energy_scale

    h_yrs = int(assumptions.analysis_horizon_years)
    yearly_savings: list[float] = []
    yearly_om: list[float] = []
    yearly_rep: list[float] = []
    yearly_res: list[float] = []
    yearly_dis: list[float] = []
    yearly_chg: list[float] = []

    aging = analyze_degradation(candidate_replay, LinearAgingModel(), temperature_c=25.0) if battery else None
    yr1_wear_cost = (
        aging.history[-1].cumulative.capacity_loss_kwh * assumptions.battery_capex_per_kwh * energy_scale
        if aging
        else 0.0
    )

    for yr in range(1, h_yrs + 1):
        esc = (1.0 + assumptions.tariff_escalation_rate) ** (yr - 1)
        sav = yr1_net_savings * esc
        if assumptions.include_degradation_wear_in_cashflow:
            sav -= yr1_wear_cost
        yearly_savings.append(sav)
        yearly_om.append(annual_om_base)
        rep = (batt_capex * assumptions.replacement_cost_fraction) if (battery and assumptions.replacement_year == yr) else 0.0
        yearly_rep.append(rep)
        res = (total_capex * assumptions.residual_value_fraction) if (yr == h_yrs and has_asset) else 0.0
        yearly_res.append(res)
        yearly_dis.append(yr1_discharged_kwh)
        yearly_chg.append(yr1_charging_cost * esc)

    cf_metrics = compute_cashflow_metrics(
        total_capex,
        yearly_savings,
        yearly_om,
        yearly_rep,
        yearly_res,
        yearly_dis,
        yearly_chg,
        assumptions.discount_rate,
    )

    # Total annualized cost of owning & operating this architecture (utility bill + annualized investment - annualized residual)
    df_sum_bill = sum((cand_annual_bill * ((1.0 + assumptions.tariff_escalation_rate) ** (y - 1))) / ((1.0 + assumptions.discount_rate) ** y) for y in range(1, h_yrs + 1))
    total_npv_system_cost = total_capex + sum((yearly_om[y - 1] + yearly_rep[y - 1] - yearly_res[y - 1]) / ((1.0 + assumptions.discount_rate) ** y) for y in range(1, h_yrs + 1)) + df_sum_bill
    annualized_total_system_cost = total_npv_system_cost * cf_metrics["crf"]

    return {
        **cf_metrics,
        "currency": assumptions.currency,
        "window_hours": round(window_hours, 3),
        "energy_annualization_factor": round(energy_scale, 3),
        "demand_annualization_months": round(demand_mult, 3),
        "annualization_disclosure": (
            f"Operating energy metrics linearized from {window_hours:.2f}h window (x{energy_scale:.2f}); "
            f"demand charges settled across {demand_mult:.2f} billing windows/yr. Representative scaling only, not 8760h chronological dispatch."
        ),
        "wear_accounting_mode": (
            "operational_wear_only"
            if assumptions.include_degradation_wear_in_cashflow
            else "discrete_replacement_capex"
        ),
        "modeled_annual_wear_diagnostic": round(yr1_wear_cost, 2),
        "capex_breakdown": {
            "battery": round(batt_capex, 2),
            "pcs": round(pcs_capex, 2),
            "solar": round(solar_capex, 2),
            "bos": round(bos_capex, 2),
            "total": round(total_capex, 2),
        },
        "annual_baseline_utility_bill": round(base_annual_bill, 2),
        "annual_candidate_utility_bill": round(cand_annual_bill, 2),
        "year1_gross_utility_savings": round(yr1_net_savings, 2),
        "year1_om_cost": round(annual_om_base, 2),
        "annual_discharged_kwh": round(yr1_discharged_kwh, 2),
        "annualized_total_system_cost": round(annualized_total_system_cost, 2),
        "npv_formatted": money(cf_metrics["npv"], assumptions.currency, compact=True),
        "capex_formatted": money(total_capex, assumptions.currency, compact=True),
    }


def _build_solar_series(profiles: EnergyProfiles, solar_scale: float, solar_kwp: float) -> tuple[tuple[float, ...], float, str]:
    """Derive solar trajectory cleanly while preserving provenance between measured and synthetic PV."""
    _check_nonnegative("Solar scale factor", solar_scale)
    _check_nonnegative("Solar PV rating (kWp)", solar_kwp)
    has_measured = any(v > 1e-9 for v in profiles.solar_kw)
    if has_measured:
        if solar_scale == 0.0:
            return tuple(0.0 for _ in profiles.solar_kw), 0.0, "no_solar"
        scaled = tuple(v * solar_scale for v in profiles.solar_kw)
        eff_kwp = solar_kwp if solar_kwp > 0 else max(scaled)
        label = "measured_or_user_solar" if abs(solar_scale - 1.0) <= 1e-9 else "scaled_user_solar_profile"
        return scaled, eff_kwp, label
    if solar_kwp <= 1e-9 or solar_scale <= 1e-9:
        return tuple(0.0 for _ in profiles.solar_kw), 0.0, "no_solar"
    # Parametric clear-sky daytime bell (6:00-18:00 UTC) flagged explicitly as synthetic PV estimate
    import math
    series = []
    for ts in profiles.timestamps:
        hr = ts.hour + ts.minute / 60.0
        if 6.0 <= hr <= 18.0:
            series.append(round(solar_kwp * solar_scale * 0.85 * math.sin(math.pi * (hr - 6.0) / 12.0), 4))
        else:
            series.append(0.0)
    return tuple(series), solar_kwp * solar_scale, "synthetic_pv_estimate"


def _run_arch_case(
    name: str,
    prof: EnergyProfiles,
    battery: Optional[BatterySpec],
    initial_soc: float,
    terminal_soc: float,
    limits: GridLimits,
    tariff: Tariff,
    assumptions: LifecycleAssumptions,
    baseline_ref: SimulationResult,
    solar_kwp: float,
    solar_provenance: str,
    temperature_c: float,
) -> dict[str, Any]:
    """Dispatch + AC verify + lifecycle evaluate one architecture configuration."""
    aging_model = LinearAgingModel()
    if battery is None:
        rep = simulate(prof, grid_limits=limits)
        if not rep.feasible:
            return {
                "configuration": name,
                "feasible": False,
                "status": f"Infeasible under grid constraints ({rep.totals.unserved_load_kwh:.2f} kWh unserved)",
                "solar_kwp": round(solar_kwp, 3),
                "solar_provenance": solar_provenance,
                "battery_kwh": 0.0,
                "battery_kw": 0.0,
                "violations": [
                    f"{v.start.isoformat()}: unserved={v.unserved_load_kwh:.2f}, chg_shortfall={v.unserved_battery_charge_kwh:.2f}, surplus={v.unallocated_surplus_kwh:.2f}"
                    for v in rep.violations
                ],
            }
        perf = analyze(rep)
        lc = evaluate_lifecycle(baseline_ref, rep, tariff, None, solar_kwp, assumptions)
        return {
            "configuration": name,
            "feasible": True,
            "status": "Baseline verified (AC ledger)" if name == "Grid only" else "Solar verified (AC ledger)",
            "solar_kwp": round(solar_kwp, 3),
            "solar_provenance": solar_provenance,
            "battery_kwh": 0.0,
            "battery_kw": 0.0,
            "grid_import_kwh": round(rep.totals.grid_import_kwh, 3),
            "grid_export_kwh": round(rep.totals.grid_export_kwh, 3),
            "curtailed_solar_kwh": round(rep.totals.curtailed_solar_kwh, 3),
            "self_consumption_rate": round(rep.totals.renewable_utilization, 4) if rep.totals.solar_kwh > 0 else None,
            "peak_import_kw": round(perf.horizon.grid_peak_demand_kw, 3),
            "equivalent_full_cycles": 0.0,
            "conversion_loss_kwh": 0.0,
            "balance_residual_kwh": round(rep.totals.balance_residual_kwh, 12),
            "lifecycle": lc,
        }

    e_init = stored_energy_at_soc(battery, initial_soc)
    case = OperatingScenario(
        name=name,
        profiles=prof,
        grid_limits=limits,
        battery=battery,
        initial_energy_kwh=e_init,
    )
    _, _, runs = dispatch(case, tariff, terminal_soc, strategies=(STRATEGIES[2], STRATEGIES[1], STRATEGIES[0]), model=aging_model, temperature_c=temperature_c)
    chosen_name = None
    chosen = None
    for strat in (STRATEGIES[2], STRATEGIES[1], STRATEGIES[0]):
        if runs.get(strat, {}).get("replay") is not None:
            chosen_name = strat
            chosen = runs[strat]
            break
    if chosen is None:
        err = runs.get(STRATEGIES[2], {}).get("status") or runs.get(STRATEGIES[0], {}).get("status") or "Infeasible dispatch"
        return {
            "configuration": name,
            "feasible": False,
            "status": str(err),
            "solar_kwp": round(solar_kwp, 3),
            "solar_provenance": solar_provenance,
            "battery_kwh": round(battery.nominal_energy_kwh, 3),
            "battery_kw": round(max(battery.max_charge_kw, battery.max_discharge_kw), 3),
            "violations": [str(err)],
        }

    rep: SimulationResult = chosen["replay"]
    perf = analyze(rep)
    aging_pt = chosen["aging"].history[-1].cumulative
    lc = evaluate_lifecycle(baseline_ref, rep, tariff, battery, solar_kwp, assumptions)
    return {
        "configuration": name,
        "feasible": True,
        "dispatch_strategy": chosen_name,
        "status": str(chosen["status"]),
        "solar_kwp": round(solar_kwp, 3),
        "solar_provenance": solar_provenance,
        "battery_kwh": round(battery.nominal_energy_kwh, 3),
        "battery_kw": round(max(battery.max_charge_kw, battery.max_discharge_kw), 3),
        "grid_import_kwh": round(rep.totals.grid_import_kwh, 3),
        "grid_export_kwh": round(rep.totals.grid_export_kwh, 3),
        "curtailed_solar_kwh": round(rep.totals.curtailed_solar_kwh, 3),
        "self_consumption_rate": round(rep.totals.renewable_utilization, 4) if rep.totals.solar_kwh > 0 else None,
        "peak_import_kw": round(perf.horizon.grid_peak_demand_kw, 3),
        "equivalent_full_cycles": round(aging_pt.equivalent_full_cycles, 5),
        "conversion_loss_kwh": round(rep.totals.battery_loss_kwh, 4),
        "balance_residual_kwh": round(rep.totals.balance_residual_kwh, 12),
        "lifecycle": lc,
    }


def compare_configurations(
    profiles: EnergyProfiles,
    battery: BatterySpec,
    initial_soc: float,
    grid_limits: GridLimits,
    tariff: Tariff,
    assumptions: LifecycleAssumptions,
    *,
    solar_kwp: float = 0.0,
    solar_scale: float = 1.0,
    terminal_soc: Optional[float] = None,
    temperature_c: float = 25.0,
) -> dict[str, Any]:
    """Compare Grid only, Solar only, Battery only, and Solar + Battery on identical site load & limits."""
    t0 = perf_counter()
    t_soc = initial_soc if terminal_soc is None else terminal_soc
    if not (battery.min_soc <= t_soc <= battery.max_soc):
        raise ValueError("Terminal SOC must lie within battery [min_soc, max_soc].")

    grid_only_prof = EnergyProfiles(profiles.timestamps, profiles.interval, profiles.load_kw, tuple(0.0 for _ in profiles.solar_kw))
    baseline_ref = simulate(grid_only_prof, grid_limits=grid_limits)
    if not baseline_ref.feasible:
        raise ValueError(
            f"Grid-only reference baseline cannot serve site load under grid limits ({baseline_ref.totals.unserved_load_kwh:.2f} kWh unserved)."
        )

    pv_series, eff_kwp, solar_prov = _build_solar_series(profiles, solar_scale, solar_kwp)
    solar_prof = EnergyProfiles(profiles.timestamps, profiles.interval, profiles.load_kw, pv_series)

    configs = [
        _run_arch_case("Grid only", grid_only_prof, None, initial_soc, t_soc, grid_limits, tariff, assumptions, baseline_ref, 0.0, "no_solar", temperature_c),
        _run_arch_case("Solar only", solar_prof, None, initial_soc, t_soc, grid_limits, tariff, assumptions, baseline_ref, eff_kwp, solar_prov, temperature_c),
        _run_arch_case("Battery only", grid_only_prof, battery, initial_soc, t_soc, grid_limits, tariff, assumptions, baseline_ref, 0.0, "no_solar", temperature_c),
        _run_arch_case("Solar + Battery", solar_prof, battery, initial_soc, t_soc, grid_limits, tariff, assumptions, baseline_ref, eff_kwp, solar_prov, temperature_c),
    ]

    feasible_configs = [c for c in configs if c.get("feasible")]
    best_by_npv = max(feasible_configs, key=lambda c: c["lifecycle"]["npv"]) if feasible_configs else None
    best_by_cost = min(feasible_configs, key=lambda c: c["lifecycle"]["annualized_total_system_cost"]) if feasible_configs else None

    solar_only_c = next((c for c in configs if c["configuration"] == "Solar only" and c["feasible"]), None)
    solar_batt_c = next((c for c in configs if c["configuration"] == "Solar + Battery" and c["feasible"]), None)
    batt_only_c = next((c for c in configs if c["configuration"] == "Battery only" and c["feasible"]), None)

    marginal_batt_npv = None
    verdict = "Evaluated feasible architectures on identical AC meter limits."
    if solar_only_c and solar_batt_c:
        marginal_batt_npv = round(solar_batt_c["lifecycle"]["npv"] - solar_only_c["lifecycle"]["npv"], 2)
        if marginal_batt_npv < 0:
            verdict = (
                f"Solar only outperforms Solar + Battery by {money(-marginal_batt_npv, assumptions.currency, compact=True)} NPV "
                "under current CAPEX/tariff rates; storage improves peak/import reduction but does not pay back standalone incremental CAPEX."
            )
        else:
            verdict = f"Solar + Battery adds {money(marginal_batt_npv, assumptions.currency, compact=True)} marginal NPV over Solar only."
    elif batt_only_c and batt_only_c["lifecycle"]["npv"] < 0:
        verdict = "Grid only outperforms Battery only in NPV under current battery CAPEX and tariff arbitrage spread."

    return {
        "currency": assumptions.currency,
        "solar_provenance": solar_prov,
        "effective_solar_kwp": round(eff_kwp, 3),
        "configurations": configs,
        "recommended_by_npv": best_by_npv["configuration"] if best_by_npv else None,
        "lowest_annualized_cost_config": best_by_cost["configuration"] if best_by_cost else None,
        "marginal_battery_npv_over_solar": marginal_batt_npv,
        "battery_economic_verdict": verdict,
        "scope_note": PLANNING_SCOPE_NOTE,
        "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
    }


def _dominates(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    """True if minimization vector a is <= b on every objective and < b on at least one."""
    return all(x <= y + 1e-9 for x, y in zip(a, b)) and any(x < y - 1e-9 for x, y in zip(a, b))


def optimize_capacity_pareto(
    profiles: EnergyProfiles,
    grid_limits: GridLimits,
    tariff: Tariff,
    assumptions: LifecycleAssumptions,
    *,
    candidate_energy_kwh: Sequence[float],
    candidate_power_kw: Optional[Sequence[float]] = None,
    candidate_solar_scales: Sequence[float] = (1.0,),
    base_solar_kwp: float = 0.0,
    soh: float = 0.80,
    min_soc: float = 0.10,
    max_soc: float = 0.90,
    initial_soc: float = 0.50,
    charge_efficiency: float = 0.90,
    discharge_efficiency: float = 0.85,
    temperature_c: float = 25.0,
    max_candidates: int = 36,
) -> dict[str, Any]:
    """Bounded verified grid search producing a 4-objective Pareto frontier over AC dispatch ledgers."""
    t0 = perf_counter()
    if not candidate_energy_kwh:
        raise ValueError("Provide at least one candidate nominal battery capacity (kWh).")
    energies = sorted({round(float(e), 4) for e in candidate_energy_kwh})
    if any(e < 0 or not isfinite(e) for e in energies):
        raise ValueError("Candidate energies must be finite and nonnegative.")
    scales = sorted({round(float(s), 4) for s in candidate_solar_scales})
    if any(s < 0 or not isfinite(s) for s in scales):
        raise ValueError("Candidate solar scale factors must be finite and nonnegative.")

    powers = [round(float(p), 4) for p in candidate_power_kw] if candidate_power_kw else None
    if powers is not None and any(p <= 0 or not isfinite(p) for p in powers):
        raise ValueError("Explicit candidate power levels must be finite and strictly positive.")

    # Count total candidate combinations cleanly
    total_combos = sum(len(powers) if (e > 0 and powers) else 1 for e in energies) * len(scales)
    if total_combos > max_candidates:
        raise ValueError(
            f"Candidate search grid ({total_combos}) exceeds CPU budget max_candidates={max_candidates}. Narrow grid points."
        )

    grid_only_prof = EnergyProfiles(profiles.timestamps, profiles.interval, profiles.load_kw, tuple(0.0 for _ in profiles.solar_kw))
    baseline_ref = simulate(grid_only_prof, grid_limits=grid_limits)
    if not baseline_ref.feasible:
        raise ValueError("No-battery zero-solar baseline is infeasible under grid limits.")

    records: list[dict[str, Any]] = []
    cid = 0
    for sc in scales:
        pv_series, eff_kwp, solar_prov = _build_solar_series(profiles, sc, base_solar_kwp)
        prof = EnergyProfiles(profiles.timestamps, profiles.interval, profiles.load_kw, pv_series)
        for e_nom in energies:
            if e_nom <= 1e-9:
                cid += 1
                res = _run_arch_case(
                    f"C{cid:02d} (No BESS, PV {sc:.2f}x)",
                    prof, None, initial_soc, initial_soc, grid_limits, tariff, assumptions,
                    baseline_ref, eff_kwp, solar_prov, temperature_c,
                )
                res["candidate_id"] = f"C{cid:02d}"
                res["solar_scale"] = sc
                records.append(res)
            else:
                p_list = powers if powers is not None else [max(1.0, round(0.25 * e_nom, 3))]
                for p_kw in p_list:
                    cid += 1
                    spec = BatterySpec(
                        nominal_energy_kwh=e_nom,
                        max_charge_kw=p_kw,
                        max_discharge_kw=p_kw,
                        charge_efficiency=charge_efficiency,
                        discharge_efficiency=discharge_efficiency,
                        soh=soh,
                        min_soc=min_soc,
                        max_soc=max_soc,
                    )
                    res = _run_arch_case(
                        f"C{cid:02d} ({e_nom:g} kWh / {p_kw:g} kW, PV {sc:.2f}x)",
                        prof, spec, initial_soc, initial_soc, grid_limits, tariff, assumptions,
                        baseline_ref, eff_kwp, solar_prov, temperature_c,
                    )
                    res["candidate_id"] = f"C{cid:02d}"
                    res["solar_scale"] = sc
                    records.append(res)

    feasible = [r for r in records if r.get("feasible")]
    vecs = {
        r["candidate_id"]: (
            r["lifecycle"]["annualized_total_system_cost"],
            r["grid_import_kwh"],
            r["peak_import_kw"],
            r["equivalent_full_cycles"],
        )
        for r in feasible
    }

    pareto_front: list[dict[str, Any]] = []
    for r in records:
        if not r.get("feasible"):
            r["pareto_optimal"] = False
            r["dominated_by"] = []
            continue
        vid = r["candidate_id"]
        v = vecs[vid]
        dom_by = [oid for oid, ov in vecs.items() if oid != vid and _dominates(ov, v)]
        r["pareto_optimal"] = len(dom_by) == 0
        r["dominated_by"] = dom_by
        if r["pareto_optimal"]:
            pareto_front.append(r)

    pareto_front.sort(key=lambda x: x["lifecycle"]["annualized_total_system_cost"])
    best_cost = min(feasible, key=lambda x: x["lifecycle"]["annualized_total_system_cost"]) if feasible else None
    best_npv = max(feasible, key=lambda x: x["lifecycle"]["npv"]) if feasible else None

    return {
        "currency": assumptions.currency,
        "candidate_count": len(records),
        "feasible_count": len(feasible),
        "pareto_count": len(pareto_front),
        "candidates": records,
        "pareto_frontier": pareto_front,
        "best_annualized_cost_id": best_cost["candidate_id"] if best_cost else None,
        "best_npv_id": best_npv["candidate_id"] if best_npv else None,
        "optimality_disclaimer": (
            "Bounded grid/candidate Pareto evaluation on verified AC dispatch — exhaustive over tested discrete candidates, "
            "not a continuous global MINLP solver."
        ),
        "scope_note": PLANNING_SCOPE_NOTE,
        "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
    }


def run_sensitivity_analysis(
    profiles: EnergyProfiles,
    battery: BatterySpec,
    initial_soc: float,
    grid_limits: GridLimits,
    tariff: Tariff,
    base_assumptions: LifecycleAssumptions,
    *,
    solar_kwp: float = 0.0,
    solar_scale: float = 1.0,
    terminal_soc: Optional[float] = None,
    temperature_c: float = 25.0,
) -> dict[str, Any]:
    """Evaluate Base / Optimistic / Pessimistic scenarios plus one-at-a-time Tornado investment sensitivity."""
    t0 = perf_counter()
    t_soc = initial_soc if terminal_soc is None else terminal_soc
    pv_series, eff_kwp, solar_prov = _build_solar_series(profiles, solar_scale, solar_kwp)
    site_prof = EnergyProfiles(profiles.timestamps, profiles.interval, profiles.load_kw, pv_series)
    grid_only_prof = EnergyProfiles(profiles.timestamps, profiles.interval, profiles.load_kw, tuple(0.0 for _ in profiles.solar_kw))
    baseline_ref = simulate(grid_only_prof, grid_limits=grid_limits)
    if not baseline_ref.feasible:
        raise ValueError("Sensitivity reference baseline is infeasible under grid limits.")

    def _eval(prof_in: EnergyProfiles, batt_in: BatterySpec, tar_in: Tariff, ass_in: LifecycleAssumptions, s_kwp: float) -> dict[str, Any]:
        res = _run_arch_case("probe", prof_in, batt_in, initial_soc, t_soc, grid_limits, tar_in, ass_in, baseline_ref, s_kwp, solar_prov, temperature_c)
        if not res.get("feasible"):
            return {"feasible": False, "npv": None, "irr_pct": None, "lcos_per_kwh": None, "status": res.get("status")}
        lc = res["lifecycle"]
        return {
            "feasible": True,
            "npv": lc["npv"],
            "irr_pct": lc["irr_pct"],
            "lcos_per_kwh": lc["lcos_per_kwh"],
            "simple_payback_years": lc["simple_payback_years"],
            "annualized_total_system_cost": lc["annualized_total_system_cost"],
        }

    base_out = _eval(site_prof, battery, tariff, base_assumptions, eff_kwp)
    if not base_out["feasible"]:
        raise ValueError(f"Base configuration is infeasible: {base_out.get('status')}")

    opt_ass = replace(
        base_assumptions,
        battery_capex_per_kwh=base_assumptions.battery_capex_per_kwh * 0.80,
        discount_rate=max(0.02, base_assumptions.discount_rate - 0.02),
        analysis_horizon_years=min(30, base_assumptions.analysis_horizon_years + 2),
        tariff_escalation_rate=min(0.10, base_assumptions.tariff_escalation_rate + 0.015),
    )
    opt_tariff = Tariff(
        tuple(p * 1.15 for p in tariff.buy),
        tariff.sell * 1.15,
        tariff.demand * 1.15,
        tariff.replacement,
        tariff.currency,
    )
    opt_out = _eval(site_prof, battery, opt_tariff, opt_ass, eff_kwp)

    pess_rep_yr = min(base_assumptions.analysis_horizon_years, 7) if base_assumptions.replacement_year is not None else None
    pess_ass = replace(
        base_assumptions,
        battery_capex_per_kwh=base_assumptions.battery_capex_per_kwh * 1.25,
        discount_rate=min(0.30, base_assumptions.discount_rate + 0.03),
        replacement_year=pess_rep_yr,
    )
    pess_tariff = Tariff(
        tuple(max(tariff.sell * 0.85, p * 0.85) for p in tariff.buy),
        tariff.sell * 0.85,
        tariff.demand * 0.85,
        tariff.replacement,
        tariff.currency,
    )
    pess_out = _eval(site_prof, battery, pess_tariff, pess_ass, eff_kwp)

    base_npv = float(base_out["npv"])
    tornado_specs = [
        (
            "Battery CAPEX (+/-25%)",
            _eval(site_prof, battery, tariff, replace(base_assumptions, battery_capex_per_kwh=base_assumptions.battery_capex_per_kwh * 0.75), eff_kwp),
            _eval(site_prof, battery, tariff, replace(base_assumptions, battery_capex_per_kwh=base_assumptions.battery_capex_per_kwh * 1.25), eff_kwp),
            "-25% CAPEX",
            "+25% CAPEX",
        ),
        (
            "Electricity Tariff (+/-20%)",
            _eval(site_prof, battery, Tariff(tuple(p * 0.80 for p in tariff.buy), tariff.sell * 0.80, tariff.demand * 0.80, tariff.replacement, tariff.currency), base_assumptions, eff_kwp),
            _eval(site_prof, battery, Tariff(tuple(p * 1.20 for p in tariff.buy), tariff.sell * 1.20, tariff.demand * 1.20, tariff.replacement, tariff.currency), base_assumptions, eff_kwp),
            "-20% Tariff",
            "+20% Tariff",
        ),
        (
            "Discount Rate (+/-3 pp)",
            _eval(site_prof, battery, tariff, replace(base_assumptions, discount_rate=max(0.01, base_assumptions.discount_rate - 0.03)), eff_kwp),
            _eval(site_prof, battery, tariff, replace(base_assumptions, discount_rate=min(0.40, base_assumptions.discount_rate + 0.03)), eff_kwp),
            "-3 pp Discount",
            "+3 pp Discount",
        ),
        (
            "Project Horizon (+/-3 yrs)",
            _eval(
                site_prof,
                battery,
                tariff,
                replace(
                    base_assumptions,
                    analysis_horizon_years=max(3, base_assumptions.analysis_horizon_years - 3),
                    replacement_year=(
                        min(max(3, base_assumptions.analysis_horizon_years - 3), base_assumptions.replacement_year)
                        if base_assumptions.replacement_year is not None
                        else None
                    ),
                ),
                eff_kwp,
            ),
            _eval(site_prof, battery, tariff, replace(base_assumptions, analysis_horizon_years=min(35, base_assumptions.analysis_horizon_years + 3)), eff_kwp),
            "-3 Years",
            "+3 Years",
        ),
        (
            "Round-Trip Efficiency (+/-5 pp)",
            _eval(
                site_prof,
                BatterySpec(
                    battery.nominal_energy_kwh,
                    battery.max_charge_kw,
                    battery.max_discharge_kw,
                    max(0.60, battery.charge_efficiency - 0.025),
                    max(0.60, battery.discharge_efficiency - 0.025),
                    battery.soh,
                    battery.min_soc,
                    battery.max_soc,
                ),
                tariff,
                base_assumptions,
                eff_kwp,
            ),
            _eval(
                site_prof,
                BatterySpec(
                    battery.nominal_energy_kwh,
                    battery.max_charge_kw,
                    battery.max_discharge_kw,
                    min(1.0, battery.charge_efficiency + 0.025),
                    min(1.0, battery.discharge_efficiency + 0.025),
                    battery.soh,
                    battery.min_soc,
                    battery.max_soc,
                ),
                tariff,
                base_assumptions,
                eff_kwp,
            ),
            "-5 pp RTE",
            "+5 pp RTE",
        ),
        (
            "Solar Yield Uncertainty (+/-20%)",
            _eval(EnergyProfiles(site_prof.timestamps, site_prof.interval, site_prof.load_kw, tuple(s * 0.80 for s in site_prof.solar_kw)), battery, tariff, base_assumptions, eff_kwp),
            _eval(EnergyProfiles(site_prof.timestamps, site_prof.interval, site_prof.load_kw, tuple(s * 1.20 for s in site_prof.solar_kw)), battery, tariff, base_assumptions, eff_kwp),
            "-20% PV",
            "+20% PV",
        ),
    ]

    tornado: list[dict[str, Any]] = []
    for label, case_a, case_b, lab_a, lab_b in tornado_specs:
        npv_a = case_a["npv"] if case_a.get("feasible") else None
        npv_b = case_b["npv"] if case_b.get("feasible") else None
        low_npv = min(x for x in (npv_a, npv_b, base_npv) if x is not None)
        high_npv = max(x for x in (npv_a, npv_b, base_npv) if x is not None)
        tornado.append(
            {
                "driver": label,
                "case_a_label": lab_a,
                "case_a_npv": npv_a,
                "case_a_delta_npv": round(npv_a - base_npv, 2) if npv_a is not None else None,
                "case_b_label": lab_b,
                "case_b_npv": npv_b,
                "case_b_delta_npv": round(npv_b - base_npv, 2) if npv_b is not None else None,
                "low_npv": round(low_npv, 2),
                "high_npv": round(high_npv, 2),
                "swing_npv": round(high_npv - low_npv, 2),
            }
        )
    tornado.sort(key=lambda r: r["swing_npv"], reverse=True)

    return {
        "currency": base_assumptions.currency,
        "scenarios": {
            "Base": base_out,
            "Optimistic": opt_out,
            "Pessimistic": pess_out,
        },
        "tornado": tornado,
        "scope_note": PLANNING_SCOPE_NOTE,
        "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
    }
