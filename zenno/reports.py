"""ZENNO Report Studio, multi-format exporters (CSV, JSON, XLSX, HTML, PDF, DOCX, PPTX) and AI-ready research pack."""

import csv
from datetime import datetime, timezone
from html import escape
from io import BytesIO, StringIO
import json
import re
from typing import Any, Optional

from docx import Document
from docx.shared import Inches, Pt, RGBColor
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from pptx import Presentation
from pptx.dml.color import RGBColor as PptxRGB
from pptx.util import Inches as PptxInches, Pt as PptxPt
from reportlab.graphics.shapes import Circle as RLCircle, Drawing, Polygon as RLPolygon, PolyLine as RLPolyLine
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from bess.experiment import ASSUMPTIONS
from bess.finance import money

from . import charts_render
from .version import DESCRIPTION, ENGINE_BASELINE_VERSION, OWNER, PRODUCT_NAME, PROTOTYPE_NOTICE, TAGLINE, ZENNO_VERSION

ZENNO_EQUATIONS = [
    ("AC Energy Transfer", "E_load = P_load * dt; E_solar = P_solar * dt; E_net = E_load - E_solar + E_batt_charge - E_batt_discharge"),
    ("Available Capacity & SOC", "E_avail = SOH * E_nom; SOC(E) = E / E_avail; E_min = min_soc * E_avail; E_max = max_soc * E_avail"),
    ("Directional Storage Step", "E_end = E_start + eta_c * E_ac_charge - E_ac_discharge / eta_d; Residual = E_in - E_out - Loss - (E_end - E_start)"),
    ("Equivalent Full Cycles", "EFC = Sum(E_internal_discharge) / E_nom  (EFC uses nominal rating; SOC uses SOH-scaled capacity)"),
    ("Study-Window Settlement", "Bill = Sum(E_import_t * price_t) - E_export * credit + Demand_Rate * max(P_import)"),
    ("Linear Aging Proxy", "L_cal = k_cal * ((1 - a/2)*H + a*S)/8760 * Q10^((T-25)/10); L_cyc = k_cyc * EFC"),
]

ZENNO_REFERENCES = [
    "U.S. DOE (2024). Battery Energy Storage System Evaluation Method (AC metering & round-trip efficiency).",
    "PyPSA Storage Constraints Documentation (directional charging/discharging efficiencies).",
    "MERC Case No. 75 of 2025 (25 Mar 2026). MSEDCL HT I(A) FY 2026-27 ToD & Wheeling Tariff Order.",
    "Bertsimas & Sim (2004). The Price of Robustness. Operations Research.",
    "Rockafellar & Uryasev (2000). Optimization of Conditional Value-at-Risk.",
    "UConn-ISU-ILCC LFP Aging Dataset (CC BY 4.0; DOI: 10.1016/j.jpowsour.2024.235813).",
]

PRESENTATION_STYLES = {
    "Academic Research": {
        "bg": PptxRGB(248, 250, 252),
        "header_bg": PptxRGB(8, 31, 35),
        "accent": PptxRGB(8, 127, 91),
        "text": PptxRGB(16, 24, 39),
        "muted": PptxRGB(71, 85, 105),
        "subtitle": "Scientific & Empirical Methodology Deck",
    },
    "Technical Engineering": {
        "bg": PptxRGB(242, 245, 247),
        "header_bg": PptxRGB(16, 45, 44),
        "accent": PptxRGB(65, 230, 174),
        "text": PptxRGB(16, 24, 39),
        "muted": PptxRGB(51, 65, 85),
        "subtitle": "System Physics, Ledger & Optimization Engineering Deck",
    },
    "Competition Presentation": {
        "bg": PptxRGB(255, 255, 255),
        "header_bg": PptxRGB(8, 31, 35),
        "accent": PptxRGB(255, 172, 50),
        "text": PptxRGB(16, 24, 39),
        "muted": PptxRGB(71, 85, 105),
        "subtitle": "Decision Reliability Evidence & Trade-Off Showcase",
    },
    "Industrial Management Summary": {
        "bg": PptxRGB(245, 247, 250),
        "header_bg": PptxRGB(16, 45, 44),
        "accent": PptxRGB(8, 127, 91),
        "text": PptxRGB(16, 24, 39),
        "muted": PptxRGB(71, 85, 105),
        "subtitle": "Executive Economics, Risk & Feasibility Briefing",
    },
}


def _latest_by_type(analyses: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for item in analyses:
        t = item["analysis_type"]
        if t not in latest:
            latest[t] = item
    return latest


def build_report_snapshot(
    *,
    project: dict[str, Any],
    datasets: list[dict[str, Any]],
    analyses: list[dict[str, Any]],
    mode: str = "quick",
    style: str = "Technical Engineering",
    narrative: Optional[dict[str, str]] = None,
    selected_analysis_ids: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Assemble authentic project snapshot using completed database records & full provenance (Section 49)."""
    filtered = [a for a in analyses if not selected_analysis_ids or a["id"] in selected_analysis_ids]
    latest = _latest_by_type(filtered)
    narrative = narrative or {}
    ds_map = {d["id"]: d for d in datasets}
    per_analysis_provenance = {
        a_type: {
            "analysis_id": item["id"],
            "title": item["title"],
            "created_at": item["created_at"],
            "dataset_id": item.get("dataset_id"),
            "dataset_name": ds_map[item["dataset_id"]]["name"] if item.get("dataset_id") in ds_map else "N/A / Synthetic",
            "dataset_version": item.get("dataset_version", 1),
            "dataset_sha256": item.get("dataset_sha256", ""),
            "canonical_spec_hash": item.get("canonical_spec_hash", ""),
            "verification_status": (item.get("verification") or {}).get("overall_status", "NOT EVALUATED"),
            "coverage": (item.get("result") or {}).get("coverage"),
            "feasible": item.get("feasible"),
            "software_version": item.get("software_version") or ZENNO_VERSION,
        }
        for a_type, item in latest.items()
    }
    sim = latest.get("simulation", {}).get("result")
    disp = latest.get("dispatch", {}).get("result")
    deg = latest.get("degradation", {}).get("result")
    unc = latest.get("uncertainty", {}).get("result")
    adp = latest.get("adaptive", {}).get("result")
    rob = latest.get("robust", {}).get("result")
    ml = latest.get("ml_health", {}).get("result") or latest.get("hybrid", {}).get("result")
    val = latest.get("validation", {}).get("result")
    plan_size = latest.get("planning_sizing", {}).get("result")
    plan_cfg = latest.get("planning_configs", {}).get("result")
    plan_par = latest.get("planning_pareto", {}).get("result")
    plan_sens = latest.get("planning_sensitivity", {}).get("result")
    twin_sim = latest.get("twin_simulation", {}).get("result")
    twin_soc = latest.get("twin_soc", {}).get("result")
    twin_id = latest.get("twin_identification", {}).get("result")
    pred_fc = latest.get("predictive_forecast", {}).get("result")
    pred_anom = latest.get("predictive_anomaly", {}).get("result")
    pred_cf = latest.get("predictive_counterfactual", {}).get("result")
    pred_dec = latest.get("predictive_decision", {}).get("result")
    sp_pf = latest.get("spatial_powerflow", {}).get("result")
    sp_hc = latest.get("spatial_hosting", {}).get("result")
    sp_res = latest.get("spatial_resilience", {}).get("result")
    fl_res = latest.get("future_lab", {}).get("result")

    limitations = [
        PROTOTYPE_NOTICE,
        "Model calculations rely on constant interval-average AC power and fixed run-level SOH/efficiency assumptions.",
    ]
    for source_block in (sim, disp, deg, rob, ml, plan_size, plan_cfg, plan_par, plan_sens, twin_sim, twin_soc, twin_id, pred_fc, pred_anom, pred_cf, pred_dec, sp_pf, sp_hc, sp_res, fl_res):
        if source_block and source_block.get("limitations"):
            for lim in source_block["limitations"]:
                if lim not in limitations:
                    limitations.append(lim)

    key_findings: list[str] = []
    if sim:
        key_findings.append(sim["explanation"]["what_happened"])
    if sp_pf:
        key_findings.append(sp_pf["explanation"]["what_happened"])
    if fl_res:
        key_findings.append(fl_res["explanation"]["what_happened"])
    if pred_fc:
        key_findings.append(pred_fc["explanation"]["what_happened"])
    if pred_dec:
        key_findings.append(pred_dec["explanation"]["what_happened"])
    if pred_anom:
        key_findings.append(pred_anom["explanation"]["what_happened"])
    if pred_cf:
        key_findings.append(pred_cf["explanation"]["what_happened"])
    if plan_size:
        key_findings.append(plan_size["explanation"]["what_happened"])
    if plan_cfg:
        key_findings.append(plan_cfg["explanation"]["what_happened"])
    if plan_par:
        key_findings.append(plan_par["explanation"]["what_happened"])
    if twin_sim:
        key_findings.append(twin_sim["explanation"]["what_happened"])
    if twin_soc:
        key_findings.append(twin_soc["explanation"]["what_happened"])
    if twin_id:
        key_findings.append(twin_id["explanation"]["what_happened"])
    if disp:
        key_findings.append(disp["explanation"]["what_happened"])
    if deg:
        key_findings.append(deg["explanation"]["what_happened"])
    if adp:
        key_findings.append(adp["explanation"]["what_happened"])
    if rob:
        key_findings.append(rob["explanation"]["what_happened"])
    if ml:
        key_findings.append(ml["explanation"]["what_happened"])
    if not key_findings:
        key_findings.append("No computational analyses have been executed in this project yet.")

    default_exec = (
        f"Engineering evaluation for site '{project.get('site_name') or project['name']}' "
        f"({project.get('location') or 'Location unspecified'}) under ZENNO {project.get('edition', 'BASIC')}."
    )
    return {
        "schema": "zenno.report/1",
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "product": {
            "name": PRODUCT_NAME,
            "tagline": TAGLINE,
            "description": DESCRIPTION,
            "owner": OWNER,
            "zenno_version": ZENNO_VERSION,
            "engine_baseline_version": ENGINE_BASELINE_VERSION,
        },
        "mode": mode,
        "style": style,
        "per_analysis_provenance": per_analysis_provenance,
        "project": {
            "id": project["id"],
            "name": project["name"],
            "objective": project.get("objective") or "Evaluate BESS technical feasibility, economics, and reliability.",
            "site_name": project.get("site_name") or project["name"],
            "location": project.get("location") or "Not specified",
            "researcher": project.get("researcher") or OWNER,
            "description": project.get("description") or "",
            "analysis_type": project.get("analysis_type") or "BESS Evaluation",
            "analysis_period": project.get("analysis_period") or "",
            "data_source": project.get("data_source") or "",
            "edition": project.get("edition", "BASIC"),
            "battery_config": project.get("battery_config"),
            "grid_config": project.get("grid_config"),
            "tariff_config": project.get("tariff_config"),
        },
        "datasets": [
            {
                "id": d["id"],
                "name": d["name"],
                "kind": d["dataset_kind"],
                "filename": d["filename"],
                "row_count": d["row_count"],
                "interval_minutes": d["interval_minutes"],
                "start_utc": d["start_utc"],
                "end_utc": d["end_utc"],
                "provenance": d["provenance"],
                "sha256": d["sha256"],
            }
            for d in datasets
        ],
        "narrative": {
            "executive_summary": narrative.get("executive_summary") or default_exec,
            "engineering_objectives": narrative.get("engineering_objectives") or (project.get("objective") or default_exec),
            "discussion": narrative.get("discussion") or (
                "All computed quantities originate from the AC-metered simulation ledger, HiGHS MILP solver, "
                "and held-out cell splits with matched denominators."
            ),
            "conclusion": narrative.get("conclusion") or (
                key_findings[0] if key_findings else "Run site simulation and dispatch studies to populate engineering conclusions."
            ),
        },
        "computed": {
            "simulation": sim,
            "dispatch": disp,
            "degradation": deg,
            "uncertainty": unc,
            "adaptive": adp,
            "robust": rob,
            "ml_health": ml,
            "validation": val,
            "planning_sizing": plan_size,
            "planning_configs": plan_cfg,
            "planning_pareto": plan_par,
            "planning_sensitivity": plan_sens,
            "twin_simulation": twin_sim,
            "twin_soc": twin_soc,
            "twin_identification": twin_id,
            "predictive_forecast": pred_fc,
            "predictive_anomaly": pred_anom,
            "predictive_counterfactual": pred_cf,
            "predictive_decision": pred_dec,
            "spatial_powerflow": sp_pf,
            "spatial_hosting": sp_hc,
            "spatial_resilience": sp_res,
            "future_lab": fl_res,
        },
        "key_findings": key_findings,
        "equations": [{"name": n, "formula": f} for n, f in ZENNO_EQUATIONS],
        "assumptions": list(ASSUMPTIONS),
        "limitations": limitations,
        "references": ZENNO_REFERENCES,
    }


def export_report_json(snapshot: dict[str, Any]) -> bytes:
    return json.dumps(snapshot, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8")


def export_report_csv(snapshot: dict[str, Any]) -> bytes:
    stream = StringIO(newline="")
    w = csv.writer(stream, lineterminator="\n")
    w.writerow(["section", "category", "key", "value", "unit"])
    p = snapshot["project"]
    for k in ("name", "site_name", "location", "researcher", "edition", "objective", "data_source"):
        w.writerow(["project", "metadata", k, p.get(k, ""), ""])
    for idx, finding in enumerate(snapshot["key_findings"], 1):
        w.writerow(["findings", "summary", f"finding_{idx}", finding, ""])

    sim = snapshot["computed"].get("simulation")
    if sim:
        for item in sim.get("scheduled_summary") or []:
            w.writerow(["simulation", "scheduled", item["key"], item["value"], item["unit"]])
        for item in sim.get("baseline_summary") or []:
            w.writerow(["simulation", "baseline", item["key"], item["value"], item["unit"]])
        for row in sim.get("scheduled_intervals") or []:
            w.writerow(["interval_ledger", row["start_utc"], "load_kw", row["load_kw"], "kW"])
            w.writerow(["interval_ledger", row["start_utc"], "solar_kw", row["solar_kw"], "kW"])
            w.writerow(["interval_ledger", row["start_utc"], "battery_request_kw", row["battery_request_kw"], "kW"])
            w.writerow(["interval_ledger", row["start_utc"], "grid_import_kwh", row["grid_import_kwh"], "kWh"])
            w.writerow(["interval_ledger", row["start_utc"], "grid_export_kwh", row["grid_export_kwh"], "kWh"])
            w.writerow(["interval_ledger", row["start_utc"], "end_soc_fraction", row["end_soc_fraction"], "fraction"])

    disp = snapshot["computed"].get("dispatch")
    if disp:
        unit = disp.get("unit", "inr")
        for s_name, s_val in (disp.get("strategies") or {}).items():
            costs = s_val.get("costs") or {}
            for ck, cv in costs.items():
                w.writerow(["dispatch", s_name, ck, cv, disp.get("currency") if ck.endswith(unit) else ""])

    ml = snapshot["computed"].get("ml_health")
    if ml:
        for model_name, metrics in (ml.get("test_metrics") or {}).items():
            for mk, mv in metrics.items():
                w.writerow(["ml_health", model_name, mk, mv, "pp" if "pp" in mk else "count"])

    plan_size = snapshot["computed"].get("planning_sizing")
    if plan_size:
        w.writerow(["planning", "sizing", "nominal_energy_kwh", plan_size.get("nominal_energy_kwh"), "kWh"])
        w.writerow(["planning", "sizing", "available_energy_kwh", plan_size.get("available_energy_kwh"), "kWh"])
        w.writerow(["planning", "sizing", "usable_energy_kwh", plan_size.get("usable_energy_kwh"), "kWh"])
        w.writerow(["planning", "sizing", "discharge_power_kw", plan_size.get("discharge_power_kw"), "kW"])
        w.writerow(["planning", "sizing", "sizing_status", plan_size.get("sizing_status"), ""])
    plan_cfg = snapshot["computed"].get("planning_configs")
    if plan_cfg:
        curr = plan_cfg.get("currency", "INR")
        for cfg in plan_cfg.get("configurations") or []:
            lc = cfg.get("lifecycle") or {}
            if lc:
                w.writerow(["planning", cfg["configuration"], "capex", lc.get("capex"), curr])
                w.writerow(["planning", cfg["configuration"], "npv", lc.get("npv"), curr])
                w.writerow(["planning", cfg["configuration"], "irr_pct", lc.get("irr_pct"), "%"])
                w.writerow(["planning", cfg["configuration"], "lcos_per_kwh", lc.get("lcos_per_kwh"), f"{curr}/kWh"])
                w.writerow(["planning", cfg["configuration"], "annualized_total_system_cost", lc.get("annualized_total_system_cost"), f"{curr}/yr"])

    twin_sim = snapshot["computed"].get("twin_simulation")
    if twin_sim:
        sm = twin_sim.get("summary") or {}
        w.writerow(["digital_twin", twin_sim.get("model_type"), "peak_temperature_c", sm.get("peak_temperature_c"), "C"])
        w.writerow(["digital_twin", twin_sim.get("model_type"), "total_heat_gen_kj", sm.get("total_heat_gen_kj"), "kJ"])
    twin_soc = snapshot["computed"].get("twin_soc")
    if twin_soc:
        for nm, ev in (twin_soc.get("estimators") or {}).items():
            sm = ev.get("soc_metrics") or {}
            w.writerow(["digital_twin", nm, "soc_rmse_pp", sm.get("rmse_pp"), "pp"])
            w.writerow(["digital_twin", nm, "voltage_rmse_mv", ev.get("voltage_rmse_mv"), "mV"])
    twin_id = snapshot["computed"].get("twin_identification")
    if twin_id:
        w.writerow(["digital_twin", "param_id", "holdout_rmse_mv", (twin_id.get("holdout_metrics") or {}).get("rmse_mv"), "mV"])
    pred_fc = snapshot["computed"].get("predictive_forecast")
    if pred_fc:
        w.writerow(["predictive", "forecast_selected", pred_fc.get("selected_model_name"), pred_fc.get("selected_rmse"), "rmse"])
        w.writerow(["predictive", "trust_engine", "trust_state", (pred_fc.get("trust") or {}).get("trust_state"), ""])
    pred_dec = snapshot["computed"].get("predictive_decision")
    if pred_dec:
        w.writerow(["predictive", "decision_impact", "paradox_detected", pred_dec.get("paradox_detected"), pred_dec.get("paradox_note")])

    for idx, lim in enumerate(snapshot["limitations"], 1):
        w.writerow(["limitations", "scientific", f"limit_{idx}", lim, ""])
    return stream.getvalue().encode("utf-8")


def export_report_xlsx(snapshot: dict[str, Any]) -> bytes:
    """Section 26: Formatted multi-worksheet Excel workbook verified reopenable by openpyxl."""
    wb = openpyxl.Workbook()
    header_fill = PatternFill("solid", fgColor="081F23")
    sub_fill = PatternFill("solid", fgColor="E6F4EF")
    header_font = Font(color="FFFFFF", bold=True, size=11)
    bold_font = Font(bold=True, color="081F23")

    def style_header(ws, row_idx: int, col_count: int) -> None:
        for c in range(1, col_count + 1):
            cell = ws.cell(row=row_idx, column=c)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="left", vertical="center")

    def autofit(ws) -> None:
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val = "" if cell.value is None else str(cell.value)
                max_len = max(max_len, min(55, len(val)))
            ws.column_dimensions[col_letter].width = max(14, max_len + 4)

    # Sheet 1: Project Info
    ws1 = wb.active
    ws1.title = "Project Info"
    ws1.append(["ZENNO Engineering Report", f"Mode: {snapshot['mode'].upper()} | Style: {snapshot['style']}"])
    ws1.append(["Product", f"{PRODUCT_NAME} v{ZENNO_VERSION} (Engine {ENGINE_BASELINE_VERSION})"])
    ws1.append(["Generated (UTC)", snapshot["generated_utc"]])
    ws1.append([])
    ws1.append(["Field", "Value"])
    style_header(ws1, 5, 2)
    p = snapshot["project"]
    for label, key in (
        ("Project Name", "name"),
        ("Engineering Objective", "objective"),
        ("Site Name", "site_name"),
        ("Location", "location"),
        ("Engineer / Researcher", "researcher"),
        ("Active Edition", "edition"),
        ("Data Source", "data_source"),
    ):
        ws1.append([label, str(p.get(key) or "")])
    ws1.append(["Executive Summary", snapshot["narrative"]["executive_summary"]])
    ws1.append(["Conclusion", snapshot["narrative"]["conclusion"]])
    autofit(ws1)

    # Sheet 2: Input Data
    ws2 = wb.create_sheet("Input Data")
    ws2.append(["Dataset Name", "Kind", "Filename", "Rows", "Interval (min)", "Start UTC", "End UTC", "SHA-256", "Provenance"])
    style_header(ws2, 1, 9)
    for d in snapshot["datasets"]:
        ws2.append([d["name"], d["kind"], d["filename"], d["row_count"], d["interval_minutes"], d["start_utc"], d["end_utc"], d["sha256"][:16], d["provenance"]])
    if not snapshot["datasets"]:
        ws2.append(["No datasets recorded in this project", "", "", 0, "", "", "", "", ""])
    sim = snapshot["computed"].get("simulation")
    if sim and sim.get("scheduled_intervals"):
        ws2.append([])
        ws2.append(["Start UTC", "Load (kW)", "Solar (kW)", "Battery Request (kW)", "Grid Import (kWh)", "Grid Export (kWh)", "Curtailed PV (kWh)", "End SOC (%)", "Residual (kWh)"])
        style_header(ws2, ws2.max_row, 9)
        for row in sim["scheduled_intervals"]:
            ws2.append([
                row["start_utc"], row["load_kw"], row["solar_kw"], row["battery_request_kw"],
                row["grid_import_kwh"], row["grid_export_kwh"], row["curtailed_solar_kwh"],
                round(100.0 * row["end_soc_fraction"], 2) if row["end_soc_fraction"] is not None else None,
                row["balance_residual_kwh"],
            ])
    autofit(ws2)

    # Sheet 3: Engineering Results
    ws3 = wb.create_sheet("Engineering Results")
    ws3.append(["Quantity", "Baseline (No Battery)", "Scheduled Case", "Unit"])
    style_header(ws3, 1, 4)
    if sim:
        base_map = {q["key"]: q["value"] for q in sim.get("baseline_summary") or []}
        for q in sim.get("scheduled_summary") or []:
            ws3.append([q["label"], base_map.get(q["key"], "—"), q["value"], q["unit"]])
    else:
        ws3.append(["Status", "Not executed in this project", "", ""])
    autofit(ws3)

    # Sheet 4: Financial Results
    ws4 = wb.create_sheet("Financial Results")
    disp = snapshot["computed"].get("dispatch")
    if disp:
        curr = disp.get("currency", "INR")
        unit = disp.get("unit", "inr")
        ws4.append(["Strategy", "Status", f"Bill ({curr})", f"Gross Savings ({curr})", f"Wear Proxy ({curr})", f"Net Benefit ({curr})", "Peak (kW)", "EFC"])
        style_header(ws4, 1, 8)
        base_c = (disp.get("baseline") or {}).get("costs") or {}
        if base_c:
            ws4.append(["No Battery Baseline", "Feasible", base_c.get(f"bill_{unit}"), 0.0, 0.0, 0.0, base_c.get("peak_kw"), 0.0])
        for s_name, payload in (disp.get("strategies") or {}).items():
            c = payload.get("costs") or {}
            ws4.append([
                s_name, payload.get("status"), c.get(f"bill_{unit}"), c.get(f"gross_{unit}"),
                c.get(f"wear_{unit}"), c.get(f"net_{unit}"), c.get("peak_kw"), c.get("efc"),
            ])
    else:
        ws4.append(["Economic Dispatch Status", "Not executed in this project"])
        style_header(ws4, 1, 2)
    autofit(ws4)

    # Sheet 5: Strategy Comparison
    ws5 = wb.create_sheet("Strategy Comparison")
    ws5.append(["Domain", "Policy / Strategy", "Feasible / Attempted", "Mean Cost", "CVaR", "Notes"])
    style_header(ws5, 1, 6)
    rob = snapshot["computed"].get("robust")
    adp = snapshot["computed"].get("adaptive")
    if rob:
        for name, s in (rob.get("robust_summary") or {}).items():
            cost = s.get("cost") or {}
            ws5.append(["Robust Study", name, f"{s['feasible']}/{s['attempted']}", cost.get("mean"), cost.get("cvar"), "Nondominated" if s.get("nondominated") else ""])
    elif adp:
        for name, s in (adp.get("summary", {}).get("strategies") or {}).items():
            cost = s.get("conditional_cost") or {}
            ws5.append(["Adaptive Study", name, f"{s['feasible']}/{s['attempted']}", cost.get("mean"), None, ""])
    else:
        ws5.append(["Uncertainty/Adaptive/Robust", "Not executed in this project", "", "", "", ""])
    autofit(ws5)

    # Sheet 6: Assumptions
    ws6 = wb.create_sheet("Assumptions")
    ws6.append(["Category", "Item", "Detail"])
    style_header(ws6, 1, 3)
    for name, formula in ZENNO_EQUATIONS:
        ws6.append(["Equation", name, formula])
    for idx, a in enumerate(snapshot["assumptions"], 1):
        ws6.append(["Assumption", f"A{idx}", a])
    for idx, l in enumerate(snapshot["limitations"], 1):
        ws6.append(["Limitation", f"L{idx}", l])
    autofit(ws6)

    # Sheet 7: Validation Results
    ws7 = wb.create_sheet("Validation Results")
    ws7.append(["Check / Model", "Outcome", "Metric / Observed", "Expected / Scope"])
    style_header(ws7, 1, 4)
    val = snapshot["computed"].get("validation")
    if val:
        for chk in val.get("benchmark_checks") or []:
            ws7.append([chk["check"], "PASS" if chk["passed"] else "FAIL", chk["observed"], chk["expected"]])
    ml = snapshot["computed"].get("ml_health")
    if ml:
        ws7.append(["ML Selected Model", ml.get("selected_model"), f"Test MAE {ml['test_metrics'][ml['selected_model']]['mae_pp']:.4f} pp", ml.get("horizon")])
    if not val and not ml:
        ws7.append(["Scientific Validation / ML", "Not executed in this project", "", ""])
    for cell in ws1["A"]:
        if cell.row in (1, 5):
            cell.font = bold_font if cell.row == 1 else header_font
    ws1["A2"].fill = sub_fill
    autofit(ws7)

    # Sheet 8: Energy Planning Intelligence (ZENNO 3.0)
    plan_size = snapshot["computed"].get("planning_sizing")
    plan_cfg = snapshot["computed"].get("planning_configs")
    plan_par = snapshot["computed"].get("planning_pareto")
    twin_sim = snapshot["computed"].get("twin_simulation")
    twin_soc = snapshot["computed"].get("twin_soc")
    twin_id = snapshot["computed"].get("twin_identification")
    pred_fc = snapshot["computed"].get("predictive_forecast")
    pred_anom = snapshot["computed"].get("predictive_anomaly")
    pred_cf = snapshot["computed"].get("predictive_counterfactual")
    pred_dec = snapshot["computed"].get("predictive_decision")
    sp_pf = snapshot["computed"].get("spatial_powerflow")
    sp_hc = snapshot["computed"].get("spatial_hosting")
    fl_res = snapshot["computed"].get("future_lab")
    plan_sens = snapshot["computed"].get("planning_sensitivity")
    if any((plan_size, plan_cfg, plan_par, plan_sens)):
        ws8 = wb.create_sheet("Energy Planning")
        ws8.append(["Module", "Configuration / Item", "Metric / Status", "Value", "Unit / Detail"])
        style_header(ws8, 1, 5)
        if plan_size:
            ws8.append(["Battery Sizing", plan_size.get("sizing_status"), "Nominal Capacity", plan_size.get("nominal_energy_kwh"), "kWh"])
            ws8.append(["Battery Sizing", plan_size.get("governing_constraint"), "Available Capacity (SOH)", plan_size.get("available_energy_kwh"), "kWh"])
            ws8.append(["Battery Sizing", "Operating Window", "Usable Capacity", plan_size.get("usable_energy_kwh"), "kWh"])
            ws8.append(["Battery Sizing", "PCS AC Power", "Charge / Discharge", f"{plan_size.get('charge_power_kw')} / {plan_size.get('discharge_power_kw')}", "kW"])
        if plan_cfg:
            curr = plan_cfg.get("currency", "INR")
            for c in plan_cfg.get("configurations") or []:
                lc = c.get("lifecycle") or {}
                ws8.append(["Config Compare", c["configuration"], "Feasible" if c.get("feasible") else "Infeasible", lc.get("npv"), f"{curr} NPV"])
                if lc:
                    ws8.append(["Lifecycle Detail", c["configuration"], "CAPEX / LCOS / Payback", f"{lc.get('capex')} {curr}", f"LCOS={lc.get('lcos_per_kwh')} | PB={lc.get('simple_payback_years')} yr"])
        if plan_par:
            for cand in (plan_par.get("pareto_frontier") or [])[:12]:
                ws8.append(["Pareto Frontier", cand["name"] if "name" in cand else cand["configuration"], f"Cost {cand['lifecycle']['annualized_total_system_cost']}", cand["grid_import_kwh"], f"kWh import | Peak {cand['peak_import_kw']} kW"])
        if plan_sens:
            for row in (plan_sens.get("tornado") or [])[:6]:
                ws8.append(["Sensitivity Tornado", row["driver"], "NPV Swing", row["swing_npv"], plan_sens.get("currency", "INR")])
        autofit(ws8)

    twin_sim = snapshot["computed"].get("twin_simulation")
    twin_soc = snapshot["computed"].get("twin_soc")
    twin_id = snapshot["computed"].get("twin_identification")
    pred_fc = snapshot["computed"].get("predictive_forecast")
    pred_anom = snapshot["computed"].get("predictive_anomaly")
    pred_cf = snapshot["computed"].get("predictive_counterfactual")
    pred_dec = snapshot["computed"].get("predictive_decision")
    sp_pf = snapshot["computed"].get("spatial_powerflow")
    sp_hc = snapshot["computed"].get("spatial_hosting")
    fl_res = snapshot["computed"].get("future_lab")
    if any((twin_sim, twin_soc, twin_id)):
        ws9 = wb.create_sheet("Digital Twin")
        ws9.append(["Module", "Model / Estimator", "Metric", "Value", "Detail"])
        style_header(ws9, 1, 5)
        if twin_sim:
            sm = twin_sim.get("summary") or {}
            ws9.append(["ECM + Thermal", twin_sim.get("model_type"), "Peak Temp", sm.get("peak_temperature_c"), f"C | Heat {sm.get('total_heat_gen_kj')} kJ"])
        if twin_soc:
            for nm, ev in (twin_soc.get("estimators") or {}).items():
                rmse_pp = (ev.get("soc_metrics") or {}).get("rmse_pp")
                ws9.append(["Causal SOC", nm, "RMSE (pp) / V-RMSE (mV)", rmse_pp if rmse_pp is not None else ev.get("voltage_rmse_mv"), f"V-MAE {ev.get('voltage_mae_mv')} mV | PSD={ev.get('psd_stable')}"])
        if twin_id:
            ip = twin_id.get("identified_params") or {}
            ws9.append(["Parameter ID", twin_id.get("model_type"), "Holdout RMSE", twin_id.get("holdout_metrics", {}).get("rmse_mv"), f"mV | R0={ip.get('r0_ohm')} R1={ip.get('r1_ohm')} C1={ip.get('c1_farad')}"])
        autofit(ws9)

    pred_fc = snapshot["computed"].get("predictive_forecast")
    pred_anom = snapshot["computed"].get("predictive_anomaly")
    pred_cf = snapshot["computed"].get("predictive_counterfactual")
    pred_dec = snapshot["computed"].get("predictive_decision")
    sp_pf = snapshot["computed"].get("spatial_powerflow")
    sp_hc = snapshot["computed"].get("spatial_hosting")
    fl_res = snapshot["computed"].get("future_lab")
    if any((pred_fc, pred_anom, pred_cf, pred_dec)):
        ws10 = wb.create_sheet("Predictive Intel")
        ws10.append(["Module", "Model / Scenario", "Metric / Status", "Value", "Detail"])
        style_header(ws10, 1, 5)
        if pred_fc:
            ws10.append(["Forecast Lab", pred_fc.get("selected_model_name"), "Holdout RMSE / Trust", pred_fc.get("selected_rmse"), (pred_fc.get("trust") or {}).get("trust_state")])
        if pred_anom:
            sm = pred_anom.get("summary") or {}
            ws10.append(["Battery Anomaly", "Residual+CUSUM+IsoForest", "Flagged Steps", sm.get("total_flagged_steps"), pred_anom.get("provenance")])
        if pred_cf:
            for sc in (pred_cf.get("scenarios") or [])[:8]:
                ws10.append(["Counterfactual", sc.get("scenario"), sc.get("status"), sc.get("operating_cost"), f"Peak {sc.get('peak_demand_kw')} kW"])
        if pred_dec:
            for st in (pred_dec.get("strategies") or []):
                ws10.append(["Prediction-to-Decision", st.get("label"), f"RMSE {st.get('forecast_rmse_kw')} kW", st.get("realized_operating_cost"), f"Regret {st.get('decision_regret_vs_oracle')}"])
        autofit(ws10)

    sp_pf = snapshot["computed"].get("spatial_powerflow")
    sp_hc = snapshot["computed"].get("spatial_hosting")
    fl_res = snapshot["computed"].get("future_lab")
    if any((sp_pf, sp_hc, fl_res)):
        ws11 = wb.create_sheet("Spatial Grid & Physics")
        ws11.append(["Module", "Bus / Scenario / Check", "Metric / Invariant", "Value", "Detail"])
        style_header(ws11, 1, 5)
        if sp_pf:
            sm = sp_pf.get("summary") or {}
            ws11.append(["AC Power Flow", sp_pf.get("method"), "V min / max / Losses", f"{sm.get('min_v_pu')}–{sm.get('max_v_pu')} pu", f"Losses {sm.get('total_loss_kw')} kW | mismatch {sm.get('max_mismatch_pu')}"])
            for b in (sp_pf.get("buses") or []):
                ws11.append(["Bus Profile", b["name"], "Voltage / Active Power", b["v_pu"], f"{b['p_kw']} kW | ang {b['angle_deg']} deg"])
        if sp_hc:
            ws11.append(["Hosting Capacity", sp_hc.get("resource_type"), "Max Hosted kW", sp_hc.get("max_hosted_kw"), sp_hc.get("limiting_factor")])
        if fl_res:
            phys = fl_res.get("physics_verification") or {}
            for chk in (phys.get("checks") or []):
                ws11.append(["Physics Verify", chk["module"], chk["invariant"], chk["status"], chk["measured_value"]])
        autofit(ws11)

    ts_net = snapshot["computed"].get("timeseries_network")
    nc_disp = snapshot["computed"].get("network_constrained")
    if ts_net or nc_disp:
        ws12 = wb.create_sheet("Network & Research")
        ws12.append(["Module", "Metric", "Value", "Scope / Notes"])
        style_header(ws12, 1, 4)
        if ts_net:
            ws12.append(["Sequential AC Network", "Converged / Steps", f"{ts_net.get('converged_steps')}/{ts_net.get('steps')}", ts_net.get("scope_note")])
            ws12.append(["Sequential AC Network", "Worst Min V / Peak Load", f"{ts_net.get('worst_min_v_pu')} pu / {ts_net.get('peak_loading_pct')}%", f"Losses {ts_net.get('total_network_losses_kwh')} kWh"])
        if nc_disp:
            ws12.append(["Network-Constrained Dispatch", "AC Verification", nc_disp.get("status"), nc_disp.get("approximation_note")])
        autofit(ws12)

    out = BytesIO()
    wb.save(out)
    wb.close()
    return out.getvalue()


def export_report_html(snapshot: dict[str, Any]) -> bytes:
    p = snapshot["project"]
    sim = snapshot["computed"].get("simulation")
    disp = snapshot["computed"].get("dispatch")
    ml = snapshot["computed"].get("ml_health")
    rob = snapshot["computed"].get("robust")

    sections = [
        f"<section class='card'><h2>Executive Summary</h2><p>{escape(snapshot['narrative']['executive_summary'])}</p>"
        f"<p><strong>Engineering Objective:</strong> {escape(snapshot['narrative']['engineering_objectives'])}</p></section>"
    ]
    sections.append(
        "<section class='card'><h2>Key Findings</h2><ul>"
        + "".join(f"<li>{escape(f)}</li>" for f in snapshot["key_findings"])
        + "</ul></section>"
    )
    if sim:
        rows = "".join(
            f"<tr><td>{escape(q['label'])}</td><td>{escape(str(q['value']))}</td><td>{escape(q['unit'])}</td></tr>"
            for q in sim.get("scheduled_summary") or []
        )
        sections.append(
            "<section class='card'><h2>Site Simulation Results</h2>"
            + charts_render.render_svg_power_chart(sim)
            + f"<table><thead><tr><th>Quantity</th><th>Scheduled</th><th>Unit</th></tr></thead><tbody>{rows}</tbody></table></section>"
        )
    if disp:
        unit = disp.get("unit", "inr")
        curr = disp.get("currency", "INR")
        rows = "".join(
            f"<tr><td>{escape(k)}</td><td>{escape(v.get('status',''))}</td>"
            f"<td>{money((v.get('costs') or {}).get(f'bill_{unit}'), curr)}</td>"
            f"<td>{money((v.get('costs') or {}).get(f'wear_{unit}'), curr)}</td>"
            f"<td>{money((v.get('costs') or {}).get(f'net_{unit}'), curr)}</td></tr>"
            for k, v in (disp.get("strategies") or {}).items()
        )
        sections.append(
            f"<section class='card'><h2>Economic Dispatch ({escape(curr)})</h2>"
            f"<table><thead><tr><th>Strategy</th><th>Status</th><th>Bill</th><th>Wear</th><th>Net Benefit</th></tr></thead><tbody>{rows}</tbody></table></section>"
        )
    plan_size = snapshot["computed"].get("planning_sizing")
    plan_cfg = snapshot["computed"].get("planning_configs")
    plan_par = snapshot["computed"].get("planning_pareto")
    twin_sim = snapshot["computed"].get("twin_simulation")
    twin_soc = snapshot["computed"].get("twin_soc")
    twin_id = snapshot["computed"].get("twin_identification")
    pred_fc = snapshot["computed"].get("predictive_forecast")
    pred_anom = snapshot["computed"].get("predictive_anomaly")
    pred_cf = snapshot["computed"].get("predictive_counterfactual")
    pred_dec = snapshot["computed"].get("predictive_decision")
    sp_pf = snapshot["computed"].get("spatial_powerflow")
    sp_hc = snapshot["computed"].get("spatial_hosting")
    fl_res = snapshot["computed"].get("future_lab")
    if plan_size or plan_cfg or plan_par:
        plan_parts = []
        if plan_size:
            plan_parts.append(
                f"<p><strong>Battery Sizing ({escape(str(plan_size.get('sizing_status')))}):</strong> "
                f"Nominal {plan_size.get('nominal_energy_kwh')} kWh · Available {plan_size.get('available_energy_kwh')} kWh · "
                f"Usable {plan_size.get('usable_energy_kwh')} kWh · PCS {plan_size.get('charge_power_kw')}/{plan_size.get('discharge_power_kw')} kW.</p>"
            )
        if plan_cfg:
            curr_p = plan_cfg.get("currency", "INR")
            cfg_rows = "".join(
                f"<tr><td>{escape(c['configuration'])}</td><td>{'Feasible' if c.get('feasible') else 'Infeasible'}</td>"
                f"<td>{money((c.get('lifecycle') or {}).get('capex'), curr_p)}</td>"
                f"<td>{money((c.get('lifecycle') or {}).get('npv'), curr_p)}</td>"
                f"<td>{(c.get('lifecycle') or {}).get('irr_pct') or 'N/A'}</td>"
                f"<td>{(c.get('lifecycle') or {}).get('lcos_per_kwh') or 'N/A'}</td></tr>"
                for c in (plan_cfg.get("configurations") or [])
            )
            plan_parts.append(
                f"<table><thead><tr><th>Configuration</th><th>Status</th><th>CAPEX ({escape(curr_p)})</th>"
                f"<th>NPV ({escape(curr_p)})</th><th>IRR (%)</th><th>LCOS</th></tr></thead><tbody>{cfg_rows}</tbody></table>"
            )
        if plan_par:
            plan_parts.append(
                f"<p><strong>Multi-Objective Capacity Pareto:</strong> {plan_par.get('pareto_count')} nondominated designs across "
                f"{plan_par.get('feasible_count')}/{plan_par.get('candidate_count')} feasible candidates.</p>"
            )
        sections.append("<section class='card'><h2>Energy Planning Intelligence</h2>" + "".join(plan_parts) + "</section>")
    if rob:
        rows = "".join(
            f"<tr><td>{escape(k)}</td><td>{s['feasible']}/{s['attempted']}</td>"
            f"<td>{money((s.get('cost') or {}).get('mean'), rob['currency'])}</td>"
            f"<td>{money((s.get('cost') or {}).get('cvar'), rob['currency'])}</td></tr>"
            for k, s in (rob.get("robust_summary") or {}).items()
        )
        sections.append(
            "<section class='card'><h2>Robust & Risk Intelligence</h2>"
            f"<table><thead><tr><th>Policy</th><th>Feasible</th><th>Mean Cost</th><th>CVaR</th></tr></thead><tbody>{rows}</tbody></table></section>"
        )
    if ml:
        rows = "".join(
            f"<tr><td>{escape(m)}</td><td>{v['mae_pp']:.4f} pp</td><td>{v['rmse_pp']:.4f} pp</td><td>{v['bias_pp']:+.4f} pp</td></tr>"
            for m, v in (ml.get("test_metrics") or {}).items()
        )
        sections.append(
            f"<section class='card'><h2>Battery Capacity ML ({escape(ml['selected_model'])} selected)</h2>"
            f"<table><thead><tr><th>Model</th><th>Test MAE</th><th>Test RMSE</th><th>Bias</th></tr></thead><tbody>{rows}</tbody></table></section>"
        )
    twin_sim = snapshot["computed"].get("twin_simulation")
    twin_soc = snapshot["computed"].get("twin_soc")
    twin_id = snapshot["computed"].get("twin_identification")
    pred_fc = snapshot["computed"].get("predictive_forecast")
    pred_anom = snapshot["computed"].get("predictive_anomaly")
    pred_cf = snapshot["computed"].get("predictive_counterfactual")
    pred_dec = snapshot["computed"].get("predictive_decision")
    sp_pf = snapshot["computed"].get("spatial_powerflow")
    sp_hc = snapshot["computed"].get("spatial_hosting")
    fl_res = snapshot["computed"].get("future_lab")
    if twin_sim or twin_soc or twin_id:
        dt_parts = []
        if twin_sim:
            sm = twin_sim.get("summary") or {}
            dt_parts.append(
                f"<p><strong>Electro-Thermal {escape(str(twin_sim.get('model_type')))}:</strong> "
                f"V={sm.get('min_voltage_v')}–{sm.get('max_voltage_v')} V · Peak Temp {sm.get('peak_temperature_c')} °C · "
                f"Total Heat {sm.get('total_heat_gen_kj')} kJ.</p>"
            )
        if twin_soc:
            est_rows = "".join(
                f"<tr><td>{escape(nm)}</td><td>{(ev.get('soc_metrics') or {}).get('rmse_pp', 'N/A')}</td>"
                f"<td>{ev.get('voltage_rmse_mv')} mV</td><td>{ev.get('psd_stable')}</td></tr>"
                for nm, ev in (twin_soc.get("estimators") or {}).items()
            )
            dt_parts.append(
                "<table><thead><tr><th>SOC Estimator</th><th>SOC RMSE (pp)</th><th>V-RMSE</th><th>PSD Stable</th></tr></thead>"
                f"<tbody>{est_rows}</tbody></table>"
            )
        if twin_id:
            ip = twin_id.get("identified_params") or {}
            dt_parts.append(
                f"<p><strong>Parameter ID ({escape(str(twin_id.get('model_type')))}):</strong> "
                f"R₀={ip.get('r0_ohm')} Ω · R₁={ip.get('r1_ohm')} Ω · C₁={ip.get('c1_farad')} F · "
                f"Holdout RMSE={(twin_id.get('holdout_metrics') or {}).get('rmse_mv')} mV.</p>"
            )
        sections.append("<section class='card'><h2>Battery Digital Twin &amp; Causal SOC</h2>" + "".join(dt_parts) + "</section>")
    if snapshot["mode"] == "detailed":
        eq_rows = "".join(
            f"<tr><td><strong>{escape(eq['name'])}</strong></td><td><code>{escape(eq['formula'])}</code></td></tr>"
            for eq in snapshot["equations"]
        )
        sections.append(f"<section class='card'><h2>Mathematical Equations</h2><table><tbody>{eq_rows}</tbody></table></section>")
    sections.append(
        "<section class='card'><h2>Limitations & Provenance</h2><ul>"
        + "".join(f"<li>{escape(l)}</li>" for l in snapshot["limitations"])
        + "</ul><p><strong>Conclusion:</strong> "
        + escape(snapshot["narrative"]["conclusion"])
        + "</p></section>"
    )
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ZENNO Report · {escape(p['name'])}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#F2F5F7;color:#101827;font:15px/1.55 system-ui,-apple-system,sans-serif}}
header{{background:linear-gradient(135deg,#081F23,#102D2C);color:#fff;padding:28px 36px;border-bottom:4px solid #41E6AE}}
header small{{color:#41E6AE;letter-spacing:.12em;text-transform:uppercase;font-weight:700}}
header h1{{margin:6px 0 4px;font-size:26px}}
main{{max-width:1040px;margin:24px auto;padding:0 20px 40px}}
.card{{background:#fff;border:1px solid #E2E8F0;border-radius:12px;padding:18px 22px;margin-bottom:18px;box-shadow:0 2px 8px rgba(8,31,35,.04)}}
h2{{margin:0 0 12px;color:#081F23;font-size:18px;border-bottom:1px solid #E2E8F0;padding-bottom:6px}}
table{{width:100%;border-collapse:collapse;margin-top:8px}}th,td{{padding:7px 10px;border-bottom:1px solid #E2E8F0;text-align:left;font-size:13.5px}}
th{{background:#F2F5F7;color:#081F23}}code{{font-size:12.5px;background:#F2F5F7;padding:2px 6px;border-radius:4px}}
figure{{margin:12px 0}}svg{{width:100%;height:auto}}
@media print{{body{{background:#fff}}.card{{box-shadow:none;break-inside:avoid}}}}
</style></head><body>
<header><div style="display:flex;align-items:center;gap:14px;margin-bottom:8px;">
<svg width="32" height="24" viewBox="0 0 64 48" fill="none" xmlns="http://www.w3.org/2000/svg"><path fill="#D8FFFA" d="M4 13 L14 3 H46 L17 32 H5 L33 10 H17 L14 13 Z"/><path fill="#26B9AA" d="M11 44 L21 34 H36 L50 20 H60 L36 44 Z"/><path fill="#50CB91" d="M43 20 L60 3 H64 V9 L53 20 Z"/></svg>
<div><small>ZENNOFAB v{ZENNO_VERSION} · {escape(TAGLINE)} · {escape(snapshot['mode'].upper())} REPORT</small></div></div>
<h1>{escape(p['name'])}</h1>
<p>Site: {escape(p['site_name'])} · Location: {escape(p['location'])} · Edition: {escape(p['edition'])} · Build: ZENNOFAB v{ZENNO_VERSION}</p>
</header><main>{''.join(sections)}</main></body></html>"""
    return html.encode("utf-8")


def export_report_pdf(snapshot: dict[str, Any]) -> bytes:
    """Section 25-26: Genuine vector PDF using ReportLab Platypus with embedded PNG charts."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm)
    styles = getSampleStyleSheet()
    title_st = ParagraphStyle("ZennoTitle", parent=styles["Title"], textColor=colors.HexColor("#081F23"), fontSize=22, leading=26)
    h2_st = ParagraphStyle("ZennoH2", parent=styles["Heading2"], textColor=colors.HexColor("#087F5B"), spaceBefore=10, spaceAfter=6)
    body_st = ParagraphStyle("ZennoBody", parent=styles["BodyText"], fontSize=9.5, leading=13.5, textColor=colors.HexColor("#101827"))
    p = snapshot["project"]
    story: list[Any] = []

    z_logo = Drawing(34, 34)
    z_logo.add(RLPolygon([9, 2, 25, 2, 32, 9, 32, 25, 25, 32, 9, 32, 2, 25, 2, 9], fillColor=colors.HexColor("#10171C"), strokeColor=colors.HexColor("#10B981"), strokeWidth=1.5))
    z_logo.add(RLPolyLine([9, 23, 20, 23, 14, 11, 25, 11], strokeColor=colors.HexColor("#10B981"), strokeWidth=2.4))
    z_logo.add(RLPolyLine([14, 23, 25, 23, 11, 11], strokeColor=colors.HexColor("#06B6D4"), strokeWidth=1.2))
    z_logo.add(RLCircle(17, 17, 1.8, fillColor=colors.HexColor("#F59E0B"), strokeColor=colors.HexColor("#F59E0B")))

    if snapshot["mode"] == "detailed":
        story.append(Spacer(1, 18 * mm))
        story.append(z_logo)
        story.append(Spacer(1, 5 * mm))
        story.append(Paragraph(f"ZENNO {ZENNO_VERSION} — INTELLIGENCE BEYOND ENERGY", ParagraphStyle("Eyebrow", fontSize=10, textColor=colors.HexColor("#087F5B"))))
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph(escape(p["name"]), title_st))
        story.append(Spacer(1, 6 * mm))
        story.append(Paragraph(f"<b>Mode:</b> Detailed Technical Report &nbsp;|&nbsp; <b>Style:</b> {escape(snapshot['style'])}", body_st))
        story.append(Paragraph(f"<b>Site:</b> {escape(p['site_name'])} ({escape(p['location'])})", body_st))
        story.append(Paragraph(f"<b>Researcher / Engineer:</b> {escape(p['researcher'])} &nbsp;|&nbsp; <b>Edition:</b> {escape(p['edition'])}", body_st))
        story.append(Paragraph(f"<b>Generated (UTC):</b> {snapshot['generated_utc'][:19]}", body_st))
        story.append(Spacer(1, 10 * mm))
        story.append(Paragraph(escape(PROTOTYPE_NOTICE), body_st))
        story.append(PageBreak())
    else:
        story.append(z_logo)
        story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(f"ZENNO {ZENNO_VERSION} Quick Report · {escape(p['name'])}", title_st))
        story.append(Paragraph(f"Site: {escape(p['site_name'])} | Edition: {escape(p['edition'])} | {snapshot['generated_utc'][:19]} UTC", body_st))
        story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("Executive Summary & Objective", h2_st))
    story.append(Paragraph(escape(snapshot["narrative"]["executive_summary"]), body_st))
    story.append(Spacer(1, 2 * mm))
    story.append(Paragraph("<b>Engineering Objective:</b> " + escape(snapshot["narrative"]["engineering_objectives"]), body_st))

    story.append(Paragraph("Key Computational Findings", h2_st))
    for finding in snapshot["key_findings"]:
        story.append(Paragraph("• " + escape(finding), body_st))

    def add_table(data: list[list[Any]]) -> None:
        tbl = Table(data, repeatRows=1)
        tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#081F23")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(tbl)
        story.append(Spacer(1, 4 * mm))

    sim = snapshot["computed"].get("simulation")
    if sim:
        story.append(Paragraph("Site Energy Simulation Ledger", h2_st))
        base_map = {q["key"]: q["value"] for q in sim.get("baseline_summary") or []}
        rows = [["Quantity", "Baseline", "Scheduled", "Unit"]]
        for q in (sim.get("scheduled_summary") or [])[:16]:
            bv = base_map.get(q["key"], "—")
            sv = f"{q['value']:.4g}" if isinstance(q["value"], float) else str(q["value"])
            bv_s = f"{bv:.4g}" if isinstance(bv, float) else str(bv)
            rows.append([q["label"], bv_s, sv, q["unit"]])
        add_table(rows)
        png = charts_render.render_power_flow_png(sim)
        if png:
            story.append(RLImage(BytesIO(png), width=165 * mm, height=72 * mm))
            story.append(Spacer(1, 3 * mm))
        soc_png = charts_render.render_soc_png(sim)
        if soc_png and snapshot["mode"] == "detailed":
            story.append(RLImage(BytesIO(soc_png), width=165 * mm, height=62 * mm))

    disp = snapshot["computed"].get("dispatch")
    if disp:
        curr = disp.get("currency", "INR")
        unit = disp.get("unit", "inr")
        story.append(Paragraph(f"Economic Dispatch Strategy Comparison ({curr})", h2_st))
        rows = [["Strategy", "Status", f"Bill ({curr})", f"Wear ({curr})", f"Net ({curr})"]]
        for s_name, payload in (disp.get("strategies") or {}).items():
            c = payload.get("costs") or {}
            rows.append([
                s_name,
                str(payload.get("status", ""))[:24],
                money(c.get(f"bill_{unit}"), curr),
                money(c.get(f"wear_{unit}"), curr),
                money(c.get(f"net_{unit}"), curr),
            ])
        add_table(rows)
        d_png = charts_render.render_strategy_comparison_png(disp)
        if d_png:
            story.append(RLImage(BytesIO(d_png), width=155 * mm, height=70 * mm))

    plan_cfg = snapshot["computed"].get("planning_configs")
    plan_size = snapshot["computed"].get("planning_sizing")
    if plan_size or plan_cfg:
        story.append(Paragraph("Energy Planning Intelligence", h2_st))
        if plan_size:
            story.append(Paragraph(
                f"Sized Nominal: {plan_size.get('nominal_energy_kwh')} kWh | Available: {plan_size.get('available_energy_kwh')} kWh | "
                f"Usable: {plan_size.get('usable_energy_kwh')} kWh | Power: {plan_size.get('charge_power_kw')}/{plan_size.get('discharge_power_kw')} kW",
                body_st,
            ))
        if plan_cfg:
            curr_p = plan_cfg.get("currency", "INR")
            rows = [["Configuration", "Status", f"CAPEX ({curr_p})", f"NPV ({curr_p})", "Payback (yr)"]]
            for c in (plan_cfg.get("configurations") or []):
                lc = c.get("lifecycle") or {}
                rows.append([
                    c["configuration"],
                    "Feasible" if c.get("feasible") else "Infeasible",
                    money(lc.get("capex"), curr_p) if lc else "N/A",
                    money(lc.get("npv"), curr_p) if lc else "N/A",
                    str(lc.get("simple_payback_years") or lc.get("simple_payback_status", "N/A")),
                ])
            add_table(rows)
            p_png = charts_render.render_planning_configs_png(plan_cfg)
            if p_png:
                story.append(RLImage(BytesIO(p_png), width=155 * mm, height=64 * mm))

    rob = snapshot["computed"].get("robust")
    if rob and snapshot["mode"] == "detailed":
        story.append(Paragraph("Robust & Risk Intelligence", h2_st))
        r_png = charts_render.render_risk_frontier_png(rob)
        if r_png:
            story.append(RLImage(BytesIO(r_png), width=155 * mm, height=72 * mm))

    ml = snapshot["computed"].get("ml_health")
    if ml and snapshot["mode"] == "detailed":
        story.append(Paragraph(f"Battery Capacity ML ({escape(ml['selected_model'])})", h2_st))
        rows = [["Model", "Test MAE (pp)", "Test RMSE (pp)", "Bias (pp)"]]
        for m_name, m_val in (ml.get("test_metrics") or {}).items():
            rows.append([m_name, f"{m_val['mae_pp']:.4f}", f"{m_val['rmse_pp']:.4f}", f"{m_val['bias_pp']:+.4f}"])
        add_table(rows)

    if snapshot["mode"] == "detailed":
        story.append(Paragraph("Mathematical Equations", h2_st))
        add_table([["Term", "Formulation"]] + [[e["name"], e["formula"]] for e in snapshot["equations"]])

    story.append(Paragraph("Limitations, Discussion & Conclusion", h2_st))
    story.append(Paragraph(escape(snapshot["narrative"]["discussion"]), body_st))
    story.append(Spacer(1, 2 * mm))
    for lim in snapshot["limitations"]:
        story.append(Paragraph("• " + escape(lim), body_st))
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph("<b>Conclusion:</b> " + escape(snapshot["narrative"]["conclusion"]), body_st))
    doc.build(story)
    return buf.getvalue()


def export_report_docx(snapshot: dict[str, Any]) -> bytes:
    """Section 26: Genuine Word (.docx) technical report."""
    doc = Document()
    p = snapshot["project"]
    title = doc.add_heading(f"ZENNO {ZENNO_VERSION} Engineering Report — {p['name']}", level=0)
    for run in title.runs:
        run.font.color.rgb = RGBColor(8, 31, 35)
    meta = doc.add_paragraph(
        f"Mode: {snapshot['mode'].upper()} | Edition: {p['edition']} | Site: {p['site_name']} | "
        f"Location: {p['location']} | Owner/Researcher: {p['researcher']}\nGenerated UTC: {snapshot['generated_utc']}"
    )
    meta.runs[0].font.size = Pt(9.5)

    doc.add_heading("Executive Summary & Objective", level=1)
    doc.add_paragraph(snapshot["narrative"]["executive_summary"])
    doc.add_paragraph(f"Objective: {snapshot['narrative']['engineering_objectives']}")

    doc.add_heading("Key Findings", level=1)
    for f in snapshot["key_findings"]:
        doc.add_paragraph(f, style="List Bullet")

    sim = snapshot["computed"].get("simulation")
    if sim:
        doc.add_heading("Site Simulation Results", level=1)
        tbl = doc.add_table(rows=1, cols=3)
        hdr = tbl.rows[0].cells
        hdr[0].text, hdr[1].text, hdr[2].text = "Quantity", "Scheduled Value", "Unit"
        for q in (sim.get("scheduled_summary") or [])[:15]:
            row = tbl.add_row().cells
            row[0].text = str(q["label"])
            row[1].text = f"{q['value']:.4g}" if isinstance(q["value"], float) else str(q["value"])
            row[2].text = str(q["unit"])
        png = charts_render.render_power_flow_png(sim)
        if png:
            doc.add_picture(BytesIO(png), width=Inches(6.0))

    disp = snapshot["computed"].get("dispatch")
    if disp:
        curr = disp.get("currency", "INR")
        unit = disp.get("unit", "inr")
        doc.add_heading(f"Economic Dispatch ({curr})", level=1)
        tbl = doc.add_table(rows=1, cols=4)
        hdr = tbl.rows[0].cells
        hdr[0].text, hdr[1].text, hdr[2].text, hdr[3].text = "Strategy", "Bill", "Wear", "Net Benefit"
        for s_name, payload in (disp.get("strategies") or {}).items():
            c = payload.get("costs") or {}
            row = tbl.add_row().cells
            row[0].text = s_name
            row[1].text = money(c.get(f"bill_{unit}"), curr)
            row[2].text = money(c.get(f"wear_{unit}"), curr)
            row[3].text = money(c.get(f"net_{unit}"), curr)
        d_png = charts_render.render_strategy_comparison_png(disp)
        if d_png:
            doc.add_picture(BytesIO(d_png), width=Inches(5.8))

    plan_cfg = snapshot["computed"].get("planning_configs")
    if plan_cfg:
        curr_p = plan_cfg.get("currency", "INR")
        doc.add_heading(f"Energy Planning & Lifecycle Economics ({curr_p})", level=1)
        tbl = doc.add_table(rows=1, cols=4)
        hdr = tbl.rows[0].cells
        hdr[0].text, hdr[1].text, hdr[2].text, hdr[3].text = "Configuration", "CAPEX", "NPV", "Annualized Cost"
        for c in (plan_cfg.get("configurations") or []):
            lc = c.get("lifecycle") or {}
            row = tbl.add_row().cells
            row[0].text = c["configuration"]
            row[1].text = money(lc.get("capex"), curr_p) if lc else "N/A"
            row[2].text = money(lc.get("npv"), curr_p) if lc else "N/A"
            row[3].text = money(lc.get("annualized_total_system_cost"), curr_p) if lc else "N/A"
        p_png = charts_render.render_planning_configs_png(plan_cfg)
        if p_png:
            doc.add_picture(BytesIO(p_png), width=Inches(5.8))

    doc.add_heading("Equations & Limitations", level=1)
    for eq in snapshot["equations"]:
        doc.add_paragraph(f"{eq['name']}: {eq['formula']}", style="List Bullet")
    for lim in snapshot["limitations"]:
        doc.add_paragraph(lim, style="List Bullet")
    doc.add_heading("Conclusion", level=1)
    doc.add_paragraph(snapshot["narrative"]["conclusion"])

    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def build_presentation_slides(snapshot: dict[str, Any], style: str = "Technical Engineering") -> list[dict[str, Any]]:
    """Build structured slide payloads used identically by browser preview and PPTX generation."""
    if style not in PRESENTATION_STYLES:
        style = "Technical Engineering"
    p = snapshot["project"]
    sim = snapshot["computed"].get("simulation")
    disp = snapshot["computed"].get("dispatch")
    deg = snapshot["computed"].get("degradation")
    rob = snapshot["computed"].get("robust")
    adp = snapshot["computed"].get("adaptive")
    ml = snapshot["computed"].get("ml_health")
    plan_size = snapshot["computed"].get("planning_sizing")
    plan_cfg = snapshot["computed"].get("planning_configs")
    plan_par = snapshot["computed"].get("planning_pareto")
    twin_sim = snapshot["computed"].get("twin_simulation")
    twin_soc = snapshot["computed"].get("twin_soc")
    twin_id = snapshot["computed"].get("twin_identification")
    pred_fc = snapshot["computed"].get("predictive_forecast")
    pred_anom = snapshot["computed"].get("predictive_anomaly")
    pred_cf = snapshot["computed"].get("predictive_counterfactual")
    pred_dec = snapshot["computed"].get("predictive_decision")
    sp_pf = snapshot["computed"].get("spatial_powerflow")
    sp_hc = snapshot["computed"].get("spatial_hosting")
    fl_res = snapshot["computed"].get("future_lab")

    slides: list[dict[str, Any]] = [
        {
            "index": 1,
            "kind": "title",
            "title": f"ZENNO · {p['name']}",
            "subtitle": f"{PRESENTATION_STYLES[style]['subtitle']} · {TAGLINE}",
            "bullets": [
                f"Site: {p['site_name']} ({p['location']})",
                f"Engineer: {p['researcher']} · Edition: {p['edition']}",
                f"Prepared: {snapshot['generated_utc'][:10]} UTC",
            ],
            "chart_key": None,
        },
        {
            "index": 2,
            "kind": "content",
            "title": "Project Introduction & Problem Statement",
            "bullets": [
                snapshot["narrative"]["executive_summary"],
                f"Engineering Objective: {snapshot['narrative']['engineering_objectives']}",
                "Core challenge: Balancing grid constraints, peak demand, battery conversion losses, wear cost, and forecast uncertainty.",
            ],
            "chart_key": None,
        },
        {
            "index": 3,
            "kind": "content",
            "title": "ZENNO System Architecture & Methodology",
            "bullets": [
                "AC-metered constant-power energy ledger (negative P = charge, positive P = discharge).",
                "SOH scales available storage energy; EFC normalizes internal discharge to nominal rating.",
                "HiGHS MILP dispatch (S2/S3), causal rolling MPC (S3-A), finite-scenario S4 robust MILP, and cell-disjoint ML.",
            ],
            "chart_key": None,
        },
        {
            "index": 4,
            "kind": "content",
            "title": "Input Datasets & Site Configuration",
            "bullets": [
                f"Registered datasets: {len(snapshot['datasets'])} ({', '.join(d['name'] for d in snapshot['datasets'][:3]) or 'Pending upload'})",
                f"Battery rating: {(p.get('battery_config') or {}).get('nominal_energy_kwh', '—')} kWh · SOH {round(100 * float((p.get('battery_config') or {}).get('soh', 0.8)), 1)}%",
                f"Grid caps: Import {(p.get('grid_config') or {}).get('max_import_kw') or 'Unrestricted'} kW / Export {(p.get('grid_config') or {}).get('max_export_kw') if (p.get('grid_config') or {}).get('max_export_kw') is not None else 'Unrestricted'} kW",
            ],
            "chart_key": None,
        },
        {
            "index": 5,
            "kind": "content",
            "title": "Mathematical Models",
            "bullets": [f"{e['name']}: {e['formula']}" for e in snapshot["equations"][:4]],
            "chart_key": None,
        },
    ]

    if sim:
        sched_map = {q["key"]: q for q in sim.get("scheduled_summary") or []}
        slides.append({
            "index": len(slides) + 1,
            "kind": "chart",
            "title": "Site Energy Simulation & AC Ledger Results",
            "bullets": [
                f"Feasibility: {'Feasible' if sim['feasible'] else 'Infeasible Diagnostic'}",
                f"Grid Import: {sched_map['grid_import']['value']:,.2f} kWh · Peak: {sched_map['grid_peak']['value']:,.2f} kW",
                f"Solar Curtailed: {sched_map['curtailed_solar']['value']:,.2f} kWh · Residual: {sched_map['balance_residual']['value']:.2e} kWh",
            ],
            "chart_key": "power_flow",
        })

    if disp:
        curr = disp.get("currency", "INR")
        unit = disp.get("unit", "inr")
        rows = []
        for s_name, payload in (disp.get("strategies") or {}).items():
            c = payload.get("costs") or {}
            rows.append([s_name, money(c.get(f"bill_{unit}"), curr), money(c.get(f"wear_{unit}"), curr), money(c.get(f"net_{unit}"), curr)])
        slides.append({
            "index": len(slides) + 1,
            "kind": "chart",
            "title": f"Economic Strategy Comparison ({curr})",
            "bullets": [
                disp["explanation"]["what_happened"],
                f"Scope: {disp['tariff_scope']}",
            ],
            "table": [["Strategy", "Bill", "Wear", "Net Benefit"], *rows],
            "chart_key": "strategy_comparison",
        })

    if plan_size or plan_cfg or plan_par:
        bullets = []
        table_rows = None
        if plan_size:
            bullets.append(
                f"Battery Sizing ({plan_size.get('sizing_status')}): {plan_size.get('nominal_energy_kwh')} kWh nominal · "
                f"{plan_size.get('usable_energy_kwh')} kWh usable · {plan_size.get('discharge_power_kw')} kW AC."
            )
        if plan_cfg:
            curr_p = plan_cfg.get("currency", "INR")
            bullets.append(plan_cfg.get("battery_economic_verdict") or f"Recommended by NPV: {plan_cfg.get('recommended_by_npv')}.")
            table_rows = [["Config", "CAPEX", "NPV", "LCOS"]] + [
                [
                    c["configuration"],
                    money((c.get("lifecycle") or {}).get("capex"), curr_p, compact=True),
                    money((c.get("lifecycle") or {}).get("npv"), curr_p, compact=True),
                    str((c.get("lifecycle") or {}).get("lcos_per_kwh") or "N/A"),
                ]
                for c in (plan_cfg.get("configurations") or []) if c.get("feasible")
            ]
        if plan_par:
            bullets.append(f"Capacity Pareto Frontier: {plan_par.get('pareto_count')} nondominated options across {plan_par.get('candidate_count')} candidates.")
        slides.append({
            "index": len(slides) + 1,
            "kind": "chart" if plan_cfg else "content",
            "title": "Energy Planning, Sizing & Lifecycle Economics",
            "bullets": bullets,
            **({"table": table_rows} if table_rows else {}),
            "chart_key": "planning_configs" if plan_cfg else None,
        })

    if rob or adp:
        bullets = []
        if adp:
            bullets.append(adp["explanation"]["what_happened"])
        if rob:
            bullets.append(rob["explanation"]["what_happened"])
        slides.append({
            "index": len(slides) + 1,
            "kind": "chart" if rob else "content",
            "title": "Adaptive & Robust Decision Intelligence",
            "bullets": bullets,
            "chart_key": "risk_frontier" if rob else None,
        })

    if ml or deg:
        bullets = []
        if ml:
            sel = ml["selected_model"]
            tm = ml["test_metrics"][sel]
            bullets.append(f"Selected cell ML predictor: {sel} (MAE {tm['mae_pp']:.4f} pp, RMSE {tm['rmse_pp']:.4f} pp).")
            bullets.append(ml["dispatch_qualification"])
        if deg:
            bullets.append(f"Pack fade projection: {deg['initial_soh_pct']:.2f}% → {deg['projected_soh_pct']:.4f}% SOH ({money(deg['wear_cost_inr'], 'INR')} proxy).")
        slides.append({
            "index": len(slides) + 1,
            "kind": "chart" if ml else "content",
            "title": "Battery Health & ML Intelligence",
            "bullets": bullets,
            "chart_key": "ml_forecast" if ml else ("degradation" if deg else None),
        })

    if twin_sim or twin_soc or twin_id:
        bullets = []
        if twin_sim:
            sm = twin_sim.get("summary") or {}
            bullets.append(f"Electro-Thermal {twin_sim.get('model_type')} Simulation: V={sm.get('min_voltage_v')}–{sm.get('max_voltage_v')} V, Peak T={sm.get('peak_temperature_c')} °C.")
        if twin_soc:
            ekf = (twin_soc.get("estimators") or {}).get("Extended Kalman Filter (EKF)", {})
            ukf = (twin_soc.get("estimators") or {}).get("Unscented Kalman Filter (UKF)", {})
            ekf_rmse = (ekf.get("soc_metrics") or {}).get("rmse_pp")
            ukf_rmse = (ukf.get("soc_metrics") or {}).get("rmse_pp")
            if ekf_rmse is not None:
                bullets.append(f"Causal SOC Recovery: EKF RMSE {ekf_rmse:.2f} pp vs UKF {ukf_rmse:.2f} pp (PSD-stable covariance).")
            else:
                bullets.append(f"Causal EKF V-RMSE {ekf.get('voltage_rmse_mv')} mV (simulation/uploaded telemetry).")
        if twin_id:
            ip = twin_id.get("identified_params") or {}
            bullets.append(f"Bounded Parameter ID: R0={ip.get('r0_ohm')} Ω, R1={ip.get('r1_ohm')} Ω, C1={ip.get('c1_farad')} F (Holdout RMSE {twin_id.get('holdout_metrics', {}).get('rmse_mv')} mV).")
        slides.append({
            "index": len(slides) + 1,
            "kind": "chart" if (twin_soc or twin_sim) else "content",
            "title": "Battery Digital Twin & Causal SOC Estimation",
            "bullets": bullets,
            "chart_key": "digital_twin" if (twin_soc or twin_sim) else None,
        })

    if pred_fc or pred_dec or pred_anom or pred_cf:
        bullets = []
        if pred_fc:
            bullets.append(f"Forecast ({pred_fc.get('target')}, {pred_fc.get('horizon_hours')}h): {pred_fc.get('selected_model_name')} RMSE {pred_fc.get('selected_rmse')} · AI Trust: {(pred_fc.get('trust') or {}).get('trust_state')}.")
        if pred_dec:
            bullets.append(pred_dec.get("paradox_note"))
        if pred_anom:
            bullets.append(f"Battery Anomaly Screening: {(pred_anom.get('summary') or {}).get('total_flagged_steps')} unusual observations (not physical fault diagnosis).")
        if pred_cf:
            bullets.append(f"Counterfactual Studio: {sum(1 for s in pred_cf.get('scenarios', []) if s.get('feasible'))}/{len(pred_cf.get('scenarios', []))} feasible alternatives evaluated.")
        slides.append({
            "index": len(slides) + 1,
            "kind": "content",
            "title": "Predictive Intelligence & Decision Impact",
            "bullets": bullets,
            "chart_key": None,
        })

    if sp_pf or sp_hc or fl_res:
        bullets = []
        if sp_pf:
            sm = sp_pf.get("summary") or {}
            bullets.append(f"Power Flow ({sp_pf.get('method')}): V=[{sm.get('min_v_pu')}, {sm.get('max_v_pu')}] pu · Max branch {sm.get('max_branch_loading_pct')}% · Losses {sm.get('total_loss_kw')} kW.")
        if sp_hc:
            bullets.append(f"Hosting Capacity ({sp_hc.get('resource_type')}): +{sp_hc.get('max_hosted_kw')} kW ({sp_hc.get('limiting_factor')}).")
        if fl_res:
            phys = fl_res.get("physics_verification") or {}
            bullets.append(f"Physics Verification Engine: {phys.get('overall_status')} ({phys.get('passed_count')}/{len(phys.get('checks', []))} checks passed).")
        slides.append({
            "index": len(slides) + 1,
            "kind": "content",
            "title": "Spatial Grid, Power Flow & Physics Verification",
            "bullets": bullets,
            "chart_key": None,
        })

    ts_net = snapshot["computed"].get("timeseries_network")
    nc_disp = snapshot["computed"].get("network_constrained")
    if ts_net or nc_disp:
        rb = []
        if ts_net:
            rb.append(f"Sequential AC Power Flow: {ts_net.get('converged_steps')}/{ts_net.get('steps')} steps converged · Min V {ts_net.get('worst_min_v_pu')} pu · Losses {ts_net.get('total_network_losses_kwh')} kWh.")
        if nc_disp:
            rb.append(f"Network-Constrained MILP+AC Verification: {nc_disp.get('status')}.")
        slides.append({
            "index": len(slides) + 1,
            "kind": "content",
            "title": "Enterprise Network & Scientific Validation",
            "bullets": rb,
            "chart_key": None,
        })

    slides.append({
        "index": len(slides) + 1,
        "kind": "content",
        "title": "Scientific Limitations & Conclusions",
        "bullets": [
            *snapshot["limitations"][:3],
            f"Conclusion: {snapshot['narrative']['conclusion']}",
        ],
        "chart_key": None,
    })
    return slides


def export_presentation_pptx(snapshot: dict[str, Any], style: str = "Technical Engineering") -> bytes:
    """Section 27: Editable PowerPoint (.pptx) generated from authentic project results and charts."""
    theme = PRESENTATION_STYLES.get(style, PRESENTATION_STYLES["Technical Engineering"])
    slides_data = build_presentation_slides(snapshot, style)
    sim = snapshot["computed"].get("simulation")
    disp = snapshot["computed"].get("dispatch")
    deg = snapshot["computed"].get("degradation")
    rob = snapshot["computed"].get("robust")
    ml = snapshot["computed"].get("ml_health")
    plan_cfg = snapshot["computed"].get("planning_configs")
    twin_vis = snapshot["computed"].get("twin_soc") or snapshot["computed"].get("twin_simulation")

    chart_bytes_map = {
        "power_flow": charts_render.render_power_flow_png(sim) if sim else None,
        "strategy_comparison": charts_render.render_strategy_comparison_png(disp) if disp else None,
        "risk_frontier": charts_render.render_risk_frontier_png(rob) if rob else None,
        "ml_forecast": charts_render.render_ml_forecast_png(ml) if ml else None,
        "degradation": charts_render.render_degradation_png(deg) if deg else None,
        "planning_configs": charts_render.render_planning_configs_png(plan_cfg) if plan_cfg else None,
        "digital_twin": charts_render.render_digital_twin_png(twin_vis) if twin_vis else None,
    }

    prs = Presentation()
    prs.slide_width = PptxInches(13.333)
    prs.slide_height = PptxInches(7.5)
    blank_layout = prs.slide_layouts[6]

    for s_info in slides_data:
        slide = prs.slides.add_slide(blank_layout)
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = theme["header_bg"] if s_info["kind"] == "title" else theme["bg"]

        if s_info["kind"] == "title":
            emblem = slide.shapes.add_shape(10, PptxInches(0.8), PptxInches(0.65), PptxInches(0.62), PptxInches(0.62))
            emblem.fill.solid()
            emblem.fill.fore_color.rgb = PptxRGB(8, 127, 91)
            emblem.line.color.rgb = PptxRGB(65, 230, 174)
            ef = emblem.text_frame.paragraphs[0]
            ef.text = "Z"
            ef.font.size = PptxPt(20)
            ef.font.bold = True
            ef.font.color.rgb = PptxRGB(255, 255, 255)

            bar = slide.shapes.add_shape(1, PptxInches(1.6), PptxInches(0.95), PptxInches(1.8), PptxInches(0.08))
            bar.fill.solid()
            bar.fill.fore_color.rgb = theme["accent"]
            bar.line.fill.background()

            tbox = slide.shapes.add_textbox(PptxInches(0.8), PptxInches(1.5), PptxInches(11.5), PptxInches(1.4))
            tf = tbox.text_frame
            tf.word_wrap = True
            p0 = tf.paragraphs[0]
            p0.text = s_info["title"]
            p0.font.size = PptxPt(38)
            p0.font.bold = True
            p0.font.color.rgb = PptxRGB(255, 255, 255)

            p1 = tf.add_paragraph()
            p1.text = s_info["subtitle"]
            p1.font.size = PptxPt(18)
            p1.font.color.rgb = theme["accent"] if theme["accent"] != PptxRGB(8, 127, 91) else PptxRGB(65, 230, 174)

            bbox = slide.shapes.add_textbox(PptxInches(0.8), PptxInches(3.4), PptxInches(11.2), PptxInches(2.5))
            btf = bbox.text_frame
            btf.word_wrap = True
            for i, b in enumerate(s_info["bullets"]):
                para = btf.paragraphs[0] if i == 0 else btf.add_paragraph()
                para.text = f"• {b}"
                para.font.size = PptxPt(16)
                para.font.color.rgb = PptxRGB(226, 232, 240)
            continue

        # Top header band for content/chart slides
        hdr = slide.shapes.add_shape(1, PptxInches(0), PptxInches(0), PptxInches(13.333), PptxInches(1.05))
        hdr.fill.solid()
        hdr.fill.fore_color.rgb = theme["header_bg"]
        hdr.line.fill.background()

        tbox = slide.shapes.add_textbox(PptxInches(0.65), PptxInches(0.22), PptxInches(10.5), PptxInches(0.65))
        tp = tbox.text_frame.paragraphs[0]
        tp.text = s_info["title"]
        tp.font.size = PptxPt(24)
        tp.font.bold = True
        tp.font.color.rgb = PptxRGB(255, 255, 255)

        badge = slide.shapes.add_textbox(PptxInches(10.8), PptxInches(0.32), PptxInches(2.1), PptxInches(0.4))
        bp = badge.text_frame.paragraphs[0]
        bp.text = f"ZENNO {ZENNO_VERSION} · {s_info['index']}/{len(slides_data)}"
        bp.font.size = PptxPt(11)
        bp.font.color.rgb = PptxRGB(65, 230, 174)

        chart_png = chart_bytes_map.get(s_info.get("chart_key") or "")
        text_width = PptxInches(5.3) if chart_png else PptxInches(11.8)
        bbox = slide.shapes.add_textbox(PptxInches(0.65), PptxInches(1.35), text_width, PptxInches(3.2 if s_info.get("table") else 5.5))
        btf = bbox.text_frame
        btf.word_wrap = True
        for i, b in enumerate(s_info["bullets"]):
            para = btf.paragraphs[0] if i == 0 else btf.add_paragraph()
            para.text = f"• {b}"
            para.font.size = PptxPt(14 if chart_png else 16)
            para.font.color.rgb = theme["text"]
            para.space_after = PptxPt(8)

        if s_info.get("table"):
            t_rows = s_info["table"]
            tbl_shape = slide.shapes.add_table(len(t_rows), len(t_rows[0]), PptxInches(0.65), PptxInches(3.9), PptxInches(5.3), PptxInches(2.8))
            tbl = tbl_shape.table
            for r_i, row in enumerate(t_rows):
                for c_i, val in enumerate(row):
                    cell = tbl.cell(r_i, c_i)
                    cell.text = str(val)
                    for para in cell.text_frame.paragraphs:
                        para.font.size = PptxPt(10)
                        para.font.bold = r_i == 0

        if chart_png:
            slide.shapes.add_picture(BytesIO(chart_png), PptxInches(6.2), PptxInches(1.35), width=PptxInches(6.5))

    out = BytesIO()
    prs.save(out)
    return out.getvalue()


def export_ai_ready_research(
    *,
    project: dict[str, Any],
    datasets: list[dict[str, Any]],
    analyses: list[dict[str, Any]],
    sections: list[str],
    fmt: str = "json",
) -> tuple[bytes, str, str]:
    """Section 28: Structured AI-ready research export with zero authentication secrets."""
    allowed = set(sections)
    latest = _latest_by_type(analyses)
    bundle: dict[str, Any] = {
        "schema": "zenno.ai_research_pack/1",
        "exported_utc": datetime.now(timezone.utc).isoformat(),
        "privacy_notice": "Generated locally by ZENNO. Auth tokens, credentials, and private emails are omitted. Never auto-transmitted.",
        "platform": {"name": PRODUCT_NAME, "version": ZENNO_VERSION, "engine_baseline": ENGINE_BASELINE_VERSION},
    }
    if "metadata" in allowed:
        bundle["project_metadata"] = {
            k: project.get(k)
            for k in ("id", "name", "objective", "site_name", "location", "researcher", "edition", "analysis_type", "data_source")
        }
    if "inputs" in allowed:
        bundle["system_inputs"] = {
            "battery_config": project.get("battery_config"),
            "grid_config": project.get("grid_config"),
            "tariff_config": project.get("tariff_config"),
            "datasets": [
                {k: d[k] for k in ("id", "name", "dataset_kind", "filename", "row_count", "interval_minutes", "start_utc", "end_utc", "provenance", "sha256")}
                for d in datasets
            ],
        }
    if "results" in allowed:
        bundle["calculated_results"] = {
            k: {
                "title": v["title"],
                "feasible": v["feasible"],
                "status": v["status"],
                "explanation": v["result"].get("explanation"),
                "metrics": (
                    v["result"].get("scheduled_summary")
                    or v["result"].get("robust_summary")
                    or v["result"].get("test_metrics")
                    or v["result"].get("configurations")
                    or v["result"].get("pareto_frontier")
                    or v["result"].get("scenarios")
                    or v["result"].get("estimators")
                    or v["result"].get("identified_params")
                    or v["result"].get("summary")
                    or v["result"].get("strategies")
                    or v["result"].get("nominal_energy_kwh")
                ),
            }
            for k, v in latest.items()
        }
    if "limitations" in allowed:
        bundle["equations"] = [{"name": n, "formula": f} for n, f in ZENNO_EQUATIONS]
        bundle["assumptions"] = list(ASSUMPTIONS)
        bundle["limitations"] = [PROTOTYPE_NOTICE, "Research findings apply only to tested datasets, tariff scope, and cell protocols."]
        bundle["reproducibility"] = {
            "tests_command": "python -m unittest discover -s tests -v",
            "audit_command": "python -m examples.scientific_audit",
        }

    slug = re.sub(r"[^a-z0-9_-]+", "-", project["name"].lower()).strip("-")[:32] or "project"
    if fmt == "markdown":
        lines = [
            f"# ZENNO AI-Ready Research Export: {project['name']}",
            f"- **Platform:** {PRODUCT_NAME} v{ZENNO_VERSION} (Engine {ENGINE_BASELINE_VERSION})",
            f"- **Exported:** {bundle['exported_utc']}",
            f"- **Privacy:** {bundle['privacy_notice']}",
            "",
        ]
        if "metadata" in bundle or "project_metadata" in bundle:
            lines.append("## Project Metadata")
            for k, v in bundle.get("project_metadata", {}).items():
                lines.append(f"- **{k}:** {v}")
            lines.append("")
        if "system_inputs" in bundle:
            lines.append("## System Inputs & Datasets")
            for d in bundle["system_inputs"].get("datasets", []):
                lines.append(
                    f"- Dataset `{d['name']}` ({d['id']}): {d['row_count']} rows @ {d['interval_minutes']} min "
                    f"[{d['start_utc']} -> {d['end_utc']}], SHA-256 `{d['sha256'][:12]}...`, provenance: {d['provenance']}"
                )
            lines.append("")
        if "calculated_results" in bundle:
            lines.append("## Calculated Results, Verification & Explanations")
            for a_type, info in bundle["calculated_results"].items():
                lines.append(f"### {a_type.upper()} — {info['title']} (feasible={info['feasible']})")
                metrics_obj = info.get("metrics")
                if isinstance(metrics_obj, list):
                    for m in metrics_obj[:12]:
                        if isinstance(m, dict) and "label" in m:
                            lines.append(f"- **{m['label']}:** {m.get('value')} {m.get('unit', '')}")
                elif isinstance(metrics_obj, dict):
                    for mk, mv in list(metrics_obj.items())[:10]:
                        lines.append(f"- **{mk}:** {mv}")
                exp = info.get("explanation") or {}
                for ek, ev in exp.items():
                    lines.append(f"- **{ek.replace('_', ' ').title()}:** {ev}")
                lines.append("")
        if "limitations" in bundle:
            lines.append("## Equations, Limitations & Reproducibility")
            for eq in bundle["equations"]:
                lines.append(f"- **{eq['name']}:** `{eq['formula']}`")
            for lim in bundle["limitations"]:
                lines.append(f"- {lim}")
        return "\n".join(lines).encode("utf-8"), f"zenno-{slug}-ai-research.md", "text/markdown"
    return json.dumps(bundle, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8"), f"zenno-{slug}-ai-research.json", "application/json"
