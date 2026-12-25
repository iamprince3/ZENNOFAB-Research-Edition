"""Freeze dispatch plans, replay them and summarize conditional empirical risk."""
from dataclasses import dataclass, replace
from math import ceil, isclose
from statistics import mean, median, pstdev

from .degradation import analyze_degradation, AgingModelContext
from .dispatch import STRATEGIES, TOL, dispatch, settle
from .forecast import errors, realized_scenarios
from .simulation import simulate

IDLE = "Installed idle"
NO_BATTERY = "No battery"
ORACLE = "Oracle · "
POLICIES = (*STRATEGIES, IDLE, NO_BATTERY, *(ORACLE+s for s in STRATEGIES))


@dataclass(frozen=True)
class Plan:
    status: str
    power_kw: tuple[float, ...] | None
    expected_cost: float | None = None


def _idle_calendar(case, conditions):
    b = case.battery
    hours = len(conditions.tariff.buy) * conditions.profiles.interval.total_seconds()/3600
    soc = b.soc_at_energy(case.initial_energy_kwh)
    fade, _ = conditions.aging.capacity_fade(AgingModelContext(hours, hours*soc, 0, conditions.temperature_c))
    return fade*b.nominal_energy_kwh*conditions.tariff.replacement


def _cost(replay, case, conditions):
    tariff = conditions.tariff
    utility = settle(replay, tariff)
    calendar = cycle = incremental = 0.0
    idle_calendar = None
    if replay.battery_spec:
        a = analyze_degradation(replay, conditions.aging, temperature_c=conditions.temperature_c)
        fade = a.history[-1].cumulative
        scale = case.battery.nominal_energy_kwh*tariff.replacement
        calendar, cycle = scale*fade.calendar_loss_fraction, scale*fade.cycle_loss_fraction
        idle_calendar = _idle_calendar(case, conditions)
        incremental = cycle + calendar - idle_calendar
    return dict(**utility, calendar_cost=calendar, cycle_cost=cycle, idle_calendar_reference=idle_calendar,
                incremental_wear=incremental,
                installed_total=utility["total"]+calendar+cycle, operating_cost=utility["total"]+incremental)


def plan_dispatch(case, forecast, strategies=STRATEGIES):
    """Plan all strategies using only issued forecasts, with a matched terminal SOC."""
    target = case.battery.soc_at_energy(case.initial_energy_kwh)
    planned_case = replace(case, profiles=forecast.profiles)
    _, _, runs = dispatch(planned_case, forecast.tariff, target, strategies, model=forecast.aging,
                          temperature_c=forecast.temperature_c)
    return {key: (Plan(run["status"], tuple(row.battery_power_kw for row in run["replay"].intervals),
                       _cost(run["replay"], case, forecast)["operating_cost"])
                  if "replay" in run else Plan(run["status"], None)) for key, run in runs.items()}


def replay_plan(case, conditions, plan, *, installed=True):
    """Run the frozen schedule with realized inputs. Failed ledgers carry diagnostics only."""
    if plan.power_kw is None:
        return dict(status=plan.status, feasible=False)
    try:
        replay = simulate(conditions.profiles, grid_limits=case.grid_limits,
                          battery=case.battery if installed else None,
                          initial_energy_kwh=case.initial_energy_kwh if installed else None,
                          battery_power_kw=plan.power_kw if installed else None)
    except ValueError as exc:
        return dict(status=str(exc), feasible=False)
    return assess_replay(case, conditions, plan, replay, installed=installed)


def assess_replay(case, conditions, plan, replay, *, installed=True):
    """Settle a complete ledger and expose diagnostics using the matched-energy target."""
    terminal = replay.totals.stored_energy_change_kwh
    feasible = abs(terminal) <= TOL and replay.feasible
    totals = replay.totals
    row = dict(status="Feasible" if feasible else "Diagnostic · grid or terminal shortfall",
               feasible=feasible, terminal_deviation_kwh=terminal,
               terminal_soc_deviation=(terminal/case.battery.available_energy_kwh) if installed else None,
               unserved_load_kwh=totals.unserved_load_kwh,
               unserved_charge_kwh=totals.unserved_battery_charge_kwh,
               unallocated_surplus_kwh=totals.unallocated_surplus_kwh,
               curtailed_kwh=totals.curtailed_solar_kwh, residual_kwh=totals.balance_residual_kwh,
               violations=[dict(utc=v.start.isoformat(), unserved_load_kwh=v.unserved_load_kwh,
                                unserved_charge_kwh=v.unserved_battery_charge_kwh,
                                unallocated_surplus_kwh=v.unallocated_surplus_kwh) for v in replay.violations],
               end_soc=[s for _, s in replay.soc_history])
    if feasible:
        try:
            row.update(_cost(replay, case, conditions))
        except ValueError as exc:
            row["status"] = f"Feasible energy ledger · financial model unavailable: {exc}"
        if plan.expected_cost is not None and "operating_cost" in row:
            row["unexpected_cost"] = row["operating_cost"] - plan.expected_cost
    return row


def distribution(values, confidence=0.95):
    """Upper empirical loss tail. CVaR averages exactly the worst 1−confidence mass."""
    if not 0 < confidence < 1:
        raise ValueError("Confidence must be between zero and one.")
    if not values:
        return None
    sample = sorted(values)
    n = len(sample)
    tail = (1-confidence)*n
    whole = int(tail)
    cvar = (sum(sample[n-whole:]) + (tail-whole)*sample[n-whole-1])/tail
    return dict(n=n, mean=mean(sample), median=median(sample), sd=pstdev(sample),
                p05=sample[ceil(.05*n)-1], p95=sample[ceil(.95*n)-1], worst=sample[-1],
                confidence=confidence, var=sample[ceil(confidence*n)-1], cvar=cvar)


def summarize(rows):
    summaries = {}
    for policy in POLICIES:
        cases = [item["results"][policy] for item in rows]
        current = [r["operating_cost"] for r in cases if "operating_cost" in r]
        benefit = [r["benefit_vs_idle"] for r in cases if "benefit_vs_idle" in r]
        regrets = [r["regret"] for r in cases if "regret" in r]
        summaries[policy] = dict(
            attempted=len(cases), feasible=sum(r["feasible"] for r in cases),
            feasibility_rate=mean(r["feasible"] for r in cases), cost=distribution(current),
            benefit_pairs=len(benefit), negative_benefit_frequency=(sum(x < -TOL for x in benefit)/len(benefit)
                                                                  if benefit else None),
            loss_vs_idle=distribution([-x for x in benefit]), regret=distribution(regrets))
    return summaries


def evaluate(case, forecast, config):
    """Use paired realizations across all policies and isolate oracle hindsight."""
    if case.battery is None:
        raise ValueError("Enable the battery to evaluate dispatch reliability.")
    if len(forecast.profiles.timestamps) != config.horizon:
        raise ValueError("Forecast horizon must match the prepared profile.")
    if (case.profiles.timestamps != forecast.profiles.timestamps
            or case.profiles.interval != forecast.profiles.interval):
        raise ValueError("Forecast and case must use the same UTC interval grid.")
    plans = plan_dispatch(case, forecast)
    zero = Plan("Idle", (0.0,)*config.horizon)
    scenarios = []
    for name, actual in realized_scenarios(forecast, config):
        oracle = plan_dispatch(case, actual)
        results = {key: replay_plan(case, actual, plan) for key, plan in plans.items()}
        results[IDLE] = replay_plan(case, actual, zero)
        results[NO_BATTERY] = replay_plan(case, actual, zero, installed=False)
        results.update((ORACLE+key, replay_plan(case, actual, replace(plan, expected_cost=None)))
                       for key, plan in oracle.items())
        idle = results[IDLE].get("operating_cost")
        no_battery = results[NO_BATTERY].get("operating_cost")
        best = results[ORACLE+STRATEGIES[2]].get("operating_cost")
        for key, row in results.items():
            if "operating_cost" not in row or key == NO_BATTERY:
                continue
            if idle is not None:
                row["benefit_vs_idle"] = idle-row["operating_cost"]
            if no_battery is not None:
                row["benefit_vs_uninstalled"] = no_battery-row["installed_total"]
            if best is not None:
                gap = row["operating_cost"]-best
                row["regret"] = 0.0 if isclose(gap, 0, abs_tol=1e-6) else gap
        scenarios.append(dict(name=name, load_kw=actual.profiles.load_kw, solar_kw=actual.profiles.solar_kw,
            import_rates=actual.tariff.buy, temperature_c=actual.temperature_c,
            calendar_rate=actual.aging.calendar_loss_per_year, cycle_rate=actual.aging.cycle_loss_per_efc,
            oracle_power_kw={key: plan.power_kw for key, plan in oracle.items()}, results=results))
    draws = scenarios[:config.count]
    accuracy = {}
    for key, issued in (("load_kw", forecast.profiles.load_kw), ("solar_kw", forecast.profiles.solar_kw),
                        ("import_rates", forecast.tariff.buy), ("temperature_c", (forecast.temperature_c,)),
                        ("calendar_rate", (forecast.aging.calendar_loss_per_year,)),
                        ("cycle_rate", (forecast.aging.cycle_loss_per_efc,))):
        actual = [value for d in draws for value in (d[key] if isinstance(d[key], tuple) else (d[key],))]
        accuracy[key] = errors(issued*config.count, actual)
    return dict(plans=plans, scenarios=scenarios, summary=summarize(draws), forecast_errors=accuracy)
