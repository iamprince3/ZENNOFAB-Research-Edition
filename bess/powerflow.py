"""ZENNO 6.0 Spatial Engineering, AC/DC Power Flow, Smart Grid & Physics Verification Engine.

Implemented strictly on NumPy 2.5 + SciPy 1.18 (including HiGHS MILP/LP) to keep
the CPU-first runtime lean and dependency-conflict-free on Python 3.14.

Mathematical conventions:
- Per-unit system on configurable S_base_mva (default 1.0 MVA = 1,000 kVA).
- Positive bus injection P_spec > 0 = net generation into bus; P_spec < 0 = net load.
- Newton-Raphson AC power flow checks |dP, dQ|_inf < 1e-8 pu.
- DC load flow is strictly labeled an angle-only lossless linear approximation
  (V_mag assumed 1.0 pu, R neglected), never claimed AC-feasible without AC check.
- Decorative 3D objects carry simulation_enabled=False and never fabricate outputs.
"""

from __future__ import annotations

from math import cos, pi, sin, sqrt
import time
from typing import Any, Optional, Sequence

import numpy as np
from scipy.optimize import linprog

from bess.battery import BatterySpec
from bess.dispatch import STRATEGIES, Tariff, dispatch, settle
from bess.experiment import stored_energy_at_soc
from bess.grid import GridLimits
from bess.profiles import EnergyProfiles
from bess.scenarios import OperatingScenario
from bess.synthetic import synthetic_day

COMPONENT_REGISTRY: dict[str, dict[str, Any]] = {
    # Generation
    "solar_pv": {
        "id": "solar_pv",
        "category": "Energy Generation",
        "label": "Solar PV Array",
        "simulation_enabled": True,
        "role": "generator",
        "model": "Weather-scaled AC PV injection + AC power flow PQ/PV node",
        "units": {"rated_kw": "kW", "pf": "fraction"},
        "defaults": {"rated_kw": 120.0, "pf": 1.0, "curtailable": True},
        "provenance": "User irradiance/site profile or labeled synthetic clear-sky profile",
    },
    "wind_turbine": {
        "id": "wind_turbine",
        "category": "Energy Generation",
        "label": "Wind Turbine Unit",
        "simulation_enabled": True,
        "role": "generator",
        "model": "Cubic cut-in/rated/cut-out wind curve + bus injection",
        "units": {"rated_kw": "kW", "cut_in_ms": "m/s", "rated_ms": "m/s"},
        "defaults": {"rated_kw": 80.0, "cut_in_ms": 3.0, "rated_ms": 11.5, "cut_out_ms": 25.0},
        "provenance": "Modeled parametric aerodynamic curve",
    },
    "generic_generator": {
        "id": "generic_generator",
        "category": "Energy Generation",
        "label": "Dispatchable Generator",
        "simulation_enabled": True,
        "role": "generator",
        "model": "Bounded active/reactive controllable generator",
        "units": {"rated_kw": "kW", "q_max_kvar": "kVAR"},
        "defaults": {"rated_kw": 100.0, "q_max_kvar": 40.0},
        "provenance": "Nominal nameplate parameter schema",
    },
    # Storage
    "battery_container": {
        "id": "battery_container",
        "category": "Energy Storage",
        "label": "BESS Container",
        "simulation_enabled": True,
        "role": "storage",
        "model": "bess.battery directional AC ledger + bess.digital_twin thermal proxy",
        "units": {"nominal_kwh": "kWh", "rated_kw": "kW", "soh": "fraction", "soc": "fraction"},
        "defaults": {"nominal_kwh": 200.0, "rated_kw": 50.0, "soh": 0.90, "soc": 0.50, "eta": 0.90},
        "provenance": "ZENNO AC Storage Ledger + Electro-Thermal Digital Twin",
    },
    "battery_bank": {
        "id": "battery_bank",
        "category": "Energy Storage",
        "label": "Modular Battery Bank",
        "simulation_enabled": True,
        "role": "storage",
        "model": "bess.battery directional AC ledger",
        "units": {"nominal_kwh": "kWh", "rated_kw": "kW", "soh": "fraction"},
        "defaults": {"nominal_kwh": 100.0, "rated_kw": 25.0, "soh": 0.85, "soc": 0.50, "eta": 0.88},
        "provenance": "ZENNO AC Storage Ledger",
    },
    # Power Network
    "utility_grid": {
        "id": "utility_grid",
        "category": "Power Network",
        "label": "Utility Grid Feeder (Slack)",
        "simulation_enabled": True,
        "role": "slack",
        "model": "Slack / Swing Reference Bus (V=1.00 pu, theta=0.0 deg)",
        "units": {"kv": "kV", "v_set_pu": "pu", "import_cap_kw": "kW"},
        "defaults": {"kv": 11.0, "v_set_pu": 1.0, "import_cap_kw": 500.0, "export_cap_kw": 250.0},
        "provenance": "AC Load Flow Slack Reference",
    },
    "bus": {
        "id": "bus",
        "category": "Power Network",
        "label": "Distribution Electrical Bus",
        "simulation_enabled": True,
        "role": "bus",
        "model": "KCL Nodal Complex Power Balance (P_inj, Q_inj)",
        "units": {"kv": "kV", "v_min_pu": "pu", "v_max_pu": "pu"},
        "defaults": {"kv": 0.415, "v_min_pu": 0.95, "v_max_pu": 1.05},
        "provenance": "AC Nodal Admittance Formulation",
    },
    "transformer": {
        "id": "transformer",
        "category": "Power Network",
        "label": "Step-Down Transformer",
        "simulation_enabled": True,
        "role": "branch",
        "model": "Series impedance (z_pct, r_x_ratio, rating_kva) + off-nominal tap (V_to ≈ V_from / tap_pu)",
        "units": {"rating_kva": "kVA", "z_pct": "%", "r_x_ratio": "ratio", "tap_pu": "pu"},
        "defaults": {"rating_kva": 315.0, "z_pct": 4.5, "r_x_ratio": 0.15, "tap_pu": 1.0},
        "provenance": "Steady-state single-phase per-unit equivalent with off-nominal tap transformer admittance",
    },
    # Consumption
    "industrial_factory": {
        "id": "industrial_factory",
        "category": "Consumption",
        "label": "Industrial Facility Load",
        "simulation_enabled": True,
        "role": "load",
        "model": "Constant PQ demand node with stated power factor",
        "units": {"load_kw": "kW", "pf": "fraction"},
        "defaults": {"load_kw": 90.0, "pf": 0.92},
        "provenance": "Site metering or synthetic industrial benchmark",
    },
    "commercial_building": {
        "id": "commercial_building",
        "category": "Consumption",
        "label": "Commercial Building Load",
        "simulation_enabled": True,
        "role": "load",
        "model": "Constant PQ demand node",
        "units": {"load_kw": "kW", "pf": "fraction"},
        "defaults": {"load_kw": 45.0, "pf": 0.95},
        "provenance": "Site demand profile",
    },
    "ev_station": {
        "id": "ev_station",
        "category": "Consumption",
        "label": "EV Fleet Charging Hub",
        "simulation_enabled": True,
        "role": "ev_load",
        "model": "Synthetic session arrival/departure demand + Smart/V2G profile",
        "units": {"chargers": "count", "charger_kw": "kW", "v2g_enabled": "bool"},
        "defaults": {"chargers": 8, "charger_kw": 22.0, "load_kw": 44.0, "pf": 0.98, "v2g_enabled": False},
        "provenance": "SYNTHETIC_EV_FLEET_ASSUMPTION (no physical EVSE control)",
    },
    # Decorative Environment (explicitly excluded from electrical math!)
    "road": {
        "id": "road",
        "category": "Environment (Decorative)",
        "label": "Site Roadway",
        "simulation_enabled": False,
        "role": "decor",
        "model": "Visual reference only — excluded from electrical solver",
        "units": {},
        "defaults": {},
        "provenance": "Procedural non-electrical geometry",
    },
    "green_space": {
        "id": "green_space",
        "category": "Environment (Decorative)",
        "label": "Green Corridor",
        "simulation_enabled": False,
        "role": "decor",
        "model": "Visual reference only — excluded from electrical solver",
        "units": {},
        "defaults": {},
        "provenance": "Procedural non-electrical geometry",
    },
    "building_decor": {
        "id": "building_decor",
        "category": "Environment (Decorative)",
        "label": "Surrounding Structure (Non-Metered)",
        "simulation_enabled": False,
        "role": "decor",
        "model": "Visual context only — produces zero electrical flow",
        "units": {},
        "defaults": {},
        "provenance": "Procedural non-electrical geometry",
    },
}


def default_spatial_world() -> dict[str, Any]:
    """Return an authentic default 3D microgrid world with explicit logical bus connectivity."""
    nodes = [
        {"id": "grid-1", "type": "utility_grid", "name": "11kV Utility Feeder", "position": [-7.0, 0.0, -5.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": {"kv": 11.0, "v_set_pu": 1.0, "import_cap_kw": 500.0, "export_cap_kw": 250.0}},
        {"id": "bus-hv", "type": "bus", "name": "HV Bus 11kV", "position": [-3.5, 0.0, -5.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": {"kv": 11.0, "v_min_pu": 0.95, "v_max_pu": 1.05}},
        {"id": "tx-1", "type": "transformer", "name": "Main 315 kVA Transformer", "position": [0.0, 0.0, -5.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": {"rating_kva": 315.0, "z_pct": 4.5, "r_x_ratio": 0.15, "tap_pu": 1.0}},
        {"id": "bus-lv", "type": "bus", "name": "Main LV Bus 415V", "position": [0.0, 0.0, 0.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": {"kv": 0.415, "v_min_pu": 0.95, "v_max_pu": 1.05}},
        {"id": "pv-1", "type": "solar_pv", "name": "Rooftop Solar Array", "position": [-5.0, 0.0, 4.0], "rotation": [0.0, 0.3, 0.0], "scale": [1.0, 1.0, 1.0], "params": {"rated_kw": 120.0, "pf": 1.0, "curtailable": True}},
        {"id": "wind-1", "type": "wind_turbine", "name": "Campus Wind Turbine", "position": [-8.0, 0.0, 1.5], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": {"rated_kw": 60.0, "cut_in_ms": 3.0, "rated_ms": 11.5, "cut_out_ms": 25.0}},
        {"id": "bess-1", "type": "battery_container", "name": "LFP BESS Container 1", "position": [0.0, 0.0, 5.0], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": {"nominal_kwh": 200.0, "rated_kw": 50.0, "soh": 0.90, "soc": 0.50, "eta": 0.90}},
        {"id": "load-1", "type": "industrial_factory", "name": "Assembly Plant Load", "position": [5.5, 0.0, -1.0], "rotation": [0.0, -0.2, 0.0], "scale": [1.0, 1.0, 1.0], "params": {"load_kw": 95.0, "pf": 0.92}},
        {"id": "ev-1", "type": "ev_station", "name": "EV Fleet Chargers", "position": [5.5, 0.0, 4.5], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": {"chargers": 8, "charger_kw": 22.0, "load_kw": 44.0, "pf": 0.98, "v2g_enabled": False}},
        {"id": "road-1", "type": "road", "name": "Access Road (Decor)", "position": [0.0, 0.0, -2.5], "rotation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "params": {}},
    ]
    edges = [
        {"id": "e1", "from": "grid-1", "to": "bus-hv", "r_pu": 0.004, "x_pu": 0.012, "rating_kva": 500.0, "in_service": True},
        {"id": "e2", "from": "bus-hv", "to": "tx-1", "r_pu": 0.002, "x_pu": 0.008, "rating_kva": 315.0, "in_service": True},
        {"id": "e3", "from": "tx-1", "to": "bus-lv", "r_pu": 0.007, "x_pu": 0.044, "rating_kva": 315.0, "in_service": True},
        {"id": "e4", "from": "pv-1", "to": "bus-lv", "r_pu": 0.008, "x_pu": 0.010, "rating_kva": 200.0, "in_service": True},
        {"id": "e5", "from": "wind-1", "to": "bus-lv", "r_pu": 0.010, "x_pu": 0.014, "rating_kva": 150.0, "in_service": True},
        {"id": "e6", "from": "bess-1", "to": "bus-lv", "r_pu": 0.005, "x_pu": 0.009, "rating_kva": 150.0, "in_service": True},
        {"id": "e7", "from": "bus-lv", "to": "load-1", "r_pu": 0.011, "x_pu": 0.015, "rating_kva": 200.0, "in_service": True},
        {"id": "e8", "from": "bus-lv", "to": "ev-1", "r_pu": 0.012, "x_pu": 0.016, "rating_kva": 180.0, "in_service": True},
    ]
    return {"nodes": nodes, "edges": edges, "weather": {"irradiance_w_m2": 820.0, "wind_ms": 7.5, "ambient_temp_c": 29.0, "cloud_cover_pct": 15.0}}


def generate_virtual_weather(
    *,
    irradiance_w_m2: float = 820.0,
    wind_ms: float = 7.5,
    ambient_temp_c: float = 29.0,
    cloud_cover_pct: float = 15.0,
    provenance: str = "SYNTHETIC_VIRTUAL_WEATHER",
) -> dict[str, Any]:
    """Compute PV & Wind resource multipliers explicitly from user weather assumptions."""
    irr = max(0.0, min(1400.0, float(irradiance_w_m2)))
    cloud = max(0.0, min(100.0, float(cloud_cover_pct)))
    wnd = max(0.0, min(40.0, float(wind_ms)))
    temp = max(-25.0, min(60.0, float(ambient_temp_c)))

    # PV derating: irradiance / 1000 * cloud factor * thermal derate (-0.38%/K above 25C)
    temp_derate = max(0.65, 1.0 - 0.0038 * (temp - 25.0))
    pv_factor = min(1.15, (irr / 1000.0) * (1.0 - 0.45 * (cloud / 100.0)) * temp_derate)
    # Wind cubic curve between 3 m/s cut-in and 11.5 m/s rated, 25 m/s cut-out
    if wnd < 3.0 or wnd > 25.0:
        wind_factor = 0.0
    elif wnd >= 11.5:
        wind_factor = 1.0
    else:
        wind_factor = ((wnd - 3.0) / (11.5 - 3.0)) ** 3

    return {
        "irradiance_w_m2": round(irr, 1),
        "cloud_cover_pct": round(cloud, 1),
        "wind_ms": round(wnd, 2),
        "ambient_temp_c": round(temp, 1),
        "pv_output_factor": round(float(pv_factor), 4),
        "wind_output_factor": round(float(wind_factor), 4),
        "provenance": provenance,
        "note": "Weather adjustments apply strictly when user runs a simulation; visual lighting never alters math silently.",
    }


def validate_spatial_network(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, Any]:
    """Validate logical connectivity and strict ID uniqueness independently of 3D coordinates."""
    errors: list[str] = []
    warnings: list[str] = []
    node_map: dict[str, dict[str, Any]] = {}
    seen_node_ids: set[str] = set()

    for idx, n in enumerate(nodes):
        nid_raw = n.get("id")
        nid = str(nid_raw).strip() if nid_raw is not None else ""
        if not nid:
            errors.append(f"Node at index {idx} has an empty or missing identifier.")
            continue
        if nid in seen_node_ids:
            errors.append(f"Duplicate electrical/spatial bus ID '{nid}' detected; every node ID must be unique.")
            continue
        seen_node_ids.add(nid)
        node_map[nid] = n
        t = n.get("type", "")
        if t not in COMPONENT_REGISTRY:
            errors.append(f"Unknown component type '{t}' on '{nid}'.")
        elif t == "transformer":
            prm = n.get("params") or {}
            rating_kva = float(prm.get("rating_kva", 315.0))
            z_pct = float(prm.get("z_pct", 4.5))
            r_x = float(prm.get("r_x_ratio", 0.15))
            tap_pu = float(prm.get("tap_pu", 1.0))
            if rating_kva <= 0 or z_pct <= 0 or r_x < 0 or not (0.75 <= tap_pu <= 1.25):
                errors.append(
                    f"Transformer '{nid}' has invalid parameters (rating_kva={rating_kva}, z_pct={z_pct}, r_x_ratio={r_x}, tap_pu={tap_pu})."
                )

    active_nodes = [
        n for n in node_map.values()
        if COMPONENT_REGISTRY.get(n.get("type", ""), {}).get("simulation_enabled", False)
    ]
    decor_nodes = [
        n for n in node_map.values()
        if not COMPONENT_REGISTRY.get(n.get("type", ""), {}).get("simulation_enabled", False)
    ]

    slack_nodes = [n for n in active_nodes if n.get("type") == "utility_grid"]
    if len(slack_nodes) == 0:
        errors.append("Network lacks a Utility Grid Slack/Reference node ('utility_grid').")
    elif len(slack_nodes) > 1:
        warnings.append(f"{len(slack_nodes)} utility_grid nodes defined; primary Slack uses '{slack_nodes[0]['id']}'.")

    adj: dict[str, set[str]] = {n["id"]: set() for n in active_nodes}
    seen_edge_ids: set[str] = set()
    for e_idx, e in enumerate(edges):
        eid = str(e.get("id") or f"edge-{e_idx}").strip()
        if eid in seen_edge_ids:
            errors.append(f"Duplicate branch ID '{eid}' detected; branch identifiers must be unique.")
            continue
        seen_edge_ids.add(eid)
        if not e.get("in_service", True):
            continue
        u, v = e.get("from"), e.get("to")
        if u == v:
            errors.append(f"Self-loop branch '{eid}' on node '{u}' is prohibited.")
            continue
        if u not in node_map or v not in node_map:
            errors.append(f"Edge '{eid}' references missing node '{u}' or '{v}'.")
            continue
        u_en = COMPONENT_REGISTRY.get(node_map[u].get("type", ""), {}).get("simulation_enabled", False)
        v_en = COMPONENT_REGISTRY.get(node_map[v].get("type", ""), {}).get("simulation_enabled", False)
        if not u_en or not v_en:
            errors.append(f"Cannot electrically connect decorative object in edge '{eid}'.")
            continue
        r_pu = float(e.get("r_pu", 0.005))
        x_pu = float(e.get("x_pu", 0.01))
        if r_pu < 0 or x_pu <= 0:
            errors.append(f"Edge '{eid}' has non-physical impedance (r_pu={r_pu}, x_pu={x_pu}).")
        adj[u].add(v)
        adj[v].add(u)

    disconnected: list[str] = []
    reachable: set[str] = set()
    if slack_nodes:
        stack = [slack_nodes[0]["id"]]
        while stack:
            cur = stack.pop()
            if cur in reachable:
                continue
            reachable.add(cur)
            stack.extend(adj.get(cur, set()) - reachable)
        disconnected = [n["id"] for n in active_nodes if n["id"] not in reachable]
        if disconnected:
            warnings.append(f"Disconnected/islanded active node(s) from Slack: {', '.join(disconnected)}.")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "active_count": len(active_nodes),
        "decor_count": len(decor_nodes),
        "disconnected_nodes": disconnected,
        "connected_component_size": len(reachable),
    }


def _compute_bus_injections(
    active_nodes: list[dict[str, Any]],
    weather: dict[str, Any],
    *,
    battery_dispatch_kw: Optional[dict[str, float]] = None,
    ev_override_kw: Optional[dict[str, float]] = None,
    load_multiplier: float = 1.0,
    solar_multiplier: float = 1.0,
) -> tuple[dict[str, float], dict[str, float]]:
    """Convert node parameters + weather multipliers into net P_kw (>0 gen, <0 load) & Q_kvar per node."""
    wx = generate_virtual_weather(**{k: weather[k] for k in ("irradiance_w_m2", "wind_ms", "ambient_temp_c", "cloud_cover_pct") if k in weather})
    p_kw: dict[str, float] = {}
    q_kvar: dict[str, float] = {}

    for n in active_nodes:
        nid = n["id"]
        t = n.get("type", "")
        prm = n.get("params") or {}
        if t == "solar_pv":
            p = float(prm.get("rated_kw", 0.0)) * wx["pv_output_factor"] * solar_multiplier
            pf = max(0.8, min(1.0, float(prm.get("pf", 1.0))))
            q = p * sqrt(max(0.0, 1.0 / (pf * pf) - 1.0)) if pf < 1.0 else 0.0
        elif t == "wind_turbine":
            p = float(prm.get("rated_kw", 0.0)) * wx["wind_output_factor"]
            q = 0.0
        elif t == "generic_generator":
            p = float(prm.get("rated_kw", 0.0)) * 0.5
            q = 0.0
        elif t in ("battery_container", "battery_bank"):
            if battery_dispatch_kw and nid in battery_dispatch_kw:
                p = float(battery_dispatch_kw[nid])
            else:
                p = 0.0  # Idle unless scheduled (positive = discharge into bus, negative = charge)
            q = 0.0
        elif t in ("industrial_factory", "commercial_building", "configurable_load"):
            ld = max(0.0, float(prm.get("load_kw", 0.0)) * load_multiplier)
            pf = max(0.7, min(1.0, float(prm.get("pf", 0.92))))
            p = -ld
            q = -ld * sqrt(max(0.0, 1.0 / (pf * pf) - 1.0))
        elif t == "ev_station":
            ld = float(ev_override_kw[nid]) if (ev_override_kw and nid in ev_override_kw) else float(prm.get("load_kw", 0.0))
            ld *= load_multiplier
            pf = max(0.8, min(1.0, float(prm.get("pf", 0.98))))
            p = -ld
            q = -abs(ld) * sqrt(max(0.0, 1.0 / (pf * pf) - 1.0))
        else:
            p, q = 0.0, 0.0
        p_kw[nid] = p
        q_kvar[nid] = q
    return p_kw, q_kvar


def solve_ac_powerflow(
    world: dict[str, Any],
    *,
    method: str = "ac_newton",
    s_base_mva: float = 1.0,
    tol_pu: float = 1e-8,
    max_iter: int = 30,
    battery_dispatch_kw: Optional[dict[str, float]] = None,
    ev_override_kw: Optional[dict[str, float]] = None,
    load_multiplier: float = 1.0,
    solar_multiplier: float = 1.0,
) -> dict[str, Any]:
    """Solve full AC Newton-Raphson Power Flow or DC Linear Approximation over connected bus topology."""
    t0 = time.perf_counter()
    nodes = world.get("nodes") or []
    edges = world.get("edges") or []
    weather = world.get("weather") or {}

    topo = validate_spatial_network(nodes, edges)
    if not topo["valid"]:
        return {
            "method": method,
            "converged": False,
            "status": f"Topology validation failed: {'; '.join(topo['errors'])}",
            "topology": topo,
            "buses": [],
            "branches": [],
            "summary": {"total_loss_kw": None, "min_v_pu": None, "max_v_pu": None, "max_branch_loading_pct": None, "max_mismatch_pu": None},
            "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    # Restrict electrical solve strictly to the energized Slack connected component
    active_nodes = [
        n for n in nodes
        if COMPONENT_REGISTRY.get(n.get("type", ""), {}).get("simulation_enabled", False)
        and n["id"] not in set(topo["disconnected_nodes"])
    ]
    n_bus = len(active_nodes)
    idx_map = {n["id"]: i for i, n in enumerate(active_nodes)}
    slack_idx = next(i for i, n in enumerate(active_nodes) if n["type"] == "utility_grid")
    non_slack = [i for i in range(n_bus) if i != slack_idx]

    p_inj_kw, q_inj_kvar = _compute_bus_injections(
        active_nodes,
        weather,
        battery_dispatch_kw=battery_dispatch_kw,
        ev_override_kw=ev_override_kw,
        load_multiplier=load_multiplier,
        solar_multiplier=solar_multiplier,
    )
    s_base_kva = float(s_base_mva) * 1000.0
    p_spec = np.array([p_inj_kw[n["id"]] / s_base_kva for n in active_nodes], dtype=float)
    q_spec = np.array([q_inj_kvar[n["id"]] / s_base_kva for n in active_nodes], dtype=float)

    # Build Y_bus complex admittance matrix, wiring connected transformer parameters physically (Defect T01)
    Y = np.zeros((n_bus, n_bus), dtype=complex)
    node_by_id = {n["id"]: n for n in active_nodes}
    tx_bound_ids: set[str] = set()
    active_edges: list[dict[str, Any]] = []
    edge_physics: list[tuple[dict[str, Any], float, float, float, float]] = []

    for e in edges:
        if not e.get("in_service", True):
            continue
        u, v = e.get("from"), e.get("to")
        if u not in idx_map or v not in idx_map:
            continue
        i, j = idx_map[u], idx_map[v]
        r = max(1e-5, float(e.get("r_pu", 0.005)))
        x = max(1e-5, float(e.get("x_pu", 0.01)))
        rating_kva = max(1.0, float(e.get("rating_kva", 250.0)))
        tap_pu = 1.0

        # Bind transformer nameplate Z%, R/X ratio, rating_kva & off-nominal tap_pu to primary->secondary edge
        tx_node = None
        if node_by_id[u].get("type") == "transformer" and u not in tx_bound_ids:
            tx_node = node_by_id[u]
        elif node_by_id[v].get("type") == "transformer" and v not in tx_bound_ids:
            # Bind only when transformer is a terminal node without an outgoing edge
            has_out = any(oe.get("in_service", True) and oe.get("from") == v for oe in edges)
            if not has_out:
                tx_node = node_by_id[v]
        if tx_node is not None:
            tx_bound_ids.add(tx_node["id"])
            prm = tx_node.get("params") or {}
            tx_kva = max(1.0, float(prm.get("rating_kva", rating_kva)))
            z_pct = max(0.01, float(prm.get("z_pct", 4.5)))
            r_x = max(0.0, float(prm.get("r_x_ratio", 0.15)))
            tap_pu = max(0.75, min(1.25, float(prm.get("tap_pu", 1.0))))
            z_sys_pu = (z_pct / 100.0) * (s_base_kva / tx_kva)
            x = max(1e-5, z_sys_pu / sqrt(1.0 + r_x * r_x))
            r = max(1e-5, r_x * x)
            rating_kva = tx_kva

        z = complex(r, x)
        y = 1.0 / z
        # Off-nominal tap model on 'from' winding (V_from / tap_pu ≈ V_to when no-load)
        Y[i, i] += y / (tap_pu * tap_pu)
        Y[j, j] += y
        Y[i, j] -= y / tap_pu
        Y[j, i] -= y / tap_pu
        active_edges.append(e)
        edge_physics.append((e, r, x, tap_pu, rating_kva))

    G = Y.real
    B = Y.imag
    v_set_slack = float((active_nodes[slack_idx].get("params") or {}).get("v_set_pu", 1.0))
    V = np.ones(n_bus, dtype=float)
    V[slack_idx] = v_set_slack
    theta = np.zeros(n_bus, dtype=float)

    converged = False
    iters = 0
    max_mismatch = float("inf")

    if method == "dc_approx":
        # Linear DC load flow: B_dc * theta = P_spec (V fixed at 1.0 pu, lossless)
        B_dc = np.zeros((n_bus, n_bus), dtype=float)
        for e, _r, x, _tap, _rkva in edge_physics:
            i, j = idx_map[e["from"]], idx_map[e["to"]]
            b_ij = 1.0 / max(1e-5, x)
            B_dc[i, i] += b_ij
            B_dc[j, j] += b_ij
            B_dc[i, j] -= b_ij
            B_dc[j, i] -= b_ij
        if non_slack:
            B_sub = B_dc[np.ix_(non_slack, non_slack)]
            try:
                theta[non_slack] = np.linalg.solve(B_sub, p_spec[non_slack])
                converged = True
                iters = 1
                max_mismatch = float(np.max(np.abs(B_sub @ theta[non_slack] - p_spec[non_slack])))
            except np.linalg.LinAlgError:
                converged = False
        else:
            converged = True
            max_mismatch = 0.0
    else:
        # Full Polar Newton-Raphson AC Power Flow
        for it in range(1, max_iter + 1):
            iters = it
            P_calc = np.zeros(n_bus, dtype=float)
            Q_calc = np.zeros(n_bus, dtype=float)
            for i in range(n_bus):
                for j in range(n_bus):
                    ang = theta[i] - theta[j]
                    P_calc[i] += V[i] * V[j] * (G[i, j] * cos(ang) + B[i, j] * sin(ang))
                    Q_calc[i] += V[i] * V[j] * (G[i, j] * sin(ang) - B[i, j] * cos(ang))

            if not non_slack:
                converged = True
                max_mismatch = 0.0
                break

            dP = p_spec[non_slack] - P_calc[non_slack]
            dQ = q_spec[non_slack] - Q_calc[non_slack]
            mismatch = np.concatenate([dP, dQ])
            max_mismatch = float(np.max(np.abs(mismatch)))
            if not np.isfinite(max_mismatch) or max_mismatch > 1e6:
                converged = False
                break
            if max_mismatch < tol_pu:
                converged = True
                break

            m = len(non_slack)
            J11 = np.zeros((m, m), dtype=float)
            J12 = np.zeros((m, m), dtype=float)
            J21 = np.zeros((m, m), dtype=float)
            J22 = np.zeros((m, m), dtype=float)

            for row_a, i in enumerate(non_slack):
                for col_b, j in enumerate(non_slack):
                    if i == j:
                        J11[row_a, col_b] = -Q_calc[i] - B[i, i] * V[i] * V[i]
                        J12[row_a, col_b] = (P_calc[i] / V[i]) + G[i, i] * V[i]
                        J21[row_a, col_b] = P_calc[i] - G[i, i] * V[i] * V[i]
                        J22[row_a, col_b] = (Q_calc[i] / V[i]) - B[i, i] * V[i]
                    else:
                        ang = theta[i] - theta[j]
                        J11[row_a, col_b] = V[i] * V[j] * (G[i, j] * sin(ang) - B[i, j] * cos(ang))
                        J12[row_a, col_b] = V[i] * (G[i, j] * cos(ang) + B[i, j] * sin(ang))
                        J21[row_a, col_b] = -V[i] * V[j] * (G[i, j] * cos(ang) + B[i, j] * sin(ang))
                        J22[row_a, col_b] = V[i] * (G[i, j] * sin(ang) - B[i, j] * cos(ang))

            J = np.block([[J11, J12], [J21, J22]])
            try:
                dx = np.linalg.solve(J, mismatch)
            except np.linalg.LinAlgError:
                converged = False
                break

            # Voltage step clamping to guard against voltage collapse divergence oscillation
            d_th = np.clip(dx[:m], -0.4, 0.4)
            d_v = np.clip(dx[m:], -0.15, 0.15)
            theta[non_slack] += d_th
            V[non_slack] = np.clip(V[non_slack] + d_v, 0.25, 1.75)

        if np.max(np.abs(V[non_slack])) <= 0.30 if non_slack else False:
            converged = False

    # Recover final nodal injections & branch power flows
    V_complex = np.array([V[i] * complex(cos(theta[i]), sin(theta[i])) for i in range(n_bus)], dtype=complex)
    S_bus = V_complex * np.conj(Y @ V_complex)

    bus_results: list[dict[str, Any]] = []
    for i, n in enumerate(active_nodes):
        v_pu = float(V[i])
        bus_results.append({
            "id": n["id"],
            "name": n["name"],
            "type": n["type"],
            "kv": float((n.get("params") or {}).get("kv", 0.415)),
            "v_pu": round(v_pu, 5),
            "angle_deg": round(float(np.degrees(theta[i])), 3),
            "p_kw": round(float(S_bus[i].real * s_base_kva), 2),
            "q_kvar": round(float(S_bus[i].imag * s_base_kva), 2),
            "voltage_violation": bool(v_pu < 0.95 or v_pu > 1.05),
        })

    branch_results: list[dict[str, Any]] = []
    total_loss_kw = 0.0
    max_loading = 0.0
    for e, r, x, tap_pu, rating_kva in edge_physics:
        i, j = idx_map[e["from"]], idx_map[e["to"]]
        y = 1.0 / complex(r, x)
        if method == "dc_approx":
            flow_ij_kw = ((theta[i] - theta[j]) / x) * s_base_kva
            loss_kw = 0.0
            s_kva = abs(flow_ij_kw)
        else:
            I_ij = ((V_complex[i] / tap_pu) - V_complex[j]) * (y / tap_pu)
            I_ji = (V_complex[j] - (V_complex[i] / tap_pu)) * y
            S_ij = V_complex[i] * np.conj(I_ij)
            S_ji = V_complex[j] * np.conj(I_ji)
            flow_ij_kw = float(S_ij.real * s_base_kva)
            loss_kw = max(0.0, float((S_ij + S_ji).real * s_base_kva))
            s_kva = float(max(abs(S_ij), abs(S_ji)) * s_base_kva)
        total_loss_kw += loss_kw
        loading_pct = (s_kva / rating_kva) * 100.0
        max_loading = max(max_loading, loading_pct)
        branch_results.append({
            "id": e.get("id"),
            "from": e.get("from"),
            "to": e.get("to"),
            "r_pu": round(r, 6),
            "x_pu": round(x, 6),
            "tap_pu": round(tap_pu, 4),
            "p_from_kw": round(flow_ij_kw, 2) if converged else None,
            "s_apparent_kva": round(s_kva, 2) if converged else None,
            "rating_kva": rating_kva,
            "loading_pct": round(loading_pct, 2) if converged else None,
            "loss_kw": round(loss_kw, 3) if converged else None,
            "overloaded": bool(converged and loading_pct > 100.0),
        })

    v_vals = [b["v_pu"] for b in bus_results] if converged else []
    voltage_violations = sum(1 for b in bus_results if converged and b["voltage_violation"])
    branch_overloads = sum(1 for br in branch_results if br["overloaded"])

    return {
        "method": method,
        "converged": bool(converged),
        "iterations": iters,
        "status": (
            "Converged (AC Newton-Raphson)"
            if (converged and method != "dc_approx")
            else ("Converged (DC Linear Approximation)" if converged else "Solver did NOT converge / Voltage Collapse")
        ),
        "approximation_note": (
            "DC load flow neglects line resistance, reactive power, and voltage drops (|V| fixed at 1.0 pu); run AC Newton-Raphson before claiming voltage/loss feasibility."
            if method == "dc_approx"
            else "Full AC nodal admittance power flow solved without DC angle linearization."
        ),
        "topology": topo,
        "buses": bus_results,
        "branches": branch_results,
        "summary": {
            "total_loss_kw": round(total_loss_kw, 3) if converged else None,
            "min_v_pu": round(min(v_vals), 5) if v_vals else None,
            "max_v_pu": round(max(v_vals), 5) if v_vals else None,
            "max_branch_loading_pct": round(max_loading, 2) if converged else None,
            "voltage_violations": voltage_violations,
            "branch_overloads": branch_overloads,
            "max_mismatch_pu": round(max_mismatch, 10) if np.isfinite(max_mismatch) else None,
            "slack_import_kw": round(bus_results[slack_idx]["p_kw"], 2) if bus_results and converged else None,
        },
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def simulate_ev_fleet_intelligence(
    *,
    num_chargers: int = 8,
    charger_kw: float = 22.0,
    v2g_enabled: bool = False,
    seed: int = 42,
) -> dict[str, Any]:
    """Software-based EV charging arrival/departure profile + Smart Scheduling & optional V2G."""
    t0 = time.perf_counter()
    rng = np.random.default_rng(seed)
    n_evs = max(1, int(num_chargers))
    uncoordinated = np.zeros(24, dtype=float)
    smart = np.zeros(24, dtype=float)
    v2g_net = np.zeros(24, dtype=float)
    sessions: list[dict[str, Any]] = []

    for idx in range(n_evs):
        arrival = int(rng.integers(8, 12)) if idx % 2 == 0 else int(rng.integers(17, 20))
        stay_h = int(rng.integers(4, 9))
        req_kwh = float(rng.uniform(18.0, 48.0))
        sessions.append({"vehicle_id": f"EV-{idx+1:02d}", "arrival_hr": arrival, "departure_hr": (arrival + stay_h) % 24, "energy_kwh": round(req_kwh, 1)})
        # Uncoordinated charges immediately upon arrival at full charger_kw until satisfied
        rem = req_kwh
        for off in range(stay_h):
            hr = (arrival + off) % 24
            draw = min(charger_kw, rem)
            uncoordinated[hr] += draw
            rem -= draw

        # Smart flattens energy smoothly across dwell window (shifting away from 18..21 peak where possible)
        weights = np.array([0.4 if 18 <= ((arrival + off) % 24) <= 21 else 1.2 for off in range(stay_h)], dtype=float)
        weights /= np.sum(weights)
        for off, w in enumerate(weights):
            hr = (arrival + off) % 24
            alloc = min(charger_kw, req_kwh * w)
            smart[hr] += alloc
            v2g_net[hr] += alloc

    if v2g_enabled:
        # Optional V2G injects modest evening peak relief (only on evening peak hrs 18..20, shifted back midnight..04)
        for hr in (18, 19, 20):
            relief = min(smart[hr] + n_evs * 4.0, n_evs * 5.0)
            v2g_net[hr] = smart[hr] - relief
            v2g_net[(hr - 16) % 24] += relief * 1.1  # 90% RTE roundtrip recharge

    peak_uncoord = float(np.max(uncoordinated))
    peak_smart = float(np.max(smart))
    peak_v2g = float(np.max(v2g_net))
    return {
        "num_chargers": n_evs,
        "charger_kw": charger_kw,
        "v2g_enabled": v2g_enabled,
        "provenance": "SYNTHETIC_EV_FLEET_ASSUMPTION",
        "hours": [f"{h:02d}:00" for h in range(24)],
        "uncoordinated_kw": [round(float(x), 2) for x in uncoordinated],
        "smart_scheduled_kw": [round(float(x), 2) for x in smart],
        "v2g_net_kw": [round(float(x), 2) for x in v2g_net],
        "sessions_sample": sessions[:6],
        "summary": {
            "total_ev_energy_kwh": round(float(np.sum(uncoordinated)), 2),
            "peak_uncoordinated_kw": round(peak_uncoord, 2),
            "peak_smart_kw": round(peak_smart, 2),
            "peak_v2g_kw": round(peak_v2g, 2),
            "peak_shaved_pct": round((1.0 - peak_smart / max(peak_uncoord, 1e-6)) * 100.0, 2),
        },
        "disclaimer": "Synthetic EV arrival/departure model for grid loading evaluation; never issues physical EVSE or vehicle commands.",
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def run_vpp_microgrid_lab(
    world: dict[str, Any],
    profiles: EnergyProfiles,
    tariff: Tariff,
    *,
    islanded: bool = False,
) -> dict[str, Any]:
    """Virtual Power Plant & Microgrid coordinated vs independent DER dispatch + AC PF check."""
    t0 = time.perf_counter()
    nodes = world.get("nodes") or []
    pv_total_kw = sum(float((n.get("params") or {}).get("rated_kw", 0.0)) for n in nodes if n.get("type") == "solar_pv")
    batt_nodes = [n for n in nodes if n.get("type") in ("battery_container", "battery_bank")]
    bess_kwh = max(100.0, sum(float((n.get("params") or {}).get("nominal_kwh", 0.0)) for n in batt_nodes))
    bess_kw = max(25.0, sum(float((n.get("params") or {}).get("rated_kw", 0.0)) for n in batt_nodes))

    bat = BatterySpec(bess_kwh, bess_kw, bess_kw, 0.90, 0.85, 0.90, 0.10, 0.90)
    gl = GridLimits(0.0 if islanded else 500.0, 0.0 if islanded else 250.0)
    scale_pv = max(1.0, pv_total_kw / max(1.0, max(profiles.solar_kw) if profiles.solar_kw else 80.0))
    scaled_prof = EnergyProfiles(
        profiles.timestamps,
        profiles.interval,
        list(profiles.load_kw),
        [round(s * scale_pv, 4) for s in profiles.solar_kw],
    )
    init_e = stored_energy_at_soc(bat, 0.50)
    case = OperatingScenario(
        name="VPP Coordinated Microgrid",
        profiles=scaled_prof,
        grid_limits=gl,
        battery=bat,
        initial_energy_kwh=init_e,
        battery_power_kw=None,
    )

    _, _, ind_runs = dispatch(case, tariff, 0.50, (STRATEGIES[0],))
    _, _, vpp_runs = dispatch(case, tariff, 0.50, (STRATEGIES[2],))

    ind_run = ind_runs[STRATEGIES[0]]
    vpp_run = vpp_runs[STRATEGIES[2]]
    unit = tariff.currency.lower()

    # Run snapshot AC Power Flow at peak net-load hour with VPP dispatch applied
    peak_idx = int(np.argmax(np.asarray(scaled_prof.load_kw))) if scaled_prof.load_kw else 0
    b_kw_sched = float(vpp_run["replay"].intervals[peak_idx].battery_power_kw) if "replay" in vpp_run else 0.0
    per_batt = {n["id"]: round(b_kw_sched / max(1, len(batt_nodes)), 3) for n in batt_nodes}
    pf_check = solve_ac_powerflow(world, battery_dispatch_kw=per_batt)

    return {
        "mode": "Islanded Energy-Balance Test" if islanded else "Grid-Connected Coordinated VPP",
        "islanded": islanded,
        "aggregated_pv_kwp": round(pv_total_kw, 1),
        "aggregated_bess_kwh": round(bess_kwh, 1),
        "aggregated_bess_kw": round(bess_kw, 1),
        "independent_s1": {
            "feasible": "replay" in ind_run,
            "status": ind_run.get("status"),
            "total_cost": round(float(ind_run["costs"][f"bill_{unit}"] + ind_run["costs"][f"wear_{unit}"]), 2) if "costs" in ind_run else None,
            "peak_kw": ind_run["costs"]["peak_kw"] if "costs" in ind_run else None,
        },
        "coordinated_vpp_s3": {
            "feasible": "replay" in vpp_run,
            "status": vpp_run.get("status"),
            "total_cost": round(float(vpp_run["costs"][f"bill_{unit}"] + vpp_run["costs"][f"wear_{unit}"]), 2) if "costs" in vpp_run else None,
            "peak_kw": vpp_run["costs"]["peak_kw"] if "costs" in vpp_run else None,
            "efc": vpp_run["costs"]["efc"] if "costs" in vpp_run else None,
        },
        "ac_powerflow_snapshot": pf_check["summary"],
        "disclaimer": (
            "Steady-state AC power flow and energy-balance microgrid evaluation; does NOT constitute protection relay or transient frequency stability certification."
        ),
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def evaluate_hosting_capacity(
    world: dict[str, Any],
    *,
    resource_type: str = "solar_pv",
    step_kw: float = 50.0,
    max_added_kw: float = 400.0,
) -> dict[str, Any]:
    """Sweep incremental PV/BESS/EV injection via AC Newton-Raphson Power Flow to find limiting bus/branch."""
    t0 = time.perf_counter()
    steps = []
    max_hosted_kw = 0.0
    limiting_factor = "None reached within sweep ceiling"
    base_world = json_clone(world)

    added = 0.0
    while added <= max_added_kw + 1e-6:
        test_world = json_clone(base_world)
        target_nodes = [n for n in test_world["nodes"] if n.get("type") == resource_type]
        if target_nodes:
            prm = target_nodes[0].setdefault("params", {})
            if resource_type == "ev_station":
                prm["load_kw"] = float(prm.get("load_kw", 0.0)) + added
            else:
                prm["rated_kw"] = float(prm.get("rated_kw", 0.0)) + added
        pf = solve_ac_powerflow(test_world)
        sm = pf["summary"]
        within_bounds = bool(
            pf["converged"]
            and sm["voltage_violations"] == 0
            and sm["branch_overloads"] == 0
        )
        steps.append({
            "added_kw": round(added, 1),
            "converged": pf["converged"],
            "min_v_pu": sm["min_v_pu"],
            "max_v_pu": sm["max_v_pu"],
            "max_branch_loading_pct": sm["max_branch_loading_pct"],
            "within_bounds": within_bounds,
        })
        if within_bounds:
            max_hosted_kw = added
        else:
            if limiting_factor.startswith("None"):
                if not pf["converged"]:
                    limiting_factor = f"AC solver divergence / voltage collapse at +{added:.0f} kW"
                elif sm["voltage_violations"] > 0:
                    limiting_factor = f"Bus voltage bound [0.95, 1.05] pu exceeded at +{added:.0f} kW (V_min={sm['min_v_pu']}, V_max={sm['max_v_pu']})"
                else:
                    limiting_factor = f"Thermal branch/transformer overload ({sm['max_branch_loading_pct']}%) at +{added:.0f} kW"
        added += max(10.0, float(step_kw))

    return {
        "resource_type": resource_type,
        "max_hosted_kw": round(max_hosted_kw, 1),
        "limiting_factor": limiting_factor,
        "sweep": steps,
        "interconnection_disclaimer": "Planning-grade steady-state screening only; does NOT constitute official utility interconnection approval.",
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def run_resilience_lab(world: dict[str, Any]) -> dict[str, Any]:
    """Defensive N-1 component outage, load surge, and PV drop reliability stress test."""
    t0 = time.perf_counter()
    cases = [
        ("Nominal Baseline", 1.0, 1.0, None),
        ("Peak Demand Surge (+35%)", 1.35, 1.0, None),
        ("PV Cloud Drop (-70% Solar)", 1.0, 0.30, None),
        ("N-1 Edge Outage (EV Feeder Open)", 1.0, 1.0, "e8"),
        ("Combined Peak + Cloud Stress", 1.35, 0.30, None),
    ]
    rows: list[dict[str, Any]] = []
    for label, ld_mult, pv_mult, open_edge in cases:
        w_mod = json_clone(world)
        if open_edge:
            for e in w_mod.get("edges") or []:
                if e.get("id") == open_edge:
                    e["in_service"] = False
        pf = solve_ac_powerflow(w_mod, load_multiplier=ld_mult, solar_multiplier=pv_mult)
        sm = pf["summary"]
        isolated = pf["topology"]["disconnected_nodes"]
        ens_kw = sum(abs(float((n.get("params") or {}).get("load_kw", 0.0))) for n in w_mod["nodes"] if n["id"] in isolated)
        rows.append({
            "scenario": label,
            "converged": pf["converged"],
            "feasible_bounds": bool(pf["converged"] and sm["voltage_violations"] == 0 and sm["branch_overloads"] == 0 and not isolated),
            "min_v_pu": sm["min_v_pu"],
            "max_branch_loading_pct": sm["max_branch_loading_pct"],
            "isolated_nodes": isolated,
            "energy_not_served_kw": round(ens_kw, 2),
            "total_loss_kw": sm["total_loss_kw"],
        })
    return {
        "scenarios": rows,
        "disclaimer": "Defensive software resilience modeling only; zero interaction with physical critical infrastructure.",
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def verify_system_physics(
    *,
    simulation_res: Optional[dict[str, Any]] = None,
    twin_res: Optional[dict[str, Any]] = None,
    powerflow_res: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Shared cross-module Physics Verification Engine (Sections 37 & 50)."""
    checks: list[dict[str, Any]] = []

    if simulation_res is not None:
        sched = {q["key"]: q["value"] for q in simulation_res.get("scheduled_summary") or []}
        res_kwh = abs(float(sched.get("balance_residual", 0.0)))
        feas = bool(simulation_res.get("feasible"))
        checks.append({
            "module": "AC Site Energy Ledger",
            "invariant": "Conservation Residual (Solar + Import - Load - Export - Loss - DeltaE)",
            "status": "Passed" if (feas and res_kwh <= 1e-6) else ("Warning" if res_kwh <= 1e-3 else "Failed"),
            "measured_value": f"{res_kwh:.2e} kWh",
            "tolerance": "<= 1e-6 kWh & feasible",
        })
    else:
        checks.append({"module": "AC Site Energy Ledger", "invariant": "Energy Conservation", "status": "Not evaluated", "measured_value": "—", "tolerance": "<= 1e-6 kWh"})

    if twin_res is not None:
        sm = twin_res.get("summary") or {}
        t_res = abs(float(sm.get("thermal_balance_residual_kj", 0.0)))
        soc_ok = not bool(twin_res.get("soc_bounds_violated"))
        checks.append({
            "module": "Battery Electro-Thermal Twin",
            "invariant": "Thermal Energy Conservation & [0, 1] SOC Bounds",
            "status": "Passed" if (t_res <= 1e-6 and soc_ok) else "Failed",
            "measured_value": f"{t_res:.2e} kJ | SOC bounds ok={soc_ok}",
            "tolerance": "<= 1e-6 kJ",
        })
    else:
        checks.append({"module": "Battery Electro-Thermal Twin", "invariant": "Thermal Conservation & SOC", "status": "Not evaluated", "measured_value": "—", "tolerance": "<= 1e-6 kJ"})

    if powerflow_res is not None:
        sm = powerflow_res.get("summary") or {}
        conv = bool(powerflow_res.get("converged"))
        mm = sm.get("max_mismatch_pu")
        v_viol = int(sm.get("voltage_violations") or 0)
        b_over = int(sm.get("branch_overloads") or 0)
        if not conv:
            st = "Failed"
        elif powerflow_res.get("method") == "dc_approx":
            st = "Warning"
        elif v_viol > 0 or b_over > 0:
            st = "Warning"
        else:
            st = "Passed"
        checks.append({
            "module": "Power Flow Nodal Balance",
            "invariant": "AC Y_bus Convergence & Voltage [0.95, 1.05] pu / Branch <= 100%",
            "status": st,
            "measured_value": f"mismatch={mm} pu | V_viol={v_viol} | Overloads={b_over}",
            "tolerance": "mismatch <= 1e-6 pu (AC)",
        })
    else:
        checks.append({"module": "Power Flow Nodal Balance", "invariant": "AC Nodal Balance", "status": "Not evaluated", "measured_value": "—", "tolerance": "<= 1e-6 pu"})

    passed_n = sum(1 for c in checks if c["status"] == "Passed")
    failed_n = sum(1 for c in checks if c["status"] == "Failed")
    return {
        "overall_status": "Failed" if failed_n > 0 else ("Passed" if passed_n == len(checks) else "Warning"),
        "passed_count": passed_n,
        "failed_count": failed_n,
        "checks": checks,
    }


def json_clone(obj: dict[str, Any]) -> dict[str, Any]:
    import json
    return json.loads(json.dumps(obj))


def solve_dc_opf(world: dict[str, Any], *, s_base_mva: float = 1.0) -> dict[str, Any]:
    """HiGHS LP Linearized DC Optimal Power Flow respecting thermal branch limits."""
    t0 = time.perf_counter()
    nodes = world.get("nodes") or []
    edges = world.get("edges") or []
    weather = world.get("weather") or {}
    topo = validate_spatial_network(nodes, edges)
    if not topo["valid"]:
        return {"converged": False, "status": f"Topology invalid: {'; '.join(topo['errors'])}", "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2)}

    active_nodes = [
        n for n in nodes
        if COMPONENT_REGISTRY.get(n.get("type", ""), {}).get("simulation_enabled", False)
        and n["id"] not in set(topo["disconnected_nodes"])
    ]
    idx_map = {n["id"]: i for i, n in enumerate(active_nodes)}
    n_bus = len(active_nodes)
    slack_idx = next(i for i, n in enumerate(active_nodes) if n["type"] == "utility_grid")
    s_base_kva = float(s_base_mva) * 1000.0
    wx = generate_virtual_weather(**{k: weather[k] for k in ("irradiance_w_m2", "wind_ms", "ambient_temp_c", "cloud_cover_pct") if k in weather})

    # Variables: [theta_0..theta_{n-1}, P_gen_0..P_gen_{n-1}] in per-unit
    # Minimize P_slack cost (10 INR/kWh proxy) + local RE/gen cost (2 INR/kWh proxy)
    c = np.zeros(2 * n_bus, dtype=float)
    bounds: list[tuple[Optional[float], Optional[float]]] = []
    for i in range(n_bus):
        bounds.append((0.0, 0.0) if i == slack_idx else (-pi, pi))
    p_load_pu = np.zeros(n_bus, dtype=float)
    for i, n in enumerate(active_nodes):
        t = n.get("type", "")
        prm = n.get("params") or {}
        if t == "utility_grid":
            c[n_bus + i] = 10.0 * s_base_kva
            cap_imp = float(prm.get("import_cap_kw", 500.0)) / s_base_kva
            cap_exp = float(prm.get("export_cap_kw", 250.0)) / s_base_kva
            bounds.append((-cap_exp, cap_imp))
        elif t == "solar_pv":
            c[n_bus + i] = 1.5 * s_base_kva
            avail = float(prm.get("rated_kw", 0.0)) * wx["pv_output_factor"] / s_base_kva
            bounds.append((0.0, avail))
        elif t == "wind_turbine":
            c[n_bus + i] = 1.8 * s_base_kva
            avail = float(prm.get("rated_kw", 0.0)) * wx["wind_output_factor"] / s_base_kva
            bounds.append((0.0, avail))
        elif t == "generic_generator":
            c[n_bus + i] = 8.0 * s_base_kva
            bounds.append((0.0, float(prm.get("rated_kw", 0.0)) / s_base_kva))
        elif t in ("battery_container", "battery_bank"):
            c[n_bus + i] = 3.5 * s_base_kva
            cap = float(prm.get("rated_kw", 0.0)) / s_base_kva
            bounds.append((-cap, cap))
        else:
            bounds.append((0.0, 0.0))
            if t in ("industrial_factory", "commercial_building", "configurable_load", "ev_station"):
                p_load_pu[i] = float(prm.get("load_kw", 0.0)) / s_base_kva

    B_dc = np.zeros((n_bus, n_bus), dtype=float)
    active_edges = [e for e in edges if e.get("in_service", True) and e.get("from") in idx_map and e.get("to") in idx_map]
    for e in active_edges:
        i, j = idx_map[e["from"]], idx_map[e["to"]]
        b_ij = 1.0 / max(1e-5, float(e.get("x_pu", 0.01)))
        B_dc[i, i] += b_ij
        B_dc[j, j] += b_ij
        B_dc[i, j] -= b_ij
        B_dc[j, i] -= b_ij

    # Equality: B_dc @ theta - I @ P_gen = -P_load
    A_eq = np.hstack([B_dc, -np.eye(n_bus)])
    b_eq = -p_load_pu

    # Thermal branch constraints: -(theta_i - theta_j)/x_ij <= rating_pu AND +(theta_i - theta_j)/x_ij <= rating_pu
    A_ub_rows = []
    b_ub_rows = []
    for e in active_edges:
        i, j = idx_map[e["from"]], idx_map[e["to"]]
        x_ij = max(1e-5, float(e.get("x_pu", 0.01)))
        b_ij = 1.0 / x_ij
        lim = max(0.001, float(e.get("rating_kva", 250.0)) / s_base_kva)
        r_pos = np.zeros(2 * n_bus)
        r_pos[i] = b_ij
        r_pos[j] = -b_ij
        r_neg = -r_pos
        A_ub_rows.extend([r_pos, r_neg])
        b_ub_rows.extend([lim, lim])

    res = linprog(
        c,
        A_ub=np.vstack(A_ub_rows) if A_ub_rows else None,
        b_ub=np.asarray(b_ub_rows) if b_ub_rows else None,
        A_eq=A_eq,
        b_eq=b_eq,
        bounds=bounds,
        method="highs",
    )
    if not res.success:
        return {
            "method": "dc_opf",
            "converged": False,
            "status": f"DC OPF Infeasible / Solver status {res.status}: {res.message}",
            "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    th = res.x[:n_bus]
    p_gen_kw = res.x[n_bus:] * s_base_kva
    return {
        "method": "dc_opf",
        "converged": True,
        "status": "Optimal (DC OPF via HiGHS)",
        "objective_cost_inr_per_h": round(float(res.fun), 2),
        "dispatch_by_node": {active_nodes[i]["id"]: round(float(p_gen_kw[i]), 2) for i in range(n_bus) if abs(p_gen_kw[i]) > 1e-4 or active_nodes[i]["type"] in ("utility_grid", "solar_pv", "battery_container")},
        "approximation_note": "Linearized lossless DC OPF; confirm final flows with AC Newton-Raphson.",
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
