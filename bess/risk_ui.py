"""Offline uncertainty workspace and competition challenge."""
import streamlit as st

from .charts import _figure
from .experiment import scenario_template
from .forecast import Uncertainty, errors
from .finance import money, synthetic_prices
from .runtime import bound_study
from .risk import STRATEGIES
from .risk_experiment import CUSTOM, MSEDCL, RiskExperiment, export_json, load_config
from .tariffs import HT_LABEL, HT_SCOPE
from .technical_ui import decision_reports


def _controls(inputs, *, adaptive=False, robust=False):
    horizon = len(scenario_template(inputs.scenario, inputs.interval_minutes).profiles.timestamps)
    method = st.selectbox("Tariff", (CUSTOM[1], MSEDCL, CUSTOM[0]), key=f"study-tariff-{adaptive}-{robust}")
    is_ht = method == MSEDCL
    unit = "USD" if method == CUSTOM[0] else "INR"
    prices = synthetic_prices(unit)
    if is_ht:
        st.caption(f"{HT_LABEL}. {HT_SCOPE}")
    with st.form(f"uncertainty-{adaptive}-{robust}-{inputs}-{method}"):
        a, b, c = st.columns(3)
        count = a.number_input("Monte Carlo draws", 1, 300, 12)
        seed = b.number_input("Seed", 0, 2**31-1, 810)
        length = c.number_input("Forecast horizon (intervals)", 1, horizon, horizon)
        solar = a.number_input("Solar error σ (%)", 0.0, 200.0, 25.0)
        load = b.number_input("Load error σ (%)", 0.0, 200.0, 15.0)
        aging = c.number_input("Aging coefficient σ (%)", 0.0, 200.0, 30.0)
        solar_bias = a.number_input("Solar bias (%)", -100.0, 200.0, 0.0)
        load_bias = b.number_input("Load bias (%)", -100.0, 200.0, 0.0)
        rho = c.number_input("Serial correlation", 0.0, 0.99, 0.65)
        forecast_temp = a.number_input("Forecast cell temperature (°C)", 10.0, 40.0, 25.0)
        temperature = b.number_input("Temperature error σ (°C)", 0.0, 20.0, 3.0)
        replacement = c.number_input(f"Replacement assumption ({unit}/kWh)", 0.0,
                                     value=prices.replacement,
                                     help="Illustrative local-currency assumption, not an FX conversion.")
        settings = dict(replacement=replacement, temperature_c=forecast_temp)
        price = 0.0
        if is_ht:
            settings["power_factor"] = a.number_input("Assumed grid import power factor", 0.01, 1.0, 0.95)
        else:
            settings.update(
                off_peak=a.number_input(f"Off-peak import ({unit}/kWh)", 0.0, value=prices.off_peak),
                peak=b.number_input(f"Peak import ({unit}/kWh)", 0.0, value=prices.peak),
                export=c.number_input(f"Export credit ({unit}/kWh)", 0.0, value=prices.export),
                peak_start_utc=a.number_input("Peak start (UTC hour)", 0, 23, 11),
                peak_end_utc=b.number_input("Peak end (UTC hour)", 1, 24, 13),
                demand=c.number_input(f"Study-window demand ({unit}/kW)", 0.0, value=prices.demand),
            )
            price = a.number_input("Import price error σ (%)", 0.0, 200.0, 0.0)
        if adaptive:
            from .reliability import AdaptiveSettings
            interval = b.number_input("Revise forecasts every (intervals)", 1, horizon, 1)
            threshold = c.number_input(f"Cost overrun alert ({unit})", 0.0, value=10.0 if unit == "USD" else 300.0)
            adaptive_settings = AdaptiveSettings(interval, threshold)
        label = "Run robust comparison" if robust else ("Run adaptive comparison" if adaptive else "Run uncertainty experiment")
        submitted = st.form_submit_button(label, type="primary")
    config = RiskExperiment(inputs.scenario, inputs.interval_minutes, inputs.battery, inputs.grid_limits,
        inputs.initial_soc, Uncertainty(seed, count, length, solar/100, load/100, solar_bias/100,
        load_bias/100, rho, aging/100, temperature, price/100), method, **settings)
    bound_study(config.uncertainty)
    if adaptive:
        return config, adaptive_settings, submitted
    return config, submitted


def _results(report):
    unit = report["currency"]
    st.subheader("Paired simulation results")
    st.caption(f"{report['config']['scenario']} · {unit} · {report['billing_scope']}")
    summary = report["summary"]
    st.dataframe([{"Policy": key, "Feasible": f"{s['feasible']}/{s['attempted']}",
                   "Cost sample": s["cost"]["n"] if s["cost"] else 0,
                   "Mean cost":money(s["cost"]["mean"] if s["cost"] else None,unit,compact=True),
                   "Cost p95":money(s["cost"]["p95"] if s["cost"] else None,unit,compact=True),
                   "Worst cost":money(s["cost"]["worst"] if s["cost"] else None,unit,compact=True),
                   "Idle pairs": s["benefit_pairs"],
                   "Negative benefit (%)": 100*s["negative_benefit_frequency"]
                   if s["negative_benefit_frequency"] is not None else None}
                  for key, s in summary.items()], hide_index=True)
    with st.expander("Cost dispersion and paired downside risk"):
        st.dataframe([{"Policy": key,
                       "Median":money(s["cost"]["median"] if s["cost"] else None,unit,compact=True),
                       "Cost SD":money(s["cost"]["sd"] if s["cost"] else None,unit,compact=True),
                       "Cost p05":money(s["cost"]["p05"] if s["cost"] else None,unit,compact=True),
                       "Loss VaR 95%":money(s["loss_vs_idle"]["var"] if s["loss_vs_idle"] else None,unit,compact=True),
                       "Loss CVaR 95%":money(s["loss_vs_idle"]["cvar"] if s["loss_vs_idle"] else None,unit,compact=True),
                       "Oracle pairs":s["regret"]["n"] if s["regret"] else 0,
                       "Mean oracle regret":money(s["regret"]["mean"] if s["regret"] else None,unit,compact=True)}
                      for key, s in summary.items()], hide_index=True)
    st.caption("Costs are conditional on feasible, priced ledgers. Benefit and loss require a feasible installed-idle pair. "
               "Stress cases stay outside the Monte Carlo summary.")
    forecast_labels = {"load_kw": "Load (kW)", "solar_kw": "Solar (kW)",
                       "import_rates": f"Import price ({unit}/kWh)", "temperature_c": "Cell temperature (°C)",
                       "calendar_rate": "Calendar fade fraction/year", "cycle_rate": "Cycle fade fraction/EFC"}
    st.dataframe([{"Issued quantity": forecast_labels[key], **row}
                  for key, row in report["forecast_errors"].items()], hide_index=True)
    strategy = st.selectbox("Inspect forecast strategy", STRATEGIES)
    draws = report["scenarios"][:report["config"]["uncertainty"]["count"]]
    costs = [r["results"][strategy]["operating_cost"] for r in draws if "operating_cost" in r["results"][strategy]]
    if costs:
        figure = _figure("Scenario count")
        figure.update_xaxes(title_text=f"Operating cost ({unit})")
        figure.add_histogram(x=costs, marker_color="#128363", name=strategy)
        st.plotly_chart(figure)
    else:
        st.warning("This strategy has no priced realizations. Inspect a failure below.")
    worst = max((r for r in draws if "operating_cost" in r["results"][strategy]),
                key=lambda r: r["results"][strategy]["operating_cost"], default=draws[0])
    rows = {r["name"]: r for r in report["scenarios"]}
    option = st.selectbox("Challenge realization", tuple(rows), index=list(rows).index(worst["name"]), key=f"challenge-{strategy}")
    actual, issued = rows[option], report["issued"]
    row = actual["results"][strategy]
    st.subheader("Forecast challenge")
    figure = _figure("Interval-average power (kW)")
    for key, name, color in (("load_kw", "Load", "#34455c"), ("solar_kw", "Solar", "#128363")):
        for data, label, dash in ((issued, "forecast", "dash"), (actual, "realized", "solid")):
            figure.add_scatter(x=issued["utc"], y=data[key], name=f"{name} {label}", mode="lines+markers",
                               line=dict(shape="hv", color=color, dash=dash))
    plan = report["plans"][strategy].power_kw
    if plan is not None:
        figure.add_scatter(x=issued["utc"], y=plan, name="Frozen battery plan", mode="lines+markers",
                           line=dict(shape="hv", color="#a16037"))
    oracle = actual["oracle_power_kw"][STRATEGIES[2]]
    if oracle is not None:
        figure.add_scatter(x=issued["utc"], y=oracle, name="Hindsight S3 plan", mode="lines+markers",
                           line=dict(shape="hv", color="#764e94", dash="dot"))
    st.plotly_chart(figure)
    load_bias = errors(issued["load_kw"], actual["load_kw"])["bias"]
    solar_bias = errors(issued["solar_kw"], actual["solar_kw"])["bias"]
    st.write(f"Realized average load changed by {load_bias:+.2f} kW and solar by {solar_bias:+.2f} kW. "
             f"The battery schedule was frozen before the draw. Net grid demand follows load − solar − battery power.")
    if row["status"] != "Feasible":
        st.warning(row["status"])
    if row.get("unserved_charge_kwh", 0) > 0:
        st.caption("The terminal SOC shown in the diagnostic ledger assumes the requested charge was supplied.")
    st.dataframe([{"Quantity": key.replace("_", " "), "Value": str(value)} for key, value in row.items()
                  if key not in ("violations", "end_soc", "status")], hide_index=True)
    if row.get("violations"):
        st.dataframe(row["violations"], hide_index=True)
    payload = export_json(report)
    st.download_button("Download reproducible risk experiment", payload, "risk-experiment.json", "application/json")
    decision_reports("Forecast uncertainty", "uncertainty-technical-report", payload)


def render_uncertainty(inputs):
    st.title("Uncertainty and Stress Testing")
    st.caption("Synthetic forecast challenge · Assumed distributions · Offline")
    saved = st.session_state.get("risk_report")
    upload = st.file_uploader("Load an experiment JSON", type="json")
    if upload is not None and st.button("Replay saved configuration"):
        try:
            config = load_config(upload.getvalue())
            with st.spinner("Rebuilding the saved seeded experiment…"):
                st.session_state.risk_report = (None, config.run())
            saved = st.session_state.risk_report
        except (ValueError, OverflowError) as exc:
            st.session_state.pop("risk_report", None)
            st.error(str(exc))
            return
    if inputs.battery is None:
        st.info("Enable a battery in the sidebar to start a new experiment.")
    else:
        try:
            config, submitted = _controls(inputs)
            if submitted:
                with st.spinner("Freezing forecasts and replaying paired scenarios…"):
                    st.session_state.risk_report = (config, config.run())
                    saved = st.session_state.risk_report
            if saved and saved[0] is not None and saved[0] != config:
                saved = None
        except (ValueError, OverflowError) as exc:
            st.session_state.pop("risk_report", None)
            st.error(str(exc))
            return
    if saved:
        _results(saved[1])
    else:
        st.info("Run a new uncertainty experiment or replay a saved configuration.")
