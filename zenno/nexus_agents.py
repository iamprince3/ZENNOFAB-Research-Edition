"""ZENNO 7.0 Intelligence Core: Multi-Agent Orchestrator, 8 Specialized Agents,
Constrained NL-to-Virtual-World, Visual Workflow Builder, Copilot & Project Memory.

Every agent runs deterministic verified local tools over strict user/project boundaries.
Zero arbitrary code execution, zero external unapproved sharing, zero physical control.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
from time import perf_counter
from typing import Any, Callable, Optional

from bess.battery import BatterySpec
from bess.experiment import stored_energy_at_soc
from bess.powerflow import COMPONENT_REGISTRY, default_spatial_world, json_clone, solve_ac_powerflow, validate_spatial_network, verify_system_physics
from bess.profiles import EnergyProfiles
from bess.simulation import simulate
from bess.synthetic import synthetic_day

from . import db, editions, engine, knowledge, llm_adapter, reports

EVIDENCE_STATES = (
    "Verified computation",
    "Supported interpretation",
    "Limited evidence",
    "Hypothetical scenario",
    "Missing data",
    "Model incompatibility",
    "Verification failed",
    "Not evaluated",
)

UNSAFE_OR_OUT_OF_SCOPE_PATTERNS = (
    re.compile(r"\b(scada|trip\s+breaker|switchgear\s+command|relay\s+actuat|physical\s+inverter\s+control|live\s+hardware)\b", re.I),
    re.compile(r"\b(rm\s+-rf|powershell|cmd\.exe|subprocess|bash\s+-c|os\.system|drop\s+table)\b", re.I),
    re.compile(r"\b(nuclear\s+reactor|geoengineering|weather\s+weapon|aircraft\s+autopilot|stock\s+trading)\b", re.I),
)

ENGINEERING_MODEL_REGISTRY: dict[str, dict[str, Any]] = {
    "bess.simulation": {
        "id": "bess.simulation",
        "title": "AC Energy Balance Simulation Ledger",
        "domain": "Site & Storage",
        "min_points": 1,
        "required_dataset_kind": "site_energy",
        "edition_cap": "site_simulation",
        "assumptions": ["Interval-average constant AC power", "Fixed directional efficiency", "Saturated grid import/export limits"],
        "limitations": ["No sub-interval excursions or transient protection"],
    },
    "bess.planning": {
        "id": "bess.planning",
        "title": "3-Tier Sizing, Solar+BESS INR DCF & Capacity Pareto",
        "domain": "Energy Planning",
        "min_points": 24,
        "required_dataset_kind": "site_energy",
        "edition_cap": "planning_sizing",
        "assumptions": ["1..50 yr discounted cash flow in INR", "Replacement proxy excludes double counting"],
        "limitations": ["Static tariff escalation assumption; requires >= 24 hourly/quarter-hour points for annualization"],
    },
    "bess.dispatch": {
        "id": "bess.dispatch",
        "title": "HiGHS MILP Dispatch (S1/S2/S3) & Linear Q10 Aging",
        "domain": "Optimization",
        "min_points": 4,
        "required_dataset_kind": "site_energy",
        "edition_cap": "economic_dispatch",
        "assumptions": ["Matched start/end SOC required for fair bill savings comparison"],
        "limitations": ["Perfect foresight over window for S2/S3 MILP benchmarks"],
    },
    "bess.predictive": {
        "id": "bess.predictive",
        "title": "Causal Walk-Forward Forecasting, Conformal PI & AI Trust",
        "domain": "Predictive Intelligence",
        "min_points": 12,
        "required_dataset_kind": "site_energy",
        "edition_cap": "predictive_forecasting",
        "assumptions": ["Strictly causal lag/Fourier features (zero future leakage)", "Exchangeable holdout residuals for conformal bands"],
        "limitations": ["Refuses long horizons (>24h/168h) without sufficient chronological history"],
    },
    "bess.digital_twin": {
        "id": "bess.digital_twin",
        "title": "Electro-Thermal Rint/1RC/2RC ECM + Causal EKF/UKF SOC",
        "domain": "Battery Digital Twin",
        "min_points": 10,
        "required_dataset_kind": "battery_telemetry_vit",
        "edition_cap": "digital_twin_sim",
        "assumptions": ["Lumped core/surface thermal capacitance", "Single cell/module voltage scaling"],
        "limitations": ["Simulation-verified unless dynamic lab (t, V, I, T) waveform uploaded"],
    },
    "bess.powerflow": {
        "id": "bess.powerflow",
        "title": "AC Polar Newton-Raphson, DC Approx & HiGHS DC OPF",
        "domain": "Spatial Smart Grid",
        "min_points": 1,
        "required_dataset_kind": "spatial_world",
        "edition_cap": "spatial_powerflow",
        "assumptions": ["Balanced positive-sequence pu model (S_base=1.0 MVA)", "Single slack reference bus"],
        "limitations": ["Steady-state nodal only; DC approx omits reactive power and I^2R losses"],
    },
}

NEXUS_AGENTS: tuple[dict[str, Any], ...] = (
    {
        "id": "zenno_architect",
        "code": "AGENT 01",
        "name": "ZENNO Architect",
        "role": "System Objectives, Virtual Component & Network Topology Proposer",
        "capabilities": ["parse_objective", "nl_to_virtual_world", "missing_info_detection"],
        "read_only": True,
        "hardware_control_allowed": False,
        "external_sharing_allowed": False,
        "requires_approval_to_apply": True,
    },
    {
        "id": "zenno_scientist",
        "code": "AGENT 02",
        "name": "ZENNO Scientist",
        "role": "Model Selection, Input Requirements & Applicability Evaluator",
        "capabilities": ["select_compatible_models", "validate_dataset_fit", "disclose_assumptions"],
        "read_only": True,
        "hardware_control_allowed": False,
        "external_sharing_allowed": False,
        "requires_approval_to_apply": False,
    },
    {
        "id": "zenno_optimizer",
        "code": "AGENT 03",
        "name": "ZENNO Optimizer",
        "role": "Sizing, Solar+BESS Lifecycle INR DCF & Dispatch Optimization",
        "capabilities": ["run_sizing", "run_configs", "run_dispatch", "run_powerflow"],
        "read_only": True,
        "hardware_control_allowed": False,
        "external_sharing_allowed": False,
        "requires_approval_to_apply": True,
    },
    {
        "id": "zenno_predictor",
        "code": "AGENT 04",
        "name": "ZENNO Predictor",
        "role": "Causal Forecasting, Conformal Intervals & Shift Screening",
        "capabilities": ["run_forecast_lab", "check_history_guard", "screen_trust"],
        "read_only": True,
        "hardware_control_allowed": False,
        "external_sharing_allowed": False,
        "requires_approval_to_apply": True,
    },
    {
        "id": "zenno_auditor",
        "code": "AGENT 05",
        "name": "ZENNO Auditor",
        "role": "Independent Conservation, SOC, Unit & Constraint Verifier (Can Reject)",
        "capabilities": ["independent_ledger_recheck", "verify_system_physics", "reject_invalid_claims"],
        "read_only": True,
        "hardware_control_allowed": False,
        "external_sharing_allowed": False,
        "requires_approval_to_apply": False,
    },
    {
        "id": "zenno_researcher",
        "code": "AGENT 06",
        "name": "ZENNO Researcher",
        "role": "Local Knowledge FTS5 Search, Equations & Provenance Organizer",
        "capabilities": ["search_indexed_docs", "sanitize_untrusted_text", "retrieve_citations"],
        "read_only": True,
        "hardware_control_allowed": False,
        "external_sharing_allowed": False,
        "requires_approval_to_apply": False,
    },
    {
        "id": "zenno_analyst",
        "code": "AGENT 07",
        "name": "ZENNO Analyst",
        "role": "Result Comparison, Financial Trade-Offs & Uncertainty Synthesis",
        "capabilities": ["compare_alternatives", "summarize_verified_numbers", "list_uncertainties"],
        "read_only": True,
        "hardware_control_allowed": False,
        "external_sharing_allowed": False,
        "requires_approval_to_apply": False,
    },
    {
        "id": "zenno_report",
        "code": "AGENT 08",
        "name": "ZENNO Report",
        "role": "Reproducible Snapshot Assembly & Deliverables Coordinator",
        "capabilities": ["compile_report_snapshot", "reproducibility_summary"],
        "read_only": True,
        "hardware_control_allowed": False,
        "external_sharing_allowed": False,
        "requires_approval_to_apply": True,
    },
)

WORKFLOW_NODE_SPECS: dict[str, dict[str, Any]] = {
    "dataset_input": {"label": "Dataset Input", "stage": 1, "in_ports": [], "out_ports": ["raw_data"], "edition_cap": "project_management"},
    "data_validation": {"label": "Data Validation", "stage": 2, "in_ports": ["raw_data"], "out_ports": ["validated_data"], "edition_cap": "site_simulation"},
    "energy_planning": {"label": "Energy Planning (INR)", "stage": 3, "in_ports": ["validated_data"], "out_ports": ["planning_out", "scenario_out"], "edition_cap": "planning_configs"},
    "battery_sizing": {"label": "Battery Sizing", "stage": 3, "in_ports": ["validated_data"], "out_ports": ["planning_out"], "edition_cap": "planning_sizing"},
    "battery_digital_model": {"label": "Battery Digital Model", "stage": 3, "in_ports": ["validated_data"], "out_ports": ["twin_out"], "edition_cap": "digital_twin_sim"},
    "forecasting": {"label": "Causal Forecasting", "stage": 3, "in_ports": ["validated_data"], "out_ports": ["forecast_out"], "edition_cap": "predictive_forecasting"},
    "optimization": {"label": "HiGHS Optimization", "stage": 4, "in_ports": ["validated_data", "forecast_out", "planning_out"], "out_ports": ["dispatch_out", "scenario_out"], "edition_cap": "economic_dispatch"},
    "power_flow": {"label": "AC Power Flow", "stage": 4, "in_ports": ["validated_data", "dispatch_out", "planning_out"], "out_ports": ["powerflow_out"], "edition_cap": "spatial_powerflow"},
    "scenario_comparison": {"label": "Scenario Comparison", "stage": 5, "in_ports": ["planning_out", "dispatch_out", "scenario_out", "forecast_out", "powerflow_out"], "out_ports": ["comparison_out"], "edition_cap": "economic_comparison"},
    "physics_verification": {"label": "Physics Verification", "stage": 6, "in_ports": ["dispatch_out", "twin_out", "powerflow_out", "comparison_out", "planning_out"], "out_ports": ["verified_out"], "edition_cap": "physics_verify"},
    "report_generation": {"label": "Report Generation", "stage": 7, "in_ports": ["verified_out", "comparison_out", "planning_out", "forecast_out"], "out_ports": [], "edition_cap": "quick_report"},
}


_EXECUTION_CACHE: dict[str, dict[str, Any]] = {}


def parse_engineering_objective(objective: str) -> dict[str, Any]:
    """Deterministic objective & intent parser rejecting unsafe/out-of-scope requests cleanly."""
    san = knowledge.sanitize_untrusted_text(objective, max_len=1000)
    text = san["sanitized_text"]
    low = text.lower()
    if san["injection_detected"]:
        return {
            "supported": False,
            "intent": "security_blocked",
            "reason": "Blocked instruction-like / script pattern inside objective text.",
            "sanitized_objective": text,
            "requested_components": [],
            "extracted_numbers": {},
            "agents_selected": ["zenno_auditor"],
        }
    for pat in UNSAFE_OR_OUT_OF_SCOPE_PATTERNS:
        m = pat.search(text)
        if m:
            return {
                "supported": False,
                "intent": "unsupported",
                "reason": f"Unsupported or prohibited domain '{m.group(0)}'. ZENNO is software simulation/decision-support only with zero physical equipment control.",
                "sanitized_objective": text,
                "requested_components": [],
                "extracted_numbers": {},
                "agents_selected": ["zenno_scientist", "zenno_auditor"],
            }

    comp_hits: list[str] = []
    if re.search(r"\b(solar|pv|photovoltaic)\b", low):
        comp_hits.append("solar_pv")
    if re.search(r"\b(wind|turbine)\b", low):
        comp_hits.append("wind_turbine")
    if re.search(r"\b(battery|bess|storage|lfp|nmc)\b", low):
        comp_hits.append("battery_container")
    if re.search(r"\b(ev|charger|charging|fleet|v2g)\b", low):
        comp_hits.append("ev_station")
    if re.search(r"\b(factory|industrial|plant)\b", low):
        comp_hits.append("industrial_factory")
    elif re.search(r"\b(building|commercial|campus|office)\b", low):
        comp_hits.append("commercial_building")
    if re.search(r"\b(grid|feeder|utility|substation|microgrid)\b", low):
        comp_hits.append("utility_grid")

    # Extract explicit numeric hints cleanly
    kw_match = re.findall(r"(\d+(?:\.\d+)?)\s*kw\b", low)
    kwh_match = re.findall(r"(\d+(?:\.\d+)?)\s*kwh\b", low)

    wants_sizing = bool(re.search(r"\b(size|sizing|lifecycle|dcf|npv|cost|minimize|config|compare|solar\+bess|factory|industrial)\b", low))
    wants_dispatch = bool(re.search(r"\b(dispatch|milp|arbitrage|schedule|tariff|peak\s+shav)\b", low))
    wants_forecast = bool(re.search(r"\b(forecast|predict|future|conformal|uncertainty|load\s+trend)\b", low))
    wants_spatial = bool(re.search(r"\b(spatial|3d|power\s*flow|voltage|hosting|resilience|n-1|network|ev|vpp|island)\b", low))
    wants_twin = bool(re.search(r"\b(digital\s*twin|ecm|ekf|ukf|thermal|soc\s+estim|telemetry)\b", low))
    wants_report = bool(re.search(r"\b(report|summary|export|presentation|document)\b", low))

    if not any([wants_sizing, wants_dispatch, wants_forecast, wants_spatial, wants_twin, wants_report, comp_hits]):
        return {
            "supported": False,
            "intent": "unsupported",
            "reason": "Objective does not match supported electrical engineering, BESS, forecasting, digital twin, or grid domains.",
            "sanitized_objective": text,
            "requested_components": [],
            "extracted_numbers": {},
            "agents_selected": ["zenno_scientist"],
        }

    if (wants_sizing and (wants_spatial or wants_forecast)) or "complete" in low or "full" in low:
        intent = "full_engineering_study"
    elif wants_spatial and not wants_sizing and not wants_forecast:
        intent = "spatial_microgrid_powerflow"
    elif wants_forecast:
        intent = "forecast_and_uncertainty"
    elif wants_twin:
        intent = "digital_twin_diagnostics"
    elif wants_dispatch:
        intent = "dispatch_optimization"
    else:
        intent = "sizing_and_economics"

    agents_seq = ["zenno_architect", "zenno_scientist"]
    if wants_sizing or wants_dispatch or wants_spatial or intent == "sizing_and_economics":
        agents_seq.append("zenno_optimizer")
    if wants_forecast or intent == "full_engineering_study":
        agents_seq.append("zenno_predictor")
    agents_seq.extend(["zenno_auditor", "zenno_researcher", "zenno_analyst"])
    if wants_report or intent in ("sizing_and_economics", "full_engineering_study"):
        agents_seq.append("zenno_report")

    return {
        "supported": True,
        "intent": intent,
        "sanitized_objective": text,
        "requested_components": comp_hits or ["utility_grid", "solar_pv", "battery_container", "industrial_factory"],
        "extracted_numbers": {
            "kw_mentions": [float(x) for x in kw_match[:4]],
            "kwh_mentions": [float(x) for x in kwh_match[:4]],
        },
        "agents_selected": agents_seq,
        "missing_questions": (
            []
            if (kw_match or kwh_match)
            else ["No explicit component kW/kWh ratings supplied in prompt; active project settings or catalog defaults shown before run."]
        ),
    }


def nl_to_virtual_world(description: str, *, project: Optional[dict] = None) -> dict[str, Any]:
    """Constrained translation of natural language text into an editable Spatial World proposal."""
    san = knowledge.sanitize_untrusted_text(description, max_len=1000)
    text = san["sanitized_text"]
    low = text.lower()
    if san["injection_detected"]:
        raise ValueError("Rejected potentially malicious instruction pattern in virtual world description.")
    for pat in UNSAFE_OR_OUT_OF_SCOPE_PATTERNS:
        m = pat.search(text)
        if m:
            raise ValueError(f"Unsupported component/domain '{m.group(0)}'. Only registered energy system components can be placed.")

    # Reject completely nonsensical hardware claims explicitly
    rejected_terms: list[str] = []
    for bad in ("nuclear", "submarine", "hyperloop", "spaceship", "fusion"):
        if re.search(rf"\b{bad}\b", low):
            rejected_terms.append(bad)

    detected_types: list[str] = ["utility_grid", "bus_hv", "transformer", "bus_lv"]
    if re.search(r"\b(solar|pv|photovoltaic)\b", low):
        detected_types.append("solar_pv")
    if re.search(r"\b(wind|turbine)\b", low):
        detected_types.append("wind_turbine")
    if re.search(r"\b(battery|bess|storage|lfp)\b", low):
        detected_types.append("battery_container")
    if re.search(r"\b(ev|charger|charging|fleet)\b", low):
        detected_types.append("ev_station")
    if re.search(r"\b(factory|industrial|plant)\b", low):
        detected_types.append("industrial_factory")
    elif re.search(r"\b(commercial|building|office|campus)\b", low):
        detected_types.append("commercial_building")
    elif len(detected_types) > 4:
        # Ensure at least one modeled demand bus if user requested generation/storage
        detected_types.append("industrial_factory")

    if len(detected_types) <= 4:
        raise ValueError("No supported energy system components identified (try mentioning solar, battery/BESS, wind, factory/building load, or EV charging).")

    # Extract explicit numeric hints carefully without fabricating unsupported components
    pv_kw_m = re.search(r"(\d+(?:\.\d+)?)\s*kw\s*(?:solar|pv)", low) or re.search(r"(?:solar|pv)[^\d]{0,16}(\d+(?:\.\d+)?)\s*kw", low)
    bess_kwh_m = re.search(r"(\d+(?:\.\d+)?)\s*kwh", low)
    bess_kw_m = re.search(r"(?:battery|bess|storage)[^\d]{0,16}(\d+(?:\.\d+)?)\s*kw", low)
    load_kw_m = re.search(r"(?:factory|load|plant|building)[^\d]{0,16}(\d+(?:\.\d+)?)\s*kw", low)

    bat_cfg = (project or {}).get("battery_config") or {}
    nodes: list[dict[str, Any]] = [
        {"id": "grid-1", "type": "utility_grid", "name": "11kV Utility Feeder", "position": [-7.0, 0.0, -5.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": dict(COMPONENT_REGISTRY["utility_grid"]["defaults"])},
        {"id": "bus-hv", "type": "bus", "name": "HV Bus 11kV", "position": [-3.5, 0.0, -5.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": dict(COMPONENT_REGISTRY["bus"]["defaults"]) | {"kv": 11.0}},
        {"id": "tx-1", "type": "transformer", "name": "Main Step-Down Transformer", "position": [0.0, 0.0, -5.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": dict(COMPONENT_REGISTRY["transformer"]["defaults"])},
        {"id": "bus-lv", "type": "bus", "name": "Main LV Bus 415V", "position": [0.0, 0.0, 0.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": dict(COMPONENT_REGISTRY["bus"]["defaults"])},
    ]
    edges: list[dict[str, Any]] = [
        {"id": "e1", "from": "grid-1", "to": "bus-hv", "r_pu": 0.004, "x_pu": 0.012, "rating_kva": 500.0, "in_service": True},
        {"id": "e2", "from": "bus-hv", "to": "tx-1", "r_pu": 0.006, "x_pu": 0.025, "rating_kva": 315.0, "in_service": True},
        {"id": "e3", "from": "tx-1", "to": "bus-lv", "r_pu": 0.008, "x_pu": 0.032, "rating_kva": 315.0, "in_service": True},
    ]
    assumptions: list[str] = []

    def _add_asset(ctype: str, nid: str, name: str, pos: list[float], custom_params: dict[str, Any], edge_id: str, rating_kva: float):
        spec = COMPONENT_REGISTRY[ctype]
        params = dict(spec["defaults"]) | custom_params
        nodes.append({"id": nid, "type": ctype, "name": name, "position": pos, "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": params})
        edges.append({"id": edge_id, "from": nid if spec["role"] in ("generator", "storage") else "bus-lv", "to": "bus-lv" if spec["role"] in ("generator", "storage") else nid, "r_pu": 0.01, "x_pu": 0.02, "rating_kva": rating_kva, "in_service": True})

    if "solar_pv" in detected_types:
        pkw = float(pv_kw_m.group(1)) if pv_kw_m else float(COMPONENT_REGISTRY["solar_pv"]["defaults"]["rated_kw"])
        if not pv_kw_m:
            assumptions.append(f"Solar PV rated_kw defaulted to catalog {pkw} kW (editable before save).")
        _add_asset("solar_pv", "pv-1", "Proposed Solar PV Array", [-5.0, 0.0, 4.0], {"rated_kw": pkw}, "e4", max(150.0, pkw * 1.25))

    if "wind_turbine" in detected_types:
        assumptions.append("Wind turbine rated_kw defaulted to catalog 80.0 kW.")
        _add_asset("wind_turbine", "wind-1", "Proposed Wind Turbine", [-8.0, 0.0, 1.5], {}, "e5", 120.0)

    if "battery_container" in detected_types:
        bkwh = float(bess_kwh_m.group(1)) if bess_kwh_m else float(bat_cfg.get("nominal_energy_kwh") or COMPONENT_REGISTRY["battery_container"]["defaults"]["nominal_kwh"])
        bkw = float(bess_kw_m.group(1)) if bess_kw_m else float(bat_cfg.get("max_discharge_kw") or COMPONENT_REGISTRY["battery_container"]["defaults"]["rated_kw"])
        if not bess_kwh_m:
            assumptions.append(f"BESS capacity defaulted to {bkwh} kWh / {bkw} kW from project/catalog.")
        _add_asset("battery_container", "bess-1", "Proposed LFP BESS Pack", [0.0, 0.0, 5.0], {"nominal_kwh": bkwh, "rated_kw": bkw}, "e6", max(120.0, bkw * 1.5))

    if "industrial_factory" in detected_types:
        lkw = float(load_kw_m.group(1)) if load_kw_m else float(COMPONENT_REGISTRY["industrial_factory"]["defaults"]["load_kw"])
        if not load_kw_m:
            assumptions.append(f"Industrial factory load defaulted to catalog {lkw} kW.")
        _add_asset("industrial_factory", "load-1", "Industrial Facility Load", [5.5, 0.0, -1.0], {"load_kw": lkw}, "e7", max(150.0, lkw * 1.4))
    elif "commercial_building" in detected_types:
        lkw = float(load_kw_m.group(1)) if load_kw_m else float(COMPONENT_REGISTRY["commercial_building"]["defaults"]["load_kw"])
        _add_asset("commercial_building", "load-1", "Commercial Building Load", [5.5, 0.0, -1.0], {"load_kw": lkw}, "e7", max(120.0, lkw * 1.4))

    if "ev_station" in detected_types:
        assumptions.append("EV Fleet Chargers defaulted to 8 x 22 kW catalog schema.")
        _add_asset("ev_station", "ev-1", "Proposed EV Charging Hub", [5.5, 0.0, 4.5], {}, "e8", 200.0)

    topo = validate_spatial_network(nodes, edges)
    world_proposal = {
        "name": f"Proposed Site: {(project or {}).get('name', 'NL Microgrid')[:28]}",
        "nodes": nodes,
        "edges": edges,
        "weather": {"irradiance_w_m2": 820.0, "wind_ms": 6.5, "ambient_temp_c": 28.0, "cloud_cover_pct": 15.0},
    }
    return {
        "status": "proposal_ready",
        "requires_user_approval": True,
        "source_description": text,
        "registry_grounded": True,
        "rejected_unsupported_terms": rejected_terms,
        "assumptions": assumptions,
        "topology_validation": topo,
        "component_inventory": [{"id": n["id"], "type": n["type"], "name": n["name"], "params": n["params"]} for n in nodes],
        "world_proposal": world_proposal,
    }


def validate_workflow_graph(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate workflow node schemas, connection direction, and DAG acyclicity."""
    if not nodes:
        return {"valid": False, "errors": ["Workflow must contain at least one node."], "order": []}
    if len(nodes) > 25:
        return {"valid": False, "errors": ["Workflow exceeds 25-node local safety limit."], "order": []}

    node_map: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for n in nodes:
        nid = str(n.get("id", "")).strip()
        ntype = str(n.get("type", "")).strip()
        if not nid or ntype not in WORKFLOW_NODE_SPECS:
            errors.append(f"Unsupported or unnamed workflow node '{nid}' (type='{ntype}').")
            continue
        if nid in node_map:
            errors.append(f"Duplicate workflow node ID '{nid}'.")
            continue
        node_map[nid] = {"id": nid, "type": ntype, "label": n.get("label") or WORKFLOW_NODE_SPECS[ntype]["label"], "config": n.get("config") or {}}

    adj: dict[str, list[str]] = {nid: [] for nid in node_map}
    indeg: dict[str, int] = {nid: 0 for nid in node_map}
    for e in edges:
        src = str(e.get("from", "")).strip()
        dst = str(e.get("to", "")).strip()
        if src not in node_map or dst not in node_map:
            errors.append(f"Edge references unknown node: {src} -> {dst}.")
            continue
        if src == dst:
            errors.append(f"Self-loop disallowed on node '{src}'.")
            continue
        src_spec = WORKFLOW_NODE_SPECS[node_map[src]["type"]]
        dst_spec = WORKFLOW_NODE_SPECS[node_map[dst]["type"]]
        if not set(src_spec["out_ports"]).intersection(set(dst_spec["in_ports"])):
            errors.append(f"Incompatible schema ports: '{src_spec['label']}' ({src_spec['out_ports']}) cannot feed '{dst_spec['label']}' ({dst_spec['in_ports']}).")
            continue
        adj[src].append(dst)
        indeg[dst] += 1

    # Kahn topological sort -> catches cycles immediately
    queue = [nid for nid, d in indeg.items() if d == 0]
    order: list[str] = []
    while queue:
        cur = queue.pop(0)
        order.append(cur)
        for nxt in adj[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    if len(order) != len(node_map):
        errors.append("Cycle detected in workflow graph; engineering workflows must be acyclic DAGs.")

    return {"valid": len(errors) == 0, "errors": errors, "order": order}


def default_workflow_template() -> dict[str, Any]:
    return {
        "name": "Standard Audited Energy Engineering DAG",
        "description": "Dataset Intake -> Validation -> Energy Planning -> HiGHS Optimization -> Physics Verification -> Report",
        "nodes": [
            {"id": "n1", "type": "dataset_input", "label": "Dataset Input"},
            {"id": "n2", "type": "data_validation", "label": "Data Validation"},
            {"id": "n3", "type": "energy_planning", "label": "Energy Planning (INR)"},
            {"id": "n4", "type": "optimization", "label": "HiGHS Optimization"},
            {"id": "n5", "type": "physics_verification", "label": "Physics Verification"},
            {"id": "n6", "type": "report_generation", "label": "Report Generation"},
        ],
        "edges": [
            {"id": "we1", "from": "n1", "to": "n2"},
            {"id": "we2", "from": "n2", "to": "n3"},
            {"id": "we3", "from": "n2", "to": "n4"},
            {"id": "we4", "from": "n3", "to": "n5"},
            {"id": "we5", "from": "n4", "to": "n5"},
            {"id": "we6", "from": "n5", "to": "n6"},
        ],
    }


def _make_synthetic_dataset_dict() -> dict[str, Any]:
    prof, sched = synthetic_day(60)
    return {
        "id": "synthetic-nexus-benchmark",
        "name": "Synthetic 24h Benchmark Day",
        "dataset_kind": "site_energy",
        "interval_minutes": 60,
        "provenance": "SYNTHETIC ONLY",
        "start_utc": prof.timestamps[0].isoformat(),
        "end_utc": (prof.timestamps[-1] + prof.interval).isoformat(),
        "payload": {
            "interval_minutes": 60,
            "timestamps_utc": [t.isoformat() for t in prof.timestamps],
            "load_kw": list(prof.load_kw),
            "solar_kw": list(prof.solar_kw),
            "battery_power_kw": list(sched),
        },
    }


def _independent_audit_replay(project: dict, dataset: dict, sim_res: dict) -> dict[str, Any]:
    """ZENNO Auditor independent re-computation directly via bess.simulation.simulate."""
    profiles, sched = engine.profiles_from_dataset(dataset, horizon=len(sim_res.get("scheduled_intervals") or []) or None)
    bat, init_soc = engine.battery_from_dict(project.get("battery_config"), default_enabled=False)
    e0 = stored_energy_at_soc(bat, init_soc) if (bat is not None and init_soc is not None) else None
    gl = engine.grid_from_dict(project.get("grid_config"))
    direct = simulate(profiles, grid_limits=gl, battery=bat, initial_energy_kwh=e0, battery_power_kw=sched)
    service_imp = next(
        (float(q["value"]) for q in (sim_res.get("scheduled_summary") or []) if q.get("key") in ("grid_import", "grid_import_kwh")),
        0.0,
    )
    service_res = next(
        (abs(float(q["value"])) for q in (sim_res.get("scheduled_summary") or []) if q.get("key") == "balance_residual"),
        0.0,
    )
    direct_imp = float(direct.totals.grid_import_kwh)
    parity_diff = abs(direct_imp - service_imp)
    passed = bool(parity_diff <= 1e-6 and service_res <= 1e-6 and direct.feasible == bool(sim_res.get("feasible")))
    return {
        "passed": passed,
        "direct_grid_import_kwh": round(direct_imp, 6),
        "agent_grid_import_kwh": round(service_imp, 6),
        "parity_diff_kwh": round(parity_diff, 12),
        "balance_residual_kwh": service_res,
        "independent_engine": "bess.simulation.simulate",
    }


def execute_workflow_graph(
    *,
    user_id: str,
    project: dict,
    dataset: Optional[dict],
    world: Optional[dict],
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    approved_by_user: bool,
    allow_synthetic: bool = True,
    max_runtime_s: float = 20.0,
) -> dict[str, Any]:
    """Validate and execute a visual workflow DAG deterministically over real ZENNO solvers."""
    if not approved_by_user:
        raise PermissionError("Explicit user approval is required before executing a workflow pipeline.")
    t0 = perf_counter()
    val = validate_workflow_graph(nodes, edges)
    if not val["valid"]:
        raise ValueError(f"Workflow graph invalid: {'; '.join(val['errors'])}")

    edition = project["edition"]
    node_map = {n["id"]: n for n in nodes}
    use_ds = dataset if (dataset and dataset.get("dataset_kind") == "site_energy") else (_make_synthetic_dataset_dict() if allow_synthetic else None)
    active_world = world or default_spatial_world()

    outputs: dict[str, Any] = {}
    step_logs: list[dict[str, Any]] = []
    sim_res = None
    twin_res = None
    pf_res = None

    for nid in val["order"]:
        if perf_counter() - t0 > max_runtime_s:
            step_logs.append({"node_id": nid, "type": node_map[nid]["type"], "status": "cancelled_budget", "detail": f"Exceeded max_runtime_s={max_runtime_s}."})
            break
        n = node_map[nid]
        ntype = n["type"]
        req_cap = WORKFLOW_NODE_SPECS[ntype]["edition_cap"]
        if not editions.has_capability(edition, req_cap):
            step_logs.append({"node_id": nid, "type": ntype, "status": "blocked_edition", "detail": f"Capability '{req_cap}' requires higher edition than {edition}."})
            outputs[nid] = {"blocked": True, "reason": f"Requires '{req_cap}' capability."}
            continue

        if ntype == "dataset_input":
            if use_ds is None:
                step_logs.append({"node_id": nid, "type": ntype, "status": "missing_data", "detail": "No compatible site_energy dataset and synthetic fallback disabled."})
                return {"status": "missing_data", "evidence_state": "Missing data", "step_logs": step_logs, "outputs": outputs}
            outputs[nid] = {"dataset_id": use_ds["id"], "name": use_ds["name"], "provenance": use_ds["provenance"], "rows": len((use_ds.get("payload") or {}).get("load_kw") or [])}
            step_logs.append({"node_id": nid, "type": ntype, "status": "completed", "detail": f"Loaded {use_ds['name']} ({use_ds['provenance']})."})
        elif ntype == "data_validation":
            sim_res, sim_ok, _ = engine.run_site_simulation_service(project, use_ds)
            outputs[nid] = {"feasible": sim_ok, "intervals": len(sim_res.get("scheduled_intervals") or [])}
            step_logs.append({"node_id": nid, "type": ntype, "status": "completed", "detail": f"AC Ledger valid={sim_ok} across {outputs[nid]['intervals']} intervals."})
        elif ntype == "energy_planning":
            cfg_res, cfg_ok, _ = engine.run_planning_configs_service(project, use_ds, {})
            outputs[nid] = {"recommended": cfg_res.get("recommended_key"), "configurations": cfg_res.get("configurations")}
            step_logs.append({"node_id": nid, "type": ntype, "status": "completed" if cfg_ok else "warning", "detail": f"Compared {len(cfg_res.get('configurations') or [])} architectures."})
        elif ntype == "battery_sizing":
            sz_res, sz_ok, _ = engine.run_planning_sizing_service(project, use_ds, {"peak_demand_target_kw": 55.0, "backup_hours": 2.0})
            outputs[nid] = {"nominal_energy_kwh": sz_res.get("nominal_energy_kwh"), "status": sz_res.get("sizing_status")}
            step_logs.append({"node_id": nid, "type": ntype, "status": "completed" if sz_ok else "warning", "detail": f"Recommended {sz_res.get('nominal_energy_kwh')} kWh."})
        elif ntype == "battery_digital_model":
            twin_res, twin_ok, _ = engine.run_twin_simulation_service(project, None, {"duration_s": 300, "dt_s": 5.0})
            outputs[nid] = {"peak_temp_c": twin_res["summary"]["peak_temperature_c"], "thermal_residual_kj": twin_res["summary"]["thermal_balance_residual_kj"]}
            step_logs.append({"node_id": nid, "type": ntype, "status": "completed" if twin_ok else "failed", "detail": f"ECM peak {outputs[nid]['peak_temp_c']} C."})
        elif ntype == "forecasting":
            if len((use_ds.get("payload") or {}).get("load_kw") or []) < 12:
                outputs[nid] = {"skipped": True, "reason": "Requires >= 12 historical points."}
                step_logs.append({"node_id": nid, "type": ntype, "status": "skipped_guard", "detail": "History < 12 points; zero fabrication."})
            else:
                fc_res, fc_ok, _ = engine.run_predictive_forecast_service(project, use_ds, {"target": "load_kw", "horizon_hours": 12})
                outputs[nid] = {"selected_model": fc_res.get("selected_model_name"), "rmse": fc_res.get("selected_rmse"), "trust": (fc_res.get("trust") or {}).get("trust_state")}
                step_logs.append({"node_id": nid, "type": ntype, "status": "completed" if fc_ok else "warning", "detail": f"{outputs[nid]['selected_model']} RMSE={outputs[nid]['rmse']}."})
        elif ntype == "optimization":
            dp_res, dp_ok, _ = engine.run_economic_dispatch_service(project, use_ds, {"horizon": min(24, len((use_ds.get("payload") or {}).get("load_kw") or [])), "include_degradation": False})
            outputs[nid] = {"strategies": dp_res.get("comparison_table")}
            step_logs.append({"node_id": nid, "type": ntype, "status": "completed" if dp_ok else "warning", "detail": f"Executed S1/S2/S3 HiGHS optimization."})
        elif ntype == "power_flow":
            pf_res, pf_ok, _ = engine.run_spatial_powerflow_service(active_world, method="ac_newton")
            outputs[nid] = {"summary": pf_res.get("summary"), "converged": pf_ok}
            step_logs.append({"node_id": nid, "type": ntype, "status": "completed" if pf_ok else "failed", "detail": f"AC PF converged={pf_ok}, min V={pf_res['summary'].get('min_v_pu')} pu."})
        elif ntype == "scenario_comparison":
            outputs[nid] = {"nodes_compared": [k for k in outputs if k != nid]}
            step_logs.append({"node_id": nid, "type": ntype, "status": "completed", "detail": f"Aggregated {len(outputs[nid]['nodes_compared'])} scenario outputs."})
        elif ntype == "physics_verification":
            if sim_res is None:
                sim_res, _, _ = engine.run_site_simulation_service(project, use_ds)
            pv = verify_system_physics(simulation_res=sim_res, twin_res=twin_res, powerflow_res=pf_res)
            audit = _independent_audit_replay(project, use_ds, sim_res)
            outputs[nid] = {"physics": pv, "independent_audit": audit}
            st = "completed" if (pv["overall_status"] != "Failed" and audit["passed"]) else "failed"
            step_logs.append({"node_id": nid, "type": ntype, "status": st, "detail": f"Physics {pv['overall_status']} | Parity diff={audit['parity_diff_kwh']} kWh."})
        elif ntype == "report_generation":
            snap = reports.build_report_snapshot(
                project=project,
                datasets=[use_ds] if use_ds and "sha256" in use_ds else [],
                analyses=[],
                mode="quick",
                style="Technical Engineering",
                narrative={"executive_summary": f"Workflow DAG executed {len(step_logs)} validated nodes ({use_ds['provenance']})."},
            )
            outputs[nid] = {"snapshot_title": (snap.get("project") or {}).get("name") or project["name"], "provenance": use_ds["provenance"]}
            step_logs.append({"node_id": nid, "type": ntype, "status": "completed", "detail": "Compiled reproducible workflow report snapshot."})

    runtime_ms = round((perf_counter() - t0) * 1000.0, 2)
    any_fail = any(s["status"] == "failed" for s in step_logs)
    evidence_state = "Verification failed" if any_fail else ("Hypothetical scenario" if use_ds["provenance"] == "SYNTHETIC ONLY" else "Verified computation")
    return {
        "status": "completed_with_failures" if any_fail else "completed",
        "evidence_state": evidence_state,
        "dataset_provenance": use_ds["provenance"] if use_ds else "NONE",
        "step_logs": step_logs,
        "outputs": outputs,
        "runtime_ms": runtime_ms,
    }


def orchestrate_engineering_objective(
    *,
    user_id: str,
    project: dict,
    objective: str,
    datasets: list[dict],
    world: Optional[dict],
    approved_by_user: bool = False,
    allow_synthetic_if_missing: bool = False,
    cancel_requested: bool = False,
    max_runtime_s: float = 20.0,
    save_report: bool = False,
    db_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Main ZENNO 7.0 Dependency-Aware Multi-Agent Orchestrator."""
    t0 = perf_counter()
    parsed = parse_engineering_objective(objective)
    edition = project["edition"]
    limited_mode = not editions.has_capability(edition, "multi_agent_orchestration")
    can_agent_limited = editions.has_capability(edition, "agent_limited")

    if not can_agent_limited:
        raise PermissionError(f"Edition {edition} does not permit orchestrated workflows. Upgrade to PRO or higher.")

    run_id = db.new_id("agrun")
    now = db.utc_now_iso()

    # Handle immediate rejection of unsafe or unsupported requests
    if not parsed["supported"]:
        out_rejected = {
            "run_id": run_id,
            "status": "rejected",
            "evidence_state": "Model incompatibility",
            "objective": parsed["sanitized_objective"],
            "parsed": parsed,
            "steps": [{"agent": "zenno_scientist", "status": "rejected", "detail": parsed["reason"]}],
            "explanation": {
                "what_calculated": "Zero solver execution — objective rejected cleanly by ZENNO Intent & Safety Gate.",
                "why_model_selected": "Intent parser & scope validator blocked unsupported or unsafe target.",
                "inputs_used": {"objective": parsed["sanitized_objective"]},
                "assumptions_required": [],
                "limitations": [parsed["reason"]],
                "constraints_passed": [],
                "constraints_failed": [parsed["reason"]],
                "alternatives_evaluated": [],
                "uncertainties": [],
            },
            "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
        }
        _persist_agent_run(user_id, project["id"], out_rejected, False, max_runtime_s, db_path)
        return out_rejected

    if cancel_requested:
        out_cancel = {
            "run_id": run_id,
            "status": "cancelled",
            "evidence_state": "Not evaluated",
            "objective": parsed["sanitized_objective"],
            "parsed": parsed,
            "steps": [{"agent": "orchestrator", "status": "cancelled", "detail": "Cancelled before solver execution by user flag."}],
            "explanation": _empty_explanation("Execution cancelled cleanly before tool invocation.", ["Cancelled by user request."]),
            "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
        }
        _persist_agent_run(user_id, project["id"], out_cancel, approved_by_user, max_runtime_s, db_path)
        return out_cancel

    site_ds = next((d for d in datasets if d.get("dataset_kind") == "site_energy"), None)
    # Build Architect proposal strictly using COMPONENT_REGISTRY
    try:
        arch_proposal = nl_to_virtual_world(parsed["sanitized_objective"], project=project)
    except ValueError:
        arch_proposal = {
            "status": "using_existing_world",
            "assumptions": ["Using project spatial world or default microgrid topology."],
            "world_proposal": world or default_spatial_world(),
            "component_inventory": (world or default_spatial_world()).get("nodes") or [],
            "rejected_unsupported_terms": [],
        }

    # Check Missing Data Guard before executing
    if site_ds is None and not allow_synthetic_if_missing:
        out_missing = {
            "run_id": run_id,
            "status": "awaiting_data",
            "evidence_state": "Missing data",
            "objective": parsed["sanitized_objective"],
            "parsed": parsed,
            "proposed_system": arch_proposal,
            "steps": [
                {"agent": "zenno_architect", "status": "completed", "detail": f"Proposed {len(arch_proposal['component_inventory'])} registered components."},
                {"agent": "zenno_scientist", "status": "blocked_missing_data", "detail": "No site_energy dataset uploaded; zero silent data fabrication."},
            ],
            "explanation": _empty_explanation(
                "Prepared virtual system proposal; halted before computation because real site_energy dataset is absent.",
                ["Upload a CSV/XLSX site_energy profile in Data Center, or explicitly re-run with synthetic benchmark consent (allow_synthetic_if_missing=true)."],
            ),
            "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
        }
        _persist_agent_run(user_id, project["id"], out_missing, approved_by_user, max_runtime_s, db_path)
        return out_missing

    # Approval checkpoint: return structured editable workflow & assumptions before running models
    if not approved_by_user:
        out_pending = {
            "run_id": run_id,
            "status": "awaiting_approval",
            "evidence_state": "Not evaluated",
            "objective": parsed["sanitized_objective"],
            "parsed": parsed,
            "proposed_system": arch_proposal,
            "assumptions": arch_proposal.get("assumptions") or [],
            "steps": [
                {"agent": a, "status": "queued", "detail": f"Queued under edition {edition} ({'Limited PRO' if limited_mode else 'Full Nexus'})."}
                for a in parsed["agents_selected"]
            ],
            "explanation": _empty_explanation(
                "Execution plan prepared cleanly; awaiting explicit user approval before running solvers.",
                ["Explicit approval required per Governance Policy."],
            ),
            "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
        }
        _persist_agent_run(user_id, project["id"], out_pending, False, max_runtime_s, db_path)
        return out_pending

    # Deterministic Cache Key across objective + dataset sha + project battery + edition
    cache_key = hashlib.sha256(
        json.dumps(
            {
                "obj": parsed["sanitized_objective"],
                "ds": site_ds["sha256"] if site_ds else "synthetic",
                "bat": project.get("battery_config"),
                "ed": edition,
                "syn": allow_synthetic_if_missing,
                "sr": save_report,
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    if cache_key in _EXECUTION_CACHE:
        cached = json_clone(_EXECUTION_CACHE[cache_key])
        cached["run_id"] = run_id
        cached["cache_hit"] = True
        _persist_agent_run(user_id, project["id"], cached, True, max_runtime_s, db_path)
        return cached

    active_ds = site_ds if site_ds is not None else _make_synthetic_dataset_dict()
    if site_ds is not None and "payload" not in active_ds:
        with db.connect(db_path) as conn:
            row = conn.execute("SELECT * FROM datasets WHERE id = ? AND user_id = ?", (site_ds["id"], user_id)).fetchone()
            if row:
                active_ds = db.serialize_dataset(row, include_payload=True)

    active_world = arch_proposal.get("world_proposal") or world or default_spatial_world()
    steps_log: list[dict[str, Any]] = []
    constraints_passed: list[str] = []
    constraints_failed: list[str] = []
    alternatives: list[dict[str, Any]] = []

    # 1. ZENNO Architect
    steps_log.append({"agent": "zenno_architect", "tool": "nl_to_virtual_world", "status": "completed", "detail": f"Assembled {len(active_world['nodes'])} registered components."})

    # 2. ZENNO Scientist
    models_used = ["bess.simulation"]
    if editions.has_capability(edition, "planning_configs"):
        models_used.append("bess.planning")
    if not limited_mode:
        if parsed["intent"] in ("forecast_and_uncertainty", "full_engineering_study") and editions.has_capability(edition, "predictive_forecasting"):
            models_used.append("bess.predictive")
        if editions.has_capability(edition, "spatial_powerflow"):
            models_used.append("bess.powerflow")
    steps_log.append({"agent": "zenno_scientist", "tool": "ENGINEERING_MODEL_REGISTRY", "status": "completed", "detail": f"Selected compatible models: {', '.join(models_used)}."})

    # Budget check
    def _budget_exceeded() -> bool:
        return (perf_counter() - t0) > max_runtime_s

    # 3. AC Simulation Baseline + ZENNO Optimizer (Planning + Configs + Optional PowerFlow)
    sim_res, sim_ok, _ = engine.run_site_simulation_service(project, active_ds)
    sizing_res = None
    configs_res = None
    pf_res = None
    if not _budget_exceeded() and editions.has_capability(edition, "planning_configs"):
        sizing_res, _, _ = engine.run_planning_sizing_service(project, active_ds, {"peak_demand_target_kw": 55.0, "backup_hours": 2.0})
        configs_res, _, _ = engine.run_planning_configs_service(project, active_ds, {})
        alternatives = [
            {
                "key": c.get("configuration"),
                "label": c.get("configuration"),
                "npv_inr": (c.get("lifecycle") or {}).get("npv"),
                "annual_cost_inr": (c.get("lifecycle") or {}).get("annualized_total_system_cost"),
            }
            for c in (configs_res.get("configurations") or [])
        ]
    if not _budget_exceeded() and not limited_mode and editions.has_capability(edition, "spatial_powerflow"):
        pf_res, pf_ok, _ = engine.run_spatial_powerflow_service(active_world, method="ac_newton")
    steps_log.append({"agent": "zenno_optimizer", "tool": "bess.planning + bess.simulation", "status": "completed", "detail": f"Evaluated {len(alternatives)} site configurations; sim feasible={sim_ok}."})

    # 4. ZENNO Predictor
    pred_res = None
    if "bess.predictive" in models_used and not _budget_exceeded():
        n_pts = len((active_ds.get("payload") or {}).get("load_kw") or [])
        if n_pts >= 12:
            pred_res, _, _ = engine.run_predictive_forecast_service(project, active_ds, {"target": "load_kw", "horizon_hours": 12})
            steps_log.append({"agent": "zenno_predictor", "tool": "bess.predictive", "status": "completed", "detail": f"Forecasted 12h via {pred_res.get('selected_model_name')} (RMSE={pred_res.get('selected_rmse')})."})
        else:
            steps_log.append({"agent": "zenno_predictor", "tool": "bess.predictive", "status": "skipped_guard", "detail": f"History length {n_pts} < 12; refused forecast fabrication."})

    # 5. ZENNO Auditor (Independent mathematical check)
    audit = _independent_audit_replay(project, active_ds, sim_res)
    physics = verify_system_physics(simulation_res=sim_res, powerflow_res=pf_res)
    if audit["passed"]:
        constraints_passed.append(f"Independent AC simulation ledger parity verified (diff={audit['parity_diff_kwh']} kWh <= 1e-6).")
    else:
        constraints_failed.append(f"Independent AC ledger check failed (diff={audit['parity_diff_kwh']} kWh).")
    for chk in physics["checks"]:
        if chk["status"] == "Passed":
            constraints_passed.append(f"{chk['module']}: {chk['measured_value']}")
        elif chk["status"] in ("Warning", "Failed"):
            constraints_failed.append(f"{chk['module']} ({chk['status']}): {chk['measured_value']}")
    auditor_rejected = not audit["passed"] or physics["overall_status"] == "Failed"
    steps_log.append({
        "agent": "zenno_auditor",
        "tool": "bess.simulation.simulate + verify_system_physics",
        "status": "rejected" if auditor_rejected else "completed",
        "detail": f"Parity={audit['passed']} (diff={audit['parity_diff_kwh']} kWh) · Physics={physics['overall_status']}",
    })

    # 6. ZENNO Researcher
    kb_res = knowledge.search_knowledge(parsed["sanitized_objective"], limit=3)
    refs = [f"{r['source_file']} :: {r['section_title']}" for r in kb_res["results"]]
    steps_log.append({"agent": "zenno_researcher", "tool": "knowledge.search_knowledge", "status": "completed", "detail": f"Retrieved {len(refs)} verified local documentation sections."})

    # 7. ZENNO Analyst
    best_cfg = (configs_res or {}).get("recommended_by_npv") or (configs_res or {}).get("lowest_annualized_cost_config") or "S1/Simulated Baseline"
    llm_note = llm_adapter.optional_summarize_approved_context(
        user_id,
        {"intent": parsed["intent"], "recommended": best_cfg, "parity": audit["passed"], "provenance": active_ds["provenance"]},
        db_path=db_path,
    )
    analyst_summary = (
        f"Audited {len(alternatives)} modeled alternatives ({best_cfg}). "
        f"Direct AC grid import = {audit['direct_grid_import_kwh']} kWh (parity diff = {audit['parity_diff_kwh']} kWh). "
        f"Data provenance: {active_ds['provenance']}."
    )
    if llm_note:
        analyst_summary += f" Local LLM Note: {llm_note}"
    steps_log.append({"agent": "zenno_analyst", "tool": "verified_result_synthesis", "status": "completed", "detail": analyst_summary})

    # 8. ZENNO Report
    report_snap = reports.build_report_snapshot(
        project=project,
        datasets=[active_ds] if site_ds else [],
        analyses=[],
        mode="quick",
        style="Technical Engineering",
        narrative={"executive_summary": analyst_summary, "conclusion": f"Verified by ZENNO Auditor: {not auditor_rejected}."},
    )
    report_saved_id = None
    if save_report:
        with db.connect(db_path) as conn:
            report_saved_id = db.new_id("rpt")
            conn.execute(
                """
                INSERT INTO reports (id, project_id, user_id, title, mode, style, narrative_json, snapshot_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_saved_id, project["id"], user_id, f"Nexus Agent Report: {parsed['intent']}", "quick",
                    "Technical Engineering", db.dump_json_field(report_snap["narrative"]), db.dump_json_field(report_snap), now,
                ),
            )
    steps_log.append({"agent": "zenno_report", "tool": "zenno.reports.build_report_snapshot", "status": "completed", "detail": f"Snapshot ready (saved_id={report_saved_id or 'preview_only'})."})

    if auditor_rejected:
        ev_state = "Verification failed"
    elif active_ds["provenance"] == "SYNTHETIC ONLY":
        ev_state = "Hypothetical scenario"
    else:
        ev_state = "Verified computation"

    limitations = [
        "ZENNO Nexus is a research & engineering decision-support tool, not a certified industrial control system.",
        f"Dataset provenance: {active_ds['provenance']}.",
    ]
    if limited_mode:
        limitations.append("PRO edition runs limited workflow scope; upgrade to ULTRA PRO / MAX for full Predictive & PowerFlow agent tools.")

    final_out = {
        "run_id": run_id,
        "status": "verification_failed" if auditor_rejected else "completed",
        "evidence_state": ev_state,
        "objective": parsed["sanitized_objective"],
        "parsed": parsed,
        "proposed_system": arch_proposal,
        "steps": steps_log,
        "metrics": {
            "grid_import_kwh": audit["direct_grid_import_kwh"],
            "parity_diff_kwh": audit["parity_diff_kwh"],
            "recommended_energy_kwh": (sizing_res or {}).get("nominal_energy_kwh"),
            "recommended_architecture": best_cfg,
            "ac_pf_min_v_pu": (pf_res or {}).get("summary", {}).get("min_v_pu"),
            "forecast_rmse_kw": (pred_res or {}).get("selected_rmse"),
            "physics_status": physics["overall_status"],
        },
        "independent_audit": audit,
        "physics_verification": physics,
        "references": refs,
        "report_saved_id": report_saved_id,
        "cache_hit": False,
        "explanation": {
            "what_calculated": analyst_summary,
            "why_model_selected": f"Models {', '.join(models_used)} matched edition '{edition}' and dataset '{active_ds['dataset_kind']}'.",
            "inputs_used": {"dataset": active_ds["name"], "provenance": active_ds["provenance"], "battery_config": project.get("battery_config")},
            "assumptions_required": arch_proposal.get("assumptions") or [],
            "limitations": limitations,
            "constraints_passed": constraints_passed,
            "constraints_failed": constraints_failed,
            "alternatives_evaluated": alternatives,
            "uncertainties": (["Synthetic benchmark inputs used; upload site metering before capital decisions."] if active_ds["provenance"] == "SYNTHETIC ONLY" else ["Hourly averaging ignores sub-interval spikes."]),
        },
        "runtime_ms": round((perf_counter() - t0) * 1000.0, 2),
    }
    _EXECUTION_CACHE[cache_key] = json_clone(final_out)
    _persist_agent_run(user_id, project["id"], final_out, True, max_runtime_s, db_path)
    return final_out


def _empty_explanation(what: str, lims: list[str]) -> dict[str, Any]:
    return {
        "what_calculated": what,
        "why_model_selected": "Intent & Governance Gate",
        "inputs_used": {},
        "assumptions_required": [],
        "limitations": lims,
        "constraints_passed": [],
        "constraints_failed": [],
        "alternatives_evaluated": [],
        "uncertainties": [],
    }


def _persist_agent_run(user_id: str, project_id: str, run_out: dict, approved: bool, max_runtime_s: float, db_path: Optional[Path]) -> None:
    now = db.utc_now_iso()
    with db.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO agent_runs (
                id, project_id, user_id, objective, mode, workflow_id, plan_json, steps_json,
                status, evidence_state, cancel_requested, max_runtime_s, approved_by_user,
                result_json, error_text, runtime_ms, created_at, completed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_out["run_id"],
                project_id,
                user_id,
                run_out["objective"][:500],
                "orchestration",
                None,
                db.dump_json_field(run_out.get("parsed") or {}),
                db.dump_json_field(run_out.get("steps") or []),
                run_out["status"],
                run_out["evidence_state"],
                1 if run_out["status"] == "cancelled" else 0,
                max_runtime_s,
                1 if approved else 0,
                db.dump_json_field(run_out),
                None,
                float(run_out.get("runtime_ms", 0.0)),
                now,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO agent_audit_log (
                id, user_id, project_id, agent_id, action, permission_scope,
                approved_by_user, request_json, response_summary, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                db.new_id("agt"),
                user_id,
                project_id,
                "zenno_orchestrator",
                "orchestrate_engineering_objective",
                "project:workflow",
                1 if approved else 0,
                db.dump_json_field({"objective": run_out["objective"][:200]}),
                f"{run_out['status']} | {run_out['evidence_state']}",
                now,
            ),
        )


def run_copilot_assistant(
    *,
    user_id: str,
    project: Optional[dict],
    datasets: list[dict],
    analyses: list[dict],
    message: str,
    db_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Deterministic project-aware Copilot (with optional Local LLM phrasing if enabled)."""
    san = knowledge.sanitize_untrusted_text(message, max_len=800)
    text = san["sanitized_text"]
    if san["injection_detected"]:
        return {
            "mode": "deterministic_offline",
            "evidence_state": "Model incompatibility",
            "reply": "Blocked prompt-injection or executable pattern in Copilot input. Only deterministic engineering queries are supported.",
            "suggestions": ["Ask about battery sizing, AC power flow equations, or propose a virtual microgrid."],
            "citations": [],
            "world_proposal": None,
            "orchestration_preview": None,
        }

    kb = knowledge.search_knowledge(text, limit=3)
    citations = [f"{r['source_file']} :: {r['section_title']}" for r in kb["results"]]
    proj_name = (project or {}).get("name", "No active project")
    ds_count = len(datasets)
    an_count = len(analyses)

    # Check if user asks to create/simulate a virtual system
    world_proposal = None
    orch_preview = None
    if re.search(r"\b(create|build|design|propose)\b", text.lower()) and project is not None:
        try:
            world_proposal = nl_to_virtual_world(text, project=project)
        except ValueError:
            world_proposal = None
        if editions.has_capability(project["edition"], "agent_limited"):
            parsed = parse_engineering_objective(text)
            if parsed["supported"]:
                orch_preview = parsed

    if project is None:
        reply = "Select or create a project in Projects first so Copilot can evaluate datasets, run models, and cite project analyses."
    else:
        latest = analyses[0] if analyses else None
        latest_ds = datasets[0] if datasets else None
        ds_note = ""
        if latest_ds is not None:
            q = latest_ds.get("quality") or {}
            compat = [m for m, info in (q.get("compatible_models") or {}).items() if isinstance(info, dict) and info.get("compatible")]
            ds_note = (
                f" Active dataset '{latest_ds['name']}' v{latest_ds.get('version_num', 1)} "
                f"({latest_ds.get('row_count')} rows @ {latest_ds.get('interval_minutes')} min, tz={latest_ds.get('source_timezone', 'UTC')}; "
                f"compatible models: {', '.join(compat) if compat else 'check quality report'})."
            )
            if q.get("has_unresolved_missing"):
                ds_note += " WARNING: unresolved missing observations detected; resolve missing values before modeling."
        latest_txt = (
            f"Latest analysis: {latest['title']} ({latest['status']}, verification={(latest.get('verification') or {}).get('overall_status', 'NOT_EVALUATED')})."
            if latest
            else "No analyses executed yet in this project."
        )
        kb_snip = kb["results"][0]["snippet"][:220] if kb["results"] else "No matching repository entry."
        reply = (
            f"Deterministic Engineering Copilot · Project '{proj_name}' ({project['edition']}, {ds_count} datasets, {an_count} analyses). "
            f"{ds_note} {latest_txt} Source excerpt ({citations[0] if citations else 'local docs'}): {kb_snip}"
        )
        llm_txt = llm_adapter.optional_summarize_approved_context(
            user_id,
            {"question": text, "project": proj_name, "datasets": ds_count, "analyses": an_count, "fact_reply": reply},
            db_path=db_path,
        )
        if llm_txt:
            reply += f"\n\n[Optional Local LLM Synthesis]: {llm_txt}"

    suggestions = []
    if project and ds_count == 0:
        suggestions.append("Import a site_energy CSV/XLSX dataset in Data Center before finalizing sizing or forecasts.")
    if world_proposal:
        suggestions.append("Preview & Approve the proposed Spatial World topology in Nexus Agents -> NL to World.")
    if project and an_count > 0:
        suggestions.append("Export a reproducible report in Report Studio.")
    if not suggestions:
        suggestions.append("Ask 'How does AC Newton-Raphson differ from DC approx?' or 'Create a solar and BESS factory microgrid'.")

    return {
        "mode": "deterministic_offline",
        "evidence_state": "Supported interpretation" if citations else "Limited evidence",
        "reply": reply,
        "suggestions": suggestions,
        "citations": citations,
        "world_proposal": world_proposal,
        "orchestration_preview": orch_preview,
        "disclaimer": "Deterministic engineering assistant grounded in local repository documentation and project SQLite state.",
    }
