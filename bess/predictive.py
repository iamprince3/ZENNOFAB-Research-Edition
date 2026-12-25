"""ZENNO 5.0 Predictive Intelligence scientific engine.

Strictly CPU-runnable, zero external API calls, causal rolling-origin
verification without future leakage, conformal prediction intervals,
deterministic AI Trust diagnostics, statistical/ML battery anomaly detection,
counterfactual dispatch evaluation, and prediction-to-decision verification.
"""

from __future__ import annotations

from dataclasses import asdict
from math import cos, pi, sin, sqrt
import time
from typing import Any, Optional, Sequence

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor, IsolationForest, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from bess.battery import BatterySpec
from bess.degradation import LinearAgingModel, analyze_degradation
from bess.digital_twin import ECMParams, ThermalParams, compare_soc_estimators, simulate_ecm_thermal
from bess.dispatch import STRATEGIES, Tariff, dispatch, settle
from bess.experiment import stored_energy_at_soc
from bess.grid import GridLimits
from bess.metrics import analyze
from bess.profiles import EnergyProfiles
from bess.scenarios import OperatingScenario
from bess.simulation import simulate

SUPPORTED_HORIZONS_H = (1, 6, 24, 48, 168)
SUPPORTED_TARGETS = (
    "load_kw",
    "solar_kw",
    "wind_kw",
    "ambient_temp_c",
    "net_load_kw",
    "peak_demand_kw",
    "battery_temp_c",
)


def _safe_mape(y_true: np.ndarray, y_pred: np.ndarray, min_denom: float = 1.0) -> tuple[Optional[float], str]:
    mask = np.abs(y_true) >= min_denom
    if not np.any(mask):
        return None, f"MAPE omitted because all observed magnitudes are below {min_denom} (avoids zero-division distortion)."
    frac = float(np.mean(mask))
    val = float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100.0)
    note = "Computed over nonzero target steps >= 1.0." if frac == 1.0 else f"Computed over {frac*100:.1f}% of steps where |y| >= {min_denom}."
    return round(val, 3), note


def _build_feature_row(history: np.ndarray, idx: int, steps_per_day: int) -> np.ndarray:
    """Strictly causal tabular lag & calendar features constructed using history[:idx+1] only."""
    last = float(history[idx])
    lag1 = float(history[idx - 1]) if idx >= 1 else last
    lag2 = float(history[idx - 2]) if idx >= 2 else lag1
    lag_day = float(history[idx - steps_per_day + 1]) if idx + 1 >= steps_per_day else last
    win_start = max(0, idx - min(6, steps_per_day) + 1)
    roll_mean = float(np.mean(history[win_start : idx + 1]))
    roll_std = float(np.std(history[win_start : idx + 1]))
    tod_pos = ((idx + 1) % max(1, steps_per_day)) / max(1, steps_per_day)
    return np.array(
        [
            last,
            lag1,
            lag2,
            lag_day,
            roll_mean,
            roll_std,
            sin(2.0 * pi * tod_pos),
            cos(2.0 * pi * tod_pos),
        ],
        dtype=float,
    )


def _fit_one_step_models(
    train_series: np.ndarray,
    steps_per_day: int,
) -> dict[str, Any]:
    """Train strictly causal multi-model 1-step-ahead predictors on train_series."""
    min_hist = 4
    xs: list[np.ndarray] = []
    ys: list[float] = []
    for i in range(min_hist, len(train_series) - 1):
        xs.append(_build_feature_row(train_series, i, steps_per_day))
        ys.append(float(train_series[i + 1]))
    X = np.vstack(xs) if xs else np.zeros((1, 8), dtype=float)
    y = np.array(ys, dtype=float) if ys else np.array([float(train_series[-1])], dtype=float)

    scaler = StandardScaler()
    Xs = scaler.fit_transform(X)

    ridge = Ridge(alpha=2.0)
    ridge.fit(Xs, y)

    rf = RandomForestRegressor(n_estimators=36, max_depth=6, min_samples_leaf=2, random_state=42)
    rf.fit(X, y)

    gbr = GradientBoostingRegressor(n_estimators=48, max_depth=3, learning_rate=0.08, random_state=42)
    gbr.fit(X, y)

    return {
        "scaler": scaler,
        "ridge": ridge,
        "rf": rf,
        "gbr": gbr,
        "steps_per_day": steps_per_day,
    }


def _recursive_predict(
    model_bundle: Optional[dict[str, Any]],
    model_key: str,
    prefix_history: np.ndarray,
    horizon_steps: int,
    steps_per_day: int,
    *,
    nonnegative: bool = True,
) -> np.ndarray:
    """Strictly causal iterative multi-step forecast using only prefix_history."""
    buf = list(float(v) for v in prefix_history)
    preds: list[float] = []
    for h in range(horizon_steps):
        if model_key == "persistence":
            yhat = buf[-1]
        elif model_key == "seasonal_naive":
            look = len(buf) - steps_per_day
            yhat = buf[look] if look >= 0 else buf[-1]
        elif model_key == "holt_trend":
            alpha, beta = 0.45, 0.15
            window = buf[-min(len(buf), max(4, steps_per_day)) :]
            level = window[0]
            trend = 0.0
            for val in window[1:]:
                prev_lvl = level
                level = alpha * val + (1.0 - alpha) * (level + trend)
                trend = beta * (level - prev_lvl) + (1.0 - beta) * trend
            yhat = level + trend
        else:
            assert model_bundle is not None
            arr = np.array(buf, dtype=float)
            feat = _build_feature_row(arr, len(arr) - 1, steps_per_day).reshape(1, -1)
            if model_key == "ridge":
                yhat = float(model_bundle["ridge"].predict(model_bundle["scaler"].transform(feat))[0])
            elif model_key == "random_forest":
                yhat = float(model_bundle["rf"].predict(feat)[0])
            elif model_key == "gradient_boosting":
                yhat = float(model_bundle["gbr"].predict(feat)[0])
            else:
                raise ValueError(f"Unsupported forecast model key '{model_key}'.")
        if nonnegative:
            yhat = max(0.0, yhat)
        preds.append(round(float(yhat), 4))
        buf.append(float(yhat))
    return np.array(preds, dtype=float)


def evaluate_ai_trust(
    series: Sequence[float],
    *,
    horizon_steps: int,
    interval_minutes: float,
    validation_errors: Sequence[float],
    pi_target_coverage: float = 0.90,
    pi_observed_coverage: Optional[float] = None,
    provenance: str = "UNKNOWN",
) -> dict[str, Any]:
    """Deterministic documented AI Trust Engine (no fabricated confidence %).

    Produces one of: 'Supported', 'Limited evidence', 'High uncertainty',
    'Outside validated domain', or 'Insufficient data'.
    """
    arr = np.asarray(series, dtype=float)
    n = len(arr)
    iv_min = max(1e-6, float(interval_minutes))
    steps_per_hour = max(1e-6, 60.0 / iv_min)
    horizon_h = horizon_steps / steps_per_hour
    history_h = n / steps_per_hour

    finite_mask = np.isfinite(arr)
    missing_fraction = float(1.0 - np.mean(finite_mask)) if n > 0 else 1.0
    clean = arr[finite_mask]

    reasons: list[str] = []
    recommendations: list[str] = []

    if n < 16 or len(clean) < 16:
        return {
            "trust_state": "Insufficient data",
            "applicable": False,
            "missing_fraction": round(missing_fraction, 4),
            "history_hours": round(history_h, 2),
            "horizon_hours": round(horizon_h, 2),
            "extrapolation_ratio": round(horizon_h / max(history_h, 1e-6), 2),
            "distribution_shift_z": None,
            "error_deterioration_ratio": None,
            "pi_coverage_observed": pi_observed_coverage,
            "reasons": [f"Only {len(clean)} valid observations available; minimum 16 steps required for rolling evaluation."],
            "recommendations": ["Import >= 48–168 hours of timestamped history in Data Center before trusting ML forecasts."],
            "rule_boundary": "Documented deterministic trust rules; does not invent heuristic confidence percentages.",
        }

    # Check distribution shift between early train split and recent holdout tail
    split = max(8, int(0.65 * len(clean)))
    head = clean[:split]
    tail = clean[split:] if split < len(clean) else clean[-4:]
    head_std = float(np.std(head))
    shift_z = abs(float(np.mean(tail)) - float(np.mean(head))) / max(head_std, 1e-6)

    # Check error deterioration across chronological holdout
    errs = np.abs(np.asarray(validation_errors, dtype=float)) if len(validation_errors) >= 4 else np.array([0.0])
    half = max(1, len(errs) // 2)
    err_early = float(np.mean(errs[:half]))
    err_late = float(np.mean(errs[half:])) if len(errs) > half else err_early
    err_ratio = err_late / max(err_early, 1e-6) if err_early > 1e-6 else 1.0

    extrap_ratio = horizon_h / max(history_h, 1e-6)
    cov_gap = (pi_target_coverage - pi_observed_coverage) if pi_observed_coverage is not None else 0.0

    state = "Supported"
    if missing_fraction > 0.05:
        state = "Insufficient data"
        reasons.append(f"Missing/non-finite observations = {missing_fraction*100:.1f}% (> 5% limit).")
        recommendations.append("Clean gaps or re-export telemetry before forecasting.")
    if extrap_ratio > 0.50:
        state = "Outside validated domain"
        reasons.append(f"Requested {horizon_h:.1f}h horizon exceeds 50% of {history_h:.1f}h observed history.")
        recommendations.append(f"Supply >= {max(48, int(horizon_h * 3))} hours of continuous history for multi-day forecasts.")
    if shift_z > 1.75:
        if state == "Supported":
            state = "Outside validated domain"
        reasons.append(f"Recent distribution shift z={shift_z:.2f} (> 1.75 SD vs baseline history).")
        recommendations.append("Recalibrate models on recent operating regime or add exogenous schedule context.")
    if cov_gap > 0.12 or err_ratio > 1.65:
        if state == "Supported":
            state = "High uncertainty"
        if cov_gap > 0.12:
            reasons.append(f"Empirical PI coverage {pi_observed_coverage*100:.1f}% falls >12 pp below {pi_target_coverage*100:.0f}% target.")
        if err_ratio > 1.65:
            reasons.append(f"Error grew {err_ratio:.2f}x from early validation to late holdout window.")
        recommendations.append("Trigger controlled forecast recalibration or inspect regime disturbances.")
    if state == "Supported" and ("SYNTHETIC" in provenance.upper() or history_h < 72):
        state = "Limited evidence"
        if "SYNTHETIC" in provenance.upper():
            reasons.append(f"Dataset provenance is {provenance} (not measured site metering).")
        if history_h < 72:
            reasons.append(f"History spans {history_h:.1f}h (< 72h recommended for seasonal cycle generalization).")
        recommendations.append("Upload >= 7 days of metered site history for seasonal calibration verification.")

    if not reasons:
        reasons.append("Chronological residual variance, missing ratio, and horizon support fall within documented thresholds.")
        recommendations.append("Continue tracking rolling forecast error against incoming measurements.")

    return {
        "trust_state": state,
        "applicable": state in ("Supported", "Limited evidence", "High uncertainty"),
        "missing_fraction": round(missing_fraction, 4),
        "history_hours": round(history_h, 2),
        "horizon_hours": round(horizon_h, 2),
        "extrapolation_ratio": round(extrap_ratio, 3),
        "distribution_shift_z": round(shift_z, 3),
        "error_deterioration_ratio": round(err_ratio, 3),
        "pi_coverage_observed": round(float(pi_observed_coverage), 4) if pi_observed_coverage is not None else None,
        "reasons": reasons,
        "recommendations": recommendations,
        "rule_boundary": "Deterministic trust rules (missing <=5%, shift z<=1.75, extrap<=0.50, cov gap<=12pp); never invents heuristic confidence %.",
    }


def run_forecasting_lab(
    series: Sequence[float],
    timestamps_utc: Sequence[str],
    *,
    target: str = "load_kw",
    horizon_hours: float = 24.0,
    interval_minutes: float = 60.0,
    provenance: str = "UNKNOWN",
    bootstrap_paths: int = 12,
    seed: int = 42,
) -> dict[str, Any]:
    """Run causal rolling-origin forecasting comparison + conformal PI + bootstrap scenarios + AI Trust."""
    t0 = time.perf_counter()
    if target not in SUPPORTED_TARGETS:
        raise ValueError(f"Unsupported forecast target '{target}'. Supported: {', '.join(SUPPORTED_TARGETS)}.")
    iv_min = float(interval_minutes)
    if iv_min <= 0 or not np.isfinite(iv_min):
        raise ValueError("interval_minutes must be positive.")

    y = np.asarray(series, dtype=float)
    n = len(y)
    steps_per_hour = max(1.0, 60.0 / iv_min)
    steps_per_day = max(2, min(1440, int(round(24.0 * 60.0 / iv_min))))
    raw_h_steps = max(1, int(round(float(horizon_hours) * 60.0 / iv_min)))
    horizon_capped = raw_h_steps > 720
    horizon_steps = min(720, raw_h_steps)

    if not np.all(np.isfinite(y)):
        raise ValueError("Forecast input series contains NaN or Inf values; inspect data quality first.")
    if n < 12:
        raise ValueError(f"At least 12 intervals required for rolling-origin evaluation (got {n}).")

    # Enforce honest history guard for multi-day 168h horizon
    if horizon_hours >= 168 and n < steps_per_day * 3:
        raise ValueError(
            f"168-hour horizon requires at least {steps_per_day * 3} historical steps (3 days at {iv_min:g} min); got {n}."
        )

    nonnegative = target not in ("battery_temp_c", "ambient_temp_c", "net_load_kw")

    # Chronological rolling-origin evaluation across the trailing validation tail
    train_end = max(8, int(round(0.65 * n)))
    if train_end >= n - 1:
        train_end = n - 2
    train_arr = y[:train_end]
    eval_arr = y[train_end:]

    bundle = _fit_one_step_models(train_arr, steps_per_day)

    model_specs = (
        ("persistence", "Persistence Baseline"),
        ("seasonal_naive", "Seasonal Naive Baseline"),
        ("holt_trend", "Statistical Exponential Trend"),
        ("ridge", "Ridge Autoregressive"),
        ("random_forest", "Random Forest Regressor"),
        ("gradient_boosting", "Gradient Boosting Regressor"),
    )

    model_results: list[dict[str, Any]] = []
    best_model_key = "persistence"
    best_rmse = float("inf")
    best_residuals = np.zeros(max(1, len(eval_arr)), dtype=float)

    eval_len = len(eval_arr)
    eval_stride = max(1, eval_len // 480)
    eval_indices = list(range(train_end, n, eval_stride))
    eval_target_arr = np.asarray([float(y[idx]) for idx in eval_indices], dtype=float)

    for key, label in model_specs:
        m_t0 = time.perf_counter()
        preds_eval: list[float] = []
        for idx in eval_indices:
            # Strict causality: only y[:idx] is visible when predicting step idx
            yhat = float(_recursive_predict(bundle, key, y[:idx], 1, steps_per_day, nonnegative=nonnegative)[0])
            preds_eval.append(yhat)
        preds_np = np.asarray(preds_eval, dtype=float)
        resids = eval_target_arr - preds_np
        abs_resids = np.abs(resids)
        mae = float(np.mean(abs_resids))
        rmse = float(np.sqrt(np.mean(resids ** 2)))
        bias = float(np.mean(preds_np - eval_target_arr))
        mape, mape_note = _safe_mape(eval_target_arr, preds_np)

        # Split conformal empirical interval (calibrating q90 on first half of residuals, checking on second half)
        cal_cut = max(1, len(abs_resids) // 2)
        q90 = float(np.quantile(abs_resids[:cal_cut], 0.90)) if len(abs_resids) > 1 else float(abs_resids[0])
        test_res = abs_resids[cal_cut:] if cal_cut < len(abs_resids) else abs_resids
        cov90 = float(np.mean(test_res <= q90)) if len(test_res) > 0 else 1.0
        stab = float(np.std(np.diff(preds_np))) if len(preds_np) >= 2 else 0.0
        m_ms = (time.perf_counter() - m_t0) * 1000.0

        # Out-of-sample future point forecast over horizon_steps
        fut = _recursive_predict(bundle, key, y, horizon_steps, steps_per_day, nonnegative=nonnegative)

        model_results.append({
            "model_key": key,
            "model_name": label,
            "mae": round(mae, 4),
            "rmse": round(rmse, 4),
            "bias": round(bias, 4),
            "mape_pct": mape,
            "mape_note": mape_note,
            "pi_90_halfwidth": round(q90, 4),
            "pi_90_coverage": round(cov90, 4),
            "forecast_stability_sd": round(stab, 4),
            "runtime_ms": round(m_ms, 2),
            "eval_predictions": [round(float(v), 4) for v in preds_np],
            "future_point_forecast": [round(float(v), 4) for v in fut],
        })
        if rmse < best_rmse:
            best_rmse = rmse
            best_model_key = key
            best_residuals = resids

    best_entry = next(m for m in model_results if m["model_key"] == best_model_key)
    baseline_rmse = model_results[0]["rmse"]
    ml_beats_persistence = best_model_key not in ("persistence", "seasonal_naive")

    # Conformal multi-step intervals growing with sqrt(h) residual accumulation + Quantile GBR envelope
    point_fut = np.asarray(best_entry["future_point_forecast"], dtype=float)
    abs_pool = np.abs(best_residuals)
    q80_step1 = float(np.quantile(abs_pool, 0.80))
    q90_step1 = float(np.quantile(abs_pool, 0.90))
    scale_factors = np.array([sqrt(1.0 + 0.12 * min(h, steps_per_day)) for h in range(horizon_steps)], dtype=float)
    lo_90 = np.maximum(0.0, point_fut - q90_step1 * scale_factors) if nonnegative else point_fut - q90_step1 * scale_factors
    hi_90 = point_fut + q90_step1 * scale_factors
    lo_80 = np.maximum(0.0, point_fut - q80_step1 * scale_factors) if nonnegative else point_fut - q80_step1 * scale_factors
    hi_80 = point_fut + q80_step1 * scale_factors

    # Moving-block bootstrap scenarios preserving temporal error dependence
    rng = np.random.default_rng(seed)
    block_len = min(4, max(1, len(best_residuals)))
    scenarios: list[list[float]] = []
    for _ in range(max(4, min(bootstrap_paths, 24))):
        sampled_noise: list[float] = []
        while len(sampled_noise) < horizon_steps:
            start = int(rng.integers(0, max(1, len(best_residuals) - block_len + 1)))
            sampled_noise.extend(float(v) for v in best_residuals[start : start + block_len])
        path = point_fut + np.asarray(sampled_noise[:horizon_steps], dtype=float)
        if nonnegative:
            path = np.maximum(0.0, path)
        scenarios.append([round(float(v), 4) for v in path])

    trust = evaluate_ai_trust(
        y,
        horizon_steps=horizon_steps,
        interval_minutes=iv_min,
        validation_errors=best_residuals,
        pi_target_coverage=0.90,
        pi_observed_coverage=best_entry["pi_90_coverage"],
        provenance=provenance,
    )

    if iv_min < 1.0:
        future_step_labels = [f"+{round((i + 1) * iv_min * 60.0, 2):g}s" for i in range(horizon_steps)]
    else:
        future_step_labels = [f"+{round((i + 1) * iv_min / 60.0, 2):g}h" for i in range(horizon_steps)]
    actual_horizon_h = round(horizon_steps * iv_min / 60.0, 6)
    elapsed_history_s = round(n * iv_min * 60.0, 3)
    runtime_ms = (time.perf_counter() - t0) * 1000.0
    return {
        "target": target,
        "provenance": provenance,
        "is_synthetic": "SYNTHETIC" in provenance.upper(),
        "horizon_hours": actual_horizon_h,
        "requested_horizon_hours": horizon_hours,
        "horizon_capped": horizon_capped,
        "horizon_steps": horizon_steps,
        "interval_minutes": round(iv_min, 6),
        "interval_seconds": round(iv_min * 60.0, 3),
        "elapsed_history_seconds": elapsed_history_s,
        "history_count": n,
        "train_split_index": train_end,
        "selected_model_key": best_model_key,
        "selected_model_name": best_entry["model_name"],
        "selected_rmse": best_entry["rmse"],
        "selected_mae": best_entry["mae"],
        "ml_beats_persistence": ml_beats_persistence,
        "baseline_comparison_note": (
            f"{best_entry['model_name']} improved holdout RMSE ({best_entry['rmse']:.3f} vs Persistence {baseline_rmse:.3f})."
            if ml_beats_persistence
            else f"Baseline ({best_entry['model_name']}, RMSE {best_entry['rmse']:.3f}) matched or outperformed complex ML on this history."
        ),
        "models": model_results,
        "history_timestamps": list(timestamps_utc[-2000:]),
        "history_values": [round(float(v), 4) for v in y[-2000:]],
        "eval_timestamps": [timestamps_utc[idx] for idx in eval_indices],
        "eval_actuals": [round(float(v), 4) for v in eval_target_arr],
        "future_labels": future_step_labels,
        "point_forecast": [round(float(v), 4) for v in point_fut],
        "pi_90_lower": [round(float(v), 4) for v in lo_90],
        "pi_90_upper": [round(float(v), 4) for v in hi_90],
        "pi_80_lower": [round(float(v), 4) for v in lo_80],
        "pi_80_upper": [round(float(v), 4) for v in hi_80],
        "pi_mean_width_90": round(float(np.mean(hi_90 - lo_90)), 4),
        "bootstrap_scenarios": scenarios,
        "uncertainty_disclaimer": "Prediction intervals are empirical conformal/residual bands calibrated on historical split errors; they are NOT guaranteed hard safety bounds.",
        "trust": trust,
        "runtime_ms": round(runtime_ms, 2),
    }


def analyze_battery_anomalies(
    time_s: Sequence[float],
    current_a: Sequence[float],
    voltage_v: Sequence[float],
    temperature_c: Optional[Sequence[float]] = None,
    *,
    ecm_params: Optional[ECMParams] = None,
    thermal_params: Optional[ThermalParams] = None,
    provenance: str = "SYNTHETIC_VIT_ANOMALY_BENCHMARK",
) -> dict[str, Any]:
    """Detect statistical/ML anomalies on V-I-T telemetry without equating them to physical fault diagnosis."""
    t0 = time.perf_counter()
    t_arr = np.asarray(time_s, dtype=float)
    i_arr = np.asarray(current_a, dtype=float)
    v_arr = np.asarray(voltage_v, dtype=float)
    temp_arr = np.asarray(temperature_c, dtype=float) if temperature_c is not None else np.full_like(t_arr, 25.0)
    n = len(t_arr)
    if n < 12 or not (len(i_arr) == n and len(v_arr) == n and len(temp_arr) == n):
        raise ValueError("Anomaly detection requires >= 12 matching time, current, voltage, and temperature samples.")

    ecm = ecm_params or ECMParams()
    therm = thermal_params or ThermalParams()

    # Data quality audit
    nan_count = int(np.sum(~np.isfinite(i_arr) | ~np.isfinite(v_arr) | ~np.isfinite(temp_arr)))
    flat_v = bool(n >= 5 and np.allclose(v_arr, v_arr[0], atol=1e-6))
    dt_diffs = np.diff(t_arr)
    non_monotonic = int(np.sum(dt_diffs <= 0))

    # Digital Twin model residual monitoring
    sim = simulate_ecm_thermal(t_arr.tolist(), i_arr.tolist(), ecm, therm, initial_soc=0.72)
    v_pred = np.asarray(sim["terminal_voltage_v"], dtype=float)
    v_resid = v_arr - v_pred
    med = float(np.median(v_resid))
    mad = float(np.median(np.abs(v_resid - med)))
    robust_sigma = max(1.4826 * mad, 0.005)
    z_resid = np.abs(v_resid - med) / robust_sigma
    resid_flags = z_resid > 3.5

    # Thermal change-point (CUSUM on temperature rise rate)
    dT = np.diff(temp_arr, prepend=temp_arr[0])
    dT_mean = float(np.mean(dT))
    cusum_pos = np.zeros(n, dtype=float)
    for k in range(1, n):
        cusum_pos[k] = max(0.0, cusum_pos[k - 1] + (dT[k] - dT_mean - 0.15))
    thermal_cp_flags = cusum_pos > 2.0

    # Isolation Forest unsupervised multivariate screening
    dV = np.diff(v_arr, prepend=v_arr[0])
    feat = np.column_stack([v_arr, i_arr, temp_arr, dV, v_resid])
    iso = IsolationForest(contamination=0.05, random_state=42)
    iso_pred = iso.fit_predict(feat)
    iso_scores = -iso.score_samples(feat)
    iso_flags = iso_pred == -1

    # Voltage boundary / thermal excursion check
    bound_flags = (v_arr < 2.0) | (v_arr > 4.35) | (temp_arr > 55.0)
    combined_flags = resid_flags | thermal_cp_flags | iso_flags | bound_flags

    events: list[dict[str, Any]] = []
    for idx in np.where(combined_flags)[0][:40]:
        reasons = []
        if resid_flags[idx]:
            reasons.append(f"ECM V-residual z={z_resid[idx]:.2f}")
        if thermal_cp_flags[idx]:
            reasons.append(f"Thermal CUSUM={cusum_pos[idx]:.2f} C")
        if iso_flags[idx]:
            reasons.append("IsolationForest outlier")
        if bound_flags[idx]:
            reasons.append("Threshold excursion")
        events.append({
            "index": int(idx),
            "time_s": round(float(t_arr[idx]), 2),
            "voltage_v": round(float(v_arr[idx]), 4),
            "temperature_c": round(float(temp_arr[idx]), 2),
            "residual_mv": round(float(v_resid[idx] * 1000.0), 2),
            "cusum_c": round(float(cusum_pos[idx]), 3),
            "iso_score": round(float(iso_scores[idx]), 4),
            "signals": reasons,
        })

    quality_score = max(0.0, round(100.0 - 15.0 * nan_count - 10.0 * non_monotonic - (25.0 if flat_v else 0.0), 1))
    return {
        "provenance": provenance,
        "is_synthetic": "SYNTHETIC" in provenance.upper(),
        "sample_count": n,
        "sensor_quality": {
            "quality_score_pct": quality_score,
            "nan_count": nan_count,
            "non_monotonic_timestamps": non_monotonic,
            "frozen_voltage_sensor": flat_v,
        },
        "summary": {
            "total_flagged_steps": int(np.sum(combined_flags)),
            "ecm_residual_anomalies": int(np.sum(resid_flags)),
            "thermal_changepoint_steps": int(np.sum(thermal_cp_flags)),
            "isolation_forest_outliers": int(np.sum(iso_flags)),
            "max_abs_voltage_residual_mv": round(float(np.max(np.abs(v_resid)) * 1000.0), 2),
            "max_thermal_cusum_c": round(float(np.max(cusum_pos)), 3),
            "peak_temperature_c": round(float(np.max(temp_arr)), 2),
        },
        "anomaly_events": events,
        "series": {
            "time_s": [round(float(x), 2) for x in t_arr],
            "voltage_residual_mv": [round(float(x * 1000.0), 2) for x in v_resid],
            "thermal_cusum_c": [round(float(x), 3) for x in cusum_pos],
            "flagged": [bool(x) for x in combined_flags],
        },
        "diagnostic_disclaimer": (
            "Statistical residuals and Isolation Forest scores highlight unusual observations, NOT confirmed physical cell faults; "
            "no physical protection or control commands are issued."
        ),
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def _strategy_key_to_label(strategy: str) -> str:
    s = (strategy or "S3").upper().strip()
    if s in STRATEGIES:
        return s
    if s == "S1":
        return STRATEGIES[0]
    if s == "S2":
        return STRATEGIES[1]
    return STRATEGIES[2]


def _solve_dispatch_on_forecast(
    issued_load: np.ndarray,
    issued_solar: np.ndarray,
    realized_profiles: EnergyProfiles,
    battery: BatterySpec,
    initial_soc: float,
    grid_limits: GridLimits,
    tariff: Tariff,
    replacement_per_kwh: float,
    strategy: str = "S3",
) -> dict[str, Any]:
    """Optimize on forecast only (zero future leakage), then replay on realized_profiles."""
    strat_label = _strategy_key_to_label(strategy)
    forecast_profiles = EnergyProfiles(
        realized_profiles.timestamps,
        realized_profiles.interval,
        [max(0.0, float(v)) for v in issued_load],
        [max(0.0, float(v)) for v in issued_solar],
    )
    init_e = stored_energy_at_soc(battery, initial_soc)
    case = OperatingScenario(
        name="Predictive Replay",
        profiles=forecast_profiles,
        grid_limits=grid_limits,
        battery=battery,
        initial_energy_kwh=init_e,
        battery_power_kw=None,
    )
    _, _, runs = dispatch(case, tariff, initial_soc, (strat_label,), model=LinearAgingModel())
    run = runs[strat_label]
    if "replay" not in run:
        return {
            "feasible": False,
            "plan_status": str(run.get("status", "Dispatch infeasible")),
            "realized_operating_cost": None,
            "bill": None,
            "wear_cost": None,
            "unserved_load_kwh": None,
            "curtailed_solar_kwh": None,
            "balance_residual_kwh": None,
            "constraint_violations": 1,
        }

    sched = [float(iv.battery_power_kw) for iv in run["replay"].intervals]
    replay = simulate(
        realized_profiles,
        battery=battery,
        initial_energy_kwh=init_e,
        battery_power_kw=sched,
        grid_limits=grid_limits,
    )
    if not replay.feasible:
        unserved = sum(iv.unserved_load_kwh + iv.unserved_battery_charge_kwh for iv in replay.intervals)
        return {
            "feasible": False,
            "plan_status": "Realized replay violated grid/storage bounds",
            "realized_operating_cost": None,
            "bill": None,
            "wear_cost": None,
            "unserved_load_kwh": round(unserved, 4),
            "curtailed_solar_kwh": round(replay.totals.curtailed_solar_kwh, 4),
            "balance_residual_kwh": round(replay.totals.balance_residual_kwh, 9),
            "constraint_violations": sum(0 if iv.feasible else 1 for iv in replay.intervals),
        }

    settled = settle(replay, tariff)
    bill = float(settled["total"])
    peak_kw = float(settled["peak_kw"])
    deg = analyze_degradation(
        replay,
        LinearAgingModel(),
        temperature_c=25.0,
        profile_repetitions=1,
    )
    wear = float(deg.history[-1].cumulative.capacity_loss_kwh * replacement_per_kwh)
    return {
        "feasible": True,
        "plan_status": "Feasible on realized ledger",
        "realized_operating_cost": round(bill + wear, 2),
        "bill": round(bill, 2),
        "wear_cost": round(wear, 2),
        "peak_kw": round(peak_kw, 3),
        "unserved_load_kwh": round(sum(iv.unserved_load_kwh for iv in replay.intervals), 4),
        "curtailed_solar_kwh": round(replay.totals.curtailed_solar_kwh, 4),
        "balance_residual_kwh": round(replay.totals.balance_residual_kwh, 10),
        "constraint_violations": 0,
    }


def evaluate_prediction_to_decision(
    profiles: EnergyProfiles,
    battery: BatterySpec,
    initial_soc: float,
    grid_limits: GridLimits,
    tariff: Tariff,
    replacement_per_kwh: float = 18_000.0,
    *,
    provenance: str = "SYNTHETIC ONLY",
) -> dict[str, Any]:
    """Flagship ZENNO 5.0 module: evaluate whether lower statistical RMSE actually improves realized HiGHS dispatch."""
    t0 = time.perf_counter()
    loads = np.asarray(profiles.load_kw, dtype=float)
    solars = np.asarray(profiles.solar_kw, dtype=float)
    n = len(loads)
    dt_min = max(1, int(round(profiles.interval.total_seconds() / 60.0)))
    steps_per_day = max(2, int(round(24.0 * 60.0 / dt_min)))

    if n < 8:
        raise ValueError("Prediction-to-Decision evaluation requires >= 8 chronological intervals.")

    split = max(4, n // 2)
    realized_eval = EnergyProfiles(
        profiles.timestamps[split:],
        profiles.interval,
        loads[split:].tolist(),
        solars[split:].tolist(),
    )
    h_len = len(realized_eval.load_kw)
    true_load = loads[split:]
    true_solar = solars[split:]

    load_bundle = _fit_one_step_models(loads[:split], steps_per_day)
    solar_bundle = _fit_one_step_models(solars[:split], steps_per_day)
    tariff_eval = Tariff(
        buy=tuple(tariff.buy[split:]) if len(tariff.buy) == n else (tariff.buy[0],) * h_len,
        sell=tariff.sell,
        demand=tariff.demand,
        replacement=replacement_per_kwh,
        currency=tariff.currency,
    )

    candidates = (
        ("persistence", "Persistence + S3 Dispatch", 0.0),
        ("holt_trend", "Statistical Trend + S3 Dispatch", 0.0),
        ("ridge", "Ridge ML + S3 Dispatch", 0.0),
        ("gradient_boosting", "Gradient Boosting ML + S3 Dispatch", 0.0),
        ("uncertainty_buffer", "Uncertainty-Aware ML (Reserve +10% Load)", 0.10),
    )

    rows: list[dict[str, Any]] = []
    oracle = _solve_dispatch_on_forecast(
        true_load,
        true_solar,
        realized_eval,
        battery,
        initial_soc,
        grid_limits,
        tariff_eval,
        replacement_per_kwh,
    )

    for model_key, label, reserve_bump in candidates:
        c_t0 = time.perf_counter()
        if model_key == "uncertainty_buffer":
            f_load = _recursive_predict(load_bundle, "ridge", loads[:split], h_len, steps_per_day) * (1.0 + reserve_bump)
            f_solar = _recursive_predict(solar_bundle, "ridge", solars[:split], h_len, steps_per_day) * (1.0 - reserve_bump)
        else:
            f_load = _recursive_predict(load_bundle, model_key, loads[:split], h_len, steps_per_day)
            f_solar = _recursive_predict(solar_bundle, model_key, solars[:split], h_len, steps_per_day)

        rmse_load = float(np.sqrt(np.mean((true_load - f_load) ** 2)))
        rmse_solar = float(np.sqrt(np.mean((true_solar - f_solar) ** 2)))
        comb_rmse = float(np.sqrt(0.5 * (rmse_load ** 2 + rmse_solar ** 2)))

        dec = _solve_dispatch_on_forecast(
            f_load,
            f_solar,
            realized_eval,
            battery,
            initial_soc,
            grid_limits,
            tariff_eval,
            replacement_per_kwh,
        )
        oracle_cost = oracle.get("realized_operating_cost")
        cost = dec.get("realized_operating_cost")
        regret = round(cost - oracle_cost, 2) if (cost is not None and oracle_cost is not None) else None
        rows.append({
            "strategy_key": model_key,
            "label": label,
            "forecast_rmse_kw": round(comb_rmse, 3),
            "load_rmse_kw": round(rmse_load, 3),
            "solar_rmse_kw": round(rmse_solar, 3),
            **dec,
            "decision_regret_vs_oracle": regret,
            "runtime_ms": round((time.perf_counter() - c_t0) * 1000.0, 2),
        })

    # Detect statistical vs decision paradox: lowest RMSE candidate vs lowest realized operating cost
    feasible_rows = [r for r in rows if r["feasible"] and r["realized_operating_cost"] is not None]
    paradox_detected = False
    paradox_note = "Statistical accuracy aligned with lowest realized dispatch cost on this horizon."
    if len(feasible_rows) >= 2:
        best_stat = min(feasible_rows, key=lambda r: r["forecast_rmse_kw"])
        best_dec = min(feasible_rows, key=lambda r: float(r["realized_operating_cost"]))
        if best_stat["strategy_key"] != best_dec["strategy_key"]:
            paradox_detected = True
            paradox_note = (
                f"Accuracy-Decision Paradox observed: '{best_stat['label']}' had lower RMSE ({best_stat['forecast_rmse_kw']} kW), "
                f"but '{best_dec['label']}' achieved lower realized operating cost ({best_dec['realized_operating_cost']:,.2f} vs {best_stat['realized_operating_cost']:,.2f})."
            )

    return {
        "provenance": provenance,
        "evaluation_horizon_intervals": h_len,
        "oracle": oracle,
        "strategies": rows,
        "paradox_detected": paradox_detected,
        "paradox_note": paradox_note,
        "scientific_boundary": "Zero future leakage during planning; operational cost comes exclusively from independent physical replay on realized series.",
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def run_counterfactual_studio(
    profiles: EnergyProfiles,
    battery: BatterySpec,
    initial_soc: float,
    grid_limits: GridLimits,
    tariff: Tariff,
    replacement_per_kwh: float = 18_000.0,
    *,
    scenarios: Optional[list[dict[str, Any]]] = None,
    provenance: str = "SYNTHETIC ONLY",
) -> dict[str, Any]:
    """Scenario-based counterfactual what-if evaluation reusing authoritative AC simulation & dispatch."""
    t0 = time.perf_counter()
    default_specs = scenarios or [
        {"name": "Baseline System", "battery_scale": 1.0, "solar_scale": 1.0, "load_scale": 1.0, "min_soc": battery.min_soc, "strategy": "S3"},
        {"name": "Capacity +50% BESS", "battery_scale": 1.5, "solar_scale": 1.0, "load_scale": 1.0, "min_soc": battery.min_soc, "strategy": "S3"},
        {"name": "High Reserve Floor (SOC >= 25%)", "battery_scale": 1.0, "solar_scale": 1.0, "load_scale": 1.0, "min_soc": max(0.25, battery.min_soc), "strategy": "S3"},
        {"name": "Solar +30% Expansion", "battery_scale": 1.0, "solar_scale": 1.3, "load_scale": 1.0, "min_soc": battery.min_soc, "strategy": "S3"},
        {"name": "Demand Growth +20%", "battery_scale": 1.0, "solar_scale": 1.0, "load_scale": 1.2, "min_soc": battery.min_soc, "strategy": "S3"},
        {"name": "Grid Cost Only Strategy (S2)", "battery_scale": 1.0, "solar_scale": 1.0, "load_scale": 1.0, "min_soc": battery.min_soc, "strategy": "S2"},
    ]

    results: list[dict[str, Any]] = []
    for sp in default_specs:
        b_scale = max(0.2, float(sp.get("battery_scale", 1.0)))
        s_scale = max(0.0, float(sp.get("solar_scale", 1.0)))
        l_scale = max(0.1, float(sp.get("load_scale", 1.0)))
        min_soc = float(sp.get("min_soc", battery.min_soc))
        strat_label = _strategy_key_to_label(str(sp.get("strategy", "S3")))

        mod_prof = EnergyProfiles(
            profiles.timestamps,
            profiles.interval,
            [round(l * l_scale, 4) for l in profiles.load_kw],
            [round(s * s_scale, 4) for s in profiles.solar_kw],
        )
        mod_batt = BatterySpec(
            nominal_energy_kwh=round(battery.nominal_energy_kwh * b_scale, 3),
            max_charge_kw=round(battery.max_charge_kw * b_scale, 3),
            max_discharge_kw=round(battery.max_discharge_kw * b_scale, 3),
            charge_efficiency=battery.charge_efficiency,
            discharge_efficiency=battery.discharge_efficiency,
            soh=battery.soh,
            min_soc=min_soc,
            max_soc=battery.max_soc,
        )
        init_soc_safe = min(max(initial_soc, min_soc), mod_batt.max_soc)
        init_e = stored_energy_at_soc(mod_batt, init_soc_safe)
        case = OperatingScenario(
            name=sp["name"],
            profiles=mod_prof,
            grid_limits=grid_limits,
            battery=mod_batt,
            initial_energy_kwh=init_e,
            battery_power_kw=None,
        )
        _, _, runs = dispatch(case, tariff, init_soc_safe, (strat_label,), model=LinearAgingModel())
        run = runs[strat_label]
        if "replay" not in run:
            results.append({
                "scenario": sp["name"],
                "feasible": False,
                "status": str(run.get("status", "Infeasible")),
                "operating_cost": None,
                "peak_demand_kw": None,
                "renewable_utilization_pct": None,
                "unserved_energy_kwh": None,
                "wear_cost": None,
            })
            continue

        sim = run["replay"]
        settled = settle(sim, tariff)
        bill = float(settled["total"])
        deg = run["aging"]
        point = deg.history[-1].cumulative
        wear = float(point.capacity_loss_kwh * replacement_per_kwh)
        unserved = sum(iv.unserved_load_kwh + iv.unserved_battery_charge_kwh for iv in sim.intervals)
        results.append({
            "scenario": sp["name"],
            "feasible": bool(sim.feasible),
            "status": "Feasible" if sim.feasible else "Infeasible",
            "operating_cost": round(bill + wear, 2),
            "energy_bill": round(bill, 2),
            "wear_cost": round(wear, 2),
            "peak_demand_kw": round(float(settled["peak_kw"]), 3),
            "renewable_utilization_pct": round(float(sim.totals.renewable_utilization) * 100.0, 2) if sim.totals.renewable_utilization is not None else None,
            "unserved_energy_kwh": round(unserved, 4),
            "efc": round(float(point.equivalent_full_cycles), 4),
        })

    return {
        "provenance": provenance,
        "horizon_intervals": len(profiles.timestamps),
        "scenarios": results,
        "counterfactual_boundary": "Scenario-based deterministic counterfactual simulation using identical horizons; distinct from observational causal inference.",
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
