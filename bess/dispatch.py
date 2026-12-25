"""Offline dispatch on a synthetic billing window. Positive AC power discharges."""
from dataclasses import dataclass
from math import inf, isclose

from .battery import _require_finite
from .degradation import LinearAgingModel, HOURS_PER_YEAR, analyze_degradation
from .simulation import simulate

STRATEGIES = ("S1 Rule-based", "S2 Electricity cost-optimal", "S3 Degradation-aware")
TOL = 1e-7


@dataclass(frozen=True)
class Tariff:
    buy: tuple[float, ...]
    sell: float = 0.04
    demand: float = 0.0
    replacement: float = 200.0
    currency: str = "USD"

    def __post_init__(self):
        if self.currency not in ("USD", "INR"):
            raise ValueError("Tariff currency must be USD or INR.")
        object.__setattr__(self, "buy", tuple(self.buy))
        for name, value in [("export rate", self.sell), ("window demand rate", self.demand),
                            ("replacement rate", self.replacement), *(("import rate", x) for x in self.buy)]:
            _require_finite(name, value)
            if value < 0:
                raise ValueError(f"{name} must be nonnegative")
        if not self.buy or min(self.buy) < self.sell:
            raise ValueError("Each import rate must cover the export rate.")


def time_tariff(profiles, off_peak, peak, first_hour, end_hour, sell, demand, replacement, *, currency="USD"):
    """Assign the configured currency per kWh by UTC interval start."""
    _require_finite("export rate", sell)
    if not all(type(h) is int for h in (first_hour, end_hour)) or not 0 <= first_hour < end_hour <= 24:
        raise ValueError("Peak hours must satisfy 0 <= start < end <= 24 UTC.")
    for value in (off_peak, peak):
        _require_finite("import rate", value)
        if value < sell:
            raise ValueError("Both import rates must cover the export rate.")
    return Tariff(tuple(peak if first_hour <= t.hour < end_hour else off_peak
                        for t in profiles.timestamps), sell, demand, replacement, currency)


def _change(power, b, dt):
    return -dt * (power / b.discharge_efficiency if power >= 0 else power * b.charge_efficiency)


def _power(change, b, dt):
    return -(change / b.charge_efficiency if change >= 0 else change * b.discharge_efficiency) / dt


class DispatchFailure(Exception):
    """No certified, replayable schedule for this strategy."""


def _corridor(case, target, dt, power_limits=None):
    """Work backwards to find stored energies that can still reach the target."""
    b, g = case.battery, case.grid_limits
    low = high = target
    corridor = []
    if power_limits is None:
        power_limits = [
            (max(-b.max_charge_kw, load-sun-g.max_import_kw) if g.max_import_kw is not None else -b.max_charge_kw,
             min(b.max_discharge_kw, load+g.max_export_kw) if g.max_export_kw is not None else b.max_discharge_kw)
            for load, sun in zip(case.profiles.load_kw, case.profiles.solar_kw)
        ]
    for least, most in reversed(power_limits):
        corridor.append((least, most, low, high))
        low = max(b.min_energy_kwh, low - _change(least, b, dt))
        high = min(b.max_energy_kwh, high - _change(most, b, dt))
        if least > most or low > high + TOL:
            raise DispatchFailure("Infeasible power, grid or terminal energy requirement.")
    if not low - TOL <= case.initial_energy_kwh <= high + TOL:
        raise DispatchFailure("Terminal energy is unreachable from the initial energy under these limits.")
    return corridor[::-1]


def _schedule(case, target, dt, proposal=None, *, power_limits=None):
    """Follow net load (S1), or reconcile solver roundoff against reachable bounds."""
    energy, b = case.initial_energy_kwh, case.battery
    powers = []
    for t, (least, most, low, high) in enumerate(_corridor(case, target, dt, power_limits)):
        lower = max(least, _power(high - energy, b, dt))
        upper = min(most, _power(low - energy, b, dt))
        desired = (case.profiles.load_kw[t] - case.profiles.solar_kw[t]
                   if proposal is None else proposal[t])
        power = min(most, max(least, min(upper, max(lower, desired))))
        if proposal is not None and abs(desired - power) > TOL:
            raise DispatchFailure("Solver power disagrees with the feasible replay corridor.")
        energy = min(b.max_energy_kwh, max(b.min_energy_kwh, energy + _change(power, b, dt)))
        powers.append(float(power))
    return tuple(powers)


def _optimize(case, tariff, target, dt, wear, idle_interval=None, *,
              model=LinearAgingModel(), temperature_c=25.0, prior_peak_kw=0.0):
    """Solve a sparse MILP. Each block holds charge, discharge, energy, bill and direction."""
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_matrix

    b, g = case.battery, case.grid_limits
    n = len(tariff.buy)
    peak = 5 * n
    lower, upper = np.zeros(peak + 1), np.full(peak + 1, inf)
    weights, integers = np.zeros(peak + 1), np.zeros(peak + 1)
    row, col, values, lows, highs = [], [], [], [], []

    def constrain(terms, lo=-inf, hi=inf):
        for j, coefficient in terms.items():
            row.append(len(lows))
            col.append(j)
            values.append(coefficient)
        lows.append(lo)
        highs.append(hi)

    lower[peak] = prior_peak_kw
    weights[peak] = tariff.demand
    calendar_rate = model.calendar_loss_per_year * model.calendar_q10 ** ((temperature_c - 25) / 10)
    calendar = (tariff.replacement * b.nominal_energy_kwh * calendar_rate *
                model.calendar_soc_slope * dt / (HOURS_PER_YEAR * b.available_energy_kwh)) if wear else 0
    for t, (load, sun, price) in enumerate(zip(case.profiles.load_kw, case.profiles.solar_kw, tariff.buy)):
        c, d, e, bill, direction = range(5*t, 5*t+5)
        net = load - sun
        lower[e], upper[e] = b.min_energy_kwh, b.max_energy_kwh
        upper[direction] = integers[direction] = 1
        if t == idle_interval:
            upper[c] = upper[d] = 0
        lower[bill] = -inf
        weights[bill] = 1
        weights[e] = calendar * (0.5 if t == n-1 else 1)
        if wear:
            weights[d] = tariff.replacement * model.cycle_loss_per_efc * dt / b.discharge_efficiency
        constrain({c: 1, direction: -b.max_charge_kw}, hi=0)
        constrain({d: 1, direction: b.max_discharge_kw}, hi=b.max_discharge_kw)
        transfer = {e: 1, c: -dt*b.charge_efficiency, d: dt/b.discharge_efficiency}
        rhs = case.initial_energy_kwh if t == 0 else 0
        if t:
            transfer[e-5] = -1
        constrain(transfer, rhs, rhs)
        constrain({c: 1, d: -1, peak: -1}, hi=-net)
        if g.max_import_kw is not None:
            constrain({c: 1, d: -1}, hi=g.max_import_kw-net)
        if g.max_export_kw is not None:
            constrain({c: 1, d: -1}, lo=-g.max_export_kw-load)
            lower[bill] = -dt * tariff.sell * g.max_export_kw
        for rate in (price, tariff.sell):
            constrain({bill: 1, c: -dt*rate, d: dt*rate}, lo=dt*rate*net)
    lower[e] = upper[e] = target
    matrix = coo_matrix((values, (row, col)), shape=(len(lows), peak+1)).tocsc()
    result = milp(weights, integrality=integers, bounds=Bounds(lower, upper),
                  constraints=LinearConstraint(matrix, lows, highs),
                  options={"time_limit": 30, "mip_rel_gap": 0.0})
    if not result.success or result.status != 0:
        raise DispatchFailure(f"Solver status {result.status}: {result.message}")
    constant = 0
    if wear:
        constant = (calendar * case.initial_energy_kwh / 2 + tariff.replacement * b.nominal_energy_kwh *
                    calendar_rate * (1-model.calendar_soc_slope/2) * dt*n/HOURS_PER_YEAR)
    return result.x[1:peak:5] - result.x[0:peak:5], result.fun + constant


def settle(replay, tariff):
    """Price feasible AC meter readings in the tariff's explicit currency."""
    if not replay.feasible or len(replay.intervals) != len(tariff.buy):
        raise ValueError("Settlement requires a feasible ledger and one rate per interval.")
    dt = replay.intervals[0].duration_h
    imports = sum(i.grid_import_kwh*p for i, p in zip(replay.intervals, tariff.buy))
    revenue = replay.totals.grid_export_kwh * tariff.sell
    peak = max(i.grid_import_kwh for i in replay.intervals)/dt
    demand = peak * tariff.demand
    total = imports - revenue + demand
    _require_finite("Settlement total", total)
    return dict(currency=tariff.currency, import_cost=imports, export_credit=revenue,
                peak_kw=peak, demand_cost=demand, total=total)


def _bill(replay, tariff):
    """Keep historical US-dollar field names and use INR suffixes for INR."""
    result = settle(replay, tariff)
    unit = tariff.currency.lower()
    return {f"import_{unit}": result["import_cost"], f"export_revenue_{unit}": result["export_credit"],
            "peak_kw": result["peak_kw"], f"demand_{unit}": result["demand_cost"],
            f"bill_{unit}": result["total"]}


def dispatch(case, tariff, terminal_soc, strategies=STRATEGIES, *,
             model=LinearAgingModel(), temperature_c=25.0):
    """Solve selected strategies and verify them against the independent replay."""
    b, profiles = case.battery, case.profiles
    model.validate_temperature(temperature_c)
    unit = tariff.currency.lower()
    _require_finite("Terminal SOC", terminal_soc)
    if b is None or not b.min_soc <= terminal_soc <= b.max_soc:
        raise ValueError("Enable a battery and select terminal SOC within its operating limits.")
    if len(tariff.buy) != len(profiles.timestamps):
        raise ValueError("Provide one import rate per interval.")
    if not strategies or any(s not in STRATEGIES for s in strategies):
        raise ValueError("Select a recognized dispatch strategy.")
    if case.initial_energy_kwh is None:
        raise ValueError("Initial energy is required.")
    _require_finite("Initial energy", case.initial_energy_kwh)
    if not b.min_energy_kwh <= case.initial_energy_kwh <= b.max_energy_kwh:
        raise ValueError("Initial energy is outside the operating range.")
    dt = profiles.interval.total_seconds()/3600
    target = terminal_soc * b.available_energy_kwh
    baseline = simulate(profiles, grid_limits=case.grid_limits)
    base = _bill(baseline, tariff) if baseline.feasible else None
    runs = {}
    for strategy in strategies:
        try:
            objective = proposal = None
            if strategy != STRATEGIES[0]:
                proposal, objective = _optimize(case, tariff, target, dt, strategy == STRATEGIES[2],
                                                model=model, temperature_c=temperature_c)
            powers = _schedule(case, target, dt, proposal)
            replay = simulate(profiles, battery=b, initial_energy_kwh=case.initial_energy_kwh,
                              battery_power_kw=powers, grid_limits=case.grid_limits)
            if not replay.feasible or abs(replay.intervals[-1].battery.final_energy_kwh-target) > TOL:
                raise DispatchFailure("Grid or terminal energy failed replay verification.")
            aging = analyze_degradation(
                replay, model, temperature_c=temperature_c,
                replacement_cost_usd_per_kwh=tariff.replacement if tariff.currency == "USD" else None,
            )
            point = aging.history[-1].cumulative
            costs = _bill(replay, tariff)
            wear_cost = point.capacity_loss_kwh * tariff.replacement
            bill = costs[f"bill_{unit}"]
            if objective is not None and not isclose(objective, bill + (wear_cost if strategy == STRATEGIES[2] else 0),
                                                      abs_tol=1e-6, rel_tol=1e-9):
                raise DispatchFailure("Replayed costs disagree with the solver objective.")
            matched_energy = abs(case.initial_energy_kwh-target) <= TOL
            gross = base[f"bill_{unit}"] - bill if base and matched_energy else None
            costs.update({f"wear_{unit}": wear_cost, f"gross_{unit}": gross,
                          f"net_{unit}": gross-wear_cost if gross is not None else None})
            costs.update(
                         peak_reduction_kw=base["peak_kw"]-costs["peak_kw"] if base else None,
                         efc=point.equivalent_full_cycles, fade_kwh=point.capacity_loss_kwh,
                         curtailed_kwh=replay.totals.curtailed_solar_kwh,
                         renewable_fraction=replay.totals.renewable_utilization,
                         conversion_loss_kwh=replay.totals.battery_loss_kwh,
                         residual_kwh=replay.totals.balance_residual_kwh)
            runs[strategy] = dict(status="Rule completed" if proposal is None else "Optimal (HiGHS)",
                                  costs=costs, replay=replay, aging=aging)
        except (DispatchFailure, ValueError, RuntimeError, ImportError, OSError) as err:
            runs[strategy] = {"status": str(err)}
    return baseline, base, runs


def idle_alternative(case, tariff, target_soc, strategy, index, run):
    """Measure the horizon cost of forbidding battery movement in one selected interval."""
    dt = case.profiles.interval.total_seconds()/3600
    if strategy not in STRATEGIES[1:] or not 0 <= index < len(tariff.buy):
        raise ValueError("Choose an optimized strategy and a valid interval.")
    wear = strategy == STRATEGIES[2]
    target = target_soc * case.battery.available_energy_kwh
    try:
        proposed, objective = _optimize(case, tariff, target, dt, wear, idle_interval=index)
        schedule = _schedule(case, target, dt, proposed)
        replay = simulate(case.profiles, battery=case.battery, initial_energy_kwh=case.initial_energy_kwh,
                          battery_power_kw=schedule, grid_limits=case.grid_limits)
        checked = settle(replay, tariff)["total"]
        if wear:
            checked += analyze_degradation(replay, LinearAgingModel()).history[-1].cumulative.capacity_loss_kwh * tariff.replacement
        if (not replay.feasible or abs(schedule[index]) > TOL or
                not isclose(checked, objective, abs_tol=1e-6, rel_tol=1e-9)):
            raise DispatchFailure("Alternative failed replay verification.")
    except (DispatchFailure, ImportError, OSError, RuntimeError, ValueError) as exc:
        return str(exc)
    unit = tariff.currency.lower()
    original = run["costs"][f"bill_{unit}"] + (run["costs"][f"wear_{unit}"] if wear else 0)
    return f"Requiring idle here changes the optimized window objective by {checked-original:+.6f} {tariff.currency}."
