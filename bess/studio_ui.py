"""Connect the Experiment Studio workflow to the existing simulation ledger."""

from dataclasses import replace

import plotly.graph_objects as go
import streamlit as st

from .charts import energy_flow_chart, soc_chart
from .experiment import ASSUMPTIONS, DIAGNOSTIC, WITHHELD, comparison_deltas
from .studio import load_studio, read_upload, studio_case
from .technical import site_csv_report, site_html, site_record, technical_json

STAGES = ("Configure", "Simulate", "Compare", "Validate", "Export")


def _accept(config, experiment):
    st.session_state.studio_run = (config, experiment)
    st.success(f"Experiment {config.identifier[:12]} replayed.")


def _configure(inputs):
    if inputs is None:
        st.error("Apply valid battery and grid settings in the sidebar.")
    else:
        st.write(f"Selected site settings · {inputs.scenario} · {inputs.interval_minutes} min")
        with st.form("studio-new"):
            imported = st.file_uploader("Optional site CSV", type=["csv"],
                help="Use start_utc,load_kw,solar_kw,battery_power_kw. Use UTC, kW and at most 96 rows.")
            battery = inputs.battery
            soc = None
            if battery:
                soc = st.number_input("Studio initial SOC (%)", 0.0, 100.0, float(100 * inputs.initial_soc),
                                      key=f"studio-soc-{inputs}")
            if st.form_submit_button("Run experiment", type="primary"):
                try:
                    site = read_upload(imported.getvalue()) if imported is not None else None
                    config = studio_case(replace(inputs, initial_soc=soc / 100 if battery else None), site)
                    _accept(config, config.replay())
                except ValueError as error:
                    st.error(f"New experiment rejected. {error} Any previous result remains unchanged.")
    with st.expander("Replay a saved configuration"):
        with st.form("studio-replay"):
            saved = st.file_uploader("Studio configuration JSON", type=["json"])
            if st.form_submit_button("Replay saved experiment"):
                try:
                    if saved is None:
                        raise ValueError("Choose a Studio configuration file.")
                    _accept(*load_studio(saved.getvalue()))
                except ValueError as error:
                    st.error(f"Replay rejected. {error} Any previous result remains unchanged.")


def _simulate(experiment):
    st.subheader("Site power and battery state")
    result = experiment.scheduled
    if not result.feasible:
        st.warning(DIAGNOSTIC)
    st.plotly_chart(energy_flow_chart(result), config={"displaylogo": False})
    if result.soc_history:
        columns = st.columns(2)
        columns[0].metric("Configured SOH", f"{result.battery_spec.soh:.2%}")
        columns[1].metric("Available storage", f"{result.battery_spec.available_energy_kwh:.2f} kWh")
        st.plotly_chart(soc_chart(result), config={"displaylogo": False})


def _compare(experiment):
    st.subheader("Identical site conditions")
    deltas = comparison_deltas(experiment)
    if deltas is None:
        st.warning(WITHHELD)
        return
    fig = go.Figure()
    quantities = ("Grid import", "Grid export", "Solar curtailment")
    for name, result, color in (("Baseline", experiment.baseline, "#58728d"),
                                ("Scheduled", experiment.scheduled, "#047857")):
        totals = result.totals
        fig.add_bar(name=name, x=quantities, y=(totals.grid_import_kwh, totals.grid_export_kwh,
                                                totals.curtailed_solar_kwh), marker_color=color)
    fig.update_layout(yaxis_title="AC energy (kWh)", barmode="group", height=340,
                      margin=dict(t=12, b=45), legend=dict(orientation="h"))
    st.plotly_chart(fig, config={"displaylogo": False})
    st.metric("Change in peak demand", f"{deltas['grid_peak_kw']:+.2f} kW")


def _validate(experiment):
    st.subheader("Energy conservation and constraints")
    rows = []
    for label, result in (("Baseline", experiment.baseline), ("Scheduled", experiment.scheduled)):
        st.write(f"**{label}** · {'Feasible' if result.feasible else 'Infeasible'} · "
                 f"energy residual {result.totals.balance_residual_kwh:.3e} kWh")
        rows.extend({"Case":label, "Start UTC":flag.start.isoformat(), "Unserved load (kWh)":flag.unserved_load_kwh,
                     "Unserved charge (kWh)":flag.unserved_battery_charge_kwh,
                     "Surplus (kWh)":flag.unallocated_surplus_kwh} for flag in result.violations)
    if rows:
        st.dataframe(rows, hide_index=True)
    with st.expander("Meter assumptions"):
        for text in ASSUMPTIONS:
            st.write(text)


def _export(config, experiment):
    name = f"bess-{config.identifier[:12]}"
    record = site_record(config, experiment)
    st.download_button("Save replay configuration", config.save(), f"{name}-config.json", "application/json")
    st.download_button("Download experiment CSV", site_csv_report(record, experiment), f"{name}.csv", "text/csv")
    st.download_button("Download experiment JSON", technical_json(record), f"{name}.json", "application/json")
    st.download_button("Download experiment HTML", site_html(record, experiment), f"{name}.html", "text/html")
    st.caption("For PDF, open the standalone HTML and choose Print → Save as PDF in your browser.")
    if config.site is not None:
        st.caption("The saved configuration embeds the uploaded site data so the run can be replayed offline.")


def render_studio(inputs):
    st.title("Experiment Studio")
    stage = st.segmented_control("Study workflow", STAGES, default="Configure", required=True, wrap=True)
    if stage == "Configure":
        _configure(inputs)
    active = st.session_state.get("studio_run")
    if active is None:
        if stage != "Configure":
            st.info("Run a configured experiment or replay a saved configuration first.")
        return
    config, experiment = active
    st.caption(f"Active experiment {config.identifier[:12]} · {experiment.source}")
    if stage == "Export":
        _export(config, experiment)
    elif stage != "Configure":
        {"Simulate": _simulate, "Compare": _compare, "Validate": _validate}[stage](experiment)
