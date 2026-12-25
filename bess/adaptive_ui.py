"""Offline competition workspace for paired adaptive decisions."""
from datetime import datetime, timedelta

import streamlit as st

from .technical_ui import decision_reports

from .adaptive import ADAPTIVE
from .charts import _figure
from .finance import money
from .reliability import FROZEN, ORACLE, evaluate_adaptive, export_adaptive, load_adaptive
from .risk_ui import _controls


def _summary(report, timing):
    stats = report["summary"]
    currency = report["currency"]
    p = stats["pairing"]
    st.subheader("Paired strategy results")
    a, b, c = st.columns(3)
    a.metric("Forecast failures recovered", f"{p['recovered']}/{p['frozen_failed']}" if p["frozen_failed"] else "Unavailable")
    b.metric("Mean paired savings",money(p["improvement"]["mean"] if p["improvement"] else None,currency,compact=True))
    c.metric("Hindsight infeasible", stats["oracle_infeasible"])
    st.caption(f"{p['paired_costs']} common feasible cost pairs · {p['worsened']} frozen-feasible draws failed under adaptation.")
    st.dataframe([{"Policy": key, "Feasible": f"{s['feasible']}/{s['attempted']}",
                   "Priced cases": s["conditional_cost"]["n"] if s["conditional_cost"] else 0,
                   "Conditional mean":money(s["conditional_cost"]["mean"] if s["conditional_cost"] else None,currency,compact=True),
                   "Worst feasible":money(s["conditional_cost"]["worst"] if s["conditional_cost"] else None,currency,compact=True),
                   "Terminals matched": (f"{s['terminal_compliant']}/{s['terminal_evaluated']}"
                                         if s["terminal_evaluated"] else None)}
                   for key,s in stats["strategies"].items()], hide_index=True)
    with st.expander("Cost, downside and shortfall metrics"):
        st.dataframe([{"Policy": key, "Idle pairs": s["benefit_pairs"],
                       "Negative benefit (%)": 100*s["negative_benefit_frequency"]
                           if s["negative_benefit_frequency"] is not None else None,
                       "Loss VaR":money(s["loss_vs_idle"]["var"] if s["loss_vs_idle"] else None,currency,compact=True),
                       "Loss CVaR":money(s["loss_vs_idle"]["cvar"] if s["loss_vs_idle"] else None,currency,compact=True),
                       "Regret mean":money(s["regret"]["mean"] if s["regret"] else None,currency,compact=True),
                       "Full shortfall ledgers": s["full_shortfall_cases"],
                       "Expected unserved load (kWh)": s["expected_unserved_energy_kwh"]}
                       for key,s in stats["strategies"].items()], hide_index=True)
        st.caption("Loss tails use feasible installed-idle pairs at 95% confidence. "
                   "Expected unserved load requires complete, usable ledgers for all draws.")
    if timing:
        st.caption(f"{timing['n']} rolling solves · median {1000*timing['median']:.1f} ms · p95 {1000*timing['p95']:.1f} ms")
    draws = report["scenarios"][:report["config"]["uncertainty"]["count"]]
    losses = [a["operating_cost"]-f["operating_cost"] for row in draws
              if "operating_cost" in (f:=row["results"][FROZEN]) and "operating_cost" in (a:=row["results"][ADAPTIVE])]
    if losses:
        fig = _figure("Common feasible draws")
        fig.update_xaxes(title_text=f"Adaptive minus frozen S3 cost ({currency})")
        fig.add_histogram(x=losses, marker_color="#128363")
        st.plotly_chart(fig)


def _inspection(report):
    rows = {row["name"]: row for row in report["scenarios"]}
    stress = ("Stress · solar outage", "Stress · load surge", "Stress · combined")
    name = st.selectbox("Introduce a disturbance or inspect a draw", (*stress, *(key for key in rows if key not in stress)))
    selected, forecast = rows[name], report["issued"]
    results = selected["results"]
    adaptive = results[ADAPTIVE]
    st.subheader("Forecast revisions and battery decisions")
    a, b, c = st.columns(3)
    for col, key in ((a, FROZEN), (b, ADAPTIVE), (c, ORACLE)):
        result = results[key]
        label = "Feasible" if result["feasible"] else "Failed"
        col.metric(key, label)
        if "operating_cost" in result:
            col.caption(f"{money(result['operating_cost'],report['currency'])} operating cost")
    fig = _figure("AC power (kW)")
    times = forecast["utc"]
    for label, key, color in (("Load", "load_kw", "#34455c"), ("Solar", "solar_kw", "#128363")):
        for title, table, dash in (("issued", forecast, "dash"), ("realized", selected, "solid")):
            fig.add_scatter(x=times, y=table[key], name=f"{label} {title}", mode="lines+markers",
                            line=dict(shape="hv", color=color, dash=dash))
    for label, values, color in (
        ("Initial frozen plan", report["plans"][FROZEN]["power_kw"], "#a16037"),
        ("Adaptive commands", [r["power_kw"] for r in adaptive["trace"]], "#176d8a"),
        ("Hindsight commands", selected["oracle_power_kw"], "#764e94"),
    ):
        if values:
            fig.add_scatter(x=times[:len(values)], y=values, name=label, mode="lines+markers",
                            line=dict(shape="hv",color=color))
    st.plotly_chart(fig)
    soc = _figure("Requested SOC (%)")
    dt = timedelta(minutes=report["config"]["minutes"])
    start = datetime.fromisoformat(times[0])
    for label, color in ((FROZEN, "#a16037"), (ADAPTIVE,"#176d8a"), (ORACLE,"#764e94")):
        values = results[label].get("end_soc", ())
        if values:
            soc.add_scatter(x=[start+i*dt for i in range(len(values))],
                            y=[100*s for s in values], name=label, mode="lines+markers", line=dict(color=color))
    st.plotly_chart(soc)
    st.caption("SOC at a failed AC charge interval is a requested trajectory. Adaptive replay stops at that interval.")
    if adaptive["trace"]:
        t = st.selectbox("Explain a decision (UTC)", range(len(adaptive["trace"])),
                         format_func=lambda i: adaptive["trace"][i]["utc"], key=f"step-{name}")
        row = adaptive["trace"][t]
        st.write(f"{row['decision']}. The forecast issued at {row['forecast_issued']} expected "
                 f"{row['forecast_load_kw']:.2f} kW of load and {row['forecast_solar_kw']:.2f} kW of solar. "
                 f"Starting from {row['initial_energy_kwh']:.2f} kWh with a prior peak of "
                 f"{row['prior_peak_kw']:.2f} kW, the requested AC command was {row['power_kw']:+.2f} kW.")
    st.subheader("Failure timeline")
    events = sorted((dict(policy=key, **event) for key,result in results.items() for event in result["events"]),
                    key=lambda event: event["utc"])
    if events:
        st.dataframe(events, hide_index=True)
        st.caption("Hindsight feasibility applies from the start of the window. Local alternatives are evaluated before a command.")
    else:
        st.info("No failures or cost overruns in this realization.")
    with st.expander("Timestamped forecast revisions"):
        st.dataframe(adaptive["revision_history"], hide_index=True)
    with st.expander("Adaptive state and decision trace"):
        st.dataframe(adaptive["trace"], hide_index=True)


def render_adaptive(inputs):
    st.title("Adaptive Decision Laboratory")
    st.caption("Grand Challenge · Synthetic data · Offline")
    st.write("Choose a synthetic site and battery, run the initial forecast, then inspect a disturbance. "
             "A meter observation can revise the forecast only after its interval ends.")
    saved = st.session_state.get("adaptive_report")
    payload = st.file_uploader("Load an adaptive experiment JSON", type="json")
    try:
        config = settings = None
        submitted = False
        if inputs.battery is not None:
            config, settings, submitted = _controls(inputs, adaptive=True)
        else:
            st.info("Enable a battery in the sidebar to start a new experiment.")
        replay = payload is not None and st.button("Replay adaptive experiment")
        if replay:
            config, settings = load_adaptive(payload.getvalue())
        signature = (config, settings)
        if submitted or replay:
            with st.spinner("Planning, revising forecasts and replaying paired decisions…"):
                report, timing = evaluate_adaptive(config, settings)
                saved = (None if replay else signature, report, timing)
                st.session_state.adaptive_report = saved
        if not saved or (saved[0] is not None and saved[0] != signature):
            st.info("Run a new comparison or load a saved configuration.")
            return
    except (ValueError, OverflowError) as exc:
        st.session_state.pop("adaptive_report", None)
        st.error(str(exc))
        return
    _, report, timing = saved
    st.caption(f"{report['config']['scenario']} · {report['config']['minutes']}-minute intervals · {report['currency']}")
    st.caption(report["billing_scope"])
    _summary(report, timing)
    _inspection(report)
    payload = export_adaptive(report)
    st.download_button("Download adaptive experiment", payload, "adaptive-experiment.json",
                       "application/json")
    decision_reports("Adaptive dispatch", "adaptive-technical-report", payload)
