"""Local competition demonstration driven by the dispatch backend."""
from dataclasses import replace
import streamlit as st

from .charts import energy_flow_chart, soc_chart, soh_projection_chart
from .dispatch import STRATEGIES, dispatch, idle_alternative, time_tariff
from .dispatch_report import experiment_record, report_json
from .experiment import scenario_template, stored_energy_at_soc
from .finance import money, synthetic_prices
from .risk_experiment import CUSTOM, MSEDCL
from .tariffs import HT_SCOPE, msedcl_ht_industry
from .technical_ui import decision_reports


def render_dispatch(inputs):
    st.title("Economic Optimization Laboratory")
    st.caption("Perfect-foresight benchmark · Synthetic industrial data")
    st.write("Choose a site and battery in the sidebar. Set the tariff, run the comparison, then inspect a dispatch interval.")
    if inputs.battery is None:
        st.info("Select a scenario with an enabled battery to compare dispatch strategies.")
        return
    template = scenario_template(inputs.scenario, inputs.interval_minutes)
    st.subheader(f"{template.name} · {inputs.interval_minutes}-minute intervals")
    try:
        case = replace(template, battery=inputs.battery, grid_limits=inputs.grid_limits,
                       initial_energy_kwh=stored_energy_at_soc(inputs.battery, inputs.initial_soc))
        mode = st.selectbox("Dispatch tariff", (CUSTOM[1],MSEDCL,CUSTOM[0]))
        currency = "USD" if mode==CUSTOM[0] else "INR"
        unit = currency.lower()
        prices = synthetic_prices(currency)
        a,b,c = st.columns(3)
        replacement = a.number_input(f"Replacement assumption ({currency}/kWh)", value=prices.replacement)
        if mode==MSEDCL:
            pf = c.number_input("Assumed grid import power factor",.01,1.0,.95)
            tariff = msedcl_ht_industry(case.profiles,power_factor=pf,replacement_inr=replacement)
            scope = HT_SCOPE
        else:
            off = a.number_input(f"Off-peak import ({currency}/kWh)", value=prices.off_peak, format="%.4f")
            peak = b.number_input(f"Peak import ({currency}/kWh)", value=prices.peak, format="%.4f")
            sell = c.number_input(f"Export credit ({currency}/kWh)", value=prices.export, format="%.4f")
            start = a.number_input("Peak starts (UTC hour)", 0, 23, 11)
            end = b.number_input("Peak ends (UTC hour)", 1, 24, 13)
            demand = c.number_input(f"Window demand charge ({currency}/kW)", value=prices.demand)
            tariff = time_tariff(case.profiles,off,peak,start,end,sell,demand,replacement,currency=currency)
            scope = "Hypothetical tariff. Demand is charged once on the maximum interval import."
        st.caption(scope)
        target = b.number_input("Terminal SOC (%)", value=float(inputs.initial_soc*100),
                                key=f"target-{inputs}")/100
        choices = st.multiselect("Strategies", STRATEGIES, default=STRATEGIES)
        signature = (case, tariff, target, tuple(choices), mode)
        if st.button("Run dispatch comparison", type="primary"):
            with st.spinner("Solving and replaying dispatch schedules…"):
                result = dispatch(case, tariff, target, tuple(choices))
                st.session_state.dispatch_result = signature, result
        saved = st.session_state.get("dispatch_result")
        if not saved or saved[0] != signature:
            st.info("Run the comparison to view results for these inputs.")
            return
    except (ValueError, OverflowError) as exc:
        st.session_state.pop("dispatch_result", None)
        st.error(str(exc))
        return
    baseline, base, runs = saved[1]
    record = experiment_record(case, tariff, target, saved[1],billing_scope=scope)
    st.subheader("Billing-window comparison")
    st.caption("Wear uses the hypothetical Day 06 model at 25 °C. "
               "Gross and net benefits require a feasible and terminal-matched comparison.")
    if abs(case.initial_energy_kwh-target*case.battery.available_energy_kwh) > 1e-7:
        st.info("Terminal energy differs from starting energy. Baseline savings require matched stored energy.")
    if base:
        st.metric("Baseline partial import charge" if mode==MSEDCL else "No-battery bill",
                  money(base[f"bill_{unit}"],currency))
    else:
        st.warning(f"No-battery baseline infeasible. Unserved load {baseline.totals.unserved_load_kwh:.3f} kWh. Savings withheld.")
    successful = []
    for name, run in runs.items():
        if "costs" not in run:
            st.warning(f"{name} · {run['status']}")
        else:
            successful.append(name)
    if successful:
        headline = {f"bill_{unit}": "Partial import charge" if mode==MSEDCL else "Study-window bill",
                    f"gross_{unit}":"Gross savings", f"wear_{unit}":"Estimated wear", f"net_{unit}":"Net benefit",
                    "peak_kw":"Peak import (kW)", "efc":"Equivalent full cycles"}
        st.dataframe([{"Strategy":name, **{label:money(runs[name]["costs"][key],currency,compact=True)
                      if key.endswith(unit) else runs[name]["costs"][key]
                      for key,label in headline.items()}} for name in successful],hide_index=True)
        name = st.selectbox("Inspect dispatch", successful)
        r = runs[name]
        st.caption(f"{r['status']} · Energy balance residual {r['costs']['residual_kwh']:.3g} kWh")
        with st.expander("Meter, engineering and wear details"):
            st.dataframe([{"Quantity": key.replace("_", " "), "Value": money(value,currency) if key.endswith(unit) else str(value)}
                          for key, value in r["costs"].items()], hide_index=True)
        st.plotly_chart(energy_flow_chart(r["replay"]))
        col1, col2 = st.columns(2)
        col1.plotly_chart(soc_chart(r["replay"]))
        col2.plotly_chart(soh_projection_chart(r["aging"]))
        costs = r["costs"]
        if costs[f"net_{unit}"] is not None:
            verb = "cover" if costs[f"net_{unit}"]>=0 else "fall short of"
            st.write(f"Window savings of {money(costs[f'gross_{unit}'],currency)} {verb} "
                     f"modeled wear of {money(costs[f'wear_{unit}'],currency)}.")
        st.subheader("Interval decisions")
        decisions = record["strategies"][name]["intervals"]
        st.dataframe([{key: (money(value,currency,places=4) if key == "import_rate" or key.endswith(unit) else value)
                       for key,value in row.items()} for row in decisions], hide_index=True)
        if name in STRATEGIES[1:]:
            index = st.selectbox("Test an idle alternative (UTC)", range(len(decisions)),
                                 format_func=lambda i: decisions[i]["utc"])
            if st.button("Re-solve with this interval idle"):
                st.info(idle_alternative(case, tariff, target, name, index, r))
    payload = report_json(record)
    st.download_button("Download dispatch experiment", payload, "dispatch-experiment.json", "application/json")
    decision_reports("Economic dispatch", "dispatch-technical-report", payload)
