"""Static robust and mean–CVaR economic dispatch over a finite design set."""
from dataclasses import dataclass, replace
from math import inf, isclose

from .battery import _require_finite
from .dispatch import DispatchFailure, TOL, _corridor, _schedule
from .degradation import AgingModelContext
from .risk import Plan, assess_replay, distribution
from .simulation import simulate

S4 = "S4 Robust"
TAIL = "Mean–CVaR"


@dataclass(frozen=True)
class RobustSettings:
    severity: float = 0.75
    reserve_kwh: float = 0.0
    charge_headroom_kw: float = 0.0
    discharge_headroom_kw: float = 0.0
    import_headroom_kw: float = 0.0
    objective: str = "minimax"
    confidence: float = 0.80
    tail_weight: float = 0.5

    def __post_init__(self):
        for field in ("severity", "reserve_kwh", "charge_headroom_kw",
                      "discharge_headroom_kw", "import_headroom_kw", "confidence", "tail_weight"):
            value = getattr(self, field)
            _require_finite(field, value)
            if value < 0:
                raise ValueError(f"{field} must be nonnegative.")
        if self.objective not in ("minimax", "mean_cvar"):
            raise ValueError("Choose minimax or mean_cvar.")
        if self.severity > 3 or not 0 < self.confidence < 1 or self.tail_weight > 1:
            raise ValueError("Use severity ≤ 3, confidence in (0,1) and tail weight in [0,1].")


def design_set(issued, uncertainty, severity):
    """Construct named, deterministic challenges from issued inputs only."""
    p, tariff, aging = issued.profiles, issued.tariff, issued.aging
    if severity == 0:
        return (("Issued forecast", issued),)
    load_shift = severity*uncertainty.load_sigma
    solar_shift = severity*uncertainty.solar_sigma
    price_shift = severity*uncertainty.price_sigma
    wear_shift = severity*uncertainty.aging_sigma

    def scenario(load_factor, solar_factor, *, stressed=False):
        future = replace(p, load_kw=tuple(x*max(0,load_factor) for x in p.load_kw),
                         solar_kw=tuple(x*max(0,solar_factor) for x in p.solar_kw))
        if not stressed:
            return replace(issued, profiles=future)
        return replace(issued, profiles=future,
            tariff=replace(tariff, buy=tuple(x*(1+price_shift) for x in tariff.buy)),
            aging=replace(aging, calendar_loss_per_year=aging.calendar_loss_per_year*(1+wear_shift),
                          cycle_loss_per_efc=aging.cycle_loss_per_efc*(1+wear_shift)),
            temperature_c=min(40, issued.temperature_c+severity*uncertainty.temperature_sigma))

    return (("Issued forecast", issued),
            ("High load", scenario(1+load_shift, 1)),
            ("Low solar", scenario(1, 1-solar_shift)),
            ("High load, low solar, high cost", scenario(1+load_shift,1-solar_shift,stressed=True)),
            ("Low load, high solar", scenario(1-load_shift, 1+solar_shift)))


def _reserve_case(case, settings):
    b, g = case.battery, case.grid_limits
    floor = b.min_energy_kwh+settings.reserve_kwh
    charge = b.max_charge_kw-settings.charge_headroom_kw
    discharge = b.max_discharge_kw-settings.discharge_headroom_kw
    edge = g.max_import_kw
    if edge is None and settings.import_headroom_kw > 0:
        raise ValueError("Set a finite grid import cap to reserve grid headroom.")
    cap = None if edge is None else edge-settings.import_headroom_kw
    if (floor >= b.max_energy_kwh or case.initial_energy_kwh < floor or charge <= 0 or discharge <= 0
            or (cap is not None and cap < 0)):
        raise DispatchFailure("Infeasible reserve/headroom settings for initial and terminal energy or equipment ratings.")
    # Retain the original fractional floor bit-for-bit when reserve is zero.
    minimum = floor/b.available_energy_kwh if settings.reserve_kwh else b.min_soc
    return replace(case, battery=replace(b, min_soc=minimum, max_charge_kw=charge, max_discharge_kw=discharge),
                   grid_limits=replace(g, max_import_kw=cap))


def _limits(case, scenarios):
    """Intersect the signed AC power interval for each design realization."""
    b, g = case.battery, case.grid_limits
    columns = zip(*(zip(f.profiles.load_kw, f.profiles.solar_kw) for _,f in scenarios))
    bounds = []
    for points in columns:
        least, most = -b.max_charge_kw, b.max_discharge_kw
        if g.max_import_kw is not None:
            least = max(least, max(load-sun-g.max_import_kw for load,sun in points))
        if g.max_export_kw is not None:
            most = min(most, min(load+g.max_export_kw for load,_ in points))
        bounds.append((least, most))
    return bounds


def _incremental_coefficients(case, forecast, dt):
    """Price trapezoidal SOC exposure above idle and discharged internal energy."""
    b, m, tariff = case.battery, forecast.aging, forecast.tariff
    _, cycle = m.capacity_fade(AgingModelContext(0, 0, 1, forecast.temperature_c))
    midpoint, _ = m.capacity_fade(AgingModelContext(dt, 0.5*dt, 0, forecast.temperature_c))
    full, _ = m.capacity_fade(AgingModelContext(dt, dt, 0, forecast.temperature_c))
    calendar = 2*(full-midpoint)*tariff.replacement*b.nominal_energy_kwh/b.available_energy_kwh
    return calendar, tariff.replacement*cycle*dt/b.discharge_efficiency


def _solve(case, scenarios, settings, limits, dt):
    """One shared battery block, one settlement/cost block per realization."""
    from scipy.optimize import Bounds, LinearConstraint, milp
    from scipy.sparse import coo_matrix

    b, g = case.battery, case.grid_limits
    n, k = len(limits), len(scenarios)
    lower, upper, objective, integers = [], [], [], []
    r, c, a, lows, highs = [], [], [], [], []

    def var(lo=0.0, hi=inf, cost=0.0, integer=0):
        index = len(lower)
        lower.append(lo)
        upper.append(hi)
        objective.append(cost)
        integers.append(integer)
        return index

    def constraint(terms, lo=-inf, hi=inf):
        for j,value in terms.items():
            if value:
                r.append(len(lows))
                c.append(j)
                a.append(value)
        lows.append(lo)
        highs.append(hi)

    charge, discharge, energies = [], [], []
    initial = case.initial_energy_kwh
    for t, (least, most) in enumerate(limits):
        ch, di = var(hi=b.max_charge_kw), var(hi=b.max_discharge_kw)
        energy = var(b.min_energy_kwh, b.max_energy_kwh) if t<n-1 else var(initial, initial)
        direction = var(hi=1, integer=1)
        constraint({ch:1, direction:-b.max_charge_kw}, hi=0)
        constraint({di:1, direction:b.max_discharge_kw}, hi=b.max_discharge_kw)
        constraint({ch:-1, di:1}, lo=least, hi=most)
        flow = {energy:1, ch:-dt*b.charge_efficiency, di:dt/b.discharge_efficiency}
        if t:
            flow[energies[-1]] = -1
        rhs = 0 if t else initial
        constraint(flow, lo=rhs, hi=rhs)
        charge.append(ch)
        discharge.append(di)
        energies.append(energy)

    use_max = settings.objective == "minimax"
    eta = var(-inf, cost=1.0 if use_max else settings.tail_weight)
    for _, forecast in scenarios:
        tariff, p = forecast.tariff, forecast.profiles
        peak = var()
        cost = var(-inf, cost=0 if use_max else (1-settings.tail_weight)/k)
        calendar, cycle = _incremental_coefficients(case, forecast, dt)
        expense = {cost:1, peak:-tariff.demand}
        for t, (load, sun, buy) in enumerate(zip(p.load_kw, p.solar_kw, tariff.buy)):
            net, ch, di = load-sun, charge[t], discharge[t]
            export_floor = -inf if g.max_export_kw is None else -dt*tariff.sell*g.max_export_kw
            bill = var(export_floor)
            constraint({ch:1, di:-1, peak:-1}, hi=-net)
            for rate in (buy, tariff.sell):
                constraint({bill:1, ch:-dt*rate, di:dt*rate}, lo=dt*rate*net)
            expense.update({bill:-1, di:-cycle, energies[t]:-calendar*(0.5 if t==n-1 else 1)})
        constraint(expense, lo=-calendar*(n-0.5)*initial)
        if use_max:
            constraint({cost:1, eta:-1}, hi=0)
        elif settings.tail_weight > 0:
            excess = var(cost=settings.tail_weight/(k*(1-settings.confidence)))
            constraint({cost:1, eta:-1, excess:-1}, hi=0)
    matrix = coo_matrix((a,(r,c)), shape=(len(lows),len(lower))).tocsc()
    result = milp(objective, integrality=integers, bounds=Bounds(lower,upper),
                  constraints=LinearConstraint(matrix,lows,highs),
                  options={"time_limit":30, "mip_rel_gap":0.0})
    if result.status != 0 or not result.success:
        raise DispatchFailure(f"Solver status {result.status}: {result.message}")
    return tuple(float(result.x[d]-result.x[c]) for c,d in zip(charge,discharge)), float(result.fun)


def robust_dispatch(case, scenarios, settings=RobustSettings()):
    """Certify one fixed schedule against every declared design realization."""
    if not scenarios or case.battery is None or case.initial_energy_kwh is None:
        raise ValueError("A battery, initial energy and design scenarios are required.")
    _require_finite("Initial energy", case.initial_energy_kwh)
    if not case.battery.min_energy_kwh <= case.initial_energy_kwh <= case.battery.max_energy_kwh:
        raise ValueError("Initial energy is outside the physical SOC window.")
    grid = case.profiles
    if (len({f.tariff.currency for _,f in scenarios}) != 1
            or any(f.profiles.timestamps != grid.timestamps or f.profiles.interval != grid.interval for _,f in scenarios)):
        raise ValueError("Design scenarios must share the case UTC grid and one currency.")
    dt = grid.interval.total_seconds()/3600
    try:
        tight = _reserve_case(case, settings)
        limits = _limits(tight, scenarios)
        _corridor(tight, case.initial_energy_kwh, dt, limits)
        candidate, bound = _solve(tight, scenarios, settings, limits, dt)
        powers = _schedule(tight, case.initial_energy_kwh, dt, candidate, power_limits=limits)
        costs, audits = [], []
        for name,f in scenarios:
            # Replay original physical SOC and verify the extra design bounds independently.
            design_case = replace(case, grid_limits=tight.grid_limits)
            ledger = simulate(f.profiles, battery=case.battery, initial_energy_kwh=case.initial_energy_kwh,
                              battery_power_kw=powers, grid_limits=tight.grid_limits)
            if (not ledger.feasible or abs(ledger.totals.balance_residual_kwh) > TOL
                    or min(s for _,s in ledger.soc_history)*case.battery.available_energy_kwh < tight.battery.min_energy_kwh-TOL
                    or any(p < -tight.battery.max_charge_kw-TOL or p > tight.battery.max_discharge_kw+TOL for p in powers)):
                raise DispatchFailure(f"Design replay failed engineering certification for {name}.")
            priced = assess_replay(design_case, f, Plan("Design", powers), ledger)
            if "operating_cost" not in priced:
                raise DispatchFailure(f"Design replay could not certify cost and terminal energy for {name}.")
            costs.append(priced["operating_cost"])
            minimum = min(s for _,s in ledger.soc_history)*case.battery.available_energy_kwh
            audits.append(dict(name=name, cost=costs[-1], peak_kw=priced["peak_kw"],
                               reserve_floor_slack_kwh=minimum-tight.battery.min_energy_kwh,
                               charge_headroom_slack_kw=tight.battery.max_charge_kw-max(0,-min(powers)),
                               discharge_headroom_slack_kw=tight.battery.max_discharge_kw-max(0,max(powers)),
                               import_cap_slack_kw=(tight.grid_limits.max_import_kw-priced["peak_kw"]
                                                    if tight.grid_limits.max_import_kw is not None else None),
                               residual_kwh=priced["residual_kwh"]))
        risk = distribution(costs, settings.confidence)
        accurate = (risk["worst"] if settings.objective=="minimax"
                    else (1-settings.tail_weight)*risk["mean"]+settings.tail_weight*risk["cvar"])
        if not isclose(bound, accurate, abs_tol=1e-6, rel_tol=1e-9):
            raise DispatchFailure("Replayed design objective disagrees with the optimizer.")
        return dict(status="Certified optimum", power_kw=powers, design=risk, objective_value=accurate,
                    design_audits=audits)
    except (DispatchFailure, RuntimeError, ImportError, OSError, ValueError) as exc:
        return dict(status=str(exc), power_kw=None)
