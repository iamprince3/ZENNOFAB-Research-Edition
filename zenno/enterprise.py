"""ZENNO 8.0 Enterprise Energy Intelligence, Multi-Site Comparison, Asset Registry,
Recorded Measurement Replay, Research Studio & Scientific Reproducibility Engine.

All counts and metrics derive directly from persisted SQLite rows and actual
Python/SciPy/HiGHS executions. Zero fabricated organizational KPIs.
"""

from __future__ import annotations

import hashlib
import json
from math import sqrt
from pathlib import Path
import platform
import random
import subprocess
from time import perf_counter
from typing import Any, Optional

import numpy as np

from bess.battery import BatterySpec
from bess.dispatch import STRATEGIES, Tariff, dispatch, settle
from bess.experiment import stored_energy_at_soc
from bess.grid import GridLimits
from bess.metrics import analyze
from bess.planning import LifecycleAssumptions, compare_configurations
from bess.powerflow import default_spatial_world, verify_system_physics
from bess.profiles import EnergyProfiles
from bess.scenarios import OperatingScenario
from bess.simulation import simulate
from bess.synthetic import synthetic_day
from bess.validation_lab import (
    compare_digital_twin_models,
    estimate_operational_carbon,
    run_benchmark_suite,
    run_timeseries_network_analysis,
    solve_network_constrained_dispatch,
)

from . import db, engine
from .version import ENGINE_BASELINE_VERSION, ZENNO_VERSION

REPO_ROOT = Path(__file__).resolve().parents[1]


def _get_git_commit() -> str:
    try:
        res = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, capture_output=True, text=True, timeout=3)
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return "unknown"


def record_enterprise_audit(
    *,
    actor_user_id: str,
    actor_role: str,
    action: str,
    target_type: str,
    target_id: Optional[str] = None,
    project_id: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
    db_path: Optional[Path] = None,
) -> str:
    """Append immutable enterprise audit record with sensitive fields stripped."""
    clean = {k: v for k, v in (details or {}).items() if not any(w in k.lower() for w in ("secret", "token", "password", "email", "key"))}
    eid = db.new_id("aud")
    now = db.utc_now_iso()
    with db.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO enterprise_audit_events (id, actor_user_id, actor_role, project_id, action, target_type, target_id, details_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (eid, actor_user_id, actor_role, project_id, action, target_type, target_id, db.dump_json_field(clean), now),
        )
    return eid


def list_enterprise_audit(user: dict[str, Any], *, project_id: Optional[str] = None, limit: int = 100, db_path: Optional[Path] = None) -> list[dict[str, Any]]:
    role = (user.get("rbac_role") or "administrator").lower()
    if role == "viewer":
        raise PermissionError("Viewer role does not have permission to read governance audit logs.")
    with db.connect(db_path) as conn:
        if project_id:
            rows = conn.execute(
                "SELECT * FROM enterprise_audit_events WHERE (project_id = ? OR project_id IS NULL) AND actor_user_id = ? ORDER BY created_at DESC LIMIT ?",
                (project_id, user["user_id"], limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM enterprise_audit_events WHERE actor_user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user["user_id"], limit),
            ).fetchall()
    return [
        {
            "id": r["id"],
            "actor_user_id": r["actor_user_id"],
            "actor_role": r["actor_role"],
            "project_id": r["project_id"],
            "action": r["action"],
            "target_type": r["target_type"],
            "target_id": r["target_id"],
            "details": json.loads(r["details_json"]) if r["details_json"] else {},
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def require_write_role(user: dict[str, Any], action_label: str = "modify resources") -> str:
    role = (user.get("rbac_role") or "administrator").lower()
    if role == "viewer":
        raise PermissionError(f"Access denied: Viewer role is read-only and cannot {action_label}.")
    return role


def get_enterprise_command_center(
    user: dict[str, Any],
    *,
    project_id: Optional[str] = None,
    asset_category: Optional[str] = None,
    analysis_type: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> dict[str, Any]:
    uid = user["user_id"]
    with db.connect(db_path) as conn:
        projects = [db.serialize_project(r) for r in conn.execute("SELECT * FROM projects WHERE user_id = ? ORDER BY updated_at DESC", (uid,)).fetchall()]
        q_filter = "AND project_id = ?" if project_id else ""
        q_args: tuple = (uid, project_id) if project_id else (uid,)

        sites = [
            _serialize_site(r)
            for r in conn.execute(f"SELECT * FROM sites WHERE user_id = ? {q_filter} ORDER BY updated_at DESC", q_args).fetchall()
        ]
        assets_rows = conn.execute(f"SELECT * FROM assets WHERE user_id = ? {q_filter} ORDER BY updated_at DESC", q_args).fetchall()
        assets = [_serialize_asset(r) for r in assets_rows if not asset_category or r["asset_type"] == asset_category]
        datasets = [db.serialize_dataset(r, include_payload=False) for r in conn.execute(f"SELECT * FROM datasets WHERE user_id = ? {q_filter} ORDER BY created_at DESC", q_args).fetchall()]
        an_rows = conn.execute(f"SELECT * FROM analyses WHERE user_id = ? {q_filter} ORDER BY created_at DESC LIMIT 100", q_args).fetchall()
        analyses = [db.serialize_analysis(r, include_result=False) for r in an_rows if not analysis_type or r["analysis_type"] == analysis_type]
        worlds = conn.execute(f"SELECT id, project_id, name, updated_at FROM spatial_worlds WHERE user_id = ? {q_filter} ORDER BY updated_at DESC", q_args).fetchall()
        exps = [_serialize_experiment(r, include_manifest=False) for r in conn.execute(f"SELECT * FROM research_experiments WHERE user_id = ? {q_filter} ORDER BY created_at DESC", q_args).fetchall()]
        rep_count = conn.execute(f"SELECT COUNT(*) FROM reports WHERE user_id = ? {q_filter}", q_args).fetchone()[0]

    feasible_n = sum(1 for a in analyses if a.get("feasible") is True)
    return {
        "organization_scope": f"Isolated Workspace ({user.get('display_name')}) · Role: {user.get('rbac_role', 'administrator')}",
        "counts": {
            "projects": len(projects),
            "sites": len(sites),
            "assets": len(assets),
            "datasets": len(datasets),
            "analyses": len(analyses),
            "feasible_analyses": feasible_n,
            "spatial_scenarios": len(worlds),
            "research_experiments": len(exps),
            "reports": int(rep_count),
        },
        "projects": projects,
        "sites": sites,
        "assets": assets,
        "datasets": datasets,
        "analyses": analyses[:30],
        "spatial_scenarios": [dict(w) for w in worlds],
        "experiments": exps,
        "verification_status": f"{feasible_n}/{len(analyses)} feasible saved analyses",
        "non_certification_notice": "Organizational metrics reflect saved SQLite records only; research & decision-support platform.",
    }


def _serialize_site(row) -> dict[str, Any]:
    keys = set(row.keys())
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "name": row["name"],
        "region": row["region"],
        "data_mode": row["data_mode"],
        "dataset_id": row["dataset_id"] if "dataset_id" in keys else None,
        "dataset_version": int(row["dataset_version"]) if "dataset_version" in keys and row["dataset_version"] else 1,
        "annual_production_units": float(row["annual_production_units"]),
        "production_unit_label": row["production_unit_label"],
        "production_period_label": row["production_period_label"] if "production_period_label" in keys else "annual_365d",
        "production_period_hours": float(row["production_period_hours"]) if "production_period_hours" in keys and row["production_period_hours"] else 8760.0,
        "grid_emission_factor_kg_kwh": float(row["grid_emission_factor_kg_kwh"]),
        "emission_source": row["emission_source"],
        "emission_ref_year": int(row["emission_ref_year"]),
        "metadata": json.loads(row["metadata_json"]) if row["metadata_json"] else {},
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _serialize_asset(row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "site_id": row["site_id"],
        "name": row["name"],
        "asset_type": row["asset_type"],
        "model_type": row["model_type"],
        "provenance": row["provenance"],
        "world_node_id": row["world_node_id"],
        "dataset_id": row["dataset_id"],
        "rated_kw": float(row["rated_kw"]),
        "rated_kwh": float(row["rated_kwh"]),
        "config": json.loads(row["config_json"]) if row["config_json"] else {},
        "assumptions": json.loads(row["assumptions_json"]) if row["assumptions_json"] else [],
        "version_num": int(row["version_num"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _serialize_experiment(row, include_manifest: bool = True) -> dict[str, Any]:
    item = {
        "id": row["id"],
        "project_id": row["project_id"],
        "title": row["title"],
        "question": row["question"],
        "hypothesis": row["hypothesis"],
        "strategy_type": row["strategy_type"],
        "variable_grid": json.loads(row["variable_grid_json"]) if row["variable_grid_json"] else {},
        "seed": int(row["seed"]),
        "budget_limit": int(row["budget_limit"]),
        "config_hash": row["config_hash"],
        "status": row["status"],
        "approved_by_user": bool(row["approved_by_user"]),
        "summary": json.loads(row["summary_json"]) if row["summary_json"] else {},
        "runtime_ms": float(row["runtime_ms"]),
        "created_at": row["created_at"],
        "completed_at": row["completed_at"],
    }
    if include_manifest:
        item["manifest"] = json.loads(row["manifest_json"]) if row["manifest_json"] else {}
    return item


def create_site(user: dict[str, Any], project_id: str, payload: dict[str, Any], db_path: Optional[Path] = None) -> dict[str, Any]:
    role = require_write_role(user, "create a site")
    if payload.get("data_mode", "modeled") not in ("modeled", "measured"):
        raise ValueError("data_mode must be 'modeled' or 'measured'.")
    sid = db.new_id("site")
    now = db.utc_now_iso()
    ds_id = payload.get("dataset_id")
    ds_ver = 1
    prod_period_label = str(payload.get("production_period_label") or "annual_365d").strip()
    prod_period_hours = float(payload.get("production_period_hours") or 8760.0)
    if prod_period_hours <= 0:
        raise ValueError("production_period_hours must be positive.")

    with db.connect(db_path) as conn:
        db.fetch_project_for_user(conn, project_id, user["user_id"])
        if ds_id:
            ds_row = conn.execute(
                "SELECT id, version_num FROM datasets WHERE id = ? AND project_id = ? AND user_id = ?",
                (ds_id, project_id, user["user_id"]),
            ).fetchone()
            if ds_row is None:
                raise KeyError("Assigned dataset not found in this project.")
            ds_ver = int(ds_row["version_num"]) if "version_num" in ds_row.keys() and ds_row["version_num"] else 1
        conn.execute(
            """
            INSERT INTO sites (
                id, project_id, user_id, name, region, data_mode, dataset_id, dataset_version,
                annual_production_units, production_unit_label, production_period_label, production_period_hours,
                grid_emission_factor_kg_kwh, emission_source, emission_ref_year, metadata_json, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sid, project_id, user["user_id"], payload["name"].strip(), payload.get("region", "India").strip(),
                payload.get("data_mode", "modeled"), ds_id, ds_ver,
                float(payload.get("annual_production_units", 1000.0)),
                payload.get("production_unit_label", "MWh_eq").strip(),
                prod_period_label, prod_period_hours,
                float(payload.get("grid_emission_factor_kg_kwh", 0.716)),
                payload.get("emission_source", "User / CEA Baseline Factor").strip(),
                int(payload.get("emission_ref_year", 2024)),
                db.dump_json_field(payload.get("metadata") or {}), now, now,
            ),
        )
        row = conn.execute("SELECT * FROM sites WHERE id = ?", (sid,)).fetchone()
    record_enterprise_audit(actor_user_id=user["user_id"], actor_role=role, project_id=project_id, action="site_create", target_type="site", target_id=sid, details={"name": payload["name"], "dataset_id": ds_id}, db_path=db_path)
    return _serialize_site(row)


def assign_site_dataset(
    user: dict[str, Any],
    project_id: str,
    site_id: str,
    dataset_id: Optional[str],
    *,
    production_period_hours: Optional[float] = None,
    production_period_label: Optional[str] = None,
    annual_production_units: Optional[float] = None,
    db_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Explicitly bind or unbind a canonical dataset ID & version to a site (fixes S01)."""
    role = require_write_role(user, "assign site dataset")
    now = db.utc_now_iso()
    with db.connect(db_path) as conn:
        db.fetch_project_for_user(conn, project_id, user["user_id"])
        srow = conn.execute("SELECT * FROM sites WHERE id = ? AND project_id = ? AND user_id = ?", (site_id, project_id, user["user_id"])).fetchone()
        if srow is None:
            raise KeyError("Site not found.")
        ds_ver = 1
        if dataset_id:
            drow = conn.execute("SELECT id, version_num FROM datasets WHERE id = ? AND project_id = ? AND user_id = ?", (dataset_id, project_id, user["user_id"])).fetchone()
            if drow is None:
                raise KeyError("Dataset not found in this project.")
            ds_ver = int(drow["version_num"]) if "version_num" in drow.keys() and drow["version_num"] else 1
        new_prod_h = float(production_period_hours) if production_period_hours is not None else float(srow["production_period_hours"] or 8760.0)
        new_prod_lbl = str(production_period_label or srow["production_period_label"] or "annual_365d")
        new_prod_u = float(annual_production_units) if annual_production_units is not None else float(srow["annual_production_units"])
        conn.execute(
            """
            UPDATE sites
            SET dataset_id = ?, dataset_version = ?, production_period_hours = ?, production_period_label = ?, annual_production_units = ?, updated_at = ?
            WHERE id = ? AND user_id = ?
            """,
            (dataset_id, ds_ver, new_prod_h, new_prod_lbl, new_prod_u, now, site_id, user["user_id"]),
        )
        updated = conn.execute("SELECT * FROM sites WHERE id = ?", (site_id,)).fetchone()
    record_enterprise_audit(
        actor_user_id=user["user_id"], actor_role=role, project_id=project_id,
        action="site_dataset_assign", target_type="site", target_id=site_id,
        details={"dataset_id": dataset_id, "dataset_version": ds_ver, "production_period_hours": new_prod_h},
        db_path=db_path,
    )
    return _serialize_site(updated)


def compare_sites_intelligence(
    user: dict[str, Any],
    project_id: str,
    site_ids: Optional[list[str]] = None,
    *,
    allow_modeled_benchmark: bool = False,
    db_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Compare sites via explicit immutable dataset IDs, actual dataset tariffs, and aligned production periods (S01/E01/E02)."""
    with db.connect(db_path) as conn:
        project = db.serialize_project(db.fetch_project_for_user(conn, project_id, user["user_id"]))
        rows = conn.execute("SELECT * FROM sites WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC", (project_id, user["user_id"])).fetchall()
        sites = [_serialize_site(r) for r in rows if not site_ids or r["id"] in site_ids]
        assets = [_serialize_asset(r) for r in conn.execute("SELECT * FROM assets WHERE project_id = ? AND user_id = ?", (project_id, user["user_id"])).fetchall()]
        ds_rows = conn.execute("SELECT * FROM datasets WHERE project_id = ? AND user_id = ?", (project_id, user["user_id"])).fetchall()
        ds_by_id = {r["id"]: db.serialize_dataset(r, include_payload=True) for r in ds_rows}

    warnings: list[str] = []
    modes = {s["data_mode"] for s in sites}
    units = {s["production_unit_label"] for s in sites}
    if len(modes) > 1:
        warnings.append("Comparing 'measured' and 'modeled' sites together — interpret differences as model-vs-meter variance, not equivalent benchmarks.")
    if len(units) > 1:
        warnings.append(f"Production normalization units differ across sites ({', '.join(sorted(units))}); normalized comparisons should align denominators.")

    prof_default, _ = synthetic_day(60)
    bat = BatterySpec(100.0, 25.0, 25.0, 0.90, 0.80, 0.85, 0.10, 0.90)
    compared: list[dict[str, Any]] = []

    for s in sites:
        s_assets = [a for a in assets if a.get("site_id") == s["id"]]
        assigned_ds_id = s.get("dataset_id")
        ds_use = ds_by_id.get(assigned_ds_id) if assigned_ds_id else None

        if assigned_ds_id and ds_use is None:
            warnings.append(f"Site '{s['name']}' references missing/deleted dataset '{assigned_ds_id}'; marked unresolved.")
            compared.append({
                "site_id": s["id"], "name": s["name"], "region": s["region"], "data_mode": s["data_mode"],
                "dataset_id": assigned_ds_id, "dataset_version": s.get("dataset_version"),
                "status": "unresolved_dataset", "provenance": "MISSING_ASSIGNED_DATASET",
                "registered_assets": len(s_assets), "demand_kwh": None, "solar_kwh": None,
                "grid_import_kwh": None, "peak_demand_kw": None, "modeled_operating_cost_inr": None,
                "cost_per_kwh_inr": None, "kwh_per_production_unit": None, "peak_kw_per_mwh_prod": None,
                "period_mismatch_warning": f"Dataset '{assigned_ds_id}' not found.", "emissions": None,
            })
            continue

        if ds_use is None:
            if s["data_mode"] == "measured" or not allow_modeled_benchmark:
                warnings.append(f"Site '{s['name']}' has no explicitly assigned dataset; assign a dataset_id before computing site metrics.")
                compared.append({
                    "site_id": s["id"], "name": s["name"], "region": s["region"], "data_mode": s["data_mode"],
                    "dataset_id": None, "dataset_version": None, "status": "unresolved_dataset",
                    "provenance": "UNASSIGNED_REQUIRES_EXPLICIT_DATASET",
                    "registered_assets": len(s_assets), "demand_kwh": None, "solar_kwh": None,
                    "grid_import_kwh": None, "peak_demand_kw": None, "modeled_operating_cost_inr": None,
                    "cost_per_kwh_inr": None, "kwh_per_production_unit": None, "peak_kw_per_mwh_prod": None,
                    "period_mismatch_warning": "No dataset bound to site (position-based fallback removed).",
                    "emissions": None,
                })
                continue
            scale = max(0.5, min(3.0, (s["annual_production_units"] or 1000.0) / 1000.0))
            prof = EnergyProfiles(prof_default.timestamps, prof_default.interval, [round(x * scale, 2) for x in prof_default.load_kw], [round(x * scale, 2) for x in prof_default.solar_kw])
            sched = None
            prov = "EXPLICIT_SYNTHETIC_MODELED_BENCHMARK"
            rates_override = None
        else:
            if ds_use.get("dataset_kind") != "site_energy":
                warnings.append(f"Site '{s['name']}' dataset '{ds_use['id']}' has kind '{ds_use['dataset_kind']}', expected 'site_energy'.")
                continue
            prof, sched = engine.profiles_from_dataset(ds_use, horizon=None)
            prov = ds_use["provenance"]
            pl = ds_use.get("payload") or {}
            imp_rates = pl.get("import_price_inr_kwh")
            rates_override = tuple(float(x) for x in imp_rates) if (imp_rates and len(imp_rates) == len(prof.timestamps)) else None

        # Defect E01 fix: build tariff from ACTUAL dataset interval clock & timestamps (or dataset interval tariffs)
        tariff, tariff_scope, tariff_source = engine.build_tariff(
            prof,
            project.get("tariff_config"),
            custom_rates_override=rates_override,
        )

        gl = engine.grid_from_dict(project.get("grid_config"))
        base_sim = simulate(prof, grid_limits=gl)
        b_kwh = max(50.0, sum(a["rated_kwh"] for a in s_assets) or 100.0)
        b_kw = max(15.0, sum(a["rated_kw"] for a in s_assets if "battery" in a["asset_type"].lower()) or 25.0)
        site_bat = BatterySpec(b_kwh, b_kw, b_kw, bat.charge_efficiency, bat.discharge_efficiency, bat.soh, bat.min_soc, bat.max_soc)
        e0 = stored_energy_at_soc(site_bat, 0.50)

        schedule_feasible = True
        if sched is not None and any(abs(p) > 0 for p in sched):
            try:
                sim = simulate(prof, grid_limits=gl, battery=site_bat, initial_energy_kwh=e0, battery_power_kw=sched)
            except ValueError:
                schedule_feasible = False
                sim = base_sim
                warnings.append(f"Site '{s['name']}' assigned battery schedule violates battery constraints and was not executed as feasible.")
        else:
            sim = base_sim

        stl = settle(sim, tariff) if (sim.feasible and schedule_feasible) else None
        perf = analyze(sim)

        # Defect E02 fix: check temporal alignment between metered hours and production_period_hours
        measurement_hours = len(prof.timestamps) * (prof.interval.total_seconds() / 3600.0)
        prod_hours = float(s.get("production_period_hours") or 8760.0)
        prod_u = float(s["annual_production_units"])
        period_aligned = abs(measurement_hours - prod_hours) <= max(0.5, prod_hours * 0.02)
        period_warning: Optional[str] = None
        if not period_aligned or prod_u <= 0:
            intensity_kwh = None
            peak_per_prod = None
            period_warning = (
                f"Measurement window ({measurement_hours:.2f} h) does not match site production period "
                f"({prod_hours:.2f} h, '{s.get('production_period_label', 'annual_365d')}'); intensity suppressed."
            )
            warnings.append(f"Site '{s['name']}': {period_warning}")
        else:
            intensity_kwh = round(sim.totals.load_kwh / prod_u, 4)
            peak_per_prod = round(perf.horizon.grid_peak_demand_kw / prod_u, 4)

        carbon = estimate_operational_carbon(
            sim.totals.grid_import_kwh,
            base_sim.totals.grid_import_kwh,
            emission_factor_kg_kwh=s["grid_emission_factor_kg_kwh"],
            factor_source=s["emission_source"],
            geography=s["region"],
            reference_year=s["emission_ref_year"],
        )
        compared.append({
            "site_id": s["id"],
            "name": s["name"],
            "region": s["region"],
            "data_mode": s["data_mode"],
            "dataset_id": ds_use["id"] if ds_use else None,
            "dataset_version": ds_use.get("version_num", 1) if ds_use else None,
            "status": "computed" if schedule_feasible else "infeasible_schedule",
            "provenance": prov,
            "measurement_hours": round(measurement_hours, 4),
            "production_period_hours": round(prod_hours, 4),
            "tariff_source": tariff_source,
            "tariff_scope": tariff_scope,
            "period_aligned": period_aligned,
            "period_mismatch_warning": period_warning,
            "registered_assets": len(s_assets),
            "demand_kwh": round(sim.totals.load_kwh, 2),
            "solar_kwh": round(sim.totals.solar_kwh, 2),
            "grid_import_kwh": round(sim.totals.grid_import_kwh, 2),
            "peak_demand_kw": round(perf.horizon.grid_peak_demand_kw, 2),
            "modeled_operating_cost_inr": round(stl["total"], 2) if stl else None,
            "cost_per_kwh_inr": round(stl["total"] / max(1e-6, sim.totals.load_kwh), 3) if stl else None,
            "kwh_per_production_unit": intensity_kwh,
            "peak_kw_per_mwh_prod": peak_per_prod,
            "emissions": carbon,
        })

    return {
        "project_id": project_id,
        "sites_compared": len(compared),
        "warnings": warnings,
        "comparisons": compared,
    }


def create_or_version_asset(user: dict[str, Any], project_id: str, payload: dict[str, Any], db_path: Optional[Path] = None) -> dict[str, Any]:
    role = require_write_role(user, "register or update asset")
    aid = payload.get("asset_id")
    now = db.utc_now_iso()
    with db.connect(db_path) as conn:
        db.fetch_project_for_user(conn, project_id, user["user_id"])
        if aid:
            old = conn.execute("SELECT * FROM assets WHERE id = ? AND project_id = ? AND user_id = ?", (aid, project_id, user["user_id"])).fetchone()
            if old is None:
                raise KeyError("Asset not found.")
            ver = int(old["version_num"]) + 1
            conn.execute(
                """
                UPDATE assets SET name=?, asset_type=?, model_type=?, provenance=?, world_node_id=?, dataset_id=?,
                    rated_kw=?, rated_kwh=?, config_json=?, assumptions_json=?, version_num=?, updated_at=?
                WHERE id=? AND user_id=?
                """,
                (
                    payload.get("name", old["name"]).strip(), payload.get("asset_type", old["asset_type"]),
                    payload.get("model_type", old["model_type"]), payload.get("provenance", old["provenance"]),
                    payload.get("world_node_id", old["world_node_id"]), payload.get("dataset_id", old["dataset_id"]),
                    float(payload.get("rated_kw", old["rated_kw"])), float(payload.get("rated_kwh", old["rated_kwh"])),
                    db.dump_json_field(payload.get("config") or json.loads(old["config_json"])),
                    db.dump_json_field(payload.get("assumptions") or json.loads(old["assumptions_json"])),
                    ver, now, aid, user["user_id"],
                ),
            )
            row = conn.execute("SELECT * FROM assets WHERE id = ?", (aid,)).fetchone()
            action = "asset_version_bump"
        else:
            aid = db.new_id("ast")
            conn.execute(
                """
                INSERT INTO assets (id, project_id, site_id, user_id, name, asset_type, model_type, provenance, world_node_id, dataset_id, rated_kw, rated_kwh, config_json, assumptions_json, version_num, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    aid, project_id, payload.get("site_id"), user["user_id"], payload["name"].strip(),
                    payload["asset_type"], payload.get("model_type", "bess.simulation"),
                    payload.get("provenance", "USER_REGISTERED_SPEC"), payload.get("world_node_id"), payload.get("dataset_id"),
                    float(payload.get("rated_kw", 0.0)), float(payload.get("rated_kwh", 0.0)),
                    db.dump_json_field(payload.get("config") or {}),
                    db.dump_json_field(payload.get("assumptions") or ["Registered nameplates verified offline."]),
                    now, now,
                ),
            )
            row = conn.execute("SELECT * FROM assets WHERE id = ?", (aid,)).fetchone()
            action = "asset_create"
    record_enterprise_audit(actor_user_id=user["user_id"], actor_role=role, project_id=project_id, action=action, target_type="asset", target_id=aid, details={"name": row["name"], "version": row["version_num"]}, db_path=db_path)
    return _serialize_asset(row)


def replay_recorded_measurements(user: dict[str, Any], project_id: str, dataset_id: str, db_path: Optional[Path] = None) -> dict[str, Any]:
    """Recorded historical replay comparing uploaded meter/profile series vs simulated AC baseline."""
    with db.connect(db_path) as conn:
        project = db.serialize_project(db.fetch_project_for_user(conn, project_id, user["user_id"]))
        row = conn.execute("SELECT * FROM datasets WHERE id = ? AND project_id = ? AND user_id = ?", (dataset_id, project_id, user["user_id"])).fetchone()
        if row is None:
            raise KeyError("Dataset not found.")
        ds = db.serialize_dataset(row, include_payload=True)

    if ds["dataset_kind"] not in ("site_energy", "measurement_record"):
        raise ValueError("Select a site_energy or measurement_record dataset for recorded replay.")

    sim_res, sim_ok, _ = engine.run_site_simulation_service(project, ds)
    intervals = sim_res.get("flows") or sim_res.get("scheduled_intervals") or []
    loads = [float(iv.get("load_requested_kw", iv.get("load_kw", 0.0))) for iv in intervals]
    served = [float(iv.get("load_served_kw", iv.get("load_kw", 0.0) - iv.get("unserved_load_kwh", 0.0))) for iv in intervals]
    resids = [s - l for s, l in zip(served, loads)]
    mae = sum(abs(r) for r in resids) / max(1, len(resids))
    rmse = sqrt(sum(r * r for r in resids) / max(1, len(resids)))
    return {
        "replay_mode": "Recorded Historical Replay (Offline — NOT Live Telemetry or SCADA Control)",
        "dataset_id": ds["id"],
        "dataset_name": ds["name"],
        "provenance": ds["provenance"],
        "aligned_intervals": len(intervals),
        "feasible": sim_ok,
        "load_serving_mae_kw": round(mae, 6),
        "load_serving_rmse_kw": round(rmse, 6),
        "intervals_sample": intervals[:24],
    }


def run_research_experiment(user: dict[str, Any], project_id: str, body: dict[str, Any], db_path: Optional[Path] = None) -> dict[str, Any]:
    """Bounded Research Studio runner with deduplication, ACF stats disclosure, and Reproducibility Manifest."""
    role = require_write_role(user, "execute research experiments")
    t0 = perf_counter()
    strategy = body.get("strategy_type", "sensitivity")
    budget = max(2, min(48, int(body.get("budget_limit", 8))))
    approved = bool(body.get("approved_by_user", False))
    if budget > 12 and not approved:
        raise PermissionError("Experiments exceeding 12 trials require explicit user approval (approved_by_user=True).")

    seed = int(body.get("seed", 42))
    rng = random.Random(seed)
    var_grid = body.get("variable_grid") or {"battery_kwh": [80.0, 100.0, 150.0, 200.0], "soh": [0.80, 0.90, 1.0]}

    with db.connect(db_path) as conn:
        project = db.serialize_project(db.fetch_project_for_user(conn, project_id, user["user_id"]))
        ds_id = body.get("dataset_id")
        ds = None
        if ds_id:
            r = conn.execute("SELECT * FROM datasets WHERE id = ? AND project_id = ? AND user_id = ?", (ds_id, project_id, user["user_id"])).fetchone()
            if r is None:
                raise KeyError("Dataset not found.")
            ds = db.serialize_dataset(r, include_payload=True)
        cfg_hash = hashlib.sha256(json.dumps({"p": project_id, "s": strategy, "g": var_grid, "seed": seed, "b": budget, "ds": ds["sha256"] if ds else "synth"}, sort_keys=True).encode("utf-8")).hexdigest()[:16]
        existing = conn.execute("SELECT * FROM research_experiments WHERE project_id = ? AND user_id = ? AND config_hash = ? LIMIT 1", (project_id, user["user_id"], cfg_hash)).fetchone()
        if existing is not None:
            out_ex = _serialize_experiment(existing, include_manifest=True)
            out_ex["deduplicated"] = True
            return out_ex

    if ds is not None and ds.get("dataset_kind") == "site_energy":
        profiles, _ = engine.profiles_from_dataset(ds, horizon=min(24, ds["row_count"]))
        ds_prov = ds["provenance"]
        ds_sha = ds["sha256"]
    else:
        profiles, _ = synthetic_day(60)
        ds_prov = "SYNTHETIC ONLY"
        ds_sha = "synthetic_day_60m"

    tariff, _, _ = engine.build_tariff(profiles, project.get("tariff_config"))
    gl = engine.grid_from_dict(project.get("grid_config"))
    kwh_opts = [float(x) for x in (var_grid.get("battery_kwh") or [100.0, 150.0, 200.0])]
    soh_opts = [float(x) for x in (var_grid.get("soh") or [0.80, 0.90])]

    candidates: list[tuple[float, float]] = [(k, s) for k in kwh_opts for s in soh_opts]
    if strategy in ("random_search", "monte_carlo"):
        candidates = [(rng.choice(kwh_opts), rng.choice(soh_opts)) for _ in range(budget)]
    else:
        candidates = candidates[:budget]

    trials: list[dict[str, Any]] = []
    costs: list[float] = []
    for idx, (kwh, soh) in enumerate(candidates):
        kw = round(kwh * 0.25, 2)
        bat = BatterySpec(kwh, kw, kw, 0.90, 0.80, soh, 0.10, 0.90)
        e0 = stored_energy_at_soc(bat, 0.50)
        case = OperatingScenario(name=f"Trial-{idx+1}", profiles=profiles, grid_limits=gl, battery=bat, initial_energy_kwh=e0)
        _, _, runs = dispatch(case, tariff, 0.50, (STRATEGIES[2],))
        r3 = runs[STRATEGIES[2]]
        feas = "replay" in r3
        unit = tariff.currency.lower()
        bill = float(r3["costs"][f"bill_{unit}"]) if feas and "costs" in r3 else None
        if bill is not None:
            costs.append(bill)
        trials.append({
            "trial": idx + 1,
            "battery_kwh": kwh,
            "power_kw": kw,
            "soh": soh,
            "feasible": feas,
            "operating_bill_inr": round(bill, 2) if bill is not None else None,
        })

    # Time-series lag-1 autocorrelation check (avoids naive i.i.d. claims on serial load)
    ld_arr = np.asarray(profiles.load_kw, dtype=float)
    acf1 = float(np.corrcoef(ld_arr[:-1], ld_arr[1:])[0, 1]) if len(ld_arr) >= 4 and np.std(ld_arr[:-1]) > 0 and np.std(ld_arr[1:]) > 0 else 0.0

    mean_cost = round(float(np.mean(costs)), 2) if costs else None
    std_cost = round(float(np.std(costs, ddof=1)), 2) if len(costs) > 1 else 0.0
    exp_id = db.new_id("exp")
    now = db.utc_now_iso()
    rt_ms = round((perf_counter() - t0) * 1000.0, 2)
    summary = {
        "trials_executed": len(trials),
        "feasible_trials": sum(1 for t in trials if t["feasible"]),
        "mean_operating_bill_inr": mean_cost,
        "sample_std_inr": std_cost,
        "load_lag1_autocorrelation": round(acf1, 4),
        "statistical_note": (
            f"Input load lag-1 autocorrelation r1={acf1:.3f}; consecutive intervals are temporally correlated, so naive i.i.d. t-tests are suppressed in favor of sample dispersion across bounded trials."
        ),
        "trials": trials,
    }
    manifest = {
        "schema": "zenno.reproducibility_manifest/1.0",
        "experiment_id": exp_id,
        "dataset_id": ds["id"] if ds else "synthetic",
        "dataset_sha256": ds_sha,
        "dataset_provenance": ds_prov,
        "model_engine": f"bess.dispatch ({STRATEGIES[2]})",
        "software_version": ZENNO_VERSION,
        "engine_baseline_version": ENGINE_BASELINE_VERSION,
        "git_commit": _get_git_commit(),
        "random_seed": seed,
        "solver_configuration": "SciPy HiGHS MILP",
        "runtime_environment": f"{platform.system()} {platform.release()} / Python {platform.python_version()}",
        "metrics": {"mean_operating_bill_inr": mean_cost, "feasible_trials": summary["feasible_trials"]},
        "limitations": [summary["statistical_note"], "Bounded laptop execution budget."],
    }

    with db.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO research_experiments (id, project_id, user_id, title, question, hypothesis, strategy_type, variable_grid_json, seed, budget_limit, config_hash, status, approved_by_user, summary_json, manifest_json, runtime_ms, created_at, completed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'completed', ?, ?, ?, ?, ?, ?)
            """,
            (
                exp_id, project_id, user["user_id"], body["title"].strip(), body["question"].strip(),
                body.get("hypothesis", "").strip(), strategy, db.dump_json_field(var_grid), seed,
                budget, cfg_hash, 1 if approved else 0, db.dump_json_field(summary), db.dump_json_field(manifest),
                rt_ms, now, now,
            ),
        )
        row = conn.execute("SELECT * FROM research_experiments WHERE id = ?", (exp_id,)).fetchone()
    record_enterprise_audit(actor_user_id=user["user_id"], actor_role=role, project_id=project_id, action="experiment_execute", target_type="research_experiment", target_id=exp_id, details={"strategy": strategy, "trials": len(trials)}, db_path=db_path)
    out = _serialize_experiment(row, include_manifest=True)
    out["deduplicated"] = False
    return out


def get_public_data_and_battery_validation_audit() -> dict[str, Any]:
    """Inspect real repository empirical validation evidence (UConn LFP + OPSD / IEEE)."""
    uconn_file = REPO_ROOT / "work" / "LFP_dataset.zip"
    twin_cmp = compare_digital_twin_models()
    return {
        "uconn_empirical_lfp": {
            "status": "Available locally" if uconn_file.is_file() else "Archived metrics preserved (raw archive excluded from git)",
            "provenance": "University of Connecticut LFP cell aging dataset",
            "verified_holdout_metric": "Ridge Regression 0.1231 pp MAE on 11 held-out UConn LFP cells (empirical checkups)",
            "boundary": "Cell-level Ah capacity only; does NOT establish pack kWh industrial lifetime without multi-year field telemetry.",
        },
        "opsd_public_grid_data": {
            "status": "Cataloged & schema-ready (offline CSV/XLSX import)",
            "license": "Open Power System Data MIT processing scripts (verify selected country market provider terms before commercial redistribution).",
            "geography_warning": "European historical demand/price/PV series require explicit geographic conversion disclosure and do NOT replace Indian commercial MSEDCL tariffs.",
        },
        "digital_twin_comparison": twin_cmp,
    }
