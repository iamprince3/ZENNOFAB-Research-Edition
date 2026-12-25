"""Offline S4 design, paired trade-off and disturbance inspection."""
from datetime import datetime, timedelta

import streamlit as st

from .adaptive import ADAPTIVE
from .charts import _figure
from .finance import money
from .reliability import ORACLE
from .robust import S4, RobustSettings
from .robust_experiment import Selection, evaluate_robust, export_robust, load_robust
from .risk_ui import _controls
from .risk_experiment import CUSTOM
from .technical_ui import decision_reports


def _risk_controls(currency):
    with st.expander("Uncertainty, reserves and financial preferences", expanded=True):
        a,b,c = st.columns(3)
        severity = a.number_input("Design uncertainty scale", 0.0, 3.0, 0.75)
        reserve = b.number_input("Battery reserve above SOC floor (kWh)", min_value=0.0, value=0.0)
        margin = c.number_input("Grid import headroom (kW)", min_value=0.0, value=0.0)
        charging = a.number_input("Battery charge headroom (kW)", min_value=0.0, value=0.0)
        discharging = b.number_input("Battery discharge headroom (kW)", min_value=0.0, value=0.0)
        minimum = c.number_input("Minimum empirical feasibility (%)", 0.0, 100.0, 90.0)
        confidence = a.number_input("CVaR confidence (%)", 1.0, 99.0, 80.0)
        blend = b.number_input("CVaR weight (%)", 0.0, 100.0, 50.0)
        priority = c.selectbox("Selection priority", ("Mean cost","Tail cost"))
        cap = a.checkbox("Limit conditional tail cost")
        budget = b.number_input(f"Tail cost ceiling ({currency})", value=150.0 if currency == "USD" else 5_000.0,
                                disabled=not cap)
    return (RobustSettings(severity,reserve,charging,discharging,margin,confidence=confidence/100,
                           tail_weight=blend/100),
            Selection(minimum/100,budget if cap else None,"mean" if priority=="Mean cost" else "tail"))


def _tradeoff(report, timing):
    currency = report["currency"]
    designs, scores = report["designs"],report["robust_summary"]
    st.subheader("Held-out strategy comparison")
    st.caption(f"{report['config']['scenario']} · {currency} · {report['billing_scope']}")
    a,b,c = st.columns(3)
    a.metric("S4 feasible draws", (f"{scores[S4]['feasible']}/{scores[S4]['attempted']}"
                                     if scores[S4]["evaluated"] else "Unavailable"))
    b.metric("Adaptive feasible draws", f"{scores[ADAPTIVE]['feasible']}/{scores[ADAPTIVE]['attempted']}")
    c.metric("Screened candidate",report["recommendation"]["validated_candidate"] or "Unavailable")
    if not designs[S4]["power_kw"]:
        st.warning(f"S4 design unavailable. {designs[S4]['status']}")
    if report["recommendation"]["validated_candidate"]:
        st.caption("Nominated on a separate 40-draw pilot, then checked once against the held-out feasibility, "
                   "requested import margin and cost criteria.")
    else:
        st.caption("The pilot did not nominate a candidate meeting the criteria, or its held-out check failed. "
                   "At least 30 held-out draws and 20 valid prices are required.")
    st.dataframe([{"Policy": name, "Feasible":f"{s['feasible']}/{s['attempted']}" if s["evaluated"] else "Unavailable",
                   "Priced":s["cost"]["n"] if s["cost"] else 0,
                   "Mean cost":money(s["cost"]["mean"] if s["cost"] else None,currency,compact=True),
                   "Upper-tail CVaR":money(s["cost"]["cvar"] if s["cost"] else None,currency,compact=True),
                   "Worst cost":money(s["cost"]["worst"] if s["cost"] else None,currency,compact=True),
                   "EUE (kWh)":s["expected_unserved_kwh"]}
                   for name,s in scores.items()], hide_index=True)
    plot = _figure("Feasible held-out draws (%)")
    plot.update_xaxes(title_text=f"Mean cost on the common priced set ({currency})")
    for name,s in scores.items():
        if s["common_cost"]:
            symbol = "star-open" if name == ORACLE else ("diamond" if s["nondominated"] else "circle")
            plot.add_scatter(x=[s["common_cost"]["mean"]],y=[100*s["feasibility"]],name=name,
                             mode="markers", marker=dict(size=12 if symbol!="circle" else 7,symbol=symbol),
                             hovertext=[f"{s['common_priced']} common cost pairs"])
    if plot.data:
        st.plotly_chart(plot)
        st.caption("Diamonds mark nondominated operating policies. The hindsight star serves as a reference. "
                   "Feasibility uses every held-out draw.")
    else:
        st.info("No common priced scenarios are available for a financial trade-off chart.")
    with st.expander("Paired cost, reliability and wear"):
        comparison = report["paired_vs_adaptive"]
        st.dataframe([{"S4 family": key, "Pairs": value["common"], "Gained": value["gained"], "Lost": value["lost"],
                       "Cost change vs adaptive":money(value["cost_delta"]["mean"] if value["cost_delta"] else None,currency),
                       "Cost change CVaR":money(value["cost_delta"]["cvar"] if value["cost_delta"] else None,currency),
                       "Wear change":money(value["wear_delta"]["mean"] if value["wear_delta"] else None,currency)}
                       for key,value in comparison.items()], hide_index=True)
        st.caption("A positive change is an added cost. The exported comparison against minimax isolates reserve and headroom changes.")
    if timing:
        st.caption(f"Adaptive re-solves in this experiment had median latency {1000*timing['median']:.1f} ms.")


def _inspect(report):
    st.subheader("Grand Challenge")
    designs, scores = report["designs"], report["robust_summary"]
    variant = st.selectbox("Inspect robust or risk-averse strategy",tuple(designs))
    cases = {r["name"]:r for r in report["scenarios"]}
    feasible = [r for r in cases.values() if r["name"].startswith("MC ") and
                "operating_cost" in r["results"][variant]]
    worst = max(feasible,key=lambda r:r["results"][variant]["operating_cost"],default=None)
    default = worst["name"] if worst else "Stress · combined"
    name = st.selectbox("Realization or disturbance",tuple(cases),index=list(cases).index(default),key=f"robust-{variant}")
    row = cases[name]["results"]
    a,b = st.columns(2)
    for col,key in ((a,variant),(b,ADAPTIVE)):
        run = row[key]
        col.metric(key,"Feasible" if run["feasible"] else "Unavailable")
        col.caption(run["status"])
    st.caption("Exact design-set member." if row[variant]["in_design_set"] else
               "Outside the finite design set. Replay feasibility is empirical.")
    plot = _figure("SOC (%)")
    start = datetime.fromisoformat(report["issued"]["utc"][0])
    dt = timedelta(minutes=report["config"]["minutes"])
    for key,color in ((variant,"#128363"),(ADAPTIVE,"#637e9e")):
        soc = row[key].get("end_soc", [])
        if soc:
            plot.add_scatter(x=[start+t*dt for t in range(len(soc))],
                             y=[100*x for x in soc],name=key,mode="lines+markers",line=dict(color=color))
    if plot.data:
        st.plotly_chart(plot)
        st.caption("Infeasible replays can show requested SOC at an interval with unsupplied charge.")
    diagnostics = [dict(policy=key,**event) for key in (variant,ADAPTIVE) for event in row[key]["events"]]
    if diagnostics:
        st.dataframe(diagnostics,hide_index=True)
    alternate = "Higher battery reserve"
    if alternate in row:
        st.write(f"For this same realization, the higher-reserve variant was "
                 f"{'feasible' if row[alternate]['feasible'] else 'unavailable or infeasible'}.")
    with st.expander("Design objective, binding limits and margins"):
        design = designs[variant]
        st.write({"objective":design["settings"]["objective"],"design status":design["status"],
                  "design cost distribution":design.get("design")})
        st.dataframe(design.get("design_audits", []),hide_index=True)
        st.write({key:row[variant][key] for key in ("grid_headroom_kw","battery_reserve_kwh",
                 "charge_headroom_kw","discharge_headroom_kw") if key in row[variant]})
        observed = scores[variant]["import_margin_observed"]
        if observed:
            met = scores[variant]["import_margin_compliant"]
            st.caption(f"The selected grid import margin held in {met}/{observed} priced draws.")


def render_robust(inputs):
    st.title("Robust Optimization Laboratory")
    st.caption("Synthetic study · Offline · Fixed battery schedule")
    st.write("S4 minimizes worst design-set cost. Mean–CVaR uses weighted average and upper-tail cost. "
             "All candidate schedules must satisfy the same declared design scenarios.")
    saved = st.session_state.get("robust_report")
    payload = st.file_uploader("Load a robust experiment JSON",type="json")
    try:
        signature = None
        submit = False
        if inputs.battery is not None:
            config, adaptive, submit = _controls(inputs,adaptive=True,robust=True)
            robust, selection = _risk_controls("USD" if config.tariff_kind == CUSTOM[0] else "INR")
            signature = (config,robust,selection,adaptive)
        else:
            st.info("Enable a battery to run a new study.")
        replay = payload is not None and st.button("Replay robust experiment")
        if replay:
            signature = load_robust(payload.getvalue())
        if submit or replay:
            with st.spinner("Solving finite-scenario schedules and replaying held-out draws…"):
                report,timing = evaluate_robust(*signature)
                saved = (None if replay else signature,report,timing)
                st.session_state.robust_report = saved
        if not saved or (saved[0] is not None and saved[0]!=signature):
            st.info("Run a robust comparison or replay a saved experiment.")
            return
    except (ValueError, OverflowError) as exc:
        st.session_state.pop("robust_report",None)
        st.error(str(exc))
        return
    _,report,timing = saved
    _tradeoff(report,timing)
    _inspect(report)
    payload = export_robust(report)
    st.download_button("Download robust experiment",payload,"robust-experiment.json","application/json")
    decision_reports("Robust dispatch", "robust-technical-report", payload)
