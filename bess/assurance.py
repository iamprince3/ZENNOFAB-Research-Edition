"""Decision Assurance, CVaR, Multi-Model Disagreement, Sensitivity & 4-Arm Experiment Engine (ZENNOFAB V10)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from math import isfinite, sqrt
import random
from statistics import mean, median, pstdev
from time import perf_counter
from typing import Any, Optional, Sequence
import uuid

from .battery import BatterySpec, _require_finite
from .degradation import LinearAgingModel, analyze_degradation
from .dispatch import DispatchFailure, STRATEGIES, TOL, dispatch, settle
from .forecast import Forecast, Uncertainty, realized_scenarios
from .grid import GridLimits
from .profiles import EnergyProfiles
from .risk import IDLE, NO_BATTERY, Plan, assess_replay, plan_dispatch, replay_plan
from .robust import RobustSettings, design_set, robust_dispatch
from .scenarios import OperatingScenario
from .simulation import simulate

MODEL_VERSION = "v10.0.0-assurance"

CLASS_ACCEPT = "Accept for computational review"
CLASS_REVISE = "Revise"
CLASS_REJECT = "Reject"
CLASS_INSUFFICIENT = "Insufficient evidence"


def wilson_ci(feasible_count: int, total_count: int, z: float = 1.96) -> dict[str, Any]:
    """Wilson score interval (Wilson, JASA 1927, DOI 10.1080/01621459.1927.10502953) for binomial feasibility."""
    if total_count <= 0:
        return {"p_hat": None, "low": None, "high": None, "z": z, "n": 0, "method": "wilson_score_empty"}
    n = float(total_count)
    k = max(0.0, min(n, float(feasible_count)))
    p_hat = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p_hat + z2 / (2.0 * n)) / denom
    rad = (z * sqrt((p_hat * (1.0 - p_hat)) / n + z2 / (4.0 * n * n))) / denom
    return {
        "p_hat": round(p_hat, 6),
        "low": round(max(0.0, center - rad), 6),
        "high": round(min(1.0, center + rad), 6),
        "z": z,
        "n": int(total_count),
        "method": "wilson_score_bernoulli",
        "assumption": "Assumes identically distributed independent draws; correlated realizations use conservative block note.",
    }


def compute_cvar(
    costs: Sequence[float],
    probs: Optional[Sequence[float]] = None,
    alpha: float = 0.75,
) -> dict[str, Any]:
    """Rockafellar-Uryasev (2000, DOI 10.21314/JOR.2000.038) discrete CVaR_alpha."""
    _require_finite("Confidence level alpha", alpha)
    if not 0.0 < alpha < 1.0:
        raise ValueError("CVaR confidence level alpha must be in (0, 1).")
    if not costs:
        return {
            "sample_size": 0,
            "confidence_level": alpha,
            "expected_cost": None,
            "median_cost": None,
            "var_alpha": None,
            "cvar_alpha": None,
            "worst_cost": None,
        }
    vals = [float(c) for c in costs]
    for c in vals:
        _require_finite("Scenario cost", c)
    n = len(vals)
    if probs is None:
        w = [1.0 / n] * n
    else:
        if len(probs) != n:
            raise ValueError("Probabilities must match costs length.")
        w = [float(p) for p in probs]
        if any(p < 0 or not isfinite(p) for p in w):
            raise ValueError("Scenario probabilities must be nonnegative and finite.")
        s_w = sum(w)
        if abs(s_w - 1.0) > 1e-6:
            raise ValueError("Scenario probabilities must sum to 1.")

    paired = sorted(zip(vals, w), key=lambda pair: pair[0])
    cum = 0.0
    var_val = paired[-1][0]
    for c, p in paired:
        cum += p
        if cum >= alpha - 1e-12:
            var_val = c
            break

    # Exact Rockafellar-Uryasev evaluation: min_z [z + 1/(1-alpha) * sum(p_s * max(C_s - z, 0))]
    candidates = sorted(set(vals))
    best_cvar = min(
        z + sum(p * max(c - z, 0.0) for c, p in zip(vals, w)) / (1.0 - alpha)
        for z in candidates
    )
    exp_cost = sum(c * p for c, p in zip(vals, w))
    return {
        "sample_size": n,
        "confidence_level": alpha,
        "expected_cost": float(exp_cost),
        "median_cost": float(median(vals)),
        "var_alpha": float(var_val),
        "cvar_alpha": float(best_cvar),
        "worst_cost": float(max(vals)),
        "formula": "min_z [z + 1/(1-alpha) * sum(p_s * max(C_s - z, 0))]",
    }


def classify_decision_assurance(
    *,
    feasible_count: int,
    total_count: int,
    costs: Sequence[float],
    oracle_costs: Optional[Sequence[float]] = None,
    infeasible_count: int = 0,
    hard_constraint_violations: int = 0,
    data_completeness: float = 1.0,
    model_applicable: bool = True,
    cvar_alpha: float = 0.80,
    accept_min_feasibility: float = 0.90,
    revise_min_feasibility: float = 0.70,
    min_completeness: float = 0.95,
    independent_draws: bool = True,
) -> dict[str, Any]:
    """Classify a candidate engineering policy strictly from quantitative verification evidence."""
    thresholds = {
        "accept_min_feasibility": accept_min_feasibility,
        "revise_min_feasibility": revise_min_feasibility,
        "min_completeness": min_completeness,
        "cvar_alpha": cvar_alpha,
    }
    if not model_applicable or total_count <= 0 or data_completeness < min_completeness:
        return {
            "classification": CLASS_INSUFFICIENT,
            "reason": (
                f"Evidence insufficient: total_scenarios={total_count}, completeness={data_completeness:.3f}, "
                f"model_applicable={model_applicable}."
            ),
            "empirical_feasibility": None,
            "wilson_ci_95": wilson_ci(0, 0),
            "risk_metrics": compute_cvar([], alpha=cvar_alpha),
            "regret": {"paired_count": 0, "mean_regret": None, "max_regret": None, "excluded_infeasible": infeasible_count},
            "thresholds": thresholds,
            "disclaimer": "Computational scenario evaluation only; not a certified real-world safety or reliability rating.",
        }

    r_hat = feasible_count / total_count
    ci = wilson_ci(feasible_count, total_count)
    if not independent_draws:
        ci["method"] = "empirical_dependent_bounds_warning"
        ci["assumption"] = "Scenarios are correlated/dependent; Bernoulli Wilson CI is indicative only."

    risk = compute_cvar(costs, alpha=cvar_alpha)
    regret_vals: list[float] = []
    if oracle_costs and len(oracle_costs) == len(costs):
        regret_vals = [float(c) - float(o) for c, o in zip(costs, oracle_costs)]

    if hard_constraint_violations > 0 or infeasible_count == total_count:
        cls = CLASS_REJECT
        reason = f"Rejected: {hard_constraint_violations} hard constraint violations / {infeasible_count}/{total_count} infeasible realizations."
    elif infeasible_count > 0 or r_hat < revise_min_feasibility:
        cls = CLASS_REJECT if r_hat < revise_min_feasibility else CLASS_REVISE
        reason = f"Empirical feasibility {r_hat:.1%} below target threshold ({accept_min_feasibility:.0%}); {infeasible_count} infeasible scenario(s)."
    elif r_hat >= accept_min_feasibility:
        cls = CLASS_ACCEPT
        reason = f"Empirical feasibility {r_hat:.1%} (95% Wilson CI [{ci['low']:.1%}, {ci['high']:.1%}]) meets threshold with zero hard violations."
    else:
        cls = CLASS_REVISE
        reason = f"Empirical feasibility {r_hat:.1%} is between {revise_min_feasibility:.0%} and {accept_min_feasibility:.0%}; tune sizing/reserve."

    return {
        "classification": cls,
        "reason": reason,
        "empirical_feasibility": round(r_hat, 6),
        "feasible_scenarios": feasible_count,
        "total_scenarios": total_count,
        "infeasible_scenarios": infeasible_count,
        "hard_constraint_violations": hard_constraint_violations,
        "data_completeness": round(data_completeness, 6),
        "wilson_ci_95": ci,
        "risk_metrics": risk,
        "regret": {
            "paired_count": len(regret_vals),
            "mean_regret": float(mean(regret_vals)) if regret_vals else None,
            "max_regret": float(max(regret_vals)) if regret_vals else None,
            "excluded_infeasible": infeasible_count,
        },
        "thresholds": thresholds,
        "model_version": MODEL_VERSION,
        "disclaimer": "Simulated feasibility across sampled scenarios is NOT certified real-world grid reliability or safety.",
    }


def evaluate_multimodel_disagreement(
    case: OperatingScenario,
    tariff,
    *,
    aging: LinearAgingModel = LinearAgingModel(),
    temperature_c: float = 25.0,
    uncertainty: Optional[UncertaintyModel] = None,
) -> dict[str, Any]:
    """Compare distinct dispatch models on identical boundary assumptions and expose divergence (Section 19)."""
    target_soc = case.battery.soc_at_energy(case.initial_energy_kwh)
    _, _, std_runs = dispatch(case, tariff, target_soc, STRATEGIES, model=aging, temperature_c=temperature_c)

    models: dict[str, dict[str, Any]] = {}
    dt_h = case.profiles.interval.total_seconds() / 3600.0
    unit = tariff.currency.lower()

    for name, run in std_runs.items():
        if "replay" in run:
            rep = run["replay"]
            deg = run["aging"]
            bill = float(run["costs"][f"bill_{unit}"])
            fade_total = deg.history[-1].cumulative.calendar_loss_fraction + deg.history[-1].cumulative.cycle_loss_fraction if deg.history else 0.0
            models[name] = {
                "feasible": True,
                "bill": bill,
                "power_kw": [float(iv.battery_power_kw) for iv in rep.intervals],
                "soc": [float(s) for _, s in rep.soc_history],
                "degradation_fraction": float(fade_total),
            }
        else:
            models[name] = {"feasible": False, "status": run["status"]}

    # Add Robust Minimax (S4) and Mean-CVaR (S5) over deterministic stress set
    unc = uncertainty or Uncertainty(
        horizon=min(96, len(case.profiles.timestamps)), count=8, seed=7, load_sigma=0.10, solar_sigma=0.15, price_sigma=0.05, aging_sigma=0.10, temperature_sigma=2.0
    )
    forecast_case = Forecast(
        profiles=case.profiles,
        tariff=tariff,
        aging=aging,
        temperature_c=temperature_c,
    )
    dset = design_set(forecast_case, unc, 0.75)
    for label, obj_mode in (("S4 Robust Minimax", "minimax"), ("S5 Mean-CVaR", "mean_cvar")):
        rob = robust_dispatch(case, dset, RobustSettings(severity=0.75, objective=obj_mode, confidence=0.80, tail_weight=0.5))
        if rob.get("power_kw") is None:
            models[label] = {"feasible": False, "status": rob.get("status", "Infeasible")}
            continue
        rep = simulate(
            case.profiles,
            grid_limits=case.grid_limits,
            battery=case.battery,
            initial_energy_kwh=case.initial_energy_kwh,
            battery_power_kw=rob["power_kw"],
        )
        stl = settle(rep, tariff)
        deg = analyze_degradation(rep, aging, temperature_c=temperature_c)
        fade_total = deg.history[-1].cumulative.calendar_loss_fraction + deg.history[-1].cumulative.cycle_loss_fraction if deg.history else 0.0
        models[label] = {
            "feasible": bool(rep.feasible),
            "bill": float(stl["total"]),
            "power_kw": [float(iv.battery_power_kw) for iv in rep.intervals],
            "soc": [float(s) for _, s in rep.soc_history],
            "degradation_fraction": float(fade_total),
        }

    feasible_items = {k: v for k, v in models.items() if v.get("feasible")}
    feasible_costs = [v["bill"] for v in feasible_items.values()]
    feasibility_flags = [bool(v.get("feasible")) for v in models.values()]

    pairwise_kwh: dict[str, float] = {}
    max_soc_diff_pct = 0.0
    names_f = list(feasible_items.keys())
    for i in range(len(names_f)):
        for j in range(i + 1, len(names_f)):
            a, b = feasible_items[names_f[i]], feasible_items[names_f[j]]
            dkwh = sum(abs(pa - pb) * dt_h for pa, pb in zip(a["power_kw"], b["power_kw"]))
            pairwise_kwh[f"{names_f[i]} vs {names_f[j]}"] = round(dkwh, 4)
            s_diff = max(abs(sa - sb) for sa, sb in zip(a["soc"], b["soc"])) * 100.0
            max_soc_diff_pct = max(max_soc_diff_pct, s_diff)

    cost_spread = (max(feasible_costs) - min(feasible_costs)) if len(feasible_costs) >= 2 else 0.0
    cost_std = float(pstdev(feasible_costs)) if len(feasible_costs) >= 2 else 0.0
    deg_vals = [v["degradation_fraction"] for v in feasible_items.values()]
    deg_spread = (max(deg_vals) - min(deg_vals)) if len(deg_vals) >= 2 else 0.0
    ranked = sorted(feasible_items.items(), key=lambda kv: kv[1]["bill"])

    return {
        "model_version": MODEL_VERSION,
        "models": {k: {mk: mv for mk, mv in v.items() if mk not in ("power_kw", "soc")} for k, v in models.items()},
        "model_cost_spread": round(cost_spread, 4),
        "model_cost_std": round(cost_std, 4),
        "max_dispatch_disagreement_kwh": round(max(pairwise_kwh.values()), 4) if pairwise_kwh else 0.0,
        "pairwise_dispatch_disagreement_kwh": pairwise_kwh,
        "max_soc_disagreement_pct": round(max_soc_diff_pct, 4),
        "degradation_spread_fraction": round(deg_spread, 6),
        "feasibility_disagreement": len(set(feasibility_flags)) > 1,
        "ranking": [{"model": k, "bill": round(v["bill"], 2)} for k, v in ranked],
        "material_disagreement_detected": (cost_spread > 0.02 * max(feasible_costs, default=1.0)) or (len(set(feasibility_flags)) > 1),
        "note": "Model differences reflect objective & stress structure rather than independent statistical sampling.",
    }


def _apply_data_quality_disturbance(
    profiles: EnergyProfiles,
    kind: str,
    rng: random.Random,
) -> tuple[EnergyProfiles, dict[str, Any]]:
    """Inject controlled Section 20 disturbances and emit explicit quality metadata."""
    n = len(profiles.load_kw)
    loads = list(profiles.load_kw)
    solars = list(profiles.solar_kw)
    q_meta: dict[str, Any] = {"disturbance": kind, "completeness": 1.0, "duplicate_rate": 0.0, "missing_count": 0, "outlier_count": 0, "bias_kw": 0.0, "unit_mismatch": False, "blocking": False}

    if kind == "clean":
        return profiles, q_meta
    if kind == "missing_intervals":
        missing_idx = sorted(rng.sample(range(n), k=max(1, n // 4)))
        for idx in missing_idx:
            loads[idx] = 0.0  # Naive pipeline coerces gaps to zero unless flagged!
        comp = (n - len(missing_idx)) / n
        q_meta.update({"completeness": comp, "missing_count": len(missing_idx), "blocking": comp < 0.90})
    elif kind == "measurement_bias":
        bias = 0.18 * (sum(loads) / max(1, n))
        loads = [x + bias for x in loads]
        q_meta.update({"bias_kw": round(bias, 3), "completeness": 0.94, "blocking": False})
    elif kind == "outliers":
        idx = n // 2
        loads[idx] = max(loads) * 3.2
        q_meta.update({"outlier_count": 1, "completeness": (n - 1) / n, "blocking": True})
    elif kind == "duplicates":
        if n >= 4:
            loads[1] = loads[0]
            solars[1] = solars[0]
        q_meta.update({"duplicate_rate": 2.0 / max(1, n), "completeness": 0.88, "blocking": True})
    elif kind == "timestamp_shift":
        loads = loads[1:] + loads[:1]
        q_meta.update({"completeness": 0.96, "blocking": False})
    elif kind == "unit_mismatch":
        loads = [x * 1000.0 for x in loads]  # W pasted as kW!
        q_meta.update({"unit_mismatch": True, "completeness": 0.0, "blocking": True})
    return EnergyProfiles(profiles.timestamps, profiles.interval, tuple(loads), tuple(solars)), q_meta


def run_data_quality_experiment(
    case: OperatingScenario,
    tariff,
    *,
    aging: LinearAgingModel = LinearAgingModel(),
    temperature_c: float = 25.0,
    scenario_count: int = 12,
    seed: int = 42,
    disturbance: str = "mixed",
) -> dict[str, Any]:
    """
    Controlled 4-Arm Research Experiment (Section 20):
      Arm A: Deterministic Single-Model (S2 point forecast, naive data acceptance)
      Arm B: Single-Model Uncertainty (S2 MC evaluation)
      Arm C: Multi-Model Uncertainty (S1+S2+S3+S4 without data-quality gate)
      Arm D: Data-Quality-Aware Multi-Model Uncertainty (explicit completeness/unit/duplicate gate + S4/disagreement)
    """
    t0 = perf_counter()
    rng = random.Random(seed)
    horizon = min(96, len(case.profiles.timestamps))
    unc = Uncertainty(horizon=horizon, count=max(6, min(300, scenario_count)), seed=seed, load_sigma=0.14, solar_sigma=0.22, price_sigma=0.08, aging_sigma=0.10, temperature_sigma=2.0)

    clean_forecast = Forecast(profiles=case.profiles, tariff=tariff, aging=aging, temperature_c=temperature_c)
    realizations = list(realized_scenarios(clean_forecast, unc))

    dist_kinds = (
        ["clean", "missing_intervals", "measurement_bias", "outliers", "duplicates", "unit_mismatch"]
        if disturbance == "mixed"
        else [disturbance]
    )
    active_dist = dist_kinds[0] if len(dist_kinds) == 1 else dist_kinds[seed % len(dist_kinds)]
    observed_profiles, quality = _apply_data_quality_disturbance(case.profiles, active_dist, rng)
    obs_case = replace(case, profiles=observed_profiles)
    obs_forecast = replace(clean_forecast, profiles=observed_profiles)

    # Plan under observed data cleanly (fallback gracefully if infeasible under corrupted inputs)
    def safe_plan(target_case, target_fc, strats):
        try:
            return plan_dispatch(target_case, target_fc, strategies=strats)
        except (DispatchFailure, ValueError) as exc:
            return {s: Plan(f"Failed planning: {exc}", None) for s in strats}

    obs_plans = safe_plan(obs_case, obs_forecast, STRATEGIES)
    s2_plan = obs_plans[STRATEGIES[1]]
    s3_plan = obs_plans[STRATEGIES[2]]
    obs_dset = design_set(obs_forecast, unc, 0.75)
    rob_out = robust_dispatch(obs_case, obs_dset, RobustSettings(severity=0.75, objective="minimax"))
    s4_plan = Plan("S4 Robust", rob_out["power_kw"]) if rob_out.get("power_kw") is not None else Plan(rob_out.get("status", "Infeasible"), None)

    # Evaluate true performance against uncorrupted realizations + hindsight oracle reference
    arm_eval: dict[str, list[dict[str, Any]]] = {"A": [], "B": [], "C": [], "D": []}
    oracle_costs: list[float] = []

    for _, actual in realizations:
        or_plan = safe_plan(case, actual, (STRATEGIES[1],))[STRATEGIES[1]]
        or_row = replay_plan(case, actual, replace(or_plan, expected_cost=None))
        or_cost = or_row.get("operating_cost")
        if or_cost is not None:
            oracle_costs.append(float(or_cost))

        r_s2 = replay_plan(case, actual, s2_plan)
        r_s3 = replay_plan(case, actual, s3_plan)
        r_s4 = replay_plan(case, actual, s4_plan)

        # Arm A always "recommends" S2 if deterministic solve returned anything
        arm_eval["A"].append({"recommended": s2_plan.power_kw is not None, "truth_feasible": bool(r_s2["feasible"]), "row": r_s2, "oracle": or_cost})
        # Arm B checks S2 feasibility across draws
        arm_eval["B"].append({"recommended": bool(r_s2["feasible"]), "truth_feasible": bool(r_s2["feasible"]), "row": r_s2, "oracle": or_cost})
        # Arm C checks multi-model agreement (S2 & S3 & S4 feasible)
        c_rec = bool(r_s2["feasible"]) and bool(r_s3["feasible"]) and bool(r_s4["feasible"])
        chosen_c = r_s3 if r_s3["feasible"] else r_s2
        arm_eval["C"].append({"recommended": c_rec, "truth_feasible": bool(chosen_c["feasible"]), "row": chosen_c, "oracle": or_cost})
        # Arm D enforces Data Quality gate BEFORE accepting multi-model S4/S3 policy
        dq_ok = not quality["blocking"] and quality["completeness"] >= 0.90 and not quality["unit_mismatch"]
        d_rec = dq_ok and c_rec
        chosen_d = r_s4 if (dq_ok and r_s4["feasible"]) else chosen_c
        arm_eval["D"].append({"recommended": d_rec, "truth_feasible": bool(chosen_d["feasible"]) if dq_ok else False, "row": chosen_d, "oracle": or_cost})

    summary: dict[str, Any] = {}
    for arm_key, rows in arm_eval.items():
        n = len(rows)
        rec_count = sum(1 for r in rows if r["recommended"])
        false_acc = sum(1 for r in rows if r["recommended"] and (not r["truth_feasible"] or quality["blocking"]))
        false_rej = sum(1 for r in rows if (not r["recommended"]) and r["truth_feasible"] and not quality["blocking"])
        feas_truth = sum(1 for r in rows if r["truth_feasible"])
        costs = [float(r["row"]["operating_cost"]) for r in rows if r["row"].get("operating_cost") is not None]
        regrets = [
            float(r["row"]["operating_cost"]) - float(r["oracle"])
            for r in rows
            if r["row"].get("operating_cost") is not None and r["oracle"] is not None
        ]
        eue = [float(r["row"].get("unserved_load_kwh", 0.0)) for r in rows]
        summary[f"Method_{arm_key}"] = {
            "recommended_count": rec_count,
            "recommendation_coverage": round(rec_count / n, 4),
            "false_acceptance_rate": round(false_acc / n, 4),
            "false_rejection_rate": round(false_rej / n, 4),
            "feasibility_rate": round(feas_truth / n, 4),
            "wilson_ci_95": wilson_ci(feas_truth, n),
            "mean_operating_cost": round(mean(costs), 2) if costs else None,
            "mean_regret": round(mean(regrets), 2) if regrets else None,
            "mean_unserved_energy_kwh": round(mean(eue), 4),
        }

    runtime_ms = round((perf_counter() - t0) * 1000.0, 2)
    return {
        "experiment_id": f"exp_{uuid.uuid4().hex[:12]}",
        "model_version": MODEL_VERSION,
        "seed": seed,
        "scenario_count": len(realizations),
        "injected_disturbance": active_dist,
        "data_quality": quality,
        "arms": summary,
        "runtime_ms": runtime_ms,
        "honest_interpretation": (
            f"Under '{active_dist}', Method D blocked={quality['blocking']} yields FAR={summary['Method_D']['false_acceptance_rate']:.2f} "
            f"vs Method A FAR={summary['Method_A']['false_acceptance_rate']:.2f}; note trade-off with recommendation coverage ({summary['Method_D']['recommendation_coverage']:.2f})."
        ),
    }


def compute_sensitivity_and_resilience(
    case: OperatingScenario,
    tariff,
    *,
    aging: LinearAgingModel = LinearAgingModel(),
    step_fraction: float = 0.10,
) -> dict[str, Any]:
    """Central-difference local sensitivity and ENS resilience indices (Section 23)."""
    target_soc = case.battery.soc_at_energy(case.initial_energy_kwh)

    def eval_cost(c: OperatingScenario, tf) -> Optional[float]:
        try:
            _, _, runs = dispatch(c, tf, target_soc, (STRATEGIES[1],), model=aging)
            r = runs[STRATEGIES[1]]
            if "replay" not in r:
                return None
            return float(r["costs"][f"bill_{tf.currency.lower()}"])
        except (DispatchFailure, ValueError):
            return None

    base_cost = eval_cost(case, tariff)
    sensitivities: list[dict[str, Any]] = []

    if base_cost is not None:
        # 1. Battery capacity perturbation (keep initial_soc fraction unchanged!)
        e0_frac = target_soc
        x_cap = case.battery.nominal_energy_kwh
        h_cap = x_cap * step_fraction
        b_plus = replace(case.battery, nominal_energy_kwh=x_cap + h_cap)
        b_minus = replace(case.battery, nominal_energy_kwh=max(1.0, x_cap - h_cap))
        f_plus = eval_cost(replace(case, battery=b_plus, initial_energy_kwh=e0_frac * b_plus.available_energy_kwh), tariff)
        f_minus = eval_cost(replace(case, battery=b_minus, initial_energy_kwh=e0_frac * b_minus.available_energy_kwh), tariff)
        if f_plus is not None and f_minus is not None:
            df = (f_plus - f_minus) / (2.0 * h_cap)
            norm = (x_cap / base_cost) * df if abs(base_cost) > 1e-9 else None
            sensitivities.append({"parameter": "battery_capacity_kwh", "base_x": x_cap, "central_diff_df_dx": round(df, 4), "normalized_sensitivity": round(norm, 4) if norm is not None else None})

        # 2. Import tariff rate scale
        tf_plus = replace(tariff, buy=tuple(v * (1.0 + step_fraction) for v in tariff.buy))
        tf_minus = replace(tariff, buy=tuple(v * (1.0 - step_fraction) for v in tariff.buy))
        fp = eval_cost(case, tf_plus)
        fm = eval_cost(case, tf_minus)
        if fp is not None and fm is not None:
            df = (fp - fm) / (2.0 * step_fraction)
            norm = (1.0 / base_cost) * df if abs(base_cost) > 1e-9 else None
            sensitivities.append({"parameter": "tariff_multiplier", "base_x": 1.0, "central_diff_df_dx": round(df, 4), "normalized_sensitivity": round(norm, 4) if norm is not None else None})

    # Resilience metrics under grid cap stress (baseline replay vs outage/zero import)
    idle_sched = (0.0,) * len(case.profiles.timestamps)
    base_rep = simulate(
        case.profiles, grid_limits=case.grid_limits, battery=case.battery, initial_energy_kwh=case.initial_energy_kwh, battery_power_kw=idle_sched
    )
    outage_rep = simulate(
        case.profiles,
        grid_limits=GridLimits(max_import_kw=0.0, max_export_kw=case.grid_limits.max_export_kw),
        battery=case.battery,
        initial_energy_kwh=case.initial_energy_kwh,
        battery_power_kw=idle_sched,
    )
    dt_h = case.profiles.interval.total_seconds() / 3600.0
    lol_intervals = sum(1 for iv in outage_rep.intervals if iv.unserved_load_kwh > TOL)

    return {
        "model_version": MODEL_VERSION,
        "base_cost": round(base_cost, 2) if base_cost is not None else None,
        "currency": tariff.currency,
        "sensitivities": sensitivities,
        "resilience": {
            "grid_connected_ens_kwh": round(base_rep.totals.unserved_load_kwh, 4),
            "islanded_stress_ens_kwh": round(outage_rep.totals.unserved_load_kwh, 4),
            "islanded_loss_of_load_hours": round(lol_intervals * dt_h, 4),
            "islanded_loss_of_load_events": lol_intervals,
            "scope_note": "Simulated outage scenario metrics only; NOT utility reliability indices (SAIDI/SAIFI/LOLP).",
        },
    }
