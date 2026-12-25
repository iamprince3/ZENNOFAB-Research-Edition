"""Project, data and results workspaces for the Streamlit workstation."""

from base64 import b64encode
from dataclasses import asdict, replace
from functools import lru_cache
from html import escape
import json
from pathlib import Path

import streamlit as st

from .battery import BatterySpec
from .capabilities import EDITIONS
from .charts import energy_flow_chart
from .experiment import DIAGNOSTIC, default_inputs
from .dispatch import time_tariff
from .finance import Prices, money, synthetic_prices
from .grid import GridLimits
from .studio import SITE_FIELDS, decode_studio, read_upload, site_csv, studio_case
from .technical import EQUATIONS, site_csv_report, site_html, site_record, technical_json
from .workstation_data import balanced_schedule, interval_flow, manual_site_csv

ASSETS = Path(__file__).resolve().parents[1] / "assets"


@lru_cache
def artwork(name):
    payload = b64encode((ASSETS / f"{name}.webp").read_bytes()).decode("ascii")
    return f"data:image/webp;base64,{payload}"


def brand():
    st.html(f'<header class="bess-brand" style="--landscape:url({artwork("landscape")})">'
            '<span class="brand-battery" aria-hidden="true">ϟ</span><div><strong>BESS Intelligence</strong>'
            '<small>BESS Decision Reliability Engine</small></div><span class="brand-subtitle">Energy Engineering Workstation</span></header>')


def go(page):
    st.session_state.workspace = page


def project():
    return st.session_state.get("projects", {}).get(st.session_state.get("active_project"), {})


def project_panel():
    current = project()
    if current:
        data_range = ""
        if current.get("draft") and current["draft"].site:
            profiles, _ = site_csv(current["draft"].site, current["draft"].inputs.interval_minutes)
            data_range = f"{profiles.timestamps[0].date()} – {(profiles.timestamps[-1]+profiles.interval).date()} UTC"
        st.html(f'<div class="project-panel"><small>● Active Project</small>'
                f'<strong>{escape(current["title"])}</strong><span>{escape(current["location"])}</span>'
                f'<span>{escape(data_range)}</span></div>')
    else:
        st.html('<div class="project-panel"><small>Current project</small><strong>No project selected</strong></div>')
    st.button("Change Project", key="change-project", width="stretch", on_click=go, args=("Project",))


def render_projects():
    st.title("Project")
    projects = st.session_state.setdefault("projects", {})
    if projects:
        selected = st.selectbox("Saved in this session", tuple(projects))
        if st.button("Open project"):
            st.session_state.active_project = selected
            go("Overview")
            st.rerun()
    with st.form("new-project"):
        title = st.text_input("Project title", max_chars=72, key="project-title")
        location = st.text_input("Site location (optional)", max_chars=80, key="project-location")
        objective = st.text_area("Experiment objective", max_chars=1200)
        if st.form_submit_button("Create project", type="primary"):
            title = title.strip()
            if not title or title in projects or len(projects) >= 10:
                st.error("Use a unique project title. This session holds up to 10 projects.")
            else:
                projects[title] = dict(title=title, location=location.strip(), objective=objective.strip())
                st.session_state.active_project = title
                go("Data Center")
                st.rerun()


def _accept_draft(current, payload, minutes):
    site_csv(payload, minutes)
    previous = current.get("draft")
    inputs = replace(previous.inputs, interval_minutes=minutes) if previous else replace(
        default_inputs("Normal", minutes), battery=None, initial_soc=None, grid_limits=GridLimits())
    current.update(draft=studio_case(inputs, payload), configured=False, completed=None)


def _load_project(current, payload):
    try:
        raw = json.loads(read_upload(payload))
        if isinstance(raw, dict) and raw.get("schema") == "bess.project/1":
            saved = decode_studio(json.dumps(raw["study"]).encode("utf-8"))
            prices = Prices(**raw["inr_rates"])
        else:
            saved = decode_studio(payload)
            prices = synthetic_prices("INR")
        if saved.site is None:
            raise ValueError("Select a configuration that contains site CSV data.")
        profiles, request = site_csv(saved.site, saved.inputs.interval_minutes)
        if saved.inputs.battery is None and any(request):
            raise ValueError("This configuration needs an enabled battery for its schedule.")
        time_tariff(profiles, prices.off_peak, prices.peak, 11, 13, prices.export, prices.demand,
                    prices.replacement, currency="INR")
        current.update(draft=saved, configured=True, completed=None, prices=prices)
    except (KeyError, TypeError, RecursionError) as exc:
        raise ValueError("Invalid saved project configuration.") from exc


def render_data_center(current, load_demo):
    st.title("Data Center")
    st.caption("Site power in kW · UTC interval starts · positive battery power discharges")
    st.download_button("Download site CSV template", ",".join(SITE_FIELDS) + "\n",
                       "bess-site-template.csv", "text/csv")
    if not current:
        st.info("Create or open a project for manual data entry and CSV uploads.")
        st.button("Open Project", on_click=go, args=("Project",))
    else:
        draft = current.get("draft")
        source = st.radio("Input method", ("Manual entry", "Site CSV", "Saved configuration"), horizontal=True)
        with st.form("project-input"):
            minutes = st.selectbox("Interval duration (minutes)", (15, 60), index=0 if draft and draft.inputs.interval_minutes == 15 else 1)
            if source == "Manual entry":
                raw = st.text_area("Enter one row per interval", placeholder="2026-01-01T00:00:00Z,10,12,-4", key="manual-intervals",
                                   help="Columns in order: start_utc, load_kw, solar_kw, battery_power_kw")
            else:
                uploaded = st.file_uploader(source, type=["csv"] if source == "Site CSV" else ["json"])
            if st.form_submit_button("Save input data", type="primary"):
                try:
                    if source == "Manual entry":
                        _accept_draft(current, manual_site_csv((line.split(",") for line in raw.splitlines() if line.strip()), minutes), minutes)
                    elif uploaded is None:
                        raise ValueError("Select a file first.")
                    elif source == "Site CSV":
                        _accept_draft(current, read_upload(uploaded.getvalue()), minutes)
                    else:
                        _load_project(current, uploaded.getvalue())
                    st.success("Input data saved.")
                except ValueError as error:
                    st.error(str(error))
        if current.get("draft"):
            _configure(current)
    with st.expander("Synthetic edition demonstration"):
        st.caption("Load a clearly labeled synthetic example for the selected edition.")
        st.button("Apply profile demo", on_click=load_demo)


def _configure(current):
    draft = current["draft"]
    profiles, request = site_csv(draft.site, draft.inputs.interval_minutes)
    st.subheader("Validated input preview")
    st.caption(f"{len(request)} intervals · {profiles.timestamps[0].isoformat()} to "
               f"{(profiles.timestamps[-1] + profiles.interval).isoformat()} · User-provided data")
    st.dataframe([dict(zip(SITE_FIELDS, (t.isoformat(), load, solar, power)))
                  for t, load, solar, power in zip(profiles.timestamps, profiles.load_kw, profiles.solar_kw, request)][:12],
                 hide_index=True)
    spec = draft.inputs.battery or BatterySpec(100, 25, 25, .9, .9, 1, .1, .9)
    with st.expander("Battery and grid configuration", expanded=not current.get("configured")):
        with st.form("project-parameters-" + current["title"]):
            enabled = st.checkbox("Use battery", value=draft.inputs.battery is not None)
            a, b, c = st.columns(3)
            nominal = a.number_input("Capacity (kWh)", min_value=0.01, value=float(spec.nominal_energy_kwh))
            soc = b.number_input("Initial SOC (%)", 0., 100., float(100 * (draft.inputs.initial_soc if draft.inputs.initial_soc is not None else .5)))
            soh = c.number_input("SOH (%)", .01, 100., float(100 * spec.soh))
            charge = a.number_input("Charge limit (kW)", min_value=0., value=float(spec.max_charge_kw))
            discharge = b.number_input("Discharge limit (kW)", min_value=0., value=float(spec.max_discharge_kw))
            eta_c = c.number_input("Charge efficiency (%)", .01, 100., float(100 * spec.charge_efficiency))
            eta_d = a.number_input("Discharge efficiency (%)", .01, 100., float(100 * spec.discharge_efficiency))
            soc_min = b.number_input("SOC minimum (%)", 0., 100., float(100 * spec.min_soc))
            soc_max = c.number_input("SOC maximum (%)", 0., 100., float(100 * spec.max_soc))
            max_import = a.text_input("Import limit (kW, blank unrestricted)", value="" if draft.inputs.grid_limits.max_import_kw is None
                                      else str(draft.inputs.grid_limits.max_import_kw))
            max_export = b.text_input("Export limit (kW, blank unrestricted)", value="" if draft.inputs.grid_limits.max_export_kw is None
                                      else str(draft.inputs.grid_limits.max_export_kw))
            if st.form_submit_button("Apply configuration"):
                try:
                    battery = BatterySpec(nominal, charge, discharge, eta_c/100, eta_d/100, soh/100, soc_min/100, soc_max/100) if enabled else None
                    if enabled and not soc_min <= soc <= soc_max:
                        raise ValueError("Initial SOC must be within the selected SOC limits.")
                    if not enabled and any(request):
                        raise ValueError("Enable the battery for the supplied nonzero battery schedule.")
                    limits = GridLimits(float(max_import) if max_import.strip() else None,
                                        float(max_export) if max_export.strip() else None)
                    current.update(draft=replace(draft, inputs=replace(draft.inputs, battery=battery,
                        initial_soc=soc/100 if enabled else None, grid_limits=limits)), configured=True, completed=None)
                    st.success("Configuration ready. Open Workspace to run the analysis.")
                except ValueError as error:
                    st.error(str(error))
    with st.expander("Hypothetical INR settlement"):
        st.caption("Peak rates apply 11:00–13:00 UTC. The window demand charge applies once. Utility billing needs separate inputs.")
        rates = current.get("prices", synthetic_prices("INR"))
        with st.form("project-tariff"):
            a, b = st.columns(2)
            off = a.number_input("Off-peak import (INR/kWh)", min_value=0., value=rates.off_peak)
            peak = b.number_input("Peak import (INR/kWh)", min_value=0., value=rates.peak)
            export = a.number_input("Export credit (INR/kWh)", min_value=0., value=rates.export)
            demand = b.number_input("Demand charge (INR/kW)", min_value=0., value=rates.demand)
            if st.form_submit_button("Apply INR tariff"):
                try:
                    time_tariff(profiles, off, peak, 11, 13, export, demand, rates.replacement, currency="INR")
                    current["prices"] = Prices(off, peak, export, demand, rates.replacement)
                    st.success("INR settlement applied.")
                except ValueError as error:
                    st.error(str(error))
    if current.get("configured"):
        payload = dict(schema="bess.project/1", study=current["draft"].payload(),
                       inr_rates=asdict(current.get("prices", synthetic_prices("INR"))))
        st.download_button("Save project configuration", technical_json(payload), "bess-project.json", "application/json")


def _power(value):
    return "—" if value is None else f"{value:,.1f} kW"


def _diagram(flow, paused):
    def data(field):
        return getattr(flow, field) if flow is not None else None

    def icon(name, x, y, width, height):
        return f'<image href="{artwork(name)}" x="{x}" y="{y}" width="{width}" height="{height}"/>'

    def label(x, y, title, value=""):
        return (f'<text x="{x}" y="{y}" class="flow-label">{escape(title)}</text>'
                f'<text x="{x}" y="{y+22}" class="flow-value">{escape(value)}</text>')

    def edge(route, power, color, reverse=False):
        live = power is not None and power > 0
        paint = color if live else "#d3dadb"
        end = (' marker-start="url(#arrow-reverse)"' if reverse else ' marker-end="url(#arrow)"') if live else ""
        motion = (" flow-reverse" if reverse else " flow-forward") if live and not paused else ""
        return (f'<path d="{route}" stroke="{paint}" stroke-width="4" fill="none"{end}/>'
                f'<path d="{route}" stroke="{paint}" fill="none" class="flow-pulse{motion}"/>')

    svg = '<svg class="system-graphic" viewBox="0 0 900 250" role="img" aria-label="AC energy flow at selected simulation interval">'
    svg += ('<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="4" markerHeight="4" orient="auto-start-reverse">'
            '<path d="M0 0L10 5L0 10L3 5Z" fill="context-stroke"/></marker>'
            '<marker id="arrow-reverse" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="4" markerHeight="4" orient="auto-start-reverse">'
            '<path d="M0 0L10 5L0 10L3 5Z" fill="context-stroke"/></marker></defs>')
    svg += icon("solar", 20, 12, 134, 110) + icon("grid", 20, 133, 134, 108)
    svg += icon("ac-bus", 376, 69, 108, 98) + icon("factory", 622, 2, 138, 120) + icon("storage", 622, 132, 138, 104)
    svg += edge("M146 91H284Q303 91 303 106T324 120H376", data("solar_to_bus_kw"), "#0ab65f")
    exporting = bool(data("grid_export_kw"))
    svg += edge("M146 207H285Q302 207 302 190V166Q302 151 325 151H376",
                data("grid_export_kw") if exporting else data("grid_import_kw"), "#ed9b26", exporting)
    svg += edge("M484 120H546Q563 120 563 101V96Q563 84 585 84H622", data("load_served_kw"), "#0ab65f")
    discharge = bool(data("battery_discharge_kw"))
    svg += edge("M484 151H543Q563 151 563 168V174Q563 190 587 190H622",
                data("battery_discharge_kw") if discharge else data("battery_charge_kw"), "#0ab65f", discharge)
    grid = data("grid_export_kw") if exporting else data("grid_import_kw")
    svg += label(163, 38, "Solar PV", _power(data("solar_kw"))) + label(163, 160, "Grid export" if exporting else "Grid import", _power(grid))
    svg += label(373, 193, "Energy System", "(AC Bus)")
    svg += label(768, 43, "Industrial Load", _power(data("load_requested_kw")))
    svg += label(768, 154, "BESS (Battery)", _power(data("battery_request_kw")))
    if data("end_soc") is not None:
        svg += label(768, 205, "SOC", f'{data("end_soc"):.1%}')
    return svg + "</svg>"


def _render_diagram(flow, paused):
    style = """<style>
    body{margin:0;background:transparent;font-family:system-ui,sans-serif}
    svg{display:block;width:100%;height:auto;max-height:248px;border-radius:12px;background:#f9f9fc}
    .flow-label{fill:#101827;font-size:15px;font-weight:750}.flow-value{fill:#007b4f;font-size:15px;font-weight:750}
    .flow-pulse{stroke-width:8;opacity:.42;stroke-dasharray:11 72}
    .flow-forward{animation:march 2s linear infinite}.flow-reverse{animation:march 2s linear infinite reverse}
    @keyframes march{to{stroke-dashoffset:-83}}
    @media(prefers-reduced-motion:reduce){.flow-forward,.flow-reverse{animation:none}}
    </style>"""
    with st.container(key="energy-diagram"):
        st.iframe(style + _diagram(flow, paused))


def _run(current):
    try:
        config = current["draft"]
        current["completed"] = config, config.replay()
    except (ValueError, OverflowError) as error:
        st.error(str(error))


def workspace(profile, current, sample):
    edition = EDITIONS[profile]
    heading, focus = st.columns((1.2, 1))
    heading.title(f"{edition} Workspace")
    heading.caption("Battery & Energy Engineering")
    purpose = {
        "Basic":"Battery operation, energy flow and engineering results",
        "Advanced":"Economic dispatch, INR tariffs and battery wear",
        "Ultra":"Forecast uncertainty, stress testing and adaptive decisions",
        "Pro":"Robust dispatch, financial risk and laboratory ML",
        "Pro Max":"Research experiments, scientific validation and lab reports",
    }[edition]
    focus.html(f'<p class="edition-focus"><b>Edition Focus</b><span>{purpose}</span></p>')
    completed = current.get("completed")
    experiment = completed[1] if completed else (sample if not current else None)
    left, right = st.columns((2.26, 1), gap="medium")
    with left:
        result = experiment.scheduled if experiment else None
        with st.container(key="system-overview", border=True):
            st.subheader("System Overview – Energy Flow")
            flow = None
            if result:
                with st.popover("Interval and playback"):
                    index = st.selectbox("Simulation interval · UTC", range(len(result.intervals)),
                                         format_func=lambda i: result.intervals[i].start.strftime("%Y-%m-%d %H:%M"),
                                         key=f"flow-interval-{experiment.inputs.scenario}-{len(result.intervals)}")
                    paused = st.toggle("Pause flow")
                flow = interval_flow(result.intervals[index])
                st.caption(f"{flow.start_utc:%Y-%m-%d %H:%M} UTC · {experiment.source}")
            _render_diagram(flow, paused if result else True)
            if flow:
                st.caption(f"Export {_power(flow.grid_export_kw)} · Curtailed PV {_power(flow.curtailed_solar_kw)} · "
                           f"Unserved load {flow.unserved_load_kwh:g} kWh · Unserved charging {flow.unserved_charge_kwh:g} kWh")
                if not balanced_schedule(result):
                    st.warning(DIAGNOSTIC if not result.feasible else "The energy balance check did not pass.")
            else:
                st.caption("Add site input data to display interval energy flows and battery results.")
        cards = st.columns(4)
        cards[0].metric("SOC", f"{flow.end_soc:.1%}" if flow and flow.end_soc is not None else "—", border=True)
        cards[1].metric("Battery Power", _power(flow.battery_request_kw if flow else None), border=True)
        cards[2].metric("Load Demand", _power(flow.load_requested_kw if flow else None), border=True)
        rates = current.get("prices", synthetic_prices("INR"))
        interval_cost = None
        if flow and flow.feasible:
            buy = rates.peak if 11 <= flow.start_utc.hour < 13 else rates.off_peak
            interval_cost = (flow.grid_import_kw * buy - flow.grid_export_kw * rates.export) * result.intervals[index].duration_h
        cards[3].metric("Energy Cost", "—" if interval_cost is None else money(interval_cost), border=True,
                        help="Interval import charge minus export credit at the hypothetical INR rates. Excludes window demand.")
        if result:
            st.caption(f"Grid peak demand {experiment.scheduled_performance.horizon.grid_peak_demand_kw:g} kW · "
                       f"Energy balance residual {result.totals.balance_residual_kwh:.2e} kWh")
        with st.container(border=True):
            st.subheader("Power Flow Profile")
            if result:
                figure = energy_flow_chart(result)
                figure.update_layout(height=245, margin=dict(l=45, r=12, t=28, b=36))
                st.plotly_chart(figure, config={"displaylogo": False})
            else:
                st.caption("The power profile will appear when a simulation is complete.")
    with right:
        with st.container(border=True):
            st.subheader("Analysis Workflow")
            steps = ("Input Data", "Configure", "Run Analysis", "View Results", "Export")
            ready = 3 if experiment else 2 if current.get("configured") else 1 if current.get("draft") else 0
            for i, step in enumerate(steps):
                css = " complete" if i < ready else " active" if i == ready else ""
                st.html(f'<div class="workflow-step{css}"><b>{i+1}</b>{step}</div>')
        with st.container(key="primary-analysis", border=True):
            st.html(f'<div class="simulation-feature"><img class="simulation-art" src="{artwork("site-battery")}" alt="">'
                    '<strong>Battery<br>Simulation</strong><span>Run a site energy and battery operation analysis.</span></div>')
            if current.get("configured"):
                if st.button("Run Battery Simulation", type="primary"):
                    _run(current)
                    if current.get("completed"):
                        st.rerun()
            elif experiment:
                st.button("View Results", type="primary", on_click=go, args=("Results",))
            else:
                st.button("Open Data Center" if current else "Create Project", type="primary",
                          on_click=go, args=("Data Center" if current else "Project",))


def reports(current, sample, *, lab=False):
    st.title("Lab Report" if lab else "Reports")
    completed = current.get("completed")
    if not completed and sample is not None and not current:
        completed = studio_case(sample.inputs), sample
    if not completed:
        st.info("Run a simulation before exporting evidence.")
        return
    config, experiment = completed
    record = site_record(config, experiment, prices=current.get("prices"))
    title = current.get("title", experiment.inputs.scenario)
    if lab:
        record["project"] = {field:current.get(field,"") for field in ("title","location","objective")}
        st.subheader(title)
        st.write(current.get("objective") or "Compare AC-meter operation with and without the prescribed battery schedule.")
        st.write(f"Inputs · {experiment.source}")
        st.write("Methodology · Subject both cases to identical limits and calculate an interval energy ledger.")
        with st.expander("Equations and assumptions"):
            st.write(list(EQUATIONS))
        _render_diagram(interval_flow(experiment.scheduled.intervals[0]), True)
        st.write(f"Results · {experiment.scheduled.totals.grid_import_kwh:g} kWh grid import and "
                 f"{experiment.scheduled.totals.curtailed_solar_kwh:g} kWh curtailed PV.")
        st.write("Discussion · Charges, discharges and utility exchange are limited by the configured AC connection and battery.")
        st.write("Conclusion · " + ("The schedule is feasible and its energy balance passes." if balanced_schedule(experiment.scheduled)
                                   else "The requested schedule needs investigation before use."))
        st.caption("Model limitations and references are recorded in EQUATIONS.md and SCIENTIFIC_AUDIT.md.")
    st.download_button("CSV report", site_csv_report(record, experiment), "bess-report.csv", "text/csv")
    st.download_button("JSON report", technical_json(record), "bess-report.json", "application/json")
    st.download_button("Standalone HTML report", site_html(record, experiment), "bess-report.html", "text/html")
    st.caption("Open the HTML in your browser and choose Print → Save as PDF.")
