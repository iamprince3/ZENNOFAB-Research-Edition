"""Streamlit interface for the local BESS research application."""

from pathlib import Path

import streamlit as st

from bess import BatterySpec, GridLimits, step
from bess.charts import energy_flow_chart, soc_chart
from bess.degradation_ui import render_degradation_lab
from bess.experiment import (
    ASSUMPTIONS, DIAGNOSTIC, LIMITATIONS, WITHHELD, ExperimentInputs, comparison_deltas,
    default_inputs, run_experiment, scenario_names, stored_energy_at_soc,
)
from bess.reporting import case_summary, experiment_parameters, interval_rows, render_csv, render_html
from bess.version import VERSION
from bess.capabilities import DEMOS, DEMO_WORKSPACES, EDITIONS, MODES, PROFILES, V4, V5, pages
from bess.runtime import settings
from bess.product_ui import mode_summary, release_commit, render_challenge, render_settings, render_versions
from bess import workbench_ui as bench


def _apply(inputs):
    """Replace the active run or clear it when the current settings are invalid."""
    st.session_state.economic_inputs = inputs
    try:
        st.session_state.experiment = run_experiment(inputs)
        st.session_state.validation_error = ""
    except (ValueError, OverflowError) as error:
        st.session_state.experiment = None
        st.session_state.validation_error = str(error)


def _route(page):
    st.session_state.workspace = page


def _load_demo(profile):
    st.session_state.update(synthetic_scenario=DEMOS[profile], workspace=DEMO_WORKSPACES[profile],
                            active_project=None, sample_enabled=True)
    st.session_state.pop("scenario_context", None)


def _sidebar(profile):
    """Group workspaces and keep site parameters available throughout the app."""
    with st.sidebar:
        enabled_pages = pages(profile)
        if st.session_state.get("workspace") not in enabled_pages:
            st.session_state.workspace = "Overview"
        page = st.session_state.workspace

        def navigation_button(name, label=None, icon=None):
            st.button(label or name, key=f"navigate-{name}", width="stretch", on_click=_route, args=(name,), icon=icon,
                      type="primary" if name == page else "tertiary")

        for name, label, icon in (("Overview","Workspace","home"), ("Project",None,"folder"),
                                  ("Data Center",None,"database"), ("Analysis",None,"bar_chart"),
                                  ("Results",None,"show_chart"), ("Reports",None,"description")):
            navigation_button(name, label, f":material/{icon}:")
        bench.project_panel()
        with st.expander("Engineering workspaces", expanded=page == "Analysis"):
            for name in enabled_pages:
                if name not in ("Overview","Project","Data Center","Analysis","Results","Reports"):
                    navigation_button(name)
        with st.expander("Synthetic study settings"):
            if page == "Analysis" or st.session_state.get("sample_enabled"):
                st.caption("Synthetic scenario controls")
            scenario = st.selectbox("Synthetic scenario",scenario_names(),key="synthetic_scenario")
            minutes = st.selectbox("Simulation interval (min)",(60,15))
            with st.expander("Experience settings"):
                st.selectbox("Experience mode",MODES,key="experience_mode")
            context = (scenario, minutes)
            defaults = default_inputs(*context)
            if st.session_state.get("scenario_context") != context:
                if "scenario_context" in st.session_state:
                    st.session_state.sample_enabled = True
                st.session_state.scenario_context = context
                if st.session_state.get("sample_enabled"):
                    _apply(defaults)
            active = st.session_state.get("experiment")
            inputs = active.inputs if active else defaults
            spec = inputs.battery or defaults.battery or BatterySpec(100, 25, 25)
            unavailable = defaults.battery is None
            with st.expander("Battery and grid settings"):
                with st.form(f"controls-{scenario}-{minutes}"):
                    enabled = st.checkbox("Battery enabled", value=inputs.battery is not None,
                                          disabled=unavailable)
                    nominal = st.number_input("Nominal capacity (kWh)", value=float(spec.nominal_energy_kwh))
                    initial_soc = st.number_input("Initial SOC (%)", value=100 * (
                        inputs.initial_soc if inputs.initial_soc is not None else 0.5), format="%.4f")
                    soh = st.number_input("State of health (%)", value=100 * spec.soh, format="%.4f")
                    charge_eff = st.number_input("Charge efficiency (%)", value=100 * spec.charge_efficiency)
                    discharge_eff = st.number_input("Discharge efficiency (%)", value=100 * spec.discharge_efficiency)
                    min_soc = st.number_input("Minimum SOC (%)", value=100 * spec.min_soc, format="%.4f")
                    max_soc = st.number_input("Maximum SOC (%)", value=100 * spec.max_soc, format="%.4f")
                    max_charge = st.number_input("Maximum charge power (kW)", value=float(spec.max_charge_kw))
                    max_discharge = st.number_input("Maximum discharge power (kW)", value=float(spec.max_discharge_kw))
                    st.markdown("**Utility connection**")
                    cap_import = st.checkbox("Limit grid import", value=inputs.grid_limits.max_import_kw is not None)
                    import_value = st.number_input("Grid import limit (kW)", value=float(inputs.grid_limits.max_import_kw or 0))
                    cap_export = st.checkbox("Limit grid export", value=inputs.grid_limits.max_export_kw is not None)
                    export_value = st.number_input("Grid export limit (kW)", value=float(inputs.grid_limits.max_export_kw or 0),
                                                   help="Set the export limit to zero for a zero-export connection.")
                    submitted = st.form_submit_button("Apply settings and run", type="primary", width="stretch")
                if submitted:
                    try:
                        st.session_state.sample_enabled = True
                        battery = BatterySpec(
                            nominal, max_charge, max_discharge, charge_eff / 100, discharge_eff / 100,
                            soh / 100, min_soc / 100, max_soc / 100,
                        ) if enabled else None
                        limits = GridLimits(import_value if cap_import else None, export_value if cap_export else None)
                        _apply(ExperimentInputs(scenario, minutes, battery, initial_soc / 100 if enabled else None, limits))
                    except (ValueError, OverflowError) as error:
                        st.session_state.economic_inputs = None
                        st.session_state.experiment = None
                        st.session_state.validation_error = str(error)
    return page, st.session_state.get("experiment")


def _value(value, unit="", *, residual=False):
    if value is None:
        return "Unavailable"
    if unit == "fraction":
        return f"{value:.2%}"
    if isinstance(value, (int, float)):
        if residual:
            return f"{value:.3e} {unit}".strip()
        if unit == "count":
            return f"{value:.6g}"
        return f"{value:,.6g} {unit}".strip()
    return str(value)


def _warning(result):
    if not result.feasible:
        st.warning(DIAGNOSTIC)


def _summary(result, performance):
    st.dataframe(
        [{"Quantity": item.label, "Value": _value(
            item.value, item.unit, residual=item.key == "balance_residual"
        )} for item in case_summary(result, performance)], hide_index=True, width="stretch",
    )


def _violations(result):
    if result.violations:
        st.subheader("Constraint violations")
        st.dataframe([{
            "Interval start (UTC)": flag.start.isoformat(),
            "Unserved site load (kWh)": flag.unserved_load_kwh,
            "Unserved charge (kWh)": flag.unserved_battery_charge_kwh,
            "Unallocated surplus (kWh)": flag.unallocated_surplus_kwh,
        } for flag in result.violations], hide_index=True, width="stretch")
    else:
        st.caption("No utility constraints were violated in this case.")


def _energy_chart(result):
    st.plotly_chart(energy_flow_chart(result), width="stretch", config={"displaylogo": False})
    st.caption("Exports are shown below zero. Battery power is positive on discharge. Shading marks flagged intervals.")


def _battery_lab(experiment):
    st.title("Battery Laboratory")
    st.write("Advance one battery interval from the configured starting SOC. The meter is at the battery AC terminals.")
    spec = experiment.inputs.battery
    if spec is None:
        st.info("Select a scenario with an enabled battery to use this laboratory.")
        return
    columns = st.columns(3)
    columns[0].metric("Initial SOC", _value(experiment.inputs.initial_soc, "fraction"))
    columns[1].metric("State of health", _value(spec.soh, "fraction"))
    columns[2].metric("Available capacity", _value(spec.available_energy_kwh, "kWh"))
    with st.form("battery-step"):
        power = st.number_input("Battery AC power (kW)", value=-10.0,
                                help="Negative charges the battery and positive discharges it.")
        minutes = st.number_input("Step duration (min)", value=float(experiment.inputs.interval_minutes))
        run = st.form_submit_button("Evaluate battery step", type="primary")
    if not run:
        return
    try:
        energy = stored_energy_at_soc(spec, experiment.inputs.initial_soc)
        result = step(spec, energy, power, minutes / 60)
    except ValueError as error:
        st.error(f"Battery step rejected. {error}")
        return
    st.metric("Ending SOC", _value(result.soc, "fraction"))
    st.dataframe([
        {"Quantity": label, "Value": _value(value, unit, residual=label == "Balance residual")}
        for label, value, unit in (
            ("Available capacity at SOH", spec.available_energy_kwh, "kWh"),
            ("Initial stored energy", result.initial_energy_kwh, "kWh"),
            ("Final stored energy", result.final_energy_kwh, "kWh"),
            ("AC energy into battery", result.grid_import_kwh, "kWh"),
            ("AC energy out of battery", result.grid_export_kwh, "kWh"),
            ("Conversion loss", result.loss_kwh, "kWh"),
            ("Balance residual", result.balance_residual_kwh, "kWh"),
        )
    ], hide_index=True, width="stretch")


def _time_series(experiment):
    st.title("Time-Series Energy Simulation")
    case = st.radio("Case to inspect", ("Scheduled", "Baseline"), horizontal=True)
    result, performance = (
        (experiment.scheduled, experiment.scheduled_performance) if case == "Scheduled"
        else (experiment.baseline, experiment.baseline_performance)
    )
    _warning(result)
    st.subheader("AC energy flows")
    _energy_chart(result)
    if result.soc_history:
        st.subheader("State of charge")
        if not result.feasible:
            st.caption("SOC describes the requested trajectory. The shaded intervals are infeasible.")
        st.plotly_chart(soc_chart(result), width="stretch", config={"displaylogo": False})
    _violations(result)
    with st.expander("Engineering totals"):
        _summary(result, performance)
    with st.expander("Interval ledger"):
        st.dataframe(interval_rows(experiment, result), hide_index=True, width="stretch")


def _industrial(experiment):
    st.title("Industrial Scenario Laboratory")
    st.write("Select a synthetic case and cadence in the sidebar. The scenario sets the prescribed battery power profile.")
    _warning(experiment.scheduled)
    st.subheader("Applied settings")
    st.dataframe([{"Input": item.label, "Value": _value(item.value, item.unit)}
                  for item in experiment_parameters(experiment)], hide_index=True, width="stretch")
    _summary(experiment.scheduled, experiment.scheduled_performance)
    _violations(experiment.scheduled)


def _comparison(experiment):
    st.title("Comparative Analysis")
    st.write("Both cases use the same load, solar, cadence, and grid limits.")
    for label, result in (("Baseline", experiment.baseline), ("Scheduled", experiment.scheduled)):
        if not result.feasible:
            st.warning(f"{label} case. {DIAGNOSTIC}")
    deltas = comparison_deltas(experiment)
    if deltas is None:
        st.warning(WITHHELD)
    else:
        st.subheader("Scheduled minus baseline")
        c1, c2, c3 = st.columns(3)
        c1.metric("Grid import change", _value(deltas["grid_import_kwh"], "kWh"))
        c2.metric("Grid peak change", _value(deltas["grid_peak_kw"], "kW"))
        c3.metric("Curtailment change", _value(deltas["curtailed_solar_kwh"], "kWh"))
    base = {item.key: item for item in case_summary(experiment.baseline, experiment.baseline_performance)}
    st.dataframe([
        {"Quantity": item.label, "Baseline": _value(base[item.key].value, item.unit,
                                                    residual=item.key == "balance_residual"),
         "Scheduled": _value(item.value, item.unit, residual=item.key == "balance_residual")}
        for item in case_summary(experiment.scheduled, experiment.scheduled_performance) if item.key in base
    ], hide_index=True, width="stretch")
    if not experiment.baseline.feasible:
        st.write("**Baseline violations**")
        _violations(experiment.baseline)
    if not experiment.scheduled.feasible:
        st.write("**Scheduled violations**")
        _violations(experiment.scheduled)


def _validation(experiment):
    st.title("Scientific Validation")
    st.write("Energy conservation and operating feasibility are separate checks. An infeasible diagnostic ledger can balance.")
    st.dataframe([{
        "Case": label, "Feasible": result.feasible,
        "Horizon residual (kWh)": result.totals.balance_residual_kwh,
        "Largest absolute interval residual (kWh)": max(abs(row.balance_residual_kwh)
                                                         for row in result.intervals),
        "Flagged intervals": len(result.violations),
    } for label, result in (("Baseline", experiment.baseline), ("Scheduled", experiment.scheduled))],
        hide_index=True, width="stretch", column_config={
            "Horizon residual (kWh)": st.column_config.NumberColumn(format="%.3e"),
            "Largest absolute interval residual (kWh)": st.column_config.NumberColumn(format="%.3e"),
        })
    _warning(experiment.scheduled)
    st.subheader("Model assumptions")
    for note in ASSUMPTIONS:
        st.markdown(f"- {note}")
    st.subheader("Validation limits")
    for note in LIMITATIONS:
        st.markdown(f"- {note}")
    st.caption("See the repository test report for independent hand calculations, regression tests, and verification commands.")


def _export(experiment):
    st.title("Report Export")
    st.write("Download the current experiment with its inputs, paired results, interval ledgers, and model assumptions.")
    if not experiment.comparable:
        st.warning(WITHHELD)
    if not experiment.baseline.feasible or not experiment.scheduled.feasible:
        st.caption("Both exports label infeasible cases and preserve their diagnostic quantities.")
    filename = f"bess-{experiment.inputs.scenario.lower().replace(' ', '-')}-{experiment.inputs.interval_minutes}min"
    st.download_button("Download CSV", render_csv(experiment), file_name=f"{filename}.csv", mime="text/csv")
    st.download_button("Download HTML report", render_html(experiment), file_name=f"{filename}.html", mime="text/html")


def main():
    st.set_page_config(page_title="BESS Intelligence", page_icon="🔋", layout="wide")
    st.html(Path(__file__).with_name("assets") / "interface.css")
    bench.brand()
    try:
        config = settings()
    except ValueError as exc:
        st.error(str(exc))
        return
    editions = tuple(EDITIONS.values())
    title_col, controls, _ = st.columns((1.0, 3.0, 1.25))
    title_col.html('<div class="engineering-edition">Engineering Edition</div>')
    edition = controls.segmented_control("Edition", editions, default=EDITIONS[V4], required=True,
                                        label_visibility="collapsed", key="edition", wrap=True, width="stretch")
    profile = PROFILES[editions.index(edition)]
    page, experiment = _sidebar(profile)
    v5_commit = release_commit(config) if page in ("Version History", "Settings", "Competition Challenge") else None
    current = bench.project()
    if page == "Project":
        bench.render_projects()
        return
    if page == "Data Center":
        bench.render_data_center(current, lambda: _load_demo(profile))
        return
    if page == "Overview":
        bench.workspace(profile, current, experiment)
        return
    if page == "Analysis":
        st.title("Analysis")
        st.caption(mode_summary(st.session_state.experience_mode))
        lab_options = tuple(name for name in pages(profile) if name.endswith("Laboratory") or name in
                            ("Time-Series Energy Simulation", "AI/ML Intelligence", "Uncertainty and Stress Testing", "Experiment Studio"))
        selected = st.selectbox("Analysis model", lab_options)
        st.button("Open selected model", on_click=_route, args=(selected,))
        return
    if page in ("Reports", "Lab Report"):
        bench.reports(current, experiment, lab=page == "Lab Report")
        return
    if page == "Results":
        st.title("Results")
        completed = current.get("completed")
        outcome = completed[1] if completed else (experiment if not current else None)
        if outcome is None:
            st.info("Complete a simulation to review results.")
        else:
            st.caption(outcome.source)
            _warning(outcome.scheduled)
            _summary(outcome.scheduled, outcome.scheduled_performance)
            _violations(outcome.scheduled)
            _energy_chart(outcome.scheduled)
        return
    if current and page in ("Economic Optimization Laboratory","Uncertainty and Stress Testing",
                            "Adaptive Decision Laboratory","Robust Optimization Laboratory","Hybrid Model Laboratory"):
        st.title(page)
        st.info("This model uses a synthetic benchmark. Open Data Center to explicitly load the edition demonstration. Uploaded site power supports prescribed battery replay.")
        return
    if current:
        completed = current.get("completed")
        experiment = completed[1] if completed else None
    if page == "Version History":
        render_versions(profile,v5_commit)
        return
    if page == "Settings":
        render_settings(config,profile,v5_commit)
        return
    if page == "Competition Challenge":
        st.caption(mode_summary(st.session_state.experience_mode))
        render_challenge(profile,v5_commit)
        return
    if page == "Experiment Studio":
        from bess.studio_ui import render_studio
        render_studio(st.session_state.get("economic_inputs"))
        return
    if page == "AI/ML Intelligence":
        from bess.health_ui import render_health
        render_health(config)
        return
    if page == "Hybrid Model Laboratory":
        from bess.hybrid_ui import render_hybrid
        render_hybrid(st.session_state.get("economic_inputs") or default_inputs("Battery unavailable"))
        return
    if page == "Robust Optimization Laboratory":
        from bess.robust_ui import render_robust
        render_robust(st.session_state.get("economic_inputs") or default_inputs("Battery unavailable"))
        return
    if page == "Adaptive Decision Laboratory":
        from bess.adaptive_ui import render_adaptive
        render_adaptive(st.session_state.get("economic_inputs") or default_inputs("Battery unavailable"))
        return
    if page == "Uncertainty and Stress Testing":
        from bess.risk_ui import render_uncertainty
        inputs = st.session_state.get("economic_inputs") or default_inputs("Battery unavailable")
        render_uncertainty(inputs)
        return
    if page == "Economic Optimization Laboratory":
        from bess.dispatch_ui import render_dispatch
        render_dispatch(st.session_state.get("economic_inputs") or default_inputs("Battery unavailable"))
        return
    if experiment is None:
        st.title(page)
        error = st.session_state.get("validation_error")
        if error:
            st.error(f"Simulation rejected. {error}")
        else:
            st.info("Enter project data or load an explicit synthetic example before running this workspace.")
        return
    st.caption(f"{experiment.inputs.scenario}  ·  {experiment.inputs.interval_minutes}-minute intervals  ·  Synthetic data")
    if page == "Battery Degradation Laboratory":
        render_degradation_lab(experiment.scheduled)
        return
    handlers = {
        "Battery Laboratory": _battery_lab, "Time-Series Energy Simulation": _time_series,
        "Industrial Scenario Laboratory": _industrial, "Comparative Analysis": _comparison,
        "Scientific Validation": _validation, "Report Export": _export,
    }
    handlers[page](experiment)


if __name__ == "__main__":
    main()
