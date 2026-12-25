"""Compare paired outcomes and reproduce adaptive experiments from saved inputs."""
from dataclasses import asdict, dataclass, replace
import json
from statistics import mean

from .adaptive import ADAPTIVE, adaptive_dispatch, diagnose
from .battery import _require_finite
from .dispatch import STRATEGIES, TOL
from .forecast import realized_scenarios
from .risk import IDLE, NO_BATTERY, Plan, distribution, plan_dispatch, replay_plan
from .risk_experiment import MSEDCL, load_config
from .runtime import load_user_json
from .tariffs import HT_SCOPE, ORDER
from .version import VERSION

ORACLE = "Perfect-foresight S3"
FROZEN = STRATEGIES[2]
POLICIES = (*STRATEGIES, ADAPTIVE, IDLE, NO_BATTERY, ORACLE)


@dataclass(frozen=True)
class AdaptiveSettings:
    update_every: int = 1
    cost_overrun: float = 10.0

    def __post_init__(self):
        if type(self.update_every) is not int or not 1 <= self.update_every <= 96:
            raise ValueError("Forecast update frequency must be an interval count from 1 to 96.")
        _require_finite("Cost overrun threshold", self.cost_overrun)
        if self.cost_overrun < 0:
            raise ValueError("Cost overrun threshold must be nonnegative.")


def compare(rows):
    """Outcome counts use all draws. Money uses explicit feasible pairs."""
    if not rows:
        raise ValueError("At least one simulated realization is required.")
    matrix = {}
    for key in POLICIES:
        cases = [item["results"][key] for item in rows]
        costs = [r["operating_cost"] for r in cases if "operating_cost" in r]
        benefits = [r["benefit_vs_idle"] for r in cases if "benefit_vs_idle" in r]
        regrets = [r["regret"] for r in cases if "regret" in r]
        eue = [r["unserved_load_kwh"] for r in cases if r.get("shortfall_complete")]
        observed = [r["unserved_load_kwh"] for r in cases if "unserved_load_kwh" in r]
        terminal = [r for r in cases if key != NO_BATTERY and "terminal_deviation_kwh" in r
                    and r.get("shortfall_complete")]
        matrix[key] = dict(attempted=len(cases), feasible=sum(r["feasible"] for r in cases),
            feasibility_rate=mean(r["feasible"] for r in cases),
            mean_operating_cost=mean(costs) if len(costs)==len(cases) else None,
            conditional_cost=distribution(costs), benefit_pairs=len(benefits),
            negative_benefit_frequency=mean(b < -TOL for b in benefits) if benefits else None,
            loss_vs_idle=distribution([-b for b in benefits]), regret=distribution(regrets),
            expected_unserved_energy_kwh=mean(eue) if len(eue)==len(cases) else None,
            full_shortfall_cases=len(eue), mean_observed_unserved_kwh=mean(observed) if observed else None,
            observed_shortfall_cases=len(observed), terminal_evaluated=len(terminal),
            terminal_compliant=sum(abs(r["terminal_deviation_kwh"]) <= TOL for r in terminal))
    pairs = [(x["results"][FROZEN], x["results"][ADAPTIVE]) for x in rows]
    comparable = [(f["operating_cost"], a["operating_cost"]) for f,a in pairs
                  if "operating_cost" in f and "operating_cost" in a]
    frozen_failed = sum(not f["feasible"] for f,_ in pairs)
    recovered = sum(not f["feasible"] and a["feasible"] for f,a in pairs)
    worsened = sum(f["feasible"] and not a["feasible"] for f,a in pairs)
    return dict(strategies=matrix, oracle_infeasible=len(rows)-matrix[ORACLE]["feasible"], pairing=dict(
        paired_costs=len(comparable), frozen_mean=mean(f for f,_ in comparable) if comparable else None,
        adaptive_mean=mean(a for _,a in comparable) if comparable else None,
        improvement=distribution([f-a for f,a in comparable]),
        adaptive_loss=distribution([a-f for f,a in comparable]),
        frozen_failed=frozen_failed, recovered=recovered, worsened=worsened,
        recovery_rate=recovered/frozen_failed if frozen_failed else None))


def evaluate_adaptive(config, settings=AdaptiveSettings(), *, realizations=None):
    """Share the same seeded realization across all seven policies."""
    case, issued = config.prepare()
    plans = plan_dispatch(case, issued)
    zero = Plan("Idle", (0.0,)*config.uncertainty.horizon)
    scenarios, timings = [], []
    if realizations is None:
        realizations = realized_scenarios(issued, config.uncertainty)
    for name, actual in realizations:
        rows = {s: replay_plan(case, actual, plan) for s,plan in plans.items()}
        rows[IDLE] = replay_plan(case, actual, zero)
        rows[NO_BATTERY] = replay_plan(case, actual, zero, installed=False)
        oracle = plan_dispatch(case, actual, (FROZEN,))[FROZEN]
        rows[ORACLE] = replay_plan(case, actual, replace(oracle, expected_cost=None))
        rows[ADAPTIVE], elapsed = adaptive_dispatch(case, issued, actual, update_every=settings.update_every,
            initial_plan=plans[FROZEN], cost_threshold=settings.cost_overrun)
        timings.extend(elapsed)
        idle = rows[IDLE].get("operating_cost")
        no_battery = rows[NO_BATTERY].get("operating_cost")
        best = rows[ORACLE].get("operating_cost")
        for key, row in rows.items():
            if key != ADAPTIVE:
                row["events"] = diagnose(case, actual, row,
                    plans[key].expected_cost if key in plans else None, settings.cost_overrun)
            for event in row["events"]:
                event["hindsight_feasible"] = rows[ORACLE]["feasible"] if key != ORACLE else None
            # A frozen ledger after unsupplied charging can rely on hypothetical stored energy.
            row["shortfall_complete"] = ("unserved_load_kwh" in row
                and row.get("full_ledger", True) and not any(v["unserved_charge_kwh"] > 0 for v in row["violations"]))
            if "operating_cost" not in row or key == NO_BATTERY:
                continue
            if idle is not None:
                row["benefit_vs_idle"] = idle-row["operating_cost"]
            if no_battery is not None:
                row["benefit_vs_uninstalled"] = no_battery-row["installed_total"]
            if best is not None:
                gap = row["operating_cost"]-best
                row["regret"] = 0.0 if abs(gap) <= 1e-6 else gap
        scenarios.append(dict(name=name, load_kw=actual.profiles.load_kw, solar_kw=actual.profiles.solar_kw,
            import_rates=actual.tariff.buy, temperature_c=actual.temperature_c,
            calendar_rate=actual.aging.calendar_loss_per_year, cycle_rate=actual.aging.cycle_loss_per_efc,
            oracle_power_kw=oracle.power_kw, results=rows))
    report = dict(schema=2, version=VERSION, source="Synthetic industrial profiles and forecast revisions",
        config=asdict(config), adaptive=asdict(settings), currency=issued.tariff.currency,
        billing_scope=HT_SCOPE if config.tariff_kind == MSEDCL else "Hypothetical study-window settlement",
        tariff_source=ORDER if config.tariff_kind == MSEDCL else "User-configured synthetic rates",
        issued=dict(utc=[t.isoformat() for t in issued.profiles.timestamps],
                    load_kw=issued.profiles.load_kw, solar_kw=issued.profiles.solar_kw,
                    import_rates=issued.tariff.buy),
        plans={s:asdict(plan) for s,plan in plans.items()}, scenarios=scenarios,
        summary=compare(scenarios[:config.uncertainty.count]))
    return report, distribution(timings)


def export_adaptive(report):
    """Deterministic export. Machine-dependent timings are reported separately."""
    return json.dumps(report, allow_nan=False, indent=2)


def load_adaptive(payload):
    """Accept a V3 report and verify its saved configuration."""
    raw = load_user_json(payload)
    if not isinstance(raw, dict) or raw.get("schema") != 2:
        raise ValueError("Expected a Milestone 09 experiment JSON with schema 2.")
    try:
        config = load_config(json.dumps(dict(schema=1, config=raw["config"])))
        return config, AdaptiveSettings(**raw["adaptive"])
    except (KeyError, TypeError) as exc:
        raise ValueError("Adaptive experiment configuration is missing or invalid.") from exc
