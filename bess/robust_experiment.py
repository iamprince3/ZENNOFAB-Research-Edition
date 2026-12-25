"""Design, select and test fixed robust schedules on distinct scenario sets."""
from dataclasses import asdict, dataclass, replace
from itertools import islice
import json
from statistics import mean

from .adaptive import ADAPTIVE, diagnose
from .battery import _require_finite
from .dispatch import TOL
from .forecast import realized_scenarios
from .reliability import AdaptiveSettings, ORACLE, evaluate_adaptive
from .risk import IDLE, Plan, distribution, replay_plan
from .risk_experiment import MSEDCL, load_config
from .robust import S4, TAIL, RobustSettings, design_set, robust_dispatch
from .tariffs import HT_SCOPE
from .runtime import load_user_json

MEAN = "Mean cost"
PILOT_COUNT = 40


@dataclass(frozen=True)
class Selection:
    min_feasibility: float = 0.9
    max_tail_cost: float | None = None
    priority: str = "mean"

    def __post_init__(self):
        _require_finite("Minimum feasibility", self.min_feasibility)
        if not 0 <= self.min_feasibility <= 1 or self.priority not in ("mean","tail"):
            raise ValueError("Use a feasibility fraction between zero and one and choose a financial priority.")
        if self.max_tail_cost is not None:
            _require_finite("Tail cost limit", self.max_tail_cost)


def variants(settings, case):
    """Predeclare one-factor sensitivities and objective choices before evaluation."""
    base = replace(settings, objective="minimax")
    options = {S4: base, TAIL: replace(settings, objective="mean_cvar"),
               MEAN: replace(settings, objective="mean_cvar", tail_weight=0)}
    if settings.reserve_kwh > 0:
        options["Lower battery reserve"] = replace(base, reserve_kwh=0)
    options["Higher battery reserve"] = replace(base, reserve_kwh=base.reserve_kwh + 0.05*case.battery.available_energy_kwh)
    if settings.charge_headroom_kw or settings.discharge_headroom_kw:
        options["Lower battery power headroom"] = replace(base, charge_headroom_kw=0, discharge_headroom_kw=0)
    if case.grid_limits.max_import_kw is not None:
        if settings.import_headroom_kw > 0:
            options["Lower grid headroom"] = replace(base, import_headroom_kw=0)
        options["Higher grid headroom"] = replace(base, import_headroom_kw=base.import_headroom_kw+0.05*case.grid_limits.max_import_kw)
    return options


def _assess(case, conditions, policy, settings, design_contains):
    run = replay_plan(case, conditions, Plan(policy["status"], policy["power_kw"]))
    run["in_design_set"] = design_contains
    run["evaluated"] = policy["power_kw"] is not None
    run["events"] = diagnose(case, conditions, run)
    if "peak_kw" in run and case.grid_limits.max_import_kw is not None:
        run["grid_headroom_kw"] = case.grid_limits.max_import_kw-run["peak_kw"]
        run["maintains_import_margin"] = run["grid_headroom_kw"] >= settings.import_headroom_kw-TOL
    if run.get("end_soc"):
        battery = case.battery
        powers = policy["power_kw"]
        run["battery_reserve_kwh"] = min(run["end_soc"])*battery.available_energy_kwh-battery.min_energy_kwh
        run["charge_headroom_kw"] = battery.max_charge_kw-max(0, -min(powers))
        run["discharge_headroom_kw"] = battery.max_discharge_kw-max(0, max(powers))
    return run


def paired_comparison(rows, candidate, reference, confidence):
    """Compare only feasible priced pairs and retain all-draw reliability differences."""
    pairs = [(r["results"][candidate],r["results"][reference]) for r in rows]
    priced = [(a,b) for a,b in pairs if "operating_cost" in a and "operating_cost" in b]
    differences = [a["operating_cost"]-b["operating_cost"] for a,b in priced]
    extra_wear = [a["incremental_wear"]-b["incremental_wear"] for a,b in priced]
    gained = sum(a["feasible"] and not b["feasible"] for a,b in pairs)
    lost = sum(b["feasible"] and not a["feasible"] for a,b in pairs)
    attempted = (any(a.get("evaluated",True) for a,_ in pairs)
                 and any(b.get("evaluated",True) for _,b in pairs))
    return dict(common=len(priced), cost_delta=distribution(differences,confidence),
                wear_delta=distribution(extra_wear,confidence), gained=gained if attempted else None,
                lost=lost if attempted else None,
                feasibility_delta=(gained-lost)/len(pairs) if attempted else None)


def _stats(results, confidence):
    costs = [r["operating_cost"] for r in results if "operating_cost" in r]
    complete = [r["unserved_load_kwh"] for r in results if "unserved_load_kwh" in r
                and r.get("full_ledger",True) and not any(v["unserved_charge_kwh"]>0 for v in r["violations"])]
    observed = [r["unserved_load_kwh"] for r in results if "unserved_load_kwh" in r]
    benefits = [r["benefit_vs_idle"] for r in results if "benefit_vs_idle" in r]
    regrets = [r["regret"] for r in results if "regret" in r]
    feasible = sum(r["feasible"] for r in results)
    return dict(attempted=len(results), evaluated=sum(r.get("evaluated",True) for r in results),
                feasible=feasible, feasibility=feasible/len(results),
                cost=distribution(costs,confidence),
                expected_cost=mean(costs) if len(costs)==len(results) else None,
                import_margin_compliant=sum(r.get("maintains_import_margin",False) for r in results),
                import_margin_observed=sum("maintains_import_margin" in r for r in results),
                expected_unserved_kwh=mean(complete) if len(complete)==len(results) else None,
                complete_unserved_ledgers=len(complete), observed_unserved_mean_kwh=mean(observed) if observed else None,
                observed_unserved_ledgers=len(observed), benefit_pairs=len(benefits),
                negative_benefit_rate=mean(x < -TOL for x in benefits) if benefits else None,
                regret=distribution(regrets,confidence))


def tradeoff(rows, names, confidence, *, references=()):
    """Use one shared priced set and exclude hindsight from the decision frontier."""
    sampled = {name:_stats([row["results"][name] for row in rows], confidence) for name in names}
    available = [name for name in names if name not in references and sampled[name]["cost"] is not None]
    common = [row for row in rows if available and
              all("operating_cost" in row["results"][key] for key in available)]
    for name, data in sampled.items():
        priced = common and all("operating_cost" in row["results"][name] for row in common)
        data.update(common_priced=len(common) if priced else 0, common_cost=None, nondominated=False)
        if priced:
            data["common_cost"] = distribution([row["results"][name]["operating_cost"] for row in common], confidence)
    for name in available:
        if not common:
            break
        cost, rate = sampled[name]["common_cost"]["mean"], sampled[name]["feasibility"]
        sampled[name]["nondominated"] = not any(
            other != name and sampled[other]["common_cost"]["mean"] <= cost+TOL
            and sampled[other]["feasibility"] >= rate
            and (sampled[other]["common_cost"]["mean"] < cost-TOL or sampled[other]["feasibility"] > rate)
            for other in available
        )
    return sampled


def _meets(summary, selection, minimum_count, import_headroom_kw=0):
    cost = summary["cost"]
    return (summary["attempted"] >= minimum_count and summary["feasibility"] >= selection.min_feasibility
            and cost is not None and cost["n"] >= 20
            and (import_headroom_kw == 0
                 or summary["import_margin_compliant"]/summary["attempted"] >= selection.min_feasibility)
            and (selection.max_tail_cost is None or cost["cvar"] <= selection.max_tail_cost))


def _nominate(case, issued, uncertainty, policies, settings, selection, base):
    pilot = replace(uncertainty, seed=uncertainty.seed ^ 0x5A5A5A5A, count=PILOT_COUNT)
    keys = [name for name,s in settings.items() if policies[name]["power_kw"] is not None
            and s.reserve_kwh >= base.reserve_kwh and s.import_headroom_kw >= base.import_headroom_kw
            and s.charge_headroom_kw >= base.charge_headroom_kw and s.discharge_headroom_kw >= base.discharge_headroom_kw]
    rows = [dict(results={key:_assess(case, actual, policies[key],settings[key],False) for key in keys})
            for _,actual in islice(realized_scenarios(issued,pilot),pilot.count)]
    eligible = [key for key in keys if _meets(
        _stats([row["results"][key] for row in rows],base.confidence),selection,30,base.import_headroom_kw)]
    summary = tradeoff(rows,eligible,base.confidence) if eligible else {}
    if not eligible or summary[eligible[0]]["common_priced"] < 20:
        return None, pilot.seed, summary
    field = "mean" if selection.priority=="mean" else "cvar"
    best = min(summary[key]["common_cost"][field] for key in eligible)
    tied = [key for key in eligible if summary[key]["common_cost"][field] <= best+TOL]
    # For cost ties prefer higher feasibility, then stable preregistered ordering.
    chosen = max(tied,key=lambda key:summary[key]["feasibility"])
    return chosen, pilot.seed, summary


def evaluate_robust(config, settings=RobustSettings(), selection=Selection(), adaptive=AdaptiveSettings()):
    case, issued = config.prepare()
    scenarios = design_set(issued, config.uncertainty, settings.severity)
    options = variants(settings, case)
    policies = {key:robust_dispatch(case,scenarios,value) for key,value in options.items()}
    nominated, pilot_seed, pilot_summary = _nominate(case,issued,config.uncertainty,policies,options,selection,settings)
    actuals = tuple(realized_scenarios(issued,config.uncertainty))
    report, runtime = evaluate_adaptive(config,adaptive,realizations=actuals)
    for scenario, (_,actual) in zip(report["scenarios"],actuals):
        rows = scenario["results"]
        idle, best = rows[IDLE].get("operating_cost"), rows[ORACLE].get("operating_cost")
        member = any(actual==point for _,point in scenarios)
        for key, policy in policies.items():
            row = _assess(case,actual,policy,options[key],member)
            for event in row["events"]:
                event["hindsight_feasible"] = rows[ORACLE]["feasible"]
            if "operating_cost" in row:
                cost = row["operating_cost"]
                if idle is not None:
                    row["benefit_vs_idle"] = idle-cost
                if best is not None:
                    difference = cost-best
                    row["regret"] = 0 if abs(difference)<=1e-6 else difference
            rows[key] = row
    draws = report["scenarios"][:config.uncertainty.count]
    stats = tradeoff(draws,tuple(draws[0]["results"]),settings.confidence,references=(ORACLE,))
    comparisons = {key:paired_comparison(draws,key,ADAPTIVE,settings.confidence) for key in options}
    marginal = {key:paired_comparison(draws,key,S4,settings.confidence) for key in options if key!=S4}
    validated = nominated is not None and _meets(stats[nominated],selection,30,settings.import_headroom_kw)
    return dict(report,schema=3, robust=asdict(settings), selection=asdict(selection),
                designs={name:dict(**policy, settings=asdict(options[name])) for name,policy in policies.items()},
                design_scenarios=[dict(name=name, load_kw=f.profiles.load_kw, solar_kw=f.profiles.solar_kw,
                    tariff=asdict(f.tariff), aging=asdict(f.aging), temperature_c=f.temperature_c)
                    for name,f in scenarios],
                robust_summary=stats, paired_vs_adaptive=comparisons, paired_vs_minimax=marginal,
                recommendation=dict(pilot_candidate=nominated, pilot_seed=pilot_seed, pilot_summary=pilot_summary,
                    status="Passes empirical screens" if validated else "Unavailable",
                    validated_candidate=nominated if validated else None),
                billing_scope=HT_SCOPE if config.tariff_kind==MSEDCL else "Synthetic study-window settlement",
                robust_in_design_count=sum(r["results"][S4]["in_design_set"] for r in draws)), runtime


def export_robust(report):
    return json.dumps(report,allow_nan=False,indent=2)


def load_robust(payload):
    raw = load_user_json(payload)
    if not isinstance(raw,dict) or raw.get("schema")!=3:
        raise ValueError("Expected a Milestone 10 report with schema 3.")
    try:
        config = load_config(json.dumps(dict(schema=1,config=raw["config"])))
        return (config, RobustSettings(**raw["robust"]), Selection(**raw["selection"]),
                AdaptiveSettings(**raw["adaptive"]))
    except (KeyError,TypeError) as exc:
        raise ValueError("Invalid robust experiment configuration.") from exc
