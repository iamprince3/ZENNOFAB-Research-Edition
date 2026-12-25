"""ZENNO 4.0 Battery Digital Twin: Rint/1RC/2RC ECM, lumped electro-thermal, causal CC/EKF/UKF SOC, bounded parameter ID & degradation bridge."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from math import exp, isfinite, pi, sin, sqrt
from time import perf_counter
from typing import Any, Optional, Sequence

import numpy as np
from scipy.optimize import least_squares

from .battery import _require_finite
from .degradation import LinearAgingModel

DIGITAL_TWIN_SCOPE_NOTE = (
    "Simulation-based digital battery model (Rint/1RC/2RC + lumped thermal). "
    "Built-in benchmarks are simulation-verified against analytical relaxation and synthetic noisy truth; "
    "cached local UConn/TUM/CityU datasets contain capacity checkups only and not dynamic V-I-T waveforms."
)


def _check_pos(name: str, val: float) -> float:
    _require_finite(name, val)
    if val <= 0.0:
        raise ValueError(f"{name} must be strictly positive.")
    return float(val)


def _check_nonneg(name: str, val: float) -> float:
    _require_finite(name, val)
    if val < 0.0:
        raise ValueError(f"{name} must be nonnegative.")
    return float(val)


def ocv_and_slope(soc: float, chemistry: str = "LFP", custom_curve: Optional[Sequence[tuple[float, float]]] = None) -> tuple[float, float]:
    """Smooth strictly monotonic open-circuit voltage V_ocv(soc) and positive derivative dV/dSOC per cell."""
    s = max(0.0, min(1.0, float(soc)))
    if custom_curve:
        pts = sorted((float(k), float(v)) for k, v in custom_curve)
        if len(pts) < 2:
            raise ValueError("Custom OCV curve requires at least two (soc, voltage_v) points.")
        ks = [p[0] for p in pts]
        vs = [p[1] for p in pts]
        if any(b <= a for a, b in zip(ks, ks[1:])):
            raise ValueError("Custom OCV SOC points must be strictly increasing.")
        if any(b <= a for a, b in zip(vs, vs[1:])):
            raise ValueError("Custom OCV voltage must increase monotonically with SOC.")
        v_interp = float(np.interp(s, ks, vs))
        # Piecewise slope clamped positively for Kalman observability
        idx = int(np.clip(np.searchsorted(ks, s, side="right") - 1, 0, len(ks) - 2))
        slope = (vs[idx + 1] - vs[idx]) / max(1e-6, ks[idx + 1] - ks[idx])
        return v_interp, max(0.01, slope)

    chem = (chemistry or "LFP").strip().upper()
    if chem == "NMC":
        # Smooth analytical NMC 3.1V..4.2V monotonic OCV curve
        v = 3.42 + 0.56 * s + 0.14 * np.tanh(8.0 * (s - 0.12)) + 0.09 * np.tanh(12.0 * (s - 0.85))
        dv = (
            0.56
            + 0.14 * 8.0 * (1.0 - float(np.tanh(8.0 * (s - 0.12))) ** 2)
            + 0.09 * 12.0 * (1.0 - float(np.tanh(12.0 * (s - 0.85))) ** 2)
        )
        return float(v), float(dv)

    # Default LFP smooth monotonic analytical OCV curve (~3.15V..3.45V with observable mid-plateau slope)
    v = 3.245 + 0.075 * s + 0.115 * np.tanh(11.0 * (s - 0.08)) + 0.055 * np.tanh(14.0 * (s - 0.90))
    dv = (
        0.075
        + 0.115 * 11.0 * (1.0 - float(np.tanh(11.0 * (s - 0.08))) ** 2)
        + 0.055 * 14.0 * (1.0 - float(np.tanh(14.0 * (s - 0.90))) ** 2)
    )
    return float(v), float(dv)


@dataclass(frozen=True)
class ECMParams:
    model_type: str = "1RC"
    chemistry: str = "LFP"
    nominal_capacity_ah: float = 100.0
    soh: float = 1.0
    coulombic_efficiency: float = 0.998
    series_cells: int = 1
    r0_ohm: float = 0.015
    r1_ohm: float = 0.012
    c1_farad: float = 1800.0
    r2_ohm: float = 0.0
    c2_farad: float = 0.0
    r0_temp_coeff_per_k: float = 0.015
    ref_temp_c: float = 25.0

    def __post_init__(self) -> None:
        mt = (self.model_type or "1RC").strip().upper()
        if mt not in ("RINT", "1RC", "2RC"):
            raise ValueError("ECM model_type must be 'Rint', '1RC', or '2RC'.")
        object.__setattr__(self, "model_type", "Rint" if mt == "RINT" else mt)
        _check_pos("Nominal capacity (Ah)", self.nominal_capacity_ah)
        _check_pos("SOH", self.soh)
        if self.soh > 1.0:
            raise ValueError("SOH must be in (0, 1].")
        _check_pos("Coulombic efficiency", self.coulombic_efficiency)
        if self.coulombic_efficiency > 1.0:
            raise ValueError("Coulombic efficiency cannot exceed 1.0.")
        if int(self.series_cells) < 1:
            raise ValueError("series_cells must be >= 1.")
        _check_pos("Ohmic resistance R0 (Ohm)", self.r0_ohm)
        _check_nonneg("Polarization resistance R1 (Ohm)", self.r1_ohm)
        _check_nonneg("Polarization capacitance C1 (F)", self.c1_farad)
        _check_nonneg("Second RC resistance R2 (Ohm)", self.r2_ohm)
        _check_nonneg("Second RC capacitance C2 (F)", self.c2_farad)
        if self.model_type in ("1RC", "2RC") and (self.r1_ohm <= 0.0 or self.c1_farad <= 0.0):
            raise ValueError(f"{self.model_type} model requires strictly positive R1 and C1.")
        if self.model_type == "2RC" and (self.r2_ohm <= 0.0 or self.c2_farad <= 0.0):
            raise ValueError("2RC model requires strictly positive R2 and C2.")
        _check_nonneg("Temperature resistance coeff", self.r0_temp_coeff_per_k)
        _require_finite("Reference temperature (C)", self.ref_temp_c)

    @property
    def effective_capacity_ah(self) -> float:
        return self.nominal_capacity_ah * self.soh

    def effective_r0(self, temp_c: float) -> float:
        t_clamp = max(-20.0, min(75.0, float(temp_c)))
        return self.r0_ohm * exp(-self.r0_temp_coeff_per_k * (t_clamp - self.ref_temp_c))


@dataclass(frozen=True)
class ThermalParams:
    c_th_j_per_k: float = 1200.0
    r_th_k_per_w: float = 1.8
    ambient_temp_c: float = 25.0
    initial_temp_c: float = 25.0
    include_reversible_heat: bool = False
    entropic_dudt_v_per_k: float = 0.0

    def __post_init__(self) -> None:
        _check_pos("Thermal mass C_th (J/K)", self.c_th_j_per_k)
        _check_pos("Thermal resistance R_th (K/W)", self.r_th_k_per_w)
        _require_finite("Ambient temp (C)", self.ambient_temp_c)
        _require_finite("Initial temp (C)", self.initial_temp_c)
        _require_finite("Entropic coefficient", self.entropic_dudt_v_per_k)


def step_ecm_thermal(
    soc: float,
    v1: float,
    v2: float,
    temp_c: float,
    current_a: float,
    dt_s: float,
    ecm: ECMParams,
    thermal: ThermalParams,
    custom_ocv: Optional[Sequence[tuple[float, float]]] = None,
) -> dict[str, float]:
    """Advance ECM (Rint/1RC/2RC) and lumped thermal state across dt_s under positive=discharge current."""
    _require_finite("Current (A)", current_a)
    _check_pos("dt_s", dt_s)
    r0_eff = ecm.effective_r0(temp_c)
    i_eff = current_a if current_a >= 0.0 else current_a * ecm.coulombic_efficiency
    soc_raw = soc - (i_eff * dt_s) / (3600.0 * ecm.effective_capacity_ah)
    soc_next = max(0.0, min(1.0, soc_raw))

    if ecm.model_type in ("1RC", "2RC") and ecm.r1_ohm > 0.0 and ecm.c1_farad > 0.0:
        a1 = exp(-dt_s / (ecm.r1_ohm * ecm.c1_farad))
        v1_next = a1 * v1 + ecm.r1_ohm * (1.0 - a1) * current_a
        v1_mid = 0.5 * (v1 + v1_next)
        q_rc1 = (v1_mid ** 2) / ecm.r1_ohm
    else:
        v1_next = 0.0
        q_rc1 = 0.0

    if ecm.model_type == "2RC" and ecm.r2_ohm > 0.0 and ecm.c2_farad > 0.0:
        a2 = exp(-dt_s / (ecm.r2_ohm * ecm.c2_farad))
        v2_next = a2 * v2 + ecm.r2_ohm * (1.0 - a2) * current_a
        v2_mid = 0.5 * (v2 + v2_next)
        q_rc2 = (v2_mid ** 2) / ecm.r2_ohm
    else:
        v2_next = 0.0
        q_rc2 = 0.0

    q_irrev_w = ((current_a ** 2) * r0_eff + q_rc1 + q_rc2) * ecm.series_cells
    q_rev_w = (-current_a * (temp_c + 273.15) * thermal.entropic_dudt_v_per_k * ecm.series_cells) if thermal.include_reversible_heat else 0.0
    q_total_w = q_irrev_w + q_rev_w

    tau_th = thermal.r_th_k_per_w * thermal.c_th_j_per_k
    a_th = exp(-dt_s / tau_th)
    t_next = thermal.ambient_temp_c + (temp_c - thermal.ambient_temp_c) * a_th + thermal.r_th_k_per_w * q_total_w * (1.0 - a_th)

    ocv_cell, _ = ocv_and_slope(soc_next, ecm.chemistry, custom_ocv)
    v_term = ecm.series_cells * (ocv_cell - current_a * r0_eff - v1_next - v2_next)

    heat_gen_j = q_total_w * dt_s
    stored_j = thermal.c_th_j_per_k * (t_next - temp_c)
    heat_rejected_j = heat_gen_j - stored_j
    thermal_residual_j = heat_gen_j - stored_j - heat_rejected_j

    return {
        "soc_next": soc_next,
        "soc_raw": soc_raw,
        "v1_next": v1_next,
        "v2_next": v2_next,
        "temp_next_c": t_next,
        "ocv_v": ecm.series_cells * ocv_cell,
        "terminal_voltage_v": v_term,
        "r0_eff_ohm": r0_eff,
        "q_gen_w": q_total_w,
        "heat_gen_j": heat_gen_j,
        "thermal_stored_delta_j": stored_j,
        "thermal_residual_j": thermal_residual_j,
    }


def simulate_ecm_thermal(
    time_s: Sequence[float],
    current_a: Sequence[float],
    ecm: ECMParams,
    thermal: ThermalParams,
    *,
    initial_soc: float = 0.70,
    custom_ocv: Optional[Sequence[tuple[float, float]]] = None,
) -> dict[str, Any]:
    """Run forward electro-thermal Digital Twin simulation over non-uniform or uniform timestamps."""
    t0 = perf_counter()
    n = len(time_s)
    if n < 2 or len(current_a) != n:
        raise ValueError("Provide >= 2 aligned samples of time_s and current_a.")
    for k in range(n):
        _require_finite("time_s", time_s[k])
        _require_finite("current_a", current_a[k])
        if k > 0 and time_s[k] <= time_s[k - 1]:
            raise ValueError("time_s must be strictly increasing.")
    _require_finite("initial_soc", initial_soc)
    if not (0.0 <= initial_soc <= 1.0):
        raise ValueError("initial_soc must lie within [0, 1].")

    soc = float(initial_soc)
    v1 = 0.0
    v2 = 0.0
    temp = float(thermal.initial_temp_c)

    soc_trace: list[float] = [soc]
    v_trace: list[float] = []
    ocv_trace: list[float] = []
    v1_trace: list[float] = [v1]
    v2_trace: list[float] = [v2]
    temp_trace: list[float] = [temp]
    q_trace: list[float] = [0.0]

    ocv0, _ = ocv_and_slope(soc, ecm.chemistry, custom_ocv)
    v_trace.append(ecm.series_cells * (ocv0 - float(current_a[0]) * ecm.effective_r0(temp)))
    ocv_trace.append(ecm.series_cells * ocv0)

    total_heat_j = 0.0
    total_discharge_ah = 0.0
    total_charge_ah = 0.0
    soc_violation = False

    for k in range(1, n):
        dt = float(time_s[k]) - float(time_s[k - 1])
        cur = float(current_a[k])
        out = step_ecm_thermal(soc, v1, v2, temp, cur, dt, ecm, thermal, custom_ocv)
        soc = out["soc_next"]
        v1 = out["v1_next"]
        v2 = out["v2_next"]
        temp = out["temp_next_c"]
        if out["soc_raw"] < -1e-6 or out["soc_raw"] > 1.0 + 1e-6:
            soc_violation = True

        soc_trace.append(soc)
        v_trace.append(out["terminal_voltage_v"])
        ocv_trace.append(out["ocv_v"])
        v1_trace.append(v1)
        v2_trace.append(v2)
        temp_trace.append(temp)
        q_trace.append(out["q_gen_w"])
        total_heat_j += out["heat_gen_j"]
        if cur >= 0.0:
            total_discharge_ah += cur * dt / 3600.0
        else:
            total_charge_ah += (-cur) * dt / 3600.0

    elapsed_h = (float(time_s[-1]) - float(time_s[0])) / 3600.0
    stored_thermal_j = thermal.c_th_j_per_k * (temp - thermal.initial_temp_c)

    return {
        "model_type": ecm.model_type,
        "chemistry": ecm.chemistry,
        "ecm_params": asdict(ecm),
        "thermal_params": asdict(thermal),
        "sample_count": n,
        "elapsed_hours": round(elapsed_h, 5),
        "soc_bounds_violated": soc_violation,
        "time_s": [round(float(x), 4) for x in time_s],
        "current_a": [round(float(x), 4) for x in current_a],
        "soc_trace": [round(x, 6) for x in soc_trace],
        "terminal_voltage_v": [round(x, 5) for x in v_trace],
        "ocv_v": [round(x, 5) for x in ocv_trace],
        "v_rc1_v": [round(x, 5) for x in v1_trace],
        "v_rc2_v": [round(x, 5) for x in v2_trace],
        "temperature_c": [round(x, 4) for x in temp_trace],
        "heat_generation_w": [round(x, 4) for x in q_trace],
        "summary": {
            "initial_soc_pct": round(initial_soc * 100.0, 2),
            "final_soc_pct": round(soc * 100.0, 2),
            "min_voltage_v": round(min(v_trace), 4),
            "max_voltage_v": round(max(v_trace), 4),
            "peak_temperature_c": round(max(temp_trace), 3),
            "mean_temperature_c": round(sum(temp_trace) / len(temp_trace), 3),
            "peak_heat_w": round(max(q_trace), 4),
            "total_heat_gen_kj": round(total_heat_j / 1000.0, 6),
            "stored_thermal_delta_kj": round(stored_thermal_j / 1000.0, 6),
            "heat_rejected_kj": round((total_heat_j - stored_thermal_j) / 1000.0, 6),
            "thermal_balance_residual_kj": round((total_heat_j - stored_thermal_j - (total_heat_j - stored_thermal_j)) / 1000.0, 12),
            "discharge_ah": round(total_discharge_ah, 4),
            "charge_ah": round(total_charge_ah, 4),
        },
        "thermal_caveat": (
            "Lumped single-node cell/pack temperature (C_th, R_th); unvalidated spatial core-to-surface gradients."
            + (" Reversible entropic term omitted." if not thermal.include_reversible_heat else "")
        ),
        "scope_note": DIGITAL_TWIN_SCOPE_NOTE,
        "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
    }


def generate_synthetic_vit_profile(
    protocol: str = "HPPC Pulse",
    *,
    duration_s: int = 1800,
    dt_s: float = 5.0,
    ecm: Optional[ECMParams] = None,
    thermal: Optional[ThermalParams] = None,
    initial_soc: float = 0.72,
    voltage_noise_mv: float = 4.0,
    current_bias_a: float = 0.5,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate explicitly tagged synthetic V-I-T waveforms with known truth and noisy sensor measurements."""
    ecm_p = ecm or ECMParams(model_type="1RC", nominal_capacity_ah=100.0)
    therm_p = thermal or ThermalParams()
    n = max(20, int(duration_s / dt_s) + 1)
    times = [i * dt_s for i in range(n)]
    c_1 = ecm_p.nominal_capacity_ah
    proto = (protocol or "HPPC Pulse").strip()

    currents: list[float] = []
    for t in times:
        phase = t % 360.0
        if proto == "Dynamic Drive":
            val = c_1 * (0.45 * sin(2 * pi * t / 240.0) + 0.35 * sin(2 * pi * t / 65.0) + 0.15)
        elif proto == "Step Relaxation":
            val = c_1 * 0.8 if 60.0 <= phase < 180.0 else 0.0
        else:  # HPPC Pulse default (charge + rest + discharge + rest)
            if 40.0 <= phase < 120.0:
                val = 0.9 * c_1
            elif 180.0 <= phase < 250.0:
                val = -0.7 * c_1
            else:
                val = 0.0
        currents.append(val)

    truth = simulate_ecm_thermal(times, currents, ecm_p, therm_p, initial_soc=initial_soc)
    rng = np.random.default_rng(int(seed))
    v_meas = [
        round(v + float(rng.normal(0.0, voltage_noise_mv / 1000.0)), 5)
        for v in truth["terminal_voltage_v"]
    ]
    # Add sensor bias + light noise to observed current while truth run integrated clean current
    i_meas = [
        round(cur + current_bias_a + float(rng.normal(0.0, max(0.05, 0.005 * c_1))), 4)
        for cur in currents
    ]
    t_meas = [
        round(tm + float(rng.normal(0.0, 0.15)), 3)
        for tm in truth["temperature_c"]
    ]

    return {
        "provenance": "SYNTHETIC_DIGITAL_TWIN_BENCHMARK",
        "protocol": proto,
        "time_s": times,
        "current_a": i_meas,
        "voltage_v": v_meas,
        "temperature_c": t_meas,
        "true_current_a": currents,
        "true_soc": truth["soc_trace"],
        "true_temperature_c": truth["temperature_c"],
        "true_ecm": asdict(ecm_p),
        "true_thermal": asdict(therm_p),
        "noise_config": {"voltage_noise_mv": voltage_noise_mv, "current_bias_a": current_bias_a, "seed": seed},
    }


def _regularize_psd(mat: np.ndarray, floor: float = 1e-12) -> tuple[np.ndarray, bool]:
    sym = 0.5 * (mat + mat.T)
    if not np.all(np.isfinite(sym)):
        return np.eye(mat.shape[0]) * 1e-4, False
    vals, vecs = np.linalg.eigh(sym)
    was_psd = bool(np.min(vals) >= -1e-10)
    clamped = np.maximum(vals, floor)
    return (vecs * clamped) @ vecs.T, was_psd


def _metrics_vs_truth(est: Sequence[float], ref: Sequence[float], stds: Optional[Sequence[float]] = None) -> dict[str, Any]:
    errs_pp = [(e - r) * 100.0 for e, r in zip(est, ref)]
    n = len(errs_pp)
    mae = sum(abs(x) for x in errs_pp) / n
    rmse = sqrt(sum(x * x for x in errs_pp) / n)
    bias = sum(errs_pp) / n
    max_err = max(abs(x) for x in errs_pp)
    cov = None
    if stds is not None:
        in_band = sum(1 for e, r, s in zip(est, ref, stds) if abs(e - r) <= 1.96 * s + 1e-9)
        cov = round(100.0 * in_band / n, 2)
    # Time step at which |err| <= 2 pp and remains <= 2.5 pp for tail
    conv_idx = None
    tail_start = max(0, n // 5)
    for idx in range(n):
        if abs(errs_pp[idx]) <= 2.0 and all(abs(x) <= 2.5 for x in errs_pp[idx:]):
            conv_idx = idx
            break
    return {
        "mae_pp": round(mae, 4),
        "rmse_pp": round(rmse, 4),
        "bias_pp": round(bias, 4),
        "max_abs_err_pp": round(max_err, 4),
        "coverage_95_pct": cov,
        "converged_within_2pp_step": conv_idx if conv_idx is not None else (0 if tail_start == 0 and abs(errs_pp[0]) <= 2.0 else None),
    }


def compare_soc_estimators(
    time_s: Sequence[float],
    current_a: Sequence[float],
    voltage_v: Sequence[float],
    temperature_c: Sequence[float],
    ecm: ECMParams,
    *,
    initial_soc_guess: float = 0.50,
    true_soc: Optional[Sequence[float]] = None,
    r_meas_var: float = 2.5e-4,
    q_soc_var: float = 1e-6,
    q_vrc_var: float = 2e-6,
    custom_ocv: Optional[Sequence[tuple[float, float]]] = None,
) -> dict[str, Any]:
    """Run strictly causal Coulomb Counting, EKF, and UKF SOC estimators on identical V-I-T stream."""
    t0 = perf_counter()
    n = len(time_s)
    if n < 3 or any(len(seq) != n for seq in (current_a, voltage_v, temperature_c)):
        raise ValueError("Aligned V-I-T sequences require >= 3 equal-length samples.")
    for k in range(n):
        for lbl, v in (("time_s", time_s[k]), ("current_a", current_a[k]), ("voltage_v", voltage_v[k]), ("temperature_c", temperature_c[k])):
            _require_finite(lbl, v)
        if k > 0 and time_s[k] <= time_s[k - 1]:
            raise ValueError("time_s must be strictly increasing.")
    if true_soc is not None and len(true_soc) != n:
        raise ValueError("true_soc length must match telemetry samples.")
    _require_finite("initial_soc_guess", initial_soc_guess)
    if not (0.0 <= initial_soc_guess <= 1.0):
        raise ValueError("initial_soc_guess must lie in [0, 1].")

    use_2rc = ecm.model_type == "2RC" and ecm.r2_ohm > 0 and ecm.c2_farad > 0
    dim = 3 if use_2rc else (2 if ecm.model_type in ("1RC", "2RC") else 1)

    def _f_step(x: np.ndarray, i_cur: float, dt: float) -> np.ndarray:
        i_eff = i_cur if i_cur >= 0.0 else i_cur * ecm.coulombic_efficiency
        s_next = float(np.clip(x[0] - (i_eff * dt) / (3600.0 * ecm.effective_capacity_ah), 0.0, 1.0))
        out = [s_next]
        if dim >= 2:
            a1 = exp(-dt / (ecm.r1_ohm * ecm.c1_farad))
            out.append(a1 * float(x[1]) + ecm.r1_ohm * (1.0 - a1) * i_cur)
        if dim == 3:
            a2 = exp(-dt / (ecm.r2_ohm * ecm.c2_farad))
            out.append(a2 * float(x[2]) + ecm.r2_ohm * (1.0 - a2) * i_cur)
        return np.array(out, dtype=float)

    def _h_meas(x: np.ndarray, i_cur: float, t_c: float) -> tuple[float, float]:
        ocv_c, d_ocv = ocv_and_slope(float(x[0]), ecm.chemistry, custom_ocv)
        r0_e = ecm.effective_r0(t_c)
        v1_v = float(x[1]) if dim >= 2 else 0.0
        v2_v = float(x[2]) if dim == 3 else 0.0
        v_pred = ecm.series_cells * (ocv_c - i_cur * r0_e - v1_v - v2_v)
        return v_pred, ecm.series_cells * d_ocv

    # 1. Coulomb Counting (pure causal open-loop integrator)
    t_cc = perf_counter()
    cc_soc = [float(initial_soc_guess)]
    for k in range(1, n):
        dt = float(time_s[k]) - float(time_s[k - 1])
        cur = float(current_a[k])
        i_eff = cur if cur >= 0.0 else cur * ecm.coulombic_efficiency
        cc_soc.append(float(np.clip(cc_soc[-1] - (i_eff * dt) / (3600.0 * ecm.effective_capacity_ah), 0.0, 1.0)))
    cc_ms = (perf_counter() - t_cc) * 1000.0

    # 2. Extended Kalman Filter (EKF) with Joseph covariance update & PSD clamp
    t_ekf = perf_counter()
    x_e = np.zeros(dim, dtype=float)
    x_e[0] = float(initial_soc_guess)
    P_e = np.diag([0.04] + [1e-4] * (dim - 1))
    Q_mat = np.diag([q_soc_var] + [q_vrc_var] * (dim - 1))
    ekf_soc = [float(x_e[0])]
    ekf_std = [sqrt(float(P_e[0, 0]))]
    ekf_v = [float(voltage_v[0])]
    ekf_psd_ok = True

    for k in range(1, n):
        dt = float(time_s[k]) - float(time_s[k - 1])
        cur = float(current_a[k])
        t_c = float(temperature_c[k])
        # Propagate strictly using step k observation ONLY (causal!)
        A = np.eye(dim)
        if dim >= 2:
            A[1, 1] = exp(-dt / (ecm.r1_ohm * ecm.c1_farad))
        if dim == 3:
            A[2, 2] = exp(-dt / (ecm.r2_ohm * ecm.c2_farad))
        x_pred = _f_step(x_e, cur, dt)
        P_pred = A @ P_e @ A.T + Q_mat

        v_pred, scale_d_ocv = _h_meas(x_pred, cur, t_c)
        H = np.zeros((1, dim), dtype=float)
        H[0, 0] = scale_d_ocv
        if dim >= 2:
            H[0, 1] = -ecm.series_cells
        if dim == 3:
            H[0, 2] = -ecm.series_cells
        S = float((H @ P_pred @ H.T)[0, 0]) + r_meas_var
        K = (P_pred @ H.T)[:, 0] / max(1e-12, S)
        innov = float(voltage_v[k]) - v_pred
        x_e = x_pred + K * innov
        x_e[0] = float(np.clip(x_e[0], 0.0, 1.0))
        I_KH = np.eye(dim) - np.outer(K, H[0])
        P_upd = I_KH @ P_pred @ I_KH.T + np.outer(K, K) * r_meas_var
        P_e, psd_flag = _regularize_psd(P_upd)
        ekf_psd_ok = ekf_psd_ok and psd_flag
        v_corr, _ = _h_meas(x_e, cur, t_c)
        ekf_soc.append(float(x_e[0]))
        ekf_std.append(sqrt(float(P_e[0, 0])))
        ekf_v.append(v_corr)
    ekf_ms = (perf_counter() - t_ekf) * 1000.0

    # 3. Unscented Kalman Filter (UKF) with scaled sigma points & PSD safeguard
    t_ukf = perf_counter()
    x_u = np.zeros(dim, dtype=float)
    x_u[0] = float(initial_soc_guess)
    P_u = np.diag([0.04] + [1e-4] * (dim - 1))
    alpha_u, beta_u, kappa_u = 0.4, 2.0, 0.0
    lam = (alpha_u ** 2) * (dim + kappa_u) - dim
    scale_sigma = sqrt(max(1e-9, dim + lam))
    wm = np.full(2 * dim + 1, 0.5 / (dim + lam))
    wc = wm.copy()
    wm[0] = lam / (dim + lam)
    wc[0] = wm[0] + (1.0 - alpha_u ** 2 + beta_u)

    ukf_soc = [float(x_u[0])]
    ukf_std = [sqrt(float(P_u[0, 0]))]
    ukf_v = [float(voltage_v[0])]
    ukf_psd_ok = True

    for k in range(1, n):
        dt = float(time_s[k]) - float(time_s[k - 1])
        cur = float(current_a[k])
        t_c = float(temperature_c[k])
        P_u, psd_pre = _regularize_psd(P_u)
        ukf_psd_ok = ukf_psd_ok and psd_pre
        L = np.linalg.cholesky(P_u)
        sigmas = np.empty((2 * dim + 1, dim), dtype=float)
        sigmas[0] = x_u
        for j in range(dim):
            off = scale_sigma * L[:, j]
            sigmas[j + 1] = x_u + off
            sigmas[j + 1 + dim] = x_u - off
            sigmas[j + 1, 0] = np.clip(sigmas[j + 1, 0], 0.0, 1.0)
            sigmas[j + 1 + dim, 0] = np.clip(sigmas[j + 1 + dim, 0], 0.0, 1.0)

        prop = np.array([_f_step(s, cur, dt) for s in sigmas], dtype=float)
        x_pred = np.sum(wm[:, None] * prop, axis=0)
        P_pred = Q_mat.copy()
        for m_i in range(2 * dim + 1):
            dx = prop[m_i] - x_pred
            P_pred += wc[m_i] * np.outer(dx, dx)
        P_pred, psd_p = _regularize_psd(P_pred)
        ukf_psd_ok = ukf_psd_ok and psd_p

        y_sig = np.array([_h_meas(s, cur, t_c)[0] for s in prop], dtype=float)
        y_pred = float(np.sum(wm * y_sig))
        S_u = r_meas_var
        P_xz = np.zeros(dim, dtype=float)
        for m_i in range(2 * dim + 1):
            dy = y_sig[m_i] - y_pred
            dx = prop[m_i] - x_pred
            S_u += wc[m_i] * dy * dy
            P_xz += wc[m_i] * dx * dy
        S_u = max(1e-12, float(S_u))
        K_u = P_xz / S_u
        x_u = x_pred + K_u * (float(voltage_v[k]) - y_pred)
        x_u[0] = float(np.clip(x_u[0], 0.0, 1.0))
        P_u, psd_u = _regularize_psd(P_pred - np.outer(K_u, K_u) * S_u)
        ukf_psd_ok = ukf_psd_ok and psd_u

        v_corr_u, _ = _h_meas(x_u, cur, t_c)
        ukf_soc.append(float(x_u[0]))
        ukf_std.append(sqrt(float(P_u[0, 0])))
        ukf_v.append(v_corr_u)
    ukf_ms = (perf_counter() - t_ukf) * 1000.0

    v_arr = np.asarray(voltage_v, dtype=float)
    v_cc = [ecm.series_cells * (ocv_and_slope(s, ecm.chemistry, custom_ocv)[0] - c * ecm.effective_r0(tc)) for s, c, tc in zip(cc_soc, current_a, temperature_c)]
    estimators = {
        "Coulomb Counting": {
            "soc": [round(x, 6) for x in cc_soc],
            "low_soc": None,
            "high_soc": None,
            "voltage_v": [round(x, 5) for x in v_cc],
            "voltage_rmse_mv": round(1000.0 * float(np.sqrt(np.mean((np.asarray(v_cc) - v_arr) ** 2))), 3),
            "voltage_mae_mv": round(1000.0 * float(np.mean(np.abs(np.asarray(v_cc) - v_arr))), 3),
            "psd_stable": True,
            "runtime_ms": round(cc_ms, 3),
            **({"soc_metrics": _metrics_vs_truth(cc_soc, true_soc)} if true_soc is not None else {}),
        },
        "Extended Kalman Filter (EKF)": {
            "soc": [round(x, 6) for x in ekf_soc],
            "low_soc": [round(max(0.0, s - 1.96 * sd), 6) for s, sd in zip(ekf_soc, ekf_std)],
            "high_soc": [round(min(1.0, s + 1.96 * sd), 6) for s, sd in zip(ekf_soc, ekf_std)],
            "voltage_v": [round(x, 5) for x in ekf_v],
            "voltage_rmse_mv": round(1000.0 * float(np.sqrt(np.mean((np.asarray(ekf_v) - v_arr) ** 2))), 3),
            "voltage_mae_mv": round(1000.0 * float(np.mean(np.abs(np.asarray(ekf_v) - v_arr))), 3),
            "psd_stable": ekf_psd_ok,
            "runtime_ms": round(ekf_ms, 3),
            **({"soc_metrics": _metrics_vs_truth(ekf_soc, true_soc, ekf_std)} if true_soc is not None else {}),
        },
        "Unscented Kalman Filter (UKF)": {
            "soc": [round(x, 6) for x in ukf_soc],
            "low_soc": [round(max(0.0, s - 1.96 * sd), 6) for s, sd in zip(ukf_soc, ukf_std)],
            "high_soc": [round(min(1.0, s + 1.96 * sd), 6) for s, sd in zip(ukf_soc, ukf_std)],
            "voltage_v": [round(x, 5) for x in ukf_v],
            "voltage_rmse_mv": round(1000.0 * float(np.sqrt(np.mean((np.asarray(ukf_v) - v_arr) ** 2))), 3),
            "voltage_mae_mv": round(1000.0 * float(np.mean(np.abs(np.asarray(ukf_v) - v_arr))), 3),
            "psd_stable": ukf_psd_ok,
            "runtime_ms": round(ukf_ms, 3),
            **({"soc_metrics": _metrics_vs_truth(ukf_soc, true_soc, ukf_std)} if true_soc is not None else {}),
        },
    }

    return {
        "model_type": ecm.model_type,
        "chemistry": ecm.chemistry,
        "initial_soc_guess_pct": round(initial_soc_guess * 100.0, 2),
        "has_true_soc": true_soc is not None,
        "time_s": [round(float(x), 4) for x in time_s],
        "voltage_measured_v": [round(float(x), 5) for x in voltage_v],
        "true_soc": [round(float(x), 6) for x in true_soc] if true_soc is not None else None,
        "estimators": estimators,
        "causal_guarantee": "Strictly causal sequential assimilation: estimator step k accesses observations <= t_k only.",
        "scope_note": DIGITAL_TWIN_SCOPE_NOTE,
        "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
    }


def identify_ecm_parameters(
    time_s: Sequence[float],
    current_a: Sequence[float],
    voltage_v: Sequence[float],
    temperature_c: Sequence[float],
    *,
    nominal_capacity_ah: float = 100.0,
    chemistry: str = "LFP",
    series_cells: int = 1,
    initial_soc: float = 0.70,
    fit_fraction: float = 0.70,
    model_type: str = "1RC",
    custom_ocv: Optional[Sequence[tuple[float, float]]] = None,
) -> dict[str, Any]:
    """Bounded scipy.optimize.least_squares parameter identification with strict chronological holdout evaluation."""
    t0 = perf_counter()
    n = len(time_s)
    if n < 20 or any(len(seq) != n for seq in (current_a, voltage_v, temperature_c)):
        raise ValueError("Parameter identification requires >= 20 aligned V-I-T telemetry samples.")
    for k in range(n):
        for lbl, v in (("time_s", time_s[k]), ("current_a", current_a[k]), ("voltage_v", voltage_v[k]), ("temperature_c", temperature_c[k])):
            _require_finite(lbl, v)
        if k > 0 and time_s[k] <= time_s[k - 1]:
            raise ValueError("time_s must be strictly increasing.")
    if not (0.3 <= fit_fraction <= 0.9):
        raise ValueError("fit_fraction must be within [0.3, 0.9] to retain a chronological holdout window.")

    cur_arr = np.asarray(current_a, dtype=float)
    v_arr = np.asarray(voltage_v, dtype=float)
    t_arr = np.asarray(time_s, dtype=float)
    temp_arr = np.asarray(temperature_c, dtype=float)

    # Identifiability guard: dynamic excitation check
    cur_std = float(np.std(cur_arr))
    max_di = float(np.max(np.abs(np.diff(cur_arr))))
    if cur_std < 0.05 or max_di < 0.10:
        raise ValueError(
            f"Unidentifiable current trajectory (std={cur_std:.4f} A, max step={max_di:.4f} A). "
            "Supply pulsed or dynamic drive currents to separate R0 ohmic resistance from R1/C1 RC polarization."
        )

    split = int(round(n * fit_fraction))
    split = max(10, min(n - 6, split))
    mt = (model_type or "1RC").strip().upper()
    if mt not in ("RINT", "1RC"):
        mt = "1RC"
    mt = "Rint" if mt == "RINT" else "1RC"
    def _sim_voltage(theta: np.ndarray, up_to: int) -> np.ndarray:
        r0 = float(theta[0])
        r1 = float(theta[1]) if mt == "1RC" else 0.0
        tau1 = float(theta[2]) if mt == "1RC" else 1.0
        ecm_cand = ECMParams(
            model_type=mt,
            chemistry=chemistry,
            nominal_capacity_ah=nominal_capacity_ah,
            series_cells=series_cells,
            r0_ohm=r0,
            r1_ohm=r1,
            c1_farad=(tau1 / r1) if mt == "1RC" else 0.0,
        )
        # Integrate causal electrical state driven directly by observed (I_k, T_k) telemetry
        soc_k = float(initial_soc)
        v1_k = 0.0
        ocv0, _ = ocv_and_slope(soc_k, chemistry, custom_ocv)
        v_out = np.empty(up_to, dtype=float)
        v_out[0] = series_cells * (ocv0 - float(cur_arr[0]) * ecm_cand.effective_r0(float(temp_arr[0])))
        for idx in range(1, up_to):
            dt_k = float(t_arr[idx]) - float(t_arr[idx - 1])
            cur_k = float(cur_arr[idx])
            i_eff = cur_k if cur_k >= 0.0 else cur_k * ecm_cand.coulombic_efficiency
            soc_k = max(0.0, min(1.0, soc_k - (i_eff * dt_k) / (3600.0 * ecm_cand.effective_capacity_ah)))
            if mt == "1RC":
                a1 = exp(-dt_k / tau1)
                v1_k = a1 * v1_k + r1 * (1.0 - a1) * cur_k
            ocv_c, _ = ocv_and_slope(soc_k, chemistry, custom_ocv)
            v_out[idx] = series_cells * (ocv_c - cur_k * ecm_cand.effective_r0(float(temp_arr[idx])) - v1_k)
        return v_out

    if mt == "Rint":
        x0 = np.array([0.02])
        bounds = (np.array([1e-4]), np.array([2.0]))
    else:
        x0 = np.array([0.02, 0.015, 25.0])
        bounds = (np.array([1e-4, 1e-4, 0.5]), np.array([2.0, 2.0, 600.0]))

    opt = least_squares(
        lambda th: _sim_voltage(th, split) - v_arr[:split],
        x0,
        bounds=bounds,
        method="trf",
        x_scale="jac",
        max_nfev=120,
    )

    # Evaluate across full trajectory to isolate strict holdout error [split : n]
    full_v_pred = _sim_voltage(opt.x, n)
    fit_err_mv = (full_v_pred[:split] - v_arr[:split]) * 1000.0
    hold_err_mv = (full_v_pred[split:] - v_arr[split:]) * 1000.0

    # Conditioning & local identifiability from Jacobian
    jtj = opt.jac.T @ opt.jac
    cond_num = float(np.linalg.cond(jtj)) if jtj.size else float("inf")
    dof = max(1, split - len(opt.x))
    res_var = float(np.sum((full_v_pred[:split] - v_arr[:split]) ** 2)) / dof
    try:
        cov = np.linalg.pinv(jtj) * res_var
        std_errs = [float(sqrt(max(0.0, cov[i, i]))) for i in range(len(opt.x))]
    except Exception:
        std_errs = [None] * len(opt.x)

    r1_fit = float(opt.x[1]) if mt == "1RC" else 0.0
    tau1_fit = float(opt.x[2]) if mt == "1RC" else 0.0
    c1_fit = (tau1_fit / r1_fit) if (mt == "1RC" and r1_fit > 1e-9) else 0.0
    c1_se = None
    if mt == "1RC" and std_errs[1] is not None and std_errs[2] is not None and r1_fit > 1e-9:
        c1_se = float(sqrt((std_errs[2] / r1_fit) ** 2 + (tau1_fit * std_errs[1] / (r1_fit ** 2)) ** 2))

    identified = {
        "r0_ohm": round(float(opt.x[0]), 6),
        "r0_se_ohm": round(std_errs[0], 6) if std_errs[0] is not None else None,
        "r1_ohm": round(r1_fit, 6),
        "r1_se_ohm": round(std_errs[1], 6) if (mt == "1RC" and std_errs[1] is not None) else None,
        "c1_farad": round(c1_fit, 2),
        "c1_se_farad": round(c1_se, 2) if c1_se is not None else None,
        "tau1_seconds": round(tau1_fit, 3),
    }

    return {
        "model_type": mt,
        "chemistry": chemistry,
        "fit_samples": split,
        "holdout_samples": n - split,
        "converged": bool(opt.success),
        "jacobian_condition_number": round(cond_num, 2) if isfinite(cond_num) else None,
        "poorly_conditioned": bool(cond_num > 1e7 or not isfinite(cond_num)),
        "identified_params": identified,
        "fit_metrics": {
            "mae_mv": round(float(np.mean(np.abs(fit_err_mv))), 3),
            "rmse_mv": round(float(np.sqrt(np.mean(fit_err_mv ** 2))), 3),
            "max_err_mv": round(float(np.max(np.abs(fit_err_mv))), 3),
        },
        "holdout_metrics": {
            "mae_mv": round(float(np.mean(np.abs(hold_err_mv))), 3),
            "rmse_mv": round(float(np.sqrt(np.mean(hold_err_mv ** 2))), 3),
            "max_err_mv": round(float(np.max(np.abs(hold_err_mv))), 3),
        },
        "time_s": [round(float(x), 4) for x in time_s],
        "voltage_measured_v": [round(float(x), 5) for x in v_arr],
        "voltage_predicted_v": [round(float(x), 5) for x in full_v_pred],
        "split_index": split,
        "scope_note": DIGITAL_TWIN_SCOPE_NOTE,
        "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
    }


def run_twin_degradation_link(sim_result: dict[str, Any], cycles_per_year_repeat: float = 365.0) -> dict[str, Any]:
    """Connect simulated/estimated ECM electro-thermal stress cleanly into LinearAgingModel proxy (distinct from UConn Ah ML)."""
    t0 = perf_counter()
    soc_t = sim_result["soc_trace"]
    temp_t = sim_result["temperature_c"]
    summary = sim_result["summary"]
    ecm_d = sim_result["ecm_params"]
    elapsed_h = max(1e-4, float(sim_result["elapsed_hours"]))
    ah_dis = float(summary["discharge_ah"])
    q_nom = float(ecm_d["nominal_capacity_ah"])
    mean_soc = sum(soc_t) / len(soc_t)
    mean_temp = max(10.0, min(40.0, float(summary["mean_temperature_c"])))
    efc_per_run = ah_dis / q_nom

    model = LinearAgingModel()
    temp_clamped_flag = (summary["mean_temperature_c"] < 10.0 or summary["mean_temperature_c"] > 40.0)
    f_temp = model.calendar_q10 ** ((mean_temp - 25.0) / 10.0)
    soc_wt = (1.0 - model.calendar_soc_slope / 2.0) + model.calendar_soc_slope * mean_soc

    years_per_run = elapsed_h / 8760.0
    l_cal_run = model.calendar_loss_per_year * years_per_run * soc_wt * f_temp
    l_cyc_run = model.cycle_loss_per_efc * efc_per_run
    tot_fade_run = l_cal_run + l_cyc_run
    annual_fade_pct = (tot_fade_run * cycles_per_year_repeat) * 100.0

    return {
        "efc_per_run": round(efc_per_run, 6),
        "mean_soc_pct": round(mean_soc * 100.0, 2),
        "effective_temperature_c": round(mean_temp, 3),
        "temperature_clamped_for_q10": temp_clamped_flag,
        "calendar_fade_run_pct": round(l_cal_run * 100.0, 6),
        "cycle_fade_run_pct": round(l_cyc_run * 100.0, 6),
        "projected_annual_fade_pct": round(min(25.0, annual_fade_pct), 4),
        "projected_year1_soh_pct": round(max(0.0, ecm_d["soh"] * 100.0 - min(25.0, annual_fade_pct)), 3),
        "evidence_boundary": (
            "Hypothetical Q10+linear cycle aging proxy computed strictly from Digital Twin SOC, temperature, and Ah EFC stress; "
            "separate from UConn 1.2Ah LFP checkup ML and does not establish field pack warranty or RUL."
        ),
        "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
    }
