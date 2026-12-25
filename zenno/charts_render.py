"""Headless Matplotlib & SVG scientific chart rendering from authentic ZENNO computation results."""

from html import escape
from io import BytesIO
from typing import Any, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DEEP_TEAL = "#081F23"
MIDNIGHT = "#102D2C"
EMERALD = "#087F5B"
MINT = "#41E6AE"
AMBER = "#FFAC32"
SLATE = "#334155"
CORAL = "#C2410C"
VIOLET = "#6D28D9"


def _fig_to_png(fig) -> bytes:
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=180, bbox_inches="tight", facecolor="#FFFFFF")
    plt.close(fig)
    return buf.getvalue()


def render_power_flow_png(sim_result: dict[str, Any]) -> Optional[bytes]:
    flows = sim_result.get("flows") or []
    if not flows:
        return None
    x = list(range(len(flows)))
    labels = [f["start_utc"][11:16] for f in flows]
    load = [f["load_requested_kw"] for f in flows]
    solar = [f["solar_kw"] for f in flows]
    imp = [f["grid_import_kw"] for f in flows]
    exp = [-f["grid_export_kw"] for f in flows]
    batt = [f["battery_request_kw"] for f in flows]

    fig, ax = plt.subplots(figsize=(8.2, 3.6))
    ax.step(x, load, where="post", label="Load (kW)", color=DEEP_TEAL, linewidth=2.0)
    ax.step(x, solar, where="post", label="Solar PV (kW)", color=EMERALD, linewidth=2.0)
    ax.step(x, imp, where="post", label="Grid Import (kW)", color="#2563EB", linewidth=1.6, linestyle="--")
    if any(abs(v) > 0 for v in exp):
        ax.step(x, exp, where="post", label="Grid Export (-kW)", color=VIOLET, linewidth=1.5)
    ax.step(x, batt, where="post", label="Battery AC (±kW)", color=AMBER, linewidth=2.0)
    ax.axhline(0, color="#94A3B8", linewidth=0.8)
    step_tick = max(1, len(labels) // 8)
    ax.set_xticks(x[::step_tick])
    ax.set_xticklabels(labels[::step_tick], rotation=0, fontsize=8)
    ax.set_ylabel("Average AC Power (kW)", fontsize=9, color=DEEP_TEAL)
    ax.set_xlabel("Interval Start (UTC)", fontsize=9, color=DEEP_TEAL)
    ax.set_title("AC Site Power Ledger & Battery Dispatch", fontsize=10.5, fontweight="bold", color=DEEP_TEAL)
    ax.grid(True, linestyle=":", alpha=0.5, color="#CBD5E1")
    ax.legend(loc="upper right", fontsize=7.5, ncol=3, frameon=True)
    return _fig_to_png(fig)


def render_soc_png(sim_result: dict[str, Any]) -> Optional[bytes]:
    soc_hist = sim_result.get("soc_history") or []
    if not soc_hist:
        return None
    x = list(range(len(soc_hist)))
    y = [pt["soc_pct"] for pt in soc_hist]
    labels = [pt["timestamp"][11:16] for pt in soc_hist]

    fig, ax = plt.subplots(figsize=(8.2, 3.1))
    ax.plot(x, y, marker="o", markersize=3.2, linewidth=2.2, color=EMERALD, label="SOC (%)")
    ax.fill_between(x, y, alpha=0.14, color=MINT)
    step_tick = max(1, len(labels) // 8)
    ax.set_xticks(x[::step_tick])
    ax.set_xticklabels(labels[::step_tick], fontsize=8)
    ax.set_ylim(0, 100)
    ax.set_ylabel("State of Charge (%)", fontsize=9, color=DEEP_TEAL)
    ax.set_xlabel("Boundary Timestamp (UTC)", fontsize=9, color=DEEP_TEAL)
    ax.set_title("Battery State of Charge Trajectory", fontsize=10.5, fontweight="bold", color=DEEP_TEAL)
    ax.grid(True, linestyle=":", alpha=0.5, color="#CBD5E1")
    ax.legend(loc="upper right", fontsize=8)
    return _fig_to_png(fig)


def render_strategy_comparison_png(dispatch_result: dict[str, Any]) -> Optional[bytes]:
    strategies = dispatch_result.get("strategies") or {}
    unit = dispatch_result.get("unit", "inr")
    currency = dispatch_result.get("currency", "INR")
    names: list[str] = []
    bills: list[float] = []
    wears: list[float] = []

    baseline = dispatch_result.get("baseline") or {}
    base_costs = baseline.get("costs") or {}
    base_bill = base_costs.get(f"bill_{unit}", base_costs.get("total"))
    if baseline.get("feasible") and base_bill is not None:
        names.append("No Battery")
        bills.append(float(base_bill))
        wears.append(0.0)

    for s_name, payload in strategies.items():
        costs = payload.get("costs") or {}
        strat_bill = costs.get(f"bill_{unit}", costs.get("total"))
        if payload.get("feasible") and strat_bill is not None:
            short = s_name.split(" ", 1)[0]
            names.append(short)
            bills.append(float(strat_bill))
            wears.append(float(costs.get(f"wear_{unit}", 0.0)))

    if not names:
        return None
    fig, ax = plt.subplots(figsize=(7.4, 3.4))
    idx = list(range(len(names)))
    ax.bar(idx, bills, label=f"Utility Bill ({currency})", color=DEEP_TEAL, width=0.5)
    ax.bar(idx, wears, bottom=bills, label=f"Modeled Wear Proxy ({currency})", color=AMBER, width=0.5)
    ax.set_xticks(idx)
    ax.set_xticklabels(names, fontsize=8.5)
    ax.set_ylabel(f"Cost ({currency})", fontsize=9, color=DEEP_TEAL)
    ax.set_title(f"Economic Strategy Comparison ({currency})", fontsize=10.5, fontweight="bold", color=DEEP_TEAL)
    ax.grid(True, axis="y", linestyle=":", alpha=0.5)
    ax.legend(fontsize=8)
    return _fig_to_png(fig)


def render_degradation_png(deg_result: dict[str, Any]) -> Optional[bytes]:
    proj = deg_result.get("projection") or []
    if len(proj) < 2:
        return None
    x = [p["elapsed_days"] for p in proj]
    y = [p["projected_soh_pct"] for p in proj]
    fig, ax = plt.subplots(figsize=(7.4, 3.1))
    ax.plot(x, y, marker="o", markersize=3, linewidth=2.0, color=EMERALD, label="Projected SOH (%)")
    ax.set_xlabel("Elapsed Exposure (Days)", fontsize=9, color=DEEP_TEAL)
    ax.set_ylabel("Projected SOH (%)", fontsize=9, color=DEEP_TEAL)
    ax.set_title("Hypothetical Capacity Fade Projection", fontsize=10.5, fontweight="bold", color=DEEP_TEAL)
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.legend(fontsize=8)
    return _fig_to_png(fig)


def render_risk_frontier_png(robust_result: dict[str, Any]) -> Optional[bytes]:
    summary = robust_result.get("robust_summary") or {}
    currency = robust_result.get("currency", "INR")
    pts = []
    for name, s in summary.items():
        if s.get("common_cost"):
            pts.append((name, float(s["common_cost"]["mean"]), 100.0 * float(s["feasibility"]), bool(s.get("nondominated"))))
    if not pts:
        return None
    fig, ax = plt.subplots(figsize=(7.6, 3.6))
    for name, mean_cost, feas_pct, nondom in pts:
        marker = "D" if nondom else ("*" if "Perfect" in name else "o")
        color = EMERALD if nondom else (AMBER if "Adaptive" in name else SLATE)
        ax.scatter([mean_cost], [feas_pct], s=75 if marker != "*" else 110, marker=marker, color=color, zorder=4)
        ax.annotate(name[:18], (mean_cost, feas_pct), textcoords="offset points", xytext=(5, 4), fontsize=7)
    ax.set_xlabel(f"Common Priced Mean Cost ({currency})", fontsize=9, color=DEEP_TEAL)
    ax.set_ylabel("Empirical Feasibility (%)", fontsize=9, color=DEEP_TEAL)
    ax.set_title("Reliability vs Cost Frontier (Held-Out Draws)", fontsize=10.5, fontweight="bold", color=DEEP_TEAL)
    ax.set_ylim(-5, 108)
    ax.grid(True, linestyle=":", alpha=0.5)
    return _fig_to_png(fig)


def render_ml_forecast_png(ml_result: dict[str, Any]) -> Optional[bytes]:
    preds = ml_result.get("test_predictions") or []
    selected = ml_result.get("selected_model")
    if not preds or not selected:
        return None
    first_cell = preds[0]["cell"]
    rows = [r for r in preds if r["cell"] == first_cell]
    x = [r["target"] for r in rows]
    meas = [100.0 * r["measured"] for r in rows]
    pred = [100.0 * r["predictions"][selected] for r in rows]
    fig, ax = plt.subplots(figsize=(7.4, 3.2))
    ax.plot(x, meas, marker="o", markersize=3.5, label="Measured SOH (%)", color=DEEP_TEAL)
    ax.plot(x, pred, marker="s", markersize=3.2, label=f"{selected} Predicted (%)", color=EMERALD)
    if rows[0].get("low") is not None:
        lo = [100.0 * r["low"] for r in rows]
        hi = [100.0 * r["high"] for r in rows]
        ax.fill_between(x, lo, hi, color=MINT, alpha=0.22, label="90% Conformal Band")
    ax.set_xlabel("Checkup Index", fontsize=9, color=DEEP_TEAL)
    ax.set_ylabel("Capacity-Based SOH (%)", fontsize=9, color=DEEP_TEAL)
    ax.set_title(f"Held-Out Cell Capacity Forecast ({first_cell})", fontsize=10.5, fontweight="bold", color=DEEP_TEAL)
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.legend(fontsize=7.5)
    return _fig_to_png(fig)


def render_svg_power_chart(sim_result: dict[str, Any]) -> str:
    flows = sim_result.get("flows") or []
    if not flows:
        return "<p>No interval flows available.</p>"
    series = (
        ("Load", DEEP_TEAL, [f["load_requested_kw"] for f in flows]),
        ("Solar PV", EMERALD, [f["solar_kw"] for f in flows]),
        ("Grid Import", "#2563EB", [f["grid_import_kw"] for f in flows]),
        ("Grid Export", VIOLET, [-f["grid_export_kw"] for f in flows]),
        ("Battery AC", AMBER, [f["battery_request_kw"] for f in flows]),
    )
    low = min(0.0, *(min(v) for _, _, v in series))
    high = max(1.0, *(max(v) for _, _, v in series))
    span = high - low or 1.0
    offset = lambda y: 158.0 - 134.0 * (y - low) / span
    width = 540.0 / len(flows)
    paths = []
    for _, color, values in series:
        pts = " ".join(
            f"{x:.2f},{offset(y):.2f}"
            for i, y in enumerate(values)
            for x in (54.0 + i * width, 54.0 + (i + 1) * width)
        )
        paths.append(f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2"/>')
    axis = "".join(
        f'<text x="48" y="{offset(y):.2f}" text-anchor="end">{y:.3g}</text>'
        for y in sorted({low, 0.0, high})
    )
    legend = " · ".join(f'<span style="color:{c};font-weight:600">{escape(n)}</span>' for n, c, _ in series)
    return (
        '<figure><svg viewBox="0 0 620 190" role="img" aria-label="AC power flows in kW">'
        f'<g font-family="system-ui,sans-serif" font-size="11" fill="{DEEP_TEAL}">{axis}'
        '<text x="8" y="14">kW</text><text x="270" y="182">Ordered UTC Intervals</text></g>'
        f'<line x1="54" y1="{offset(0.0):.2f}" x2="594" y2="{offset(0.0):.2f}" stroke="#CBD5E1"/>'
        + "".join(paths)
        + f"</svg><figcaption>{legend}</figcaption></figure>"
    )


def render_planning_configs_png(configs_result: dict[str, Any]) -> Optional[bytes]:
    configs = [c for c in (configs_result.get("configurations") or []) if c.get("feasible") and c.get("lifecycle")]
    if not configs:
        return None
    names = [c["configuration"] for c in configs]
    npvs = [c["lifecycle"]["npv"] / 1e5 for c in configs]  # Lakh INR
    costs = [c["lifecycle"]["annualized_total_system_cost"] / 1e5 for c in configs]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.2, 3.3))
    colors1 = [EMERALD if v >= 0 else CORAL for v in npvs]
    ax1.bar(names, npvs, color=colors1)
    ax1.axhline(0, color="#94A3B8", linewidth=0.9)
    ax1.set_title("Lifecycle NPV (Lakh INR)", fontsize=10, fontweight="bold", color=DEEP_TEAL)
    ax1.set_ylabel("NPV (Lakh INR)", fontsize=8.5, color=DEEP_TEAL)
    ax1.tick_params(axis="x", labelrotation=18, labelsize=7.5)
    ax1.grid(True, axis="y", linestyle=":", alpha=0.5)

    ax2.bar(names, costs, color=MIDNIGHT)
    ax2.set_title("Annualized Total System Cost (Lakh/yr)", fontsize=10, fontweight="bold", color=DEEP_TEAL)
    ax2.set_ylabel("Annualized Cost (Lakh/yr)", fontsize=8.5, color=DEEP_TEAL)
    ax2.tick_params(axis="x", labelrotation=18, labelsize=7.5)
    ax2.grid(True, axis="y", linestyle=":", alpha=0.5)
    fig.tight_layout()
    return _fig_to_png(fig)


def render_digital_twin_png(twin_result: dict[str, Any]) -> Optional[bytes]:
    t = twin_result.get("time_s")
    if not t:
        return None
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8.2, 4.4), sharex=True)
    if "estimators" in twin_result:
        est = twin_result["estimators"]
        if twin_result.get("true_soc"):
            ax1.plot(t, [100.0 * s for s in twin_result["true_soc"]], label="True SOC (%)", color=DEEP_TEAL, linewidth=2.0)
        for name, clr in (("Coulomb Counting", CORAL), ("Extended Kalman Filter (EKF)", EMERALD), ("Unscented Kalman Filter (UKF)", "#2563EB")):
            if name in est:
                ax1.plot(t, [100.0 * s for s in est[name]["soc"]], label=name, color=clr, linewidth=1.6)
        ax1.set_ylabel("SOC (%)", fontsize=8.5, color=DEEP_TEAL)
        ax1.set_title("Causal SOC Estimators: CC vs EKF vs UKF", fontsize=10, fontweight="bold", color=DEEP_TEAL)
        ax1.legend(fontsize=7, ncol=2)
        ax1.grid(True, linestyle=":", alpha=0.5)

        if "voltage_measured_v" in twin_result and "Extended Kalman Filter (EKF)" in est:
            ax2.plot(t, twin_result["voltage_measured_v"], label="Measured V", color=SLATE, linewidth=1.2, alpha=0.7)
            ax2.plot(t, est["Extended Kalman Filter (EKF)"]["voltage_v"], label="EKF V_pred", color=EMERALD, linewidth=1.5)
            ax2.set_ylabel("Terminal V", fontsize=8.5, color=DEEP_TEAL)
            ax2.set_xlabel("Elapsed Time (s)", fontsize=8.5, color=DEEP_TEAL)
            ax2.legend(fontsize=7)
            ax2.grid(True, linestyle=":", alpha=0.5)
    else:
        ax1.plot(t, twin_result.get("terminal_voltage_v") or [], label="Terminal Voltage (V)", color=DEEP_TEAL, linewidth=1.8)
        if twin_result.get("ocv_v"):
            ax1.plot(t, twin_result["ocv_v"], label="OCV (V)", color=EMERALD, linestyle="--", linewidth=1.4)
        ax1.set_ylabel("Voltage (V)", fontsize=8.5, color=DEEP_TEAL)
        ax1.set_title(f"Digital Twin ECM & Thermal Response ({twin_result.get('model_type', '1RC')})", fontsize=10, fontweight="bold", color=DEEP_TEAL)
        ax1.legend(fontsize=7.5)
        ax1.grid(True, linestyle=":", alpha=0.5)

        ax2.plot(t, twin_result.get("temperature_c") or [], label="Lumped Temp (°C)", color=CORAL, linewidth=1.8)
        ax2.set_ylabel("Temperature (°C)", fontsize=8.5, color=DEEP_TEAL)
        ax2.set_xlabel("Elapsed Time (s)", fontsize=8.5, color=DEEP_TEAL)
        ax2.legend(fontsize=7.5)
        ax2.grid(True, linestyle=":", alpha=0.5)
    fig.tight_layout()
    return _fig_to_png(fig)


def render_predictive_forecast_png(pred_result: dict[str, Any]) -> bytes:
    """Render ZENNO 5.0 probabilistic forecast + empirical PI chart or decision-impact comparison."""
    fig, ax = plt.subplots(figsize=(8.2, 3.8))
    if "strategies" in pred_result:
        feasible = [s for s in (pred_result.get("strategies") or []) if s.get("feasible") and s.get("realized_operating_cost") is not None]
        labels = [s["label"].replace(" + S3 Dispatch", "") for s in feasible]
        costs = [s["realized_operating_cost"] for s in feasible]
        colors_bar = [EMERALD if i == 0 else DEEP_TEAL for i in range(len(feasible))]
        ax.barh(labels, costs, color=colors_bar)
        ax.set_xlabel("Realized Operating Cost (Bill + Wear)", fontsize=9, color=DEEP_TEAL)
        ax.set_title("Prediction-to-Decision Impact (Causal Replay)", fontsize=10.5, fontweight="bold", color=DEEP_TEAL)
        ax.grid(True, axis="x", linestyle=":", alpha=0.5)
    else:
        hist = pred_result.get("history_values") or []
        fut = pred_result.get("point_forecast") or []
        lo90 = pred_result.get("pi_90_lower") or []
        hi90 = pred_result.get("pi_90_upper") or []
        hx = list(range(len(hist)))
        fx = list(range(len(hist), len(hist) + len(fut)))
        ax.plot(hx, hist, label="Observed History", color=DEEP_TEAL, linewidth=1.8)
        if fut:
            ax.plot(fx, fut, label=f"Point Forecast ({pred_result.get('selected_model_name', 'Best')})", color=EMERALD, linewidth=2.0)
            if len(lo90) == len(fx) and len(hi90) == len(fx):
                ax.fill_between(fx, lo90, hi90, color=MINT, alpha=0.28, label="Conformal 90% PI")
        ax.set_ylabel(str(pred_result.get("target", "Value")), fontsize=9, color=DEEP_TEAL)
        ax.set_xlabel("Step Index", fontsize=9, color=DEEP_TEAL)
        ax.set_title(f"Energy Future Forecast · Trust: {pred_result.get('trust', {}).get('trust_state', 'Evaluated')}", fontsize=10.5, fontweight="bold", color=DEEP_TEAL)
        ax.legend(fontsize=7.5)
        ax.grid(True, linestyle=":", alpha=0.5)
    fig.tight_layout()
    return _fig_to_png(fig)
