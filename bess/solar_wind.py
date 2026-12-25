"""Virtual Solar PV and Wind Aerodynamic Estimators (Section 11 — Never Substitutes Measured Streams Silently)."""

from __future__ import annotations

from typing import Sequence

from .battery import _require_finite

MODEL_VERSION = "v10.0.0-renewable-virtual"


def simulate_pv_ac_kw(
    irradiance_w_m2: Sequence[float],
    ambient_temp_c: Sequence[float],
    *,
    p_stc_kw: float,
    p_ac_rated_kw: float,
    gamma_p_per_c: float = -0.004,
    noct_c: float = 45.0,
    eta_inverter: float = 0.96,
) -> list[float]:
    """
    P_dc = P_stc * (G / 1000) * [1 + gamma_P * (T_cell - 25)], P_ac = min(P_dc * eta_inv, P_ac_rated).
    Nighttime (G <= 0) is strictly clamped to 0.0 kW so negative generation cannot occur.
    """
    _require_finite("PV STC kW", p_stc_kw)
    _require_finite("PV AC rated kW", p_ac_rated_kw)
    if p_stc_kw < 0 or p_ac_rated_kw < 0 or not 0 < eta_inverter <= 1.0:
        raise ValueError("PV parameters must be nonnegative with eta_inverter in (0, 1].")
    if len(irradiance_w_m2) != len(ambient_temp_c):
        raise ValueError("Irradiance and ambient temperature lengths must match.")

    out: list[float] = []
    for g_raw, ta_raw in zip(irradiance_w_m2, ambient_temp_c):
        g = float(g_raw)
        ta = float(ta_raw)
        _require_finite("Irradiance W/m2", g)
        _require_finite("Ambient temp C", ta)
        if g <= 0.0:
            out.append(0.0)
            continue
        t_cell = ta + ((noct_c - 20.0) / 800.0) * g
        p_dc = p_stc_kw * (g / 1000.0) * (1.0 + gamma_p_per_c * (t_cell - 25.0))
        p_ac = max(0.0, min(p_dc * eta_inverter, p_ac_rated_kw))
        out.append(min(float(p_ac_rated_kw), round(p_ac, 6)))
    return out


def simulate_wind_kw(
    wind_speed_m_s: Sequence[float],
    *,
    rated_kw: float,
    rotor_area_m2: float = 1250.0,
    cp: float = 0.40,
    air_density_kg_m3: float = 1.225,
    v_cut_in: float = 3.0,
    v_cut_out: float = 25.0,
) -> list[float]:
    """
    Aerodynamic estimator P_aero = 0.5 * rho * A * Cp * v^3 / 1000 capped by turbine rated_kw
    and gated cleanly outside [v_cut_in, v_cut_out].
    """
    _require_finite("Wind rated kW", rated_kw)
    out: list[float] = []
    for v_raw in wind_speed_m_s:
        v = float(v_raw)
        _require_finite("Wind speed m/s", v)
        if v < v_cut_in or v > v_cut_out or v <= 0.0:
            out.append(0.0)
            continue
        p_kw = 0.5 * air_density_kg_m3 * rotor_area_m2 * cp * (v ** 3) / 1000.0
        out.append(min(float(rated_kw), round(min(max(0.0, p_kw), rated_kw), 6)))
    return out
