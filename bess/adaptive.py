"""Offline receding-horizon dispatch with an explicit meter information clock."""
from dataclasses import dataclass, replace
from datetime import datetime
from time import perf_counter

from .dispatch import DispatchFailure, TOL, _corridor, _optimize, _schedule
from .forecast import Forecast
from .risk import Plan, assess_replay
from .simulation import simulate

ADAPTIVE = "S3-A Adaptive"


@dataclass(frozen=True)
class Observation:
    available_at: datetime
    load_kw: float
    solar_kw: float
    import_rate: float


def window(forecast: Forecast, start: int, stop: int | None = None) -> Forecast:
    """Slice both profile and tariff on the same UTC interval grid."""
    p = forecast.profiles
    s = slice(start, stop)
    return replace(forecast, profiles=replace(p, timestamps=p.timestamps[s],
                   load_kw=p.load_kw[s], solar_kw=p.solar_kw[s]),
                   tariff=replace(forecast.tariff, buy=forecast.tariff.buy[s]))


def revise(issued, observed, index):
    """Update the unexecuted forecast from the latest usable completed meters."""
    p = issued.profiles
    stamp = p.timestamps[index]
    if len(observed) != index or any(o.available_at != t+p.interval or o.available_at > stamp
                                      for o, t in zip(observed, p.timestamps)):
        raise ValueError("Forecast revision requires ordered completed-interval observations.")
    remaining = window(issued, index)

    def adjust(expected, initial, attribute, floor=0.0):
        for t in range(index-1, -1, -1):
            if expected[t] > 0:
                ratio = getattr(observed[t], attribute)/expected[t]
                return tuple(max(floor, x*ratio) for x in initial)
        return initial

    future = remaining.profiles
    tariff = remaining.tariff
    return replace(remaining, profiles=replace(future,
        load_kw=adjust(p.load_kw, future.load_kw, "load_kw"),
        solar_kw=adjust(p.solar_kw, future.solar_kw, "solar_kw")),
        tariff=replace(tariff, buy=adjust(issued.tariff.buy, tariff.buy, "import_rate", tariff.sell)))


def failure(code, utc, constraint, cause, magnitude=None, unit=None):
    return dict(code=code, utc=utc.isoformat(), constraint=constraint, cause=cause,
                magnitude=magnitude, unit=unit, local_alternative=None, hindsight_feasible=None)


def diagnose(case, conditions, result, expected_cost=None, threshold=10.0):
    """Translate ledger quantities and statuses into timestamped failure records."""
    profiles = conditions.profiles
    end = profiles.timestamps[-1]+profiles.interval
    events = []
    for v in result.get("violations", ()):
        stamp = datetime.fromisoformat(v["utc"])
        load, charge, surplus = (v[k] for k in ("unserved_load_kwh", "unserved_charge_kwh",
                                               "unallocated_surplus_kwh"))
        if load+charge > 0:
            events.append(failure("grid_import", stamp, "Grid import power cap",
                                  "Requested import exceeded the cap.", (load+charge)*3600/profiles.interval.total_seconds(), "kW"))
        if surplus > 0:
            events.append(failure("grid_export", stamp, "Grid export power cap",
                                  "The export cap and available PV curtailment could not absorb the surplus.",
                                  surplus*3600/profiles.interval.total_seconds(), "kW"))
        for code, label, cause, value in (
            ("unserved_load", "Site load balance", "Insufficient site supply after the grid cap.", load),
            ("unserved_charge", "Battery AC charge balance", "Site load has priority over battery charging.", charge),
            ("unallocated_surplus", "Site export and curtailment balance", "No permitted destination remained.", surplus),
        ):
            if value > 0:
                events.append(failure(code, stamp, label, cause, value, "kWh"))
    terminal = result.get("terminal_deviation_kwh")
    if terminal is not None and abs(terminal) > TOL:
        events.append(failure("terminal_soc", end, "Final stored energy",
                              "Ending energy missed the matched target.", terminal, "kWh"))
    if not result["feasible"] and not events and not result.get("events"):
        message = result["status"]
        code, constraint = classify(message)
        stamp = next((t for t in profiles.timestamps if t.isoformat() in message), profiles.timestamps[0])
        events.append(failure(code, stamp, constraint, message))
    if expected_cost is not None and "operating_cost" in result:
        excess = result["operating_cost"] - expected_cost
        if excess > threshold:
            events.append(failure("cost_overrun", end, "Operating cost threshold",
                                  f"Cost exceeded its issued-plan estimate by more than {threshold:g}.",
                                  excess, conditions.tariff.currency))
    return events


def classify(message):
    text = message.lower()
    if "soc window" in text:
        return "soc_limit", "Battery SOC window"
    if "power limit" in text or "charge or discharge limit" in text:
        return "battery_power", "Battery power bounds"
    if "unreachable" in text or "terminal energy requirement" in text:
        return "terminal_unreachable", "Terminal energy reachability"
    if "infeasible" in text:
        return "solver_infeasible", "Forecast optimization feasibility"
    if "solver" in text or "highs" in text:
        return "solver_failure", "Certified optimizer result"
    return "invalid_forecast", "Valid forecast and decision inputs"


def _replay(case, forecast, energy, powers):
    return simulate(forecast.profiles, battery=case.battery, initial_energy_kwh=energy,
                    battery_power_kw=powers, grid_limits=case.grid_limits)


def _fallback(case, forecast, energy, target, previous):
    """Test named fallback schedules on the forecast before adopting any current command."""
    candidates = (("Previous feasible suffix", previous), ("Idle to horizon end", (0.0,)*len(forecast.tariff.buy)))
    for name, powers in candidates:
        if powers is not None:
            try:
                result = _replay(case, forecast, energy, powers)
                if result.feasible and abs(result.intervals[-1].battery.final_energy_kwh-target) <= TOL:
                    return name, powers
            except ValueError:
                continue
    return None, None


def adaptive_dispatch(case, issued, actual, *, update_every=1, initial_plan=None, cost_threshold=10.0):
    """Optimize the remaining window each step and execute only its first command."""
    p, a = issued.profiles, actual.profiles
    if type(update_every) is not int or update_every < 1:
        raise ValueError("Forecast update frequency must be a positive interval count.")
    if p.timestamps != a.timestamps or p.interval != a.interval or issued.tariff.currency != actual.tariff.currency:
        raise ValueError("Forecast and realization must share the interval grid and currency.")
    n = len(p.timestamps)
    target = energy = case.initial_energy_kwh
    dt = p.interval.total_seconds()/3600
    revision = issued
    observation_history, trace, events, executed = [], [], [], []
    forecast_history = []
    previous, peak, latency, solves = None, 0.0, [], 0
    expected = initial_plan.expected_cost if initial_plan else None
    abandoned = None
    ledger = None

    for t, stamp in enumerate(p.timestamps):
        if t % update_every == 0:
            try:
                revision = revise(issued, observation_history, t)
            except (ValueError, OverflowError) as exc:
                events.append(failure("invalid_forecast", stamp, "Causal forecast validation", str(exc)))
                abandoned = str(exc)
                break
            forecast_history.append(dict(issued_at=stamp.isoformat(), start_index=t,
                latest_meter_at=observation_history[-1].available_at.isoformat() if t else None,
                load_kw=revision.profiles.load_kw, solar_kw=revision.profiles.solar_kw,
                import_rates=revision.tariff.buy))
        current = window(revision, t-forecast_history[-1]["start_index"])
        remaining_case = replace(case, profiles=current.profiles, initial_energy_kwh=energy)
        method = "Reoptimized"
        try:
            if t == 0 and initial_plan is not None and initial_plan.power_kw is not None:
                powers, method = initial_plan.power_kw, "Initial S3 forecast optimum"
            else:
                _corridor(remaining_case, target, dt)
                start = perf_counter()
                try:
                    proposal, _ = _optimize(remaining_case, current.tariff, target, dt, True,
                        model=current.aging, temperature_c=current.temperature_c, prior_peak_kw=peak)
                finally:
                    solves += 1
                    latency.append(perf_counter()-start)
                powers = _schedule(remaining_case, target, dt, proposal)
        except (DispatchFailure, ValueError, RuntimeError, ImportError, OSError) as exc:
            code, constraint = classify(str(exc))
            local = failure(code, stamp, constraint, str(exc))
            method, powers = _fallback(case, current, energy, target, previous)
            local["local_alternative"] = method
            events.append(local)
            if powers is None:
                abandoned = str(exc)
                break

        actual_step = window(actual, t, t+1)
        requested = powers[0]
        try:
            step_ledger = _replay(case, actual_step, energy, (requested,))
        except ValueError as exc:
            code, constraint = classify(str(exc))
            b = case.battery
            delta = -dt*(requested/b.discharge_efficiency if requested >= 0 else requested*b.charge_efficiency)
            projected = energy+delta
            magnitude, unit = None, None
            if code == "soc_limit":
                magnitude, unit = max(b.min_energy_kwh-projected, projected-b.max_energy_kwh, 0), "kWh"
            elif code == "battery_power":
                magnitude, unit = max(-requested-b.max_charge_kw, requested-b.max_discharge_kw, 0), "kW"
            events.append(failure(code, stamp, constraint, str(exc), magnitude, unit))
            abandoned = str(exc)
            break
        row = step_ledger.intervals[0]
        trace.append(dict(utc=stamp.isoformat(), forecast_issued=forecast_history[-1]["issued_at"],
                          decision=method, power_kw=requested, initial_energy_kwh=energy,
                          requested_end_kwh=row.battery.final_energy_kwh,
                          forecast_load_kw=current.profiles.load_kw[0],
                          forecast_solar_kw=current.profiles.solar_kw[0],
                          realized_grid_import_kw=row.grid_import_kwh/dt,
                          prior_peak_kw=peak, feasible=row.feasible))
        executed.append(requested)
        if not row.feasible:
            abandoned = "Realized grid constraint failure. Simulation stopped at the diagnostic interval."
            break
        energy = row.battery.final_energy_kwh
        peak = max(peak, row.grid_import_kwh/dt)
        previous = powers[1:]
        observation_history.append(Observation(row.end, a.load_kw[t], a.solar_kw[t], actual.tariff.buy[t]))

    if executed:
        seen = window(actual, 0, len(executed))
        ledger = _replay(case, seen, target, tuple(executed))
        if abandoned is None:
            result = assess_replay(case, actual, Plan("Adaptive", tuple(executed), expected), ledger)
        else:
            totals = ledger.totals
            result = dict(feasible=False, status=abandoned,
                          violations=[dict(utc=v.start.isoformat(), unserved_load_kwh=v.unserved_load_kwh,
                              unserved_charge_kwh=v.unserved_battery_charge_kwh,
                              unallocated_surplus_kwh=v.unallocated_surplus_kwh) for v in ledger.violations],
                          unserved_load_kwh=totals.unserved_load_kwh,
                          unserved_charge_kwh=totals.unserved_battery_charge_kwh,
                          unallocated_surplus_kwh=totals.unallocated_surplus_kwh,
                          residual_kwh=totals.balance_residual_kwh,
                          end_soc=[s for _,s in ledger.soc_history])
            if len(executed) == n and totals.unserved_battery_charge_kwh == 0:
                result["terminal_deviation_kwh"] = totals.stored_energy_change_kwh
    else:
        result = dict(feasible=False, status=abandoned)
    result.update(events=events, trace=trace, revision_history=forecast_history,
                  observed_intervals=len(executed), full_ledger=len(executed)==n, optimization_calls=solves)
    result["events"].extend(diagnose(case, actual, result, expected, cost_threshold))
    return result, latency
