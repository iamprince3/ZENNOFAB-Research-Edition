"""ZENNO FastAPI application, typed endpoints, capability guards, and static offline SPA hosting."""

import csv
from dataclasses import asdict
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import re
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from bess.experiment import default_inputs, scenario_names, scenario_template

from . import agents, auth, completeness, db, db_models, editions, engine, enterprise, glossary, importer, knowledge, llm_adapter, nexus_agents, reports, schemas, verifier
from .version import DESCRIPTION, ENGINE_BASELINE_VERSION, OWNER, PRODUCT_NAME, PROTOTYPE_NOTICE, TAGLINE, ZENNO_VERSION

REPO_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"


def _extract_token(request: Request, authorization: Optional[str] = Header(default=None)) -> Optional[str]:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    cookie_token = request.cookies.get(auth.SESSION_COOKIE_NAME)
    return cookie_token.strip() if cookie_token else None


def get_current_user(request: Request, authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
    token = _extract_token(request, authorization)
    user = auth.authenticate_token(token)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required or session expired.")
    # Application-wide RBAC write protection: read-only 'viewer' cannot mutate persistent resources
    if request.method in ("POST", "PATCH", "PUT", "DELETE") and user.get("rbac_role") == "viewer":
        path = request.url.path
        if path not in ("/api/auth/logout", "/api/copilot/ask", "/api/imports/inspect"):
            raise HTTPException(
                status_code=403,
                detail="Role 'viewer' is read-only across ZENNO; assign 'analyst', 'researcher', 'engineer', or 'administrator' to modify resources.",
            )
    return user


def _require_write_role(user: dict[str, Any], action_label: str) -> None:
    try:
        enterprise.require_write_role(user, action_label)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


def _require_project_and_capability(user: dict[str, Any], project_id: str, capability: Optional[str] = None, *, require_write: bool = False, action_label: str = "modify project resources") -> dict[str, Any]:
    if require_write:
        _require_write_role(user, action_label)
    with db.connect() as conn:
        try:
            row = db.fetch_project_for_user(conn, project_id, user["user_id"])
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        project = db.serialize_project(row)
    if capability and not editions.has_capability(project["edition"], capability):
        raise HTTPException(
            status_code=403,
            detail=f"Capability '{capability}' is not available in edition '{project['edition']}'. Switch editions to unlock it.",
        )
    return project


def _load_project_dataset(user_id: str, project_id: str, dataset_id: str) -> dict[str, Any]:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM datasets WHERE id = ? AND project_id = ? AND user_id = ?",
            (dataset_id, project_id, user_id),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Dataset not found in this project.")
    return db.serialize_dataset(row, include_payload=True)


def _save_analysis(
    *,
    user_id: str,
    project_id: str,
    analysis_type: str,
    title: str,
    edition_used: str,
    dataset_id: Optional[str],
    config: dict[str, Any],
    result: dict[str, Any],
    status_text: str,
    feasible: Optional[bool],
    runtime_ms: float,
    dataset: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    analysis_id = db.new_id("anl")
    now = db.utc_now_iso()
    ds_ver = int(dataset.get("version_num", 1)) if dataset else 1
    ds_sha = str(dataset.get("sha256", "")) if dataset else ""
    spec_payload = {
        "analysis_type": analysis_type,
        "dataset_id": dataset_id,
        "dataset_version": ds_ver,
        "dataset_sha256": ds_sha,
        "config": config,
        "software_version": ZENNO_VERSION,
    }
    spec_hash = hashlib.sha256(db.dump_json_field(spec_payload).encode("utf-8")).hexdigest()[:24]
    git_commit = enterprise._get_git_commit()
    verification = verifier.verify_analysis_record(
        analysis_type=analysis_type,
        dataset=dataset,
        result=result,
        feasible=feasible,
    )
    if verification["overall_status"] == "FAILED" or feasible is False:
        result_status = "INFEASIBLE" if feasible is False else "FAILED"
    else:
        result_status = "COMPLETED"

    snapshot_id = db.new_id("snap")
    if isinstance(result.get("solver_validation"), dict):
        result["solver_validation"]["input_snapshot_id"] = snapshot_id

    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO analyses (
                id, project_id, user_id, analysis_type, title, edition_used,
                dataset_id, config_json, result_json, status, feasible, runtime_ms, created_at,
                canonical_spec_hash, dataset_version, dataset_sha256, software_version, git_commit, verification_json, result_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                analysis_id,
                project_id,
                user_id,
                analysis_type,
                title,
                edition_used,
                dataset_id,
                db.dump_json_field(config),
                db.dump_json_field(result),
                status_text,
                None if feasible is None else (1 if feasible else 0),
                runtime_ms,
                now,
                spec_hash,
                ds_ver,
                ds_sha,
                ZENNO_VERSION,
                git_commit,
                db.dump_json_field(verification),
                result_status,
            ),
        )
        conn.execute(
            """
            INSERT INTO analysis_snapshots (
                id, analysis_id, project_id, user_id, canonical_spec_hash, snapshot_json, software_commit, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                snapshot_id,
                analysis_id,
                project_id,
                user_id,
                spec_hash,
                db.dump_json_field(spec_payload),
                git_commit,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO analysis_jobs (
                id, user_id, project_id, job_type, status, stage, progress_note,
                records_total, records_processed, elapsed_ms, spec_hash, result_analysis_id,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                db.new_id("job"),
                user_id,
                project_id,
                analysis_type,
                "FAILED" if result_status == "FAILED" else "COMPLETED",
                "verified" if result_status == "COMPLETED" else result_status.lower(),
                status_text,
                int(dataset.get("row_count") or 0) if dataset else 0,
                int(dataset.get("row_count") or 0) if dataset else 0,
                round(float(runtime_ms), 2),
                spec_hash,
                analysis_id,
                now,
                now,
            ),
        )
        conn.execute("UPDATE projects SET updated_at = ? WHERE id = ?", (now, project_id))
        row = conn.execute("SELECT * FROM analyses WHERE id = ?", (analysis_id,)).fetchone()
    return db.serialize_analysis(row, include_result=True)


def create_app() -> FastAPI:
    db.init_db()
    application = FastAPI(
        title=f"{PRODUCT_NAME} API",
        description=f"{DESCRIPTION} — {TAGLINE}",
        version=ZENNO_VERSION,
    )

    allowed_origins = [
        origin.strip()
        for origin in os.environ.get(
            "ZENNO_ALLOWED_ORIGINS",
            "http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:5173,http://localhost:5173",
        ).split(",")
        if origin.strip()
    ]
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ---- Health, Version, Editions, Glossary ----

    @application.get("/api/health")
    def api_health():
        return {
            "status": "ok",
            "product": PRODUCT_NAME,
            "version": ZENNO_VERSION,
            "tagline": TAGLINE,
            "offline_ready": True,
            "frontend_built": (FRONTEND_DIST / "index.html").is_file(),
        }

    @application.get("/api/version")
    def api_version():
        return {
            "product": PRODUCT_NAME,
            "tagline": TAGLINE,
            "description": DESCRIPTION,
            "owner": OWNER,
            "zenno_version": ZENNO_VERSION,
            "engine_baseline_version": ENGINE_BASELINE_VERSION,
            "prototype_notice": PROTOTYPE_NOTICE,
            "synthetic_scenarios": list(scenario_names()),
        }

    @application.get("/api/editions")
    def api_editions():
        return editions.serialize_all_editions()

    @application.get("/api/glossary")
    def api_glossary():
        return {"parameters": glossary.PARAMETER_GLOSSARY}

    @application.get("/api/workspace/prefs")
    def api_get_workspace_prefs(user: dict = Depends(get_current_user)):
        with db.connect() as conn:
            row = conn.execute(
                "SELECT prefs_json, updated_at FROM workspace_prefs WHERE user_id = ?",
                (user["user_id"],),
            ).fetchone()
        if row is None:
            return {"prefs": {"mode": "guided", "dock_open": True, "inspector_open": True, "graphics_quality": "MEDIUM"}, "updated_at": None}
        return {"prefs": json.loads(row["prefs_json"]), "updated_at": row["updated_at"]}

    @application.patch("/api/workspace/prefs")
    def api_patch_workspace_prefs(body: schemas.WorkspacePrefsRequest, user: dict = Depends(get_current_user)):
        now = db.utc_now_iso()
        with db.connect() as conn:
            row = conn.execute(
                "SELECT prefs_json FROM workspace_prefs WHERE user_id = ?",
                (user["user_id"],),
            ).fetchone()
            merged = json.loads(row["prefs_json"]) if row else {}
            merged.update(body.prefs or {})
            conn.execute(
                """
                INSERT INTO workspace_prefs (user_id, prefs_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET prefs_json = excluded.prefs_json, updated_at = excluded.updated_at
                """,
                (user["user_id"], db.dump_json_field(merged), now),
            )
        return {"prefs": merged, "updated_at": now}

    # ---- Authentication (Local Mode + Gated Online Mode) ----

    @application.get("/api/auth/status")
    def api_auth_status(request: Request, authorization: Optional[str] = Header(default=None)):
        caps = auth.auth_capabilities()
        token = _extract_token(request, authorization)
        session = auth.authenticate_token(token)
        return {"capabilities": caps, "authenticated": session is not None, "session": session}

    @application.get("/api/auth/local/profiles")
    def api_list_local_profiles():
        try:
            return {"profiles": auth.list_local_profiles()}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.post("/api/auth/local/profiles")
    def api_create_local_profile(body: schemas.LocalProfileCreateRequest, response: Response):
        try:
            user = auth.create_local_profile(body.display_name, body.organization, body.role_title)
            session = auth.login_local_profile(user["id"])
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        response.set_cookie(
            key=auth.SESSION_COOKIE_NAME,
            value=session["session_token"],
            httponly=True,
            samesite="lax",
            secure=os.environ.get("ZENNO_COOKIE_SECURE", "0") == "1",
            max_age=auth._session_ttl_hours() * 3600,
        )
        return session

    @application.post("/api/auth/local/login")
    def api_login_local(body: schemas.LocalLoginRequest, response: Response):
        try:
            session = auth.login_local_profile(body.user_id)
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        response.set_cookie(
            key=auth.SESSION_COOKIE_NAME,
            value=session["session_token"],
            httponly=True,
            samesite="lax",
            secure=os.environ.get("ZENNO_COOKIE_SECURE", "0") == "1",
            max_age=auth._session_ttl_hours() * 3600,
        )
        return session

    @application.post("/api/auth/online/request")
    def api_online_request(body: schemas.OnlineRequestOtpRequest):
        try:
            return auth.request_online_verification(body.email)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/api/auth/online/verify")
    def api_online_verify(body: schemas.OnlineVerifyOtpRequest, response: Response):
        try:
            session = auth.verify_online_login(
                challenge_id=body.challenge_id,
                otp_code=body.otp_code,
                link_token=body.link_token,
                display_name=body.display_name,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        response.set_cookie(
            key=auth.SESSION_COOKIE_NAME,
            value=session["session_token"],
            httponly=True,
            samesite="lax",
            secure=os.environ.get("ZENNO_COOKIE_SECURE", "0") == "1",
            max_age=auth._session_ttl_hours() * 3600,
        )
        return session

    @application.post("/api/auth/logout")
    def api_logout(request: Request, response: Response, authorization: Optional[str] = Header(default=None)):
        token = _extract_token(request, authorization)
        revoked = auth.logout_token(token)
        response.delete_cookie(auth.SESSION_COOKIE_NAME)
        return {"logged_out": True, "session_revoked": revoked}

    # ---- Projects CRUD & Persistence ----

    @application.get("/api/projects")
    def api_list_projects(include_archived: bool = False, user: dict = Depends(get_current_user)):
        with db.connect() as conn:
            sql = "SELECT * FROM projects WHERE user_id = ?"
            if not include_archived:
                sql += " AND archived = 0"
            sql += " ORDER BY updated_at DESC"
            rows = conn.execute(sql, (user["user_id"],)).fetchall()
            projects = []
            for r in rows:
                p = db.serialize_project(r)
                p["dataset_count"] = conn.execute("SELECT COUNT(*) FROM datasets WHERE project_id = ?", (p["id"],)).fetchone()[0]
                p["analysis_count"] = conn.execute("SELECT COUNT(*) FROM analyses WHERE project_id = ?", (p["id"],)).fetchone()[0]
                p["report_count"] = conn.execute("SELECT COUNT(*) FROM reports WHERE project_id = ?", (p["id"],)).fetchone()[0]
                projects.append(p)
        return {"projects": projects}

    @application.post("/api/projects")
    def api_create_project(body: schemas.ProjectCreateRequest, user: dict = Depends(get_current_user)):
        try:
            enterprise.require_write_role(user, "create projects")
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        try:
            ed = editions.validate_edition(body.edition)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        project_id = db.new_id("prj")
        now = db.utc_now_iso()
        default_grid = db.dump_json_field({"max_import_kw": None, "max_export_kw": None})
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (
                    id, user_id, name, objective, site_name, location, researcher, description,
                    analysis_type, analysis_period, data_source, notes, edition, archived,
                    battery_json, grid_json, tariff_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, NULL, ?, ?)
                """,
                (
                    project_id,
                    user["user_id"],
                    body.name.strip(),
                    body.objective.strip(),
                    body.site_name.strip() or body.name.strip(),
                    body.location.strip(),
                    body.researcher.strip() or user["display_name"],
                    body.description.strip(),
                    body.analysis_type.strip(),
                    body.analysis_period.strip(),
                    body.data_source.strip(),
                    body.notes.strip(),
                    ed,
                    default_grid,
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return {"project": db.serialize_project(row)}

    @application.get("/api/projects/{project_id}")
    def api_get_project(project_id: str, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id)
        with db.connect() as conn:
            ds = [
                db.serialize_dataset(r, include_payload=False)
                for r in conn.execute("SELECT * FROM datasets WHERE project_id = ? ORDER BY created_at DESC", (project_id,)).fetchall()
            ]
            an = [
                db.serialize_analysis(r, include_result=False)
                for r in conn.execute("SELECT * FROM analyses WHERE project_id = ? ORDER BY created_at DESC", (project_id,)).fetchall()
            ]
            rp = [
                db.serialize_report(r, include_snapshot=False)
                for r in conn.execute("SELECT * FROM reports WHERE project_id = ? ORDER BY created_at DESC", (project_id,)).fetchall()
            ]
        return {"project": project, "datasets": ds, "analyses": an, "reports": rp}

    @application.patch("/api/projects/{project_id}")
    def api_update_project(project_id: str, body: schemas.ProjectUpdateRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, require_write=True, action_label="update project")
        updates: dict[str, Any] = {"updated_at": db.utc_now_iso()}
        for field in (
            "name", "objective", "site_name", "location", "researcher", "description",
            "analysis_type", "analysis_period", "data_source", "notes",
        ):
            val = getattr(body, field)
            if val is not None:
                updates[field] = val.strip()
        if body.edition is not None:
            try:
                updates["edition"] = editions.validate_edition(body.edition)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        if body.archived is not None:
            updates["archived"] = 1 if body.archived else 0
        if body.battery_config is not None:
            try:
                b_dict = body.battery_config.model_dump()
                engine.battery_from_dict(b_dict)
                updates["battery_json"] = db.dump_json_field(b_dict)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        if body.grid_config is not None:
            try:
                g_dict = body.grid_config.model_dump()
                engine.grid_from_dict(g_dict)
                updates["grid_json"] = db.dump_json_field(g_dict)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        if body.tariff_config is not None:
            t_dict = body.tariff_config.model_dump()
            if t_dict["peak_start_utc"] >= t_dict["peak_end_utc"]:
                raise HTTPException(status_code=400, detail="Peak start hour must be strictly before peak end hour.")
            if min(t_dict["off_peak"], t_dict["peak"]) < t_dict["export_credit"]:
                raise HTTPException(status_code=400, detail="Import tariffs must cover the export credit.")
            updates["tariff_json"] = db.dump_json_field(t_dict)

        cols = ", ".join(f"{k} = ?" for k in updates)
        vals = list(updates.values()) + [project_id, user["user_id"]]
        with db.connect() as conn:
            conn.execute(f"UPDATE projects SET {cols} WHERE id = ? AND user_id = ?", vals)
            row = db.fetch_project_for_user(conn, project_id, user["user_id"])
        return {"project": db.serialize_project(row)}

    @application.post("/api/projects/{project_id}/duplicate")
    def api_duplicate_project(project_id: str, user: dict = Depends(get_current_user)):
        src = _require_project_and_capability(user, project_id, require_write=True, action_label="duplicate project")
        new_pid = db.new_id("prj")
        now = db.utc_now_iso()
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (
                    id, user_id, name, objective, site_name, location, researcher, description,
                    analysis_type, analysis_period, data_source, notes, edition, archived,
                    battery_json, grid_json, tariff_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
                """,
                (
                    new_pid,
                    user["user_id"],
                    f"{src['name']} (Copy)",
                    src["objective"],
                    src["site_name"],
                    src["location"],
                    src["researcher"],
                    src["description"],
                    src["analysis_type"],
                    src["analysis_period"],
                    src["data_source"],
                    src["notes"],
                    src["edition"],
                    db.dump_json_field(src["battery_config"]) if src["battery_config"] else None,
                    db.dump_json_field(src["grid_config"]),
                    db.dump_json_field(src["tariff_config"]) if src["tariff_config"] else None,
                    now,
                    now,
                ),
            )
            for ds in conn.execute("SELECT * FROM datasets WHERE project_id = ?", (project_id,)).fetchall():
                conn.execute(
                    """
                    INSERT INTO datasets (
                        id, project_id, user_id, name, dataset_kind, filename, source_format, provenance,
                        row_count, interval_minutes, start_utc, end_utc, sha256, validation_json, payload_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        db.new_id("dst"), new_pid, user["user_id"], ds["name"], ds["dataset_kind"],
                        ds["filename"], ds["source_format"], ds["provenance"], ds["row_count"],
                        ds["interval_minutes"], ds["start_utc"], ds["end_utc"], ds["sha256"],
                        ds["validation_json"], ds["payload_json"], now,
                    ),
                )
            row = db.fetch_project_for_user(conn, new_pid, user["user_id"])
        return {"project": db.serialize_project(row)}

    @application.delete("/api/projects/{project_id}")
    def api_delete_project(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, require_write=True, action_label="delete project")
        with db.connect() as conn:
            conn.execute("DELETE FROM projects WHERE id = ? AND user_id = ?", (project_id, user["user_id"]))
        return {"deleted": True, "project_id": project_id}

    # ---- Templates & Multi-Stage File Import ----

    @application.get("/api/templates/{kind}")
    def api_download_template(kind: str, format: str = "csv"):
        try:
            content, fname, mime = importer.generate_template(kind, format)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return Response(
            content=content,
            media_type=mime,
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    @application.post("/api/imports/inspect")
    async def api_inspect_import(
        file: UploadFile = File(...),
        sheet_name: Optional[str] = Form(default=None),
        user: dict = Depends(get_current_user),
    ):
        payload = await file.read()
        try:
            return importer.inspect_uploaded_file(file.filename or "upload.csv", payload, sheet_name=sheet_name)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.get("/api/mapping-templates")
    def api_list_mapping_templates(user: dict = Depends(get_current_user)):
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM mapping_templates WHERE user_id = ? ORDER BY created_at DESC",
                (user["user_id"],),
            ).fetchall()
        return {
            "templates": [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "dataset_kind": r["dataset_kind"],
                    "mapping": json.loads(r["mapping_json"]),
                    "timezone_name": r["timezone_name"],
                    "unit_policy": json.loads(r["unit_policy_json"]),
                    "created_at": r["created_at"],
                }
                for r in rows
            ]
        }

    @application.post("/api/mapping-templates")
    def api_save_mapping_template(body: schemas.MappingTemplateCreateRequest, user: dict = Depends(get_current_user)):
        _require_write_role(user, "save mapping template")
        tid = db.new_id("tpl")
        now = db.utc_now_iso()
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO mapping_templates (id, user_id, name, dataset_kind, mapping_json, timezone_name, unit_policy_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (tid, user["user_id"], body.name.strip(), body.dataset_kind, db.dump_json_field(body.mapping), body.timezone_name, db.dump_json_field(body.unit_policy), now),
            )
            r = conn.execute("SELECT * FROM mapping_templates WHERE id = ?", (tid,)).fetchone()
        return {
            "template": {
                "id": r["id"],
                "name": r["name"],
                "dataset_kind": r["dataset_kind"],
                "mapping": json.loads(r["mapping_json"]),
                "timezone_name": r["timezone_name"],
                "unit_policy": json.loads(r["unit_policy_json"]),
                "created_at": r["created_at"],
            }
        }

    @application.post("/api/projects/{project_id}/datasets/import")
    async def api_validate_and_save_dataset(
        project_id: str,
        file: UploadFile = File(...),
        dataset_name: str = Form(default=""),
        dataset_kind: str = Form(default="site_energy"),
        sheet_name: Optional[str] = Form(default=None),
        column_mapping_json: Optional[str] = Form(default=None),
        interval_minutes: Optional[float] = Form(default=None),
        assume_naive_utc: bool = Form(default=False),
        source_timezone: Optional[str] = Form(default=None),
        power_unit: str = Form(default="kW"),
        channel_units_json: Optional[str] = Form(default=None),
        missing_data_policy: str = Form(default="strict"),
        extraction_confirmed: bool = Form(default=False),
        site_id: Optional[str] = Form(default=None),
        confirm_save: bool = Form(default=True),
        user: dict = Depends(get_current_user),
    ):
        _require_project_and_capability(user, project_id, "file_import", require_write=confirm_save, action_label="import datasets")
        payload = await file.read()
        try:
            col_map = json.loads(column_mapping_json) if column_mapping_json else None
            ch_units = json.loads(channel_units_json) if channel_units_json else None
            parsed = importer.validate_and_parse_dataset(
                filename=file.filename or "upload.csv",
                payload=payload,
                dataset_kind=dataset_kind,
                sheet_name=sheet_name,
                column_mapping=col_map,
                interval_minutes=interval_minutes,
                assume_naive_utc=assume_naive_utc,
                source_timezone=source_timezone,
                power_unit=power_unit,
                channel_units=ch_units,
                missing_data_policy=missing_data_policy,
                extraction_confirmed=extraction_confirmed,
            )
        except (ValueError, json.JSONDecodeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if not confirm_save:
            return {"preview_validated": True, "dataset": {k: v for k, v in parsed.items() if k != "payload"}}

        if parsed.get("extraction_tier") in ("extracted_document", "experimental_adapter") and not extraction_confirmed:
            raise HTTPException(status_code=400, detail="Document/OCR extracted datasets require explicit extraction_confirmed=true before persisting.")

        ds_id = db.new_id("dst")
        now = db.utc_now_iso()
        label = dataset_name.strip() or Path(file.filename or "dataset").stem
        with db.connect() as conn:
            ver_row = conn.execute(
                "SELECT COALESCE(MAX(version_num), 0) AS mx FROM datasets WHERE project_id = ? AND user_id = ? AND name = ?",
                (project_id, user["user_id"], label),
            ).fetchone()
            ver_num = int(ver_row["mx"]) + 1 if ver_row else 1
            conn.execute(
                """
                INSERT INTO datasets (
                    id, project_id, user_id, name, dataset_kind, filename, source_format, provenance,
                    row_count, interval_minutes, start_utc, end_utc, sha256, validation_json, payload_json, created_at,
                    version_num, site_id, worksheet, normalized_sha256, source_timezone, quality_json, transformation_json, unmapped_channels_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ds_id, project_id, user["user_id"], label, parsed["dataset_kind"], parsed["filename"],
                    parsed["source_format"], parsed["provenance"], parsed["row_count"], parsed["interval_minutes"],
                    parsed["start_utc"], parsed["end_utc"], parsed["sha256"],
                    db.dump_json_field(parsed["validation"]), db.dump_json_field(parsed["payload"]), now,
                    ver_num, site_id, parsed.get("worksheet") or parsed["source_format"],
                    parsed.get("normalized_sha256") or parsed["sha256"], parsed.get("source_timezone", "UTC"),
                    db.dump_json_field(parsed.get("quality") or {}),
                    db.dump_json_field(parsed.get("transformation_history") or []),
                    db.dump_json_field(parsed.get("unmapped_channels") or []),
                ),
            )
            conn.execute(
                "UPDATE projects SET data_source = ?, updated_at = ? WHERE id = ?",
                (parsed["provenance"], now, project_id),
            )
            row = conn.execute("SELECT * FROM datasets WHERE id = ?", (ds_id,)).fetchone()
        return {"preview_validated": False, "dataset": db.serialize_dataset(row, include_payload=False)}

    @application.get("/api/projects/{project_id}/datasets/{dataset_id}/rows")
    def api_dataset_paginated_rows(
        project_id: str,
        dataset_id: str,
        offset: int = 0,
        limit: int = 200,
        user: dict = Depends(get_current_user),
    ):
        _require_project_and_capability(user, project_id)
        ds = _load_project_dataset(user["user_id"], project_id, dataset_id)
        pl = ds.get("payload") or {}
        stamps = pl.get("timestamps_utc") or []
        lim = max(1, min(2000, int(limit)))
        off = max(0, int(offset))
        end = min(len(stamps), off + lim)
        rows_out = []
        for idx in range(off, end):
            row_item = {
                "index": idx,
                "timestamp_utc": stamps[idx],
                "load_kw": pl.get("load_kw", [])[idx] if idx < len(pl.get("load_kw", [])) else None,
                "solar_kw": pl.get("solar_kw", [])[idx] if idx < len(pl.get("solar_kw", [])) else None,
                "battery_power_kw": pl.get("battery_power_kw", [])[idx] if idx < len(pl.get("battery_power_kw", [])) else None,
            }
            for ch in ("wind_kw", "import_price_inr_kwh", "export_price_inr_kwh", "ambient_temp_c"):
                if ch in pl and idx < len(pl[ch]):
                    row_item[ch] = pl[ch][idx]
            rows_out.append(row_item)
        cols_out = list(rows_out[0].keys()) if rows_out else ["index", "timestamp_utc", "load_kw", "solar_kw", "battery_power_kw"]
        return {
            "dataset_id": ds["id"],
            "total_rows": len(stamps),
            "offset": off,
            "limit": lim,
            "columns": cols_out,
            "rows": rows_out,
        }

    @application.post("/api/projects/{project_id}/datasets/manual")
    def api_manual_dataset(project_id: str, body: schemas.ManualDatasetRequest, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "manual_data_entry", require_write=True, action_label="save manual dataset")
        stream = StringIO(newline="")
        w = csv.writer(stream, lineterminator="\n")
        w.writerow(["start_utc", "load_kw", "solar_kw", "battery_power_kw"])
        for r in body.rows:
            w.writerow([r.start_utc, r.load_kw, r.solar_kw if r.solar_kw is not None else "", r.battery_power_kw if r.battery_power_kw is not None else ""])
        try:
            parsed = importer.validate_and_parse_dataset(
                filename="manual-entry.csv",
                payload=stream.getvalue().encode("utf-8"),
                dataset_kind="site_energy",
                interval_minutes=body.interval_minutes,
                assume_naive_utc=body.assume_naive_utc,
                source_timezone=body.source_timezone,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        parsed["provenance"] = "User manual data entry (measurement status unverified)"
        ds_id = db.new_id("dst")
        now = db.utc_now_iso()
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO datasets (
                    id, project_id, user_id, name, dataset_kind, filename, source_format, provenance,
                    row_count, interval_minutes, start_utc, end_utc, sha256, validation_json, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ds_id, project_id, user["user_id"], body.name.strip(), "site_energy", "manual-entry.csv",
                    "manual", parsed["provenance"], parsed["row_count"], parsed["interval_minutes"],
                    parsed["start_utc"], parsed["end_utc"], parsed["sha256"],
                    db.dump_json_field(parsed["validation"]), db.dump_json_field(parsed["payload"]), now,
                ),
            )
            row = conn.execute("SELECT * FROM datasets WHERE id = ?", (ds_id,)).fetchone()
        return {"dataset": db.serialize_dataset(row, include_payload=False)}

    @application.post("/api/projects/{project_id}/datasets/synthetic-demo")
    def api_load_explicit_synthetic_demo(
        project_id: str,
        body: schemas.ExplicitSyntheticLoadRequest,
        user: dict = Depends(get_current_user),
    ):
        """Explicitly load a clearly labeled synthetic benchmark dataset when requested by the user."""
        _require_project_and_capability(user, project_id, "project_management")
        try:
            scen = scenario_template(body.scenario_name, body.interval_minutes)
            defaults = default_inputs(body.scenario_name, body.interval_minutes)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        sched = scen.battery_power_kw or (0.0,) * len(scen.profiles.timestamps)
        stream = StringIO(newline="")
        w = csv.writer(stream, lineterminator="\n")
        w.writerow(["start_utc", "load_kw", "solar_kw", "battery_power_kw"])
        for t, l, s, p in zip(scen.profiles.timestamps, scen.profiles.load_kw, scen.profiles.solar_kw, sched):
            w.writerow([t.isoformat(), l, s, p])
        parsed = importer.validate_and_parse_dataset(
            filename=f"synthetic-{body.scenario_name.lower().replace(' ', '-')}.csv",
            payload=stream.getvalue().encode("utf-8"),
            dataset_kind="site_energy",
            interval_minutes=body.interval_minutes,
        )
        parsed["provenance"] = f"Explicit synthetic benchmark '{body.scenario_name}' ({body.interval_minutes}-min)"

        ds_id = db.new_id("dst")
        now = db.utc_now_iso()
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO datasets (
                    id, project_id, user_id, name, dataset_kind, filename, source_format, provenance,
                    row_count, interval_minutes, start_utc, end_utc, sha256, validation_json, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ds_id, project_id, user["user_id"], f"Synthetic · {body.scenario_name}", "site_energy",
                    parsed["filename"], "synthetic_benchmark", parsed["provenance"], parsed["row_count"],
                    parsed["interval_minutes"], parsed["start_utc"], parsed["end_utc"], parsed["sha256"],
                    db.dump_json_field(parsed["validation"]), db.dump_json_field(parsed["payload"]), now,
                ),
            )
            if body.include_battery_preset:
                b_dict = asdict(defaults.battery) if defaults.battery else None
                if b_dict is not None:
                    b_dict["enabled"] = True
                    b_dict["initial_soc"] = defaults.initial_soc
                    b_dict["temperature_c"] = 25.0
                    b_dict["replacement_inr_per_kwh"] = 18000.0
                g_dict = asdict(defaults.grid_limits)
                conn.execute(
                    "UPDATE projects SET battery_json = ?, grid_json = ?, data_source = ?, updated_at = ? WHERE id = ?",
                    (
                        db.dump_json_field(b_dict) if b_dict else None,
                        db.dump_json_field(g_dict),
                        parsed["provenance"],
                        now,
                        project_id,
                    ),
                )
            ds_row = conn.execute("SELECT * FROM datasets WHERE id = ?", (ds_id,)).fetchone()
            proj_row = db.fetch_project_for_user(conn, project_id, user["user_id"])
        return {
            "dataset": db.serialize_dataset(ds_row, include_payload=False),
            "project": db.serialize_project(proj_row),
        }

    @application.get("/api/projects/{project_id}/datasets/{dataset_id}")
    def api_get_dataset(project_id: str, dataset_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id)
        return {"dataset": _load_project_dataset(user["user_id"], project_id, dataset_id)}

    @application.get("/api/projects/{project_id}/datasets/{dataset_id}/validation-report")
    def api_download_validation_report(project_id: str, dataset_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id)
        ds = _load_project_dataset(user["user_id"], project_id, dataset_id)
        report = {
            "schema": "zenno.validation_report/1",
            "dataset_id": ds["id"],
            "name": ds["name"],
            "filename": ds["filename"],
            "dataset_kind": ds["dataset_kind"],
            "provenance": ds["provenance"],
            "sha256": ds["sha256"],
            "validation": ds["validation"],
        }
        return Response(
            content=json.dumps(report, indent=2).encode("utf-8"),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="validation-{ds["id"]}.json"'},
        )

    @application.post("/api/projects/{project_id}/datasets/confirm-tariff")
    def api_confirm_tariff_sheet(
        project_id: str, body: schemas.ConfirmTariffSheetRequest, user: dict = Depends(get_current_user)
    ):
        _require_project_and_capability(user, project_id, "tariff_sheet_import")
        if not body.confirmed:
            raise HTTPException(status_code=400, detail="Manual confirmation is required before saving billing tariff fields.")
        if body.peak_start_utc >= body.peak_end_utc:
            raise HTTPException(status_code=400, detail="Peak start UTC hour must precede peak end UTC hour.")
        if min(body.off_peak, body.peak) < body.export_credit:
            raise HTTPException(status_code=400, detail="Import rates must be at least equal to export credit.")
        _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        t_dict = {
            "tariff_kind": "Custom INR",
            "off_peak": body.off_peak,
            "peak": body.peak,
            "peak_start_utc": body.peak_start_utc,
            "peak_end_utc": body.peak_end_utc,
            "export_credit": body.export_credit,
            "demand_charge": body.demand_charge,
            "replacement_per_kwh": body.replacement_per_kwh,
            "power_factor": 0.95,
        }
        with db.connect() as conn:
            conn.execute(
                "UPDATE projects SET tariff_json = ?, updated_at = ? WHERE id = ? AND user_id = ?",
                (db.dump_json_field(t_dict), db.utc_now_iso(), project_id, user["user_id"]),
            )
            row = db.fetch_project_for_user(conn, project_id, user["user_id"])
        return {"project": db.serialize_project(row)}

    @application.post("/api/projects/{project_id}/datasets/{dataset_id}/to-site-energy")
    def api_convert_measurement_to_site(
        project_id: str,
        dataset_id: str,
        body: dict[str, Any],
        user: dict = Depends(get_current_user),
    ):
        _require_project_and_capability(user, project_id, "measurement_import")
        ds = _load_project_dataset(user["user_id"], project_id, dataset_id)
        try:
            interval_minutes = int(body.get("interval_minutes", 60))
            assume_solar_zero = bool(body.get("assume_solar_zero", True))
            parsed = importer.convert_measurement_dataset_to_site_energy(
                ds, interval_minutes=interval_minutes, assume_solar_zero=assume_solar_zero
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        new_id = db.new_id("dst")
        now = db.utc_now_iso()
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO datasets (
                    id, project_id, user_id, name, dataset_kind, filename, source_format, provenance,
                    row_count, interval_minutes, start_utc, end_utc, sha256, validation_json, payload_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id, project_id, user["user_id"], f"{ds['name']} (Site Energy)", "site_energy",
                    parsed["filename"], "measurement_adapter", parsed["provenance"], parsed["row_count"],
                    parsed["interval_minutes"], parsed["start_utc"], parsed["end_utc"], parsed["sha256"],
                    db.dump_json_field(parsed["validation"]), db.dump_json_field(parsed["payload"]), now,
                ),
            )
            conn.execute(
                "UPDATE projects SET data_source = ?, updated_at = ? WHERE id = ?",
                (parsed["provenance"], now, project_id),
            )
            row = conn.execute("SELECT * FROM datasets WHERE id = ?", (new_id,)).fetchone()
        return {"dataset": db.serialize_dataset(row, include_payload=False)}

    # ---- Scientific Engineering Calculations ----

    @application.post("/api/projects/{project_id}/battery-step")
    def api_battery_step(project_id: str, body: schemas.BatteryStepRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "battery_step")
        try:
            res = engine.run_battery_step_eval(project.get("battery_config") or {}, body.power_kw, body.duration_minutes)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"step": res}

    @application.post("/api/projects/{project_id}/simulate")
    def api_run_simulation(project_id: str, body: schemas.SimulationRunRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "site_simulation", require_write=True, action_label="run simulation")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        try:
            result, feasible, runtime_ms = engine.run_site_simulation_service(
                project,
                ds,
                body.schedule_override,
                start_index=body.start_index,
                horizon=body.horizon,
                allow_clipping=body.allow_clipping,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        immutable_config = {
            "dataset_id": ds["id"],
            "dataset_version": ds.get("version_num", 1),
            "dataset_sha256": ds.get("sha256", ""),
            "analysis_period": {"start_utc": result["coverage"]["actual_start_utc"], "end_utc": result["coverage"]["actual_end_utc"]},
            "model_id": "bess.simulation",
            "model_version": result.get("engine_version"),
            "battery_config": project.get("battery_config"),
            "grid_config": project.get("grid_config"),
            "tariff_config": project.get("tariff_config"),
            "schedule_override": body.schedule_override,
            "start_index": body.start_index,
            "horizon": body.horizon,
            "allow_clipping": body.allow_clipping,
            "processing_policy": (ds.get("validation") or {}).get("missing_data_policy", "strict"),
            "software_version": ZENNO_VERSION,
        }
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="simulation",
            title=body.title or f"Site Simulation · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            dataset=ds,
            config=immutable_config,
            result=result,
            status_text="Feasible" if feasible else "Infeasible · Diagnostic",
            feasible=feasible,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/analyses/{analysis_id}/reproduce")
    def api_reproduce_analysis(project_id: str, analysis_id: str, user: dict = Depends(get_current_user)):
        """Re-run a historical saved analysis strictly using its frozen immutable snapshot (Defect R01)."""
        project = _require_project_and_capability(user, project_id)
        with db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM analyses WHERE id = ? AND project_id = ? AND user_id = ?",
                (analysis_id, project_id, user["user_id"]),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Analysis not found.")
        orig = db.serialize_analysis(row, include_result=True)
        cfg = orig.get("config") or {}
        ds_id = orig.get("dataset_id") or cfg.get("dataset_id")
        if orig["analysis_type"] == "simulation" and ds_id:
            ds = _load_project_dataset(user["user_id"], project_id, ds_id)
            frozen_proj = dict(project)
            if "battery_config" in cfg:
                frozen_proj["battery_config"] = cfg["battery_config"]
            if "grid_config" in cfg:
                frozen_proj["grid_config"] = cfg["grid_config"]
            if "tariff_config" in cfg:
                frozen_proj["tariff_config"] = cfg["tariff_config"]
            rep_res, rep_ok, _ = engine.run_site_simulation_service(
                frozen_proj,
                ds,
                cfg.get("schedule_override"),
                start_index=int(cfg.get("start_index", 0)),
                horizon=cfg.get("horizon"),
                allow_clipping=bool(cfg.get("allow_clipping", False)),
            )
            orig_diff = (orig.get("result") or {}).get("settlement_diff")
            rep_diff = rep_res.get("settlement_diff")
            parity_ok = (orig_diff == rep_diff) or (orig_diff is not None and rep_diff is not None and abs(float(orig_diff) - float(rep_diff)) < 1e-6)
            return {
                "reproducible": parity_ok and (rep_ok == orig["feasible"]),
                "original_analysis_id": orig["id"],
                "canonical_spec_hash": orig.get("canonical_spec_hash"),
                "original_settlement_diff": orig_diff,
                "reproduced_settlement_diff": rep_diff,
                "reproduced_result": rep_res,
            }
        raise HTTPException(status_code=400, detail=f"Reproduction replay currently implemented for 'simulation' snapshots (got '{orig['analysis_type']}').")

    @application.post("/api/projects/{project_id}/dispatch")
    def api_run_dispatch(project_id: str, body: schemas.DispatchRunRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "economic_dispatch")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        cfg = body.model_dump()
        try:
            result, feasible, runtime_ms = engine.run_economic_dispatch_service(project, ds, cfg)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="dispatch",
            title=body.title or f"Economic Dispatch · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            dataset=ds,
            config=cfg,
            result=result,
            status_text="Optimal schedules certified" if feasible else "Strategies infeasible",
            feasible=feasible,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/degradation")
    def api_run_degradation(project_id: str, body: schemas.DegradationRunRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "degradation_analysis")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        cfg = body.model_dump()
        try:
            result, feasible, runtime_ms = engine.run_degradation_service(project, ds, cfg)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="degradation",
            title=body.title or f"Degradation Projection · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            config=cfg,
            result=result,
            status_text="Completed (hypothetical linear model)",
            feasible=feasible,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/uncertainty")
    def api_run_uncertainty(project_id: str, body: schemas.RiskStudyRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "forecast_uncertainty")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        cfg = body.model_dump()
        try:
            result, feasible, runtime_ms = engine.run_uncertainty_service(project, ds, cfg)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="uncertainty",
            title=body.title or f"Uncertainty & Stress Study · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            config=cfg,
            result=result,
            status_text=f"Completed ({body.count} draws + 3 stresses)",
            feasible=feasible,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/adaptive")
    def api_run_adaptive(project_id: str, body: schemas.RiskStudyRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "adaptive_dispatch")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        cfg = body.model_dump()
        try:
            result, feasible, runtime_ms = engine.run_adaptive_service(project, ds, cfg)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="adaptive",
            title=body.title or f"Adaptive Rolling Dispatch · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            config=cfg,
            result=result,
            status_text=f"Completed ({body.count} draws + 3 stresses)",
            feasible=feasible,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/robust")
    def api_run_robust(project_id: str, body: schemas.RiskStudyRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "robust_optimization")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        cfg = body.model_dump()
        try:
            result, feasible, runtime_ms = engine.run_robust_service(project, ds, cfg)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="robust",
            title=body.title or f"Robust S4 Optimization · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            config=cfg,
            result=result,
            status_text=f"Completed ({body.count} held-out draws)",
            feasible=feasible,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/ml-health")
    def api_run_ml_health(project_id: str, body: schemas.MlHealthRequest, user: dict = Depends(get_current_user)):
        cap = "hybrid_model" if body.include_hybrid else "battery_ml"
        project = _require_project_and_capability(user, project_id, cap)
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        try:
            result, ok, runtime_ms = engine.run_ml_health_service(ds, include_hybrid=body.include_hybrid)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="hybrid" if body.include_hybrid else "ml_health",
            title=body.title or f"{'Hybrid' if body.include_hybrid else 'Cell Capacity ML'} · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            config=body.model_dump(),
            result=result,
            status_text=f"Selected {result['selected_model']}",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/scientific-validation")
    def api_run_scientific_validation(project_id: str, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "scientific_validation")
        with db.connect() as conn:
            an_rows = conn.execute(
                "SELECT * FROM analyses WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC",
                (project_id, user["user_id"]),
            ).fetchall()
            analyses = [db.serialize_analysis(r, include_result=True) for r in an_rows]
        result, ok, runtime_ms = engine.run_scientific_validation_service(project, analyses)
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="validation",
            title="Scientific Ledger & Analytical Benchmark Audit",
            edition_used=project["edition"],
            dataset_id=None,
            config={},
            result=result,
            status_text="All analytical benchmarks passed" if ok else "Validation issues detected",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    # ---- ZENNO 3.0 Energy Planning Intelligence ----

    @application.post("/api/projects/{project_id}/planning/size")
    def api_planning_size(project_id: str, body: schemas.PlanningSizingRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "planning_sizing")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        try:
            result, ok, runtime_ms = engine.run_planning_sizing_service(project, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="planning_sizing",
            title=body.title or f"Battery Sizing · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            config=body.model_dump(),
            result=result,
            status_text=result["sizing_status"],
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/planning/configs")
    def api_planning_configs(project_id: str, body: schemas.PlanningConfigsRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "planning_economics")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        try:
            result, ok, runtime_ms = engine.run_planning_configs_service(project, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="planning_configs",
            title=body.title or f"Solar + BESS Lifecycle Economics · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            config=body.model_dump(),
            result=result,
            status_text=f"Best NPV: {result.get('recommended_by_npv') or 'Unavailable'}",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/planning/pareto")
    def api_planning_pareto(project_id: str, body: schemas.PlanningParetoRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "planning_pareto")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        try:
            result, ok, runtime_ms = engine.run_planning_pareto_service(project, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="planning_pareto",
            title=body.title or f"Multi-Objective Capacity Pareto · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            config=body.model_dump(),
            result=result,
            status_text=f"{result['pareto_count']} Pareto-optimal of {result['feasible_count']} feasible",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/planning/sensitivity")
    def api_planning_sensitivity(project_id: str, body: schemas.PlanningSensitivityRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "planning_sensitivity")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        try:
            result, ok, runtime_ms = engine.run_planning_sensitivity_service(project, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="planning_sensitivity",
            title=body.title or f"Investment Sensitivity & Scenarios · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            config=body.model_dump(),
            result=result,
            status_text=f"Base NPV {result['scenarios']['Base'].get('npv')}",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    # ---- ZENNO 4.0 Battery Digital Twin ----

    @application.get("/api/projects/{project_id}/digital-twin/validation-status")
    def api_twin_validation_status(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "digital_twin_sim")
        with db.connect() as conn:
            ds_rows = conn.execute(
                "SELECT * FROM datasets WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC",
                (project_id, user["user_id"]),
            ).fetchall()
            datasets = [db.serialize_dataset(r, include_payload=False) for r in ds_rows]
        return engine.get_twin_validation_status_service(datasets)

    @application.post("/api/projects/{project_id}/digital-twin/simulate")
    def api_twin_simulate(project_id: str, body: schemas.TwinSimulateRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "digital_twin_sim")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id) if body.dataset_id else None
        try:
            result, ok, runtime_ms = engine.run_twin_simulation_service(project, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="twin_simulation",
            title=body.title or f"Digital Twin {result['model_type']} · {result['protocol']}",
            edition_used=project["edition"],
            dataset_id=ds["id"] if ds else None,
            config=body.model_dump(),
            result=result,
            status_text=f"Peak T {result['summary']['peak_temperature_c']}°C",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/digital-twin/soc-estimate")
    def api_twin_soc(project_id: str, body: schemas.TwinSocEstimateRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "digital_twin_soc")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id) if body.dataset_id else None
        try:
            result, ok, runtime_ms = engine.run_twin_soc_service(project, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="twin_soc",
            title=body.title or f"Causal SOC Benchmark · {result['protocol']}",
            edition_used=project["edition"],
            dataset_id=ds["id"] if ds else None,
            config=body.model_dump(),
            result=result,
            status_text="EKF/UKF PSD-stable" if ok else "Covariance check triggered",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/digital-twin/identify")
    def api_twin_identify(project_id: str, body: schemas.TwinIdentifyRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "digital_twin_estimation")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id) if body.dataset_id else None
        try:
            result, ok, runtime_ms = engine.run_twin_identify_service(project, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="twin_identification",
            title=body.title or f"Parameter ID ({result['model_type']}) · {result['protocol']}",
            edition_used=project["edition"],
            dataset_id=ds["id"] if ds else None,
            config=body.model_dump(),
            result=result,
            status_text=f"Holdout RMSE {result['holdout_metrics']['rmse_mv']:.2f} mV",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    # ---- ZENNO 5.0 Predictive Intelligence Endpoints ----

    @application.post("/api/projects/{project_id}/predictive/forecast")
    def api_predictive_forecast(project_id: str, body: schemas.PredictiveForecastRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "predictive_forecasting")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        try:
            result, ok, runtime_ms = engine.run_predictive_forecast_service(project, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="predictive_forecast",
            title=body.title or f"{body.horizon_hours}h Forecast ({body.target}) · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            config=body.model_dump(),
            result=result,
            status_text=f"{result['selected_model_name']} | Trust: {result['trust']['trust_state']}",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/predictive/anomaly")
    def api_predictive_anomaly(project_id: str, body: schemas.PredictiveAnomalyRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "predictive_anomaly")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id) if body.dataset_id else None
        try:
            result, ok, runtime_ms = engine.run_predictive_anomaly_service(project, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="predictive_anomaly",
            title=body.title or f"Battery Anomaly Scan ({result['provenance']})",
            edition_used=project["edition"],
            dataset_id=ds["id"] if ds else None,
            config=body.model_dump(),
            result=result,
            status_text=f"{result['summary']['total_flagged_steps']} anomaly step(s)",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/predictive/counterfactual")
    def api_predictive_counterfactual(project_id: str, body: schemas.PredictiveCounterfactualRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "predictive_counterfactual")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        try:
            result, ok, runtime_ms = engine.run_predictive_counterfactual_service(project, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="predictive_counterfactual",
            title=body.title or f"Counterfactual Studio · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            config=body.model_dump(),
            result=result,
            status_text=f"{len(result['scenarios'])} counterfactuals evaluated",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/predictive/decision-impact")
    def api_predictive_decision_impact(project_id: str, body: schemas.PredictiveDecisionRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "predictive_decision")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        try:
            result, ok, runtime_ms = engine.run_predictive_decision_service(project, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="predictive_decision",
            title=body.title or f"Prediction-to-Decision Replay · {ds['name']}",
            edition_used=project["edition"],
            dataset_id=ds["id"],
            config=body.model_dump(),
            result=result,
            status_text="Paradox detected" if result["paradox_detected"] else "Decision aligned",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.get("/api/projects/{project_id}/predictive/models")
    def api_list_forecast_models(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "predictive_retraining")
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM forecast_models WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC",
                (project_id, user["user_id"]),
            ).fetchall()
        models_out = []
        for r in rows:
            models_out.append({
                "id": r["id"],
                "version_tag": r["version_tag"],
                "target": r["target"],
                "model_name": r["model_name"],
                "horizon_steps": r["horizon_steps"],
                "dataset_id": r["dataset_id"],
                "provenance": r["provenance"],
                "metrics": json.loads(r["metrics_json"]),
                "config": json.loads(r["config_json"]),
                "status": r["status"],
                "promoted_by_user": bool(r["promoted_by_user"]),
                "created_at": r["created_at"],
                "promoted_at": r["promoted_at"],
            })
        return {"models": models_out}

    @application.post("/api/projects/{project_id}/predictive/models/retrain")
    def api_retrain_forecast_model(project_id: str, body: schemas.PredictiveRetrainRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "predictive_retraining")
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
        try:
            result, _, _ = engine.run_predictive_forecast_service(project, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        now = db.utc_now_iso()
        model_id = db.new_id("fmdl")
        metrics_payload = {
            "rmse": result["selected_rmse"],
            "mae": result["selected_mae"],
            "pi_90_halfwidth": result["pi_mean_width_90"],
            "trust_state": result["trust"]["trust_state"],
        }
        with db.connect() as conn:
            cnt = int(
                conn.execute(
                    "SELECT COUNT(*) AS c FROM forecast_models WHERE project_id = ? AND target = ?",
                    (project_id, body.target),
                ).fetchone()["c"]
            )
            incumbent_row = conn.execute(
                "SELECT * FROM forecast_models WHERE project_id = ? AND target = ? AND status = 'promoted' ORDER BY promoted_at DESC LIMIT 1",
                (project_id, body.target),
            ).fetchone()
            incumbent_rmse = json.loads(incumbent_row["metrics_json"]).get("rmse") if incumbent_row else None
            superior = incumbent_rmse is None or float(result["selected_rmse"]) <= float(incumbent_rmse)
            version_tag = f"v{cnt + 1}.0-{result['selected_model_key']}"
            conn.execute(
                """
                INSERT INTO forecast_models (id, project_id, user_id, version_tag, target, model_name, horizon_steps, dataset_id, provenance, metrics_json, config_json, status, promoted_by_user, created_at, promoted_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'candidate', 0, ?, NULL)
                """,
                (
                    model_id, project_id, user["user_id"], version_tag, body.target,
                    result["selected_model_name"], result["horizon_steps"], ds["id"],
                    ds["provenance"], db.dump_json_field(metrics_payload),
                    db.dump_json_field(body.model_dump()), now,
                ),
            )
        return {
            "candidate": {
                "id": model_id,
                "version_tag": version_tag,
                "target": body.target,
                "model_name": result["selected_model_name"],
                "metrics": metrics_payload,
                "status": "candidate",
                "beats_promoted_model": superior,
                "incumbent_rmse": incumbent_rmse,
                "auto_promoted": False,
                "message": (
                    "Candidate improved or matched incumbent RMSE; requires explicit user confirmation to promote."
                    if superior
                    else "Candidate did NOT beat incumbent promoted RMSE; preserved safely as unpromoted candidate."
                ),
            }
        }

    @application.post("/api/projects/{project_id}/predictive/models/{model_id}/promote")
    def api_promote_forecast_model(project_id: str, model_id: str, body: schemas.PredictivePromoteRequest, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "predictive_model_promotion")
        if not body.user_confirmed:
            raise HTTPException(status_code=400, detail="Explicit user confirmation (user_confirmed=true) is required before promoting a forecast model.")
        now = db.utc_now_iso()
        with db.connect() as conn:
            cand = conn.execute(
                "SELECT * FROM forecast_models WHERE id = ? AND project_id = ? AND user_id = ?",
                (model_id, project_id, user["user_id"]),
            ).fetchone()
            if cand is None:
                raise HTTPException(status_code=404, detail="Candidate forecast model not found.")
            cand_metrics = json.loads(cand["metrics_json"])
            inc = conn.execute(
                "SELECT * FROM forecast_models WHERE project_id = ? AND target = ? AND status = 'promoted' ORDER BY promoted_at DESC LIMIT 1",
                (project_id, cand["target"]),
            ).fetchone()
            if inc is not None:
                inc_rmse = json.loads(inc["metrics_json"]).get("rmse")
                if inc_rmse is not None and float(cand_metrics["rmse"]) > float(inc_rmse):
                    raise HTTPException(
                        status_code=400,
                        detail=f"Refusing promotion: candidate RMSE ({cand_metrics['rmse']}) is inferior to promoted incumbent ({inc_rmse}).",
                    )
                conn.execute(
                    "UPDATE forecast_models SET status = 'archived' WHERE project_id = ? AND target = ? AND status = 'promoted'",
                    (project_id, cand["target"]),
                )
            conn.execute(
                "UPDATE forecast_models SET status = 'promoted', promoted_by_user = 1, promoted_at = ? WHERE id = ?",
                (now, model_id),
            )
        return {"promoted_model_id": model_id, "status": "promoted", "promoted_at": now}

    # ---- ZENNO 6.0 Spatial Worlds, Smart Grid Power Flow & Unified Future Lab ----

    def _load_or_default_world(user_id: str, project_id: str, world_id: Optional[str]) -> dict:
        from bess.powerflow import default_spatial_world
        if world_id:
            with db.connect() as conn:
                r = conn.execute(
                    "SELECT * FROM spatial_worlds WHERE id = ? AND project_id = ? AND user_id = ?",
                    (world_id, project_id, user_id),
                ).fetchone()
            if r is None:
                raise HTTPException(status_code=404, detail="Spatial world not found.")
            return {
                "id": r["id"],
                "name": r["name"],
                "nodes": json.loads(r["nodes_json"]),
                "edges": json.loads(r["edges_json"]),
                "weather": json.loads(r["weather_json"]),
            }
        w = default_spatial_world()
        return {"id": None, "name": "Default Spatial Grid", **w}

    @application.get("/api/spatial/components")
    def api_spatial_components():
        from bess.powerflow import COMPONENT_REGISTRY, default_spatial_world
        return {"components": COMPONENT_REGISTRY, "default_world": default_spatial_world()}

    @application.get("/api/projects/{project_id}/worlds")
    def api_list_worlds(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "spatial_basic")
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM spatial_worlds WHERE project_id = ? AND user_id = ? ORDER BY updated_at DESC",
                (project_id, user["user_id"]),
            ).fetchall()
        return {
            "worlds": [
                {
                    "id": r["id"],
                    "project_id": r["project_id"],
                    "name": r["name"],
                    "version_tag": r["version_tag"],
                    "is_cloned_from": r["is_cloned_from"],
                    "nodes": json.loads(r["nodes_json"]),
                    "edges": json.loads(r["edges_json"]),
                    "weather": json.loads(r["weather_json"]),
                    "last_powerflow": json.loads(r["last_powerflow_json"]) if r["last_powerflow_json"] else None,
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
                for r in rows
            ]
        }

    @application.post("/api/projects/{project_id}/worlds")
    def api_create_world(project_id: str, body: schemas.SpatialWorldCreateRequest, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "spatial_basic")
        from bess.powerflow import default_spatial_world
        dw = default_spatial_world()
        nodes = body.nodes if body.nodes is not None else dw["nodes"]
        edges = body.edges if body.edges is not None else dw["edges"]
        weather = body.weather if body.weather is not None else dw["weather"]
        wid = db.new_id("wld")
        now = db.utc_now_iso()
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO spatial_worlds (id, project_id, user_id, name, version_tag, nodes_json, edges_json, weather_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'v1', ?, ?, ?, ?, ?)
                """,
                (wid, project_id, user["user_id"], body.name.strip(), db.dump_json_field(nodes), db.dump_json_field(edges), db.dump_json_field(weather), now, now),
            )
            r = conn.execute("SELECT * FROM spatial_worlds WHERE id = ?", (wid,)).fetchone()
        return {
            "world": {
                "id": r["id"],
                "project_id": r["project_id"],
                "name": r["name"],
                "version_tag": r["version_tag"],
                "nodes": json.loads(r["nodes_json"]),
                "edges": json.loads(r["edges_json"]),
                "weather": json.loads(r["weather_json"]),
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
        }

    @application.patch("/api/projects/{project_id}/worlds/{world_id}")
    def api_update_world(project_id: str, world_id: str, body: schemas.SpatialWorldUpdateRequest, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "spatial_basic")
        now = db.utc_now_iso()
        with db.connect() as conn:
            r = conn.execute(
                "SELECT * FROM spatial_worlds WHERE id = ? AND project_id = ? AND user_id = ?",
                (world_id, project_id, user["user_id"]),
            ).fetchone()
            if r is None:
                raise HTTPException(status_code=404, detail="Spatial world not found.")
            name = body.name.strip() if body.name else r["name"]
            nodes_j = db.dump_json_field(body.nodes) if body.nodes is not None else r["nodes_json"]
            edges_j = db.dump_json_field(body.edges) if body.edges is not None else r["edges_json"]
            weather_j = db.dump_json_field(body.weather) if body.weather is not None else r["weather_json"]
            conn.execute(
                "UPDATE spatial_worlds SET name = ?, nodes_json = ?, edges_json = ?, weather_json = ?, updated_at = ? WHERE id = ?",
                (name, nodes_j, edges_j, weather_j, now, world_id),
            )
            r2 = conn.execute("SELECT * FROM spatial_worlds WHERE id = ?", (world_id,)).fetchone()
        return {
            "world": {
                "id": r2["id"],
                "name": r2["name"],
                "nodes": json.loads(r2["nodes_json"]),
                "edges": json.loads(r2["edges_json"]),
                "weather": json.loads(r2["weather_json"]),
                "updated_at": r2["updated_at"],
            }
        }

    @application.post("/api/projects/{project_id}/worlds/{world_id}/clone")
    def api_clone_world(project_id: str, world_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "spatial_clone")
        now = db.utc_now_iso()
        new_wid = db.new_id("wld")
        with db.connect() as conn:
            src = conn.execute(
                "SELECT * FROM spatial_worlds WHERE id = ? AND project_id = ? AND user_id = ?",
                (world_id, project_id, user["user_id"]),
            ).fetchone()
            if src is None:
                raise HTTPException(status_code=404, detail="Spatial world not found.")
            conn.execute(
                """
                INSERT INTO spatial_worlds (id, project_id, user_id, name, version_tag, is_cloned_from, nodes_json, edges_json, weather_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'clone', ?, ?, ?, ?, ?, ?)
                """,
                (new_wid, project_id, user["user_id"], f"{src['name']} (Clone)", src["id"], src["nodes_json"], src["edges_json"], src["weather_json"], now, now),
            )
            r = conn.execute("SELECT * FROM spatial_worlds WHERE id = ?", (new_wid,)).fetchone()
        return {
            "world": {
                "id": r["id"],
                "name": r["name"],
                "is_cloned_from": r["is_cloned_from"],
                "nodes": json.loads(r["nodes_json"]),
                "edges": json.loads(r["edges_json"]),
                "weather": json.loads(r["weather_json"]),
            }
        }

    @application.post("/api/projects/{project_id}/spatial/powerflow")
    def api_spatial_powerflow(project_id: str, body: schemas.SpatialPowerFlowRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "spatial_powerflow")
        world = body.world if body.world else _load_or_default_world(user["user_id"], project_id, body.world_id)
        try:
            res, ok, runtime_ms = engine.run_spatial_powerflow_service(world, method=body.method, s_base_mva=body.s_base_mva)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if body.world_id:
            with db.connect() as conn:
                conn.execute("UPDATE spatial_worlds SET last_powerflow_json = ? WHERE id = ? AND user_id = ?", (db.dump_json_field(res), body.world_id, user["user_id"]))
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="spatial_powerflow",
            title=f"Power Flow ({body.method})",
            edition_used=project["edition"],
            dataset_id=None,
            config=body.model_dump(exclude={"world"}),
            result=res,
            status_text=res["status"],
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/spatial/vpp")
    def api_spatial_vpp(project_id: str, body: schemas.SpatialVppRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "spatial_vpp")
        world = _load_or_default_world(user["user_id"], project_id, body.world_id)
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id) if body.dataset_id else None
        res, ok, runtime_ms = engine.run_spatial_vpp_service(project, world, ds, islanded=body.islanded)
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="spatial_vpp",
            title=f"VPP & Microgrid ({'Islanded' if body.islanded else 'Grid-Connected'})",
            edition_used=project["edition"],
            dataset_id=ds["id"] if ds else None,
            config=body.model_dump(),
            result=res,
            status_text=res["mode"],
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/spatial/ev-fleet")
    def api_spatial_ev(project_id: str, body: schemas.SpatialEvRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "spatial_ev")
        res, ok, runtime_ms = engine.run_spatial_ev_service(body.model_dump())
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="spatial_ev",
            title=f"EV Energy Intelligence ({body.num_chargers} chargers)",
            edition_used=project["edition"],
            dataset_id=None,
            config=body.model_dump(),
            result=res,
            status_text=f"Peak shaved {res['summary']['peak_shaved_pct']}%",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/spatial/hosting-capacity")
    def api_spatial_hosting(project_id: str, body: schemas.SpatialHostingRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "spatial_hosting")
        world = _load_or_default_world(user["user_id"], project_id, body.world_id)
        res, ok, runtime_ms = engine.run_spatial_hosting_service(world, body.model_dump())
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="spatial_hosting",
            title=f"Hosting Capacity ({body.resource_type})",
            edition_used=project["edition"],
            dataset_id=None,
            config=body.model_dump(),
            result=res,
            status_text=f"Max +{res['max_hosted_kw']} kW",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/spatial/resilience")
    def api_spatial_resilience(project_id: str, body: schemas.SpatialResilienceRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "spatial_resilience")
        world = _load_or_default_world(user["user_id"], project_id, body.world_id)
        res, ok, runtime_ms = engine.run_spatial_resilience_service(world)
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="spatial_resilience",
            title="Grid Resilience N-1 Outage Lab",
            edition_used=project["edition"],
            dataset_id=None,
            config=body.model_dump(),
            result=res,
            status_text=f"{sum(1 for r in res['scenarios'] if r['feasible_bounds'])}/{len(res['scenarios'])} feasible",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/future-lab/run")
    def api_future_lab_run(project_id: str, body: schemas.FutureLabRunRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "future_lab", require_write=True, action_label="run Future Lab")
        world = _load_or_default_world(user["user_id"], project_id, body.world_id)
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id) if body.dataset_id else None
        try:
            res, ok, runtime_ms = engine.run_future_lab_service(project, world, ds, body.model_dump())
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"],
            project_id=project_id,
            analysis_type="future_lab",
            title="Unified ZENNO Future Lab Run",
            edition_used=project["edition"],
            dataset_id=ds["id"] if ds else None,
            dataset=ds,
            config=body.model_dump(),
            result=res,
            status_text=f"Physics: {res['physics_verification']['overall_status']}",
            feasible=ok,
            runtime_ms=runtime_ms,
        )
        return {"analysis": analysis}

    @application.get("/api/projects/{project_id}/analyses")
    def api_list_analyses(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id)
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM analyses WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC",
                (project_id, user["user_id"]),
            ).fetchall()
        return {"analyses": [db.serialize_analysis(r, include_result=False) for r in rows]}

    @application.get("/api/projects/{project_id}/analyses/{analysis_id}")
    def api_get_analysis(project_id: str, analysis_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id)
        with db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM analyses WHERE id = ? AND project_id = ? AND user_id = ?",
                (analysis_id, project_id, user["user_id"]),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Analysis not found.")
        return {"analysis": db.serialize_analysis(row, include_result=True)}

    # ---- Reports, Exports & Presentation Studio ----

    @application.post("/api/projects/{project_id}/reports")
    def api_create_report(project_id: str, body: schemas.ReportCreateRequest, user: dict = Depends(get_current_user)):
        if body.mode == "detailed":
            cap = "detailed_report"
        elif body.mode == "presentation":
            cap = "presentation_studio"
        else:
            cap = "quick_report"
        project = _require_project_and_capability(user, project_id, cap)
        with db.connect() as conn:
            ds_rows = conn.execute(
                "SELECT * FROM datasets WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC",
                (project_id, user["user_id"]),
            ).fetchall()
            an_rows = conn.execute(
                "SELECT * FROM analyses WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC",
                (project_id, user["user_id"]),
            ).fetchall()
            datasets = [db.serialize_dataset(r, include_payload=False) for r in ds_rows]
            analyses = [db.serialize_analysis(r, include_result=True) for r in an_rows]
            snapshot = reports.build_report_snapshot(
                project=project,
                datasets=datasets,
                analyses=analyses,
                mode=body.mode,
                style=body.style,
                narrative=body.narrative,
                selected_analysis_ids=body.selected_analysis_ids,
            )
            report_id = db.new_id("rpt")
            now = db.utc_now_iso()
            conn.execute(
                """
                INSERT INTO reports (id, project_id, user_id, title, mode, style, narrative_json, snapshot_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id, project_id, user["user_id"], body.title.strip(), body.mode, body.style,
                    db.dump_json_field(snapshot["narrative"]), db.dump_json_field(snapshot), now,
                ),
            )
            row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        report_obj = db.serialize_report(row, include_snapshot=True)
        slides = reports.build_presentation_slides(snapshot, body.style) if body.mode == "presentation" else None
        return {"report": report_obj, "slides": slides}

    @application.get("/api/projects/{project_id}/reports/{report_id}/download")
    def api_download_report(project_id: str, report_id: str, format: str = "html", user: dict = Depends(get_current_user)):
        fmt = format.lower()
        cap_map = {
            "csv": "export_csv",
            "json": "export_json",
            "html": "export_html",
            "pdf": "export_pdf",
            "xlsx": "export_xlsx",
            "docx": "export_docx",
            "pptx": "export_pptx",
        }
        if fmt not in cap_map:
            raise HTTPException(status_code=400, detail=f"Unsupported export format '{fmt}'.")
        _require_project_and_capability(user, project_id, cap_map[fmt])

        with db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM reports WHERE id = ? AND project_id = ? AND user_id = ?",
                (report_id, project_id, user["user_id"]),
            ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Report not found.")
        rep = db.serialize_report(row, include_snapshot=True)
        snap = rep["snapshot"]
        slug = re.sub(r"[^a-z0-9_-]+", "-", rep["title"].lower()).strip("-")[:40] or "zenno-report"

        if fmt == "csv":
            data, mime, ext = reports.export_report_csv(snap), "text/csv", "csv"
        elif fmt == "json":
            data, mime, ext = reports.export_report_json(snap), "application/json", "json"
        elif fmt == "html":
            data, mime, ext = reports.export_report_html(snap), "text/html", "html"
        elif fmt == "xlsx":
            data = reports.export_report_xlsx(snap)
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            ext = "xlsx"
        elif fmt == "docx":
            data = reports.export_report_docx(snap)
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ext = "docx"
        elif fmt == "pdf":
            data, mime, ext = reports.export_report_pdf(snap), "application/pdf", "pdf"
        else:
            data = reports.export_presentation_pptx(snap, rep["style"])
            mime = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
            ext = "pptx"

        return Response(
            content=data,
            media_type=mime,
            headers={"Content-Disposition": f'attachment; filename="{slug}.{ext}"'},
        )

    @application.post("/api/projects/{project_id}/reports/ai-export")
    def api_ai_export(project_id: str, body: schemas.AiExportRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "ai_research_export")
        with db.connect() as conn:
            ds = [
                db.serialize_dataset(r, include_payload=False)
                for r in conn.execute("SELECT * FROM datasets WHERE project_id = ? AND user_id = ?", (project_id, user["user_id"])).fetchall()
            ]
            an = [
                db.serialize_analysis(r, include_result=True)
                for r in conn.execute("SELECT * FROM analyses WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC", (project_id, user["user_id"])).fetchall()
            ]
        data, fname, mime = reports.export_ai_ready_research(
            project=project, datasets=ds, analyses=an, sections=body.sections, fmt=body.format
        )
        return Response(
            content=data,
            media_type=mime,
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    # ---- Future Read-Only AI Agent Extension Architecture ----

    @application.get("/api/projects/{project_id}/agents")
    def api_list_agents(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "agent_architecture")
        return {
            "agents": agents.list_agent_blueprints(),
            "audit_logs": agents.list_agent_audit_logs(user["user_id"], project_id),
        }

    @application.post("/api/projects/{project_id}/agents/execute")
    def api_execute_agent(project_id: str, body: schemas.AgentExecuteRequest, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "agent_architecture")
        try:
            res = agents.execute_readonly_agent_tool(
                user_id=user["user_id"],
                project_id=project_id,
                agent_id=body.agent_id,
                tool_name=body.tool_name,
                user_approved=body.user_approved,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return res

    # ---- ZENNO 7.0 Nexus Intelligence Core, Copilot, Workflows, Knowledge & Optional Local LLM ----

    @application.get("/api/knowledge/search")
    def api_knowledge_search(q: str = "", limit: int = 8, user: dict = Depends(get_current_user)):
        return knowledge.search_knowledge(q, limit=max(1, min(20, limit)))

    @application.get("/api/llm/settings")
    def api_get_llm_settings(user: dict = Depends(get_current_user)):
        return {"settings": llm_adapter.get_llm_settings(user["user_id"])}

    @application.patch("/api/llm/settings")
    def api_patch_llm_settings(body: schemas.LlmSettingsPatchRequest, user: dict = Depends(get_current_user)):
        try:
            updated = llm_adapter.save_llm_settings(user["user_id"], body.model_dump(exclude_none=True))
            return {"settings": updated}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/api/llm/probe")
    def api_probe_llm(user: dict = Depends(get_current_user)):
        return llm_adapter.probe_local_llm(user["user_id"])

    @application.post("/api/copilot/ask")
    def api_copilot_ask(body: schemas.CopilotAskRequest, user: dict = Depends(get_current_user)):
        proj = None
        datasets: list[dict] = []
        analyses: list[dict] = []
        if body.project_id:
            proj = _require_project_and_capability(user, body.project_id, "copilot_basic")
            with db.connect() as conn:
                datasets = [
                    db.serialize_dataset(r, include_payload=False)
                    for r in conn.execute("SELECT * FROM datasets WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC", (body.project_id, user["user_id"])).fetchall()
                ]
                analyses = [
                    db.serialize_analysis(r, include_result=False)
                    for r in conn.execute("SELECT * FROM analyses WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 20", (body.project_id, user["user_id"])).fetchall()
                ]
        return nexus_agents.run_copilot_assistant(
            user_id=user["user_id"],
            project=proj,
            datasets=datasets,
            analyses=analyses,
            message=body.message,
        )

    @application.get("/api/projects/{project_id}/nexus/overview")
    def api_nexus_overview(project_id: str, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "agent_limited")
        with db.connect() as conn:
            runs = [
                {
                    "id": r["id"],
                    "objective": r["objective"],
                    "status": r["status"],
                    "evidence_state": r["evidence_state"],
                    "approved_by_user": bool(r["approved_by_user"]),
                    "runtime_ms": r["runtime_ms"],
                    "created_at": r["created_at"],
                    "result": json.loads(r["result_json"]) if r["result_json"] else {},
                }
                for r in conn.execute("SELECT * FROM agent_runs WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 25", (project_id, user["user_id"])).fetchall()
            ]
            workflows = [
                {
                    "id": w["id"],
                    "name": w["name"],
                    "description": w["description"],
                    "nodes": json.loads(w["nodes_json"]),
                    "edges": json.loads(w["edges_json"]),
                    "created_at": w["created_at"],
                    "updated_at": w["updated_at"],
                }
                for w in conn.execute("SELECT * FROM agent_workflows WHERE project_id = ? AND user_id = ? ORDER BY updated_at DESC LIMIT 25", (project_id, user["user_id"])).fetchall()
            ]
        return {
            "edition": project["edition"],
            "full_orchestration_unlocked": editions.has_capability(project["edition"], "multi_agent_orchestration"),
            "agents": list(nexus_agents.NEXUS_AGENTS),
            "model_registry": list(nexus_agents.ENGINEERING_MODEL_REGISTRY.values()),
            "workflow_node_specs": nexus_agents.WORKFLOW_NODE_SPECS,
            "default_workflow": nexus_agents.default_workflow_template(),
            "runs": runs,
            "workflows": workflows,
            "audit_logs": agents.list_agent_audit_logs(user["user_id"], project_id),
        }

    @application.post("/api/projects/{project_id}/nexus/orchestrate")
    def api_nexus_orchestrate(project_id: str, body: schemas.NexusOrchestrateRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "agent_limited")
        with db.connect() as conn:
            ds_list = [
                db.serialize_dataset(r, include_payload=False)
                for r in conn.execute("SELECT * FROM datasets WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC", (project_id, user["user_id"])).fetchall()
            ]
            w_row = conn.execute("SELECT * FROM spatial_worlds WHERE project_id = ? AND user_id = ? ORDER BY updated_at DESC LIMIT 1", (project_id, user["user_id"])).fetchone()
            world = (
                {
                    "id": w_row["id"],
                    "name": w_row["name"],
                    "nodes": json.loads(w_row["nodes_json"]),
                    "edges": json.loads(w_row["edges_json"]),
                    "weather": json.loads(w_row["weather_json"]),
                }
                if w_row
                else None
            )
        try:
            res = nexus_agents.orchestrate_engineering_objective(
                user_id=user["user_id"],
                project=project,
                objective=body.objective,
                datasets=ds_list,
                world=world,
                approved_by_user=body.approved_by_user,
                allow_synthetic_if_missing=body.allow_synthetic_if_missing,
                cancel_requested=body.cancel_requested,
                max_runtime_s=body.max_runtime_s,
                save_report=body.save_report,
            )
            return res
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/api/projects/{project_id}/nexus/runs/{run_id}/cancel")
    def api_nexus_cancel_run(project_id: str, run_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "agent_limited")
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM agent_runs WHERE id = ? AND project_id = ? AND user_id = ?", (run_id, project_id, user["user_id"])).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Agent run not found.")
            conn.execute("UPDATE agent_runs SET cancel_requested = 1, status = 'cancelled' WHERE id = ?", (run_id,))
        return {"run_id": run_id, "status": "cancelled"}

    @application.post("/api/projects/{project_id}/nexus/nl-to-world")
    def api_nexus_nl_to_world(project_id: str, body: schemas.NlToWorldRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "nl_to_world")
        try:
            return nexus_agents.nl_to_virtual_world(body.description, project=project)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post("/api/projects/{project_id}/nexus/nl-to-world/apply")
    def api_nexus_nl_to_world_apply(project_id: str, body: schemas.NlToWorldApplyRequest, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "nl_to_world")
        if not body.user_approved:
            raise HTTPException(status_code=403, detail="Explicit user approval required before creating Spatial World from NL proposal.")
        from bess.powerflow import validate_spatial_network
        topo = validate_spatial_network(body.nodes, body.edges)
        if not topo["valid"]:
            raise HTTPException(status_code=400, detail="; ".join(topo["errors"]))
        wid = db.new_id("world")
        now = db.utc_now_iso()
        weather = body.weather or {"irradiance_w_m2": 820.0, "wind_ms": 6.5, "ambient_temp_c": 28.0, "cloud_cover_pct": 15.0}
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO spatial_worlds (id, project_id, user_id, name, version_tag, is_cloned_from, nodes_json, edges_json, weather_json, last_powerflow_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'nl_v1', NULL, ?, ?, ?, NULL, ?, ?)
                """,
                (wid, project_id, user["user_id"], body.name.strip(), db.dump_json_field(body.nodes), db.dump_json_field(body.edges), db.dump_json_field(weather), now, now),
            )
        return {"world": {"id": wid, "project_id": project_id, "name": body.name.strip(), "nodes": body.nodes, "edges": body.edges, "weather": weather}}

    @application.get("/api/projects/{project_id}/nexus/workflows")
    def api_nexus_list_workflows(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "workflow_builder")
        with db.connect() as conn:
            rows = conn.execute("SELECT * FROM agent_workflows WHERE project_id = ? AND user_id = ? ORDER BY updated_at DESC", (project_id, user["user_id"])).fetchall()
        return {
            "workflows": [
                {"id": r["id"], "name": r["name"], "description": r["description"], "nodes": json.loads(r["nodes_json"]), "edges": json.loads(r["edges_json"]), "created_at": r["created_at"], "updated_at": r["updated_at"]}
                for r in rows
            ],
            "node_specs": nexus_agents.WORKFLOW_NODE_SPECS,
            "default_template": nexus_agents.default_workflow_template(),
        }

    @application.post("/api/projects/{project_id}/nexus/workflows")
    def api_nexus_save_workflow(project_id: str, body: schemas.WorkflowSaveRequest, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "workflow_builder")
        val = nexus_agents.validate_workflow_graph(body.nodes, body.edges)
        if not val["valid"]:
            raise HTTPException(status_code=400, detail="; ".join(val["errors"]))
        wf_id = db.new_id("wf")
        now = db.utc_now_iso()
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO agent_workflows (id, project_id, user_id, name, description, nodes_json, edges_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (wf_id, project_id, user["user_id"], body.name.strip(), body.description.strip(), db.dump_json_field(body.nodes), db.dump_json_field(body.edges), now, now),
            )
        return {"workflow": {"id": wf_id, "project_id": project_id, "name": body.name.strip(), "description": body.description.strip(), "nodes": body.nodes, "edges": body.edges, "created_at": now, "updated_at": now}}

    @application.post("/api/projects/{project_id}/nexus/workflows/{workflow_id}/clone")
    def api_nexus_clone_workflow(project_id: str, workflow_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "workflow_builder")
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM agent_workflows WHERE id = ? AND project_id = ? AND user_id = ?", (workflow_id, project_id, user["user_id"])).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Workflow not found.")
            new_id = db.new_id("wf")
            now = db.utc_now_iso()
            clone_name = f"{row['name']} (Copy)"
            conn.execute(
                "INSERT INTO agent_workflows (id, project_id, user_id, name, description, nodes_json, edges_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (new_id, project_id, user["user_id"], clone_name, row["description"], row["nodes_json"], row["edges_json"], now, now),
            )
        return {"workflow": {"id": new_id, "name": clone_name, "nodes": json.loads(row["nodes_json"]), "edges": json.loads(row["edges_json"])}}

    @application.post("/api/projects/{project_id}/nexus/workflows/execute")
    def api_nexus_execute_workflow(project_id: str, body: schemas.WorkflowExecuteRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "workflow_builder")
        nodes = body.nodes
        edges = body.edges
        if body.workflow_id and nodes is None:
            with db.connect() as conn:
                w = conn.execute("SELECT * FROM agent_workflows WHERE id = ? AND project_id = ? AND user_id = ?", (body.workflow_id, project_id, user["user_id"])).fetchone()
                if w is None:
                    raise HTTPException(status_code=404, detail="Workflow not found.")
                nodes = json.loads(w["nodes_json"])
                edges = json.loads(w["edges_json"])
        ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id) if body.dataset_id else None
        world = _load_or_default_world(user["user_id"], project_id, body.world_id)
        try:
            return nexus_agents.execute_workflow_graph(
                user_id=user["user_id"],
                project=project,
                dataset=ds,
                world=world,
                nodes=nodes or [],
                edges=edges or [],
                approved_by_user=body.approved_by_user,
                allow_synthetic=body.allow_synthetic,
                max_runtime_s=body.max_runtime_s,
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.get("/api/projects/{project_id}/nexus/memory")
    def api_nexus_list_memory(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "project_memory")
        with db.connect() as conn:
            rows = conn.execute("SELECT * FROM project_memory WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 100", (project_id, user["user_id"])).fetchall()
        return {
            "memories": [
                {
                    "id": r["id"],
                    "memory_kind": r["memory_kind"],
                    "title": r["title"],
                    "content": json.loads(r["content_json"]),
                    "is_fact": bool(r["is_fact"]),
                    "source_ref": r["source_ref"],
                    "created_at": r["created_at"],
                }
                for r in rows
            ]
        }

    @application.post("/api/projects/{project_id}/nexus/memory")
    def api_nexus_add_memory(project_id: str, body: schemas.ProjectMemoryCreateRequest, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "project_memory")
        if body.memory_kind not in ("objective", "assumption", "decision", "dataset_note", "fact", "interpretation"):
            raise HTTPException(status_code=400, detail="Unsupported memory_kind.")
        # Strip any accidental secret fields cleanly
        san_content = {k: v for k, v in (body.content or {}).items() if not re.search(r"secret|token|password|api_key", k, re.I)}
        mid = db.new_id("mem")
        now = db.utc_now_iso()
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO project_memory (id, project_id, user_id, memory_kind, title, content_json, is_fact, source_ref, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (mid, project_id, user["user_id"], body.memory_kind, body.title.strip(), db.dump_json_field(san_content), 1 if body.is_fact else 0, body.source_ref.strip(), now),
            )
        return {"memory": {"id": mid, "memory_kind": body.memory_kind, "title": body.title.strip(), "content": san_content, "is_fact": body.is_fact, "source_ref": body.source_ref.strip(), "created_at": now}}

    @application.delete("/api/projects/{project_id}/nexus/memory/{memory_id}")
    def api_nexus_delete_memory(project_id: str, memory_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "project_memory")
        with db.connect() as conn:
            cur = conn.execute("DELETE FROM project_memory WHERE id = ? AND project_id = ? AND user_id = ?", (memory_id, project_id, user["user_id"]))
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Memory item not found.")
        return {"deleted": memory_id}

    # ---- ZENNO 8.0 Enterprise Energy Intelligence, Research Studio & Benchmarks ----

    @application.get("/api/enterprise/command-center")
    def api_enterprise_command_center(
        project_id: Optional[str] = None,
        asset_category: Optional[str] = None,
        analysis_type: Optional[str] = None,
        user: dict = Depends(get_current_user),
    ):
        return enterprise.get_enterprise_command_center(
            user, project_id=project_id, asset_category=asset_category, analysis_type=analysis_type
        )

    @application.get("/api/projects/{project_id}/enterprise/sites")
    def api_enterprise_list_sites(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id)
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sites WHERE project_id = ? AND user_id = ? ORDER BY updated_at DESC",
                (project_id, user["user_id"]),
            ).fetchall()
        return {"sites": [enterprise._serialize_site(r) for r in rows]}

    @application.post("/api/projects/{project_id}/enterprise/sites")
    def api_enterprise_create_site(project_id: str, body: schemas.SiteCreateRequest, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "asset_registry")
        try:
            return {"site": enterprise.create_site(user, project_id, body.model_dump())}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.patch("/api/projects/{project_id}/enterprise/sites/{site_id}/dataset")
    def api_enterprise_assign_site_dataset(project_id: str, site_id: str, body: schemas.SiteAssignDatasetRequest, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "asset_registry", require_write=True, action_label="assign site dataset")
        try:
            site = enterprise.assign_site_dataset(
                user, project_id, site_id, body.dataset_id,
                production_period_hours=body.production_period_hours,
                production_period_label=body.production_period_label,
                annual_production_units=body.annual_production_units,
            )
            return {"site": site}
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.get("/api/projects/{project_id}/enterprise/sites/compare")
    def api_enterprise_compare_sites(project_id: str, allow_modeled_benchmark: bool = False, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "multi_site_compare")
        return enterprise.compare_sites_intelligence(user, project_id, allow_modeled_benchmark=allow_modeled_benchmark)

    @application.get("/api/projects/{project_id}/enterprise/assets")
    def api_enterprise_list_assets(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "asset_registry")
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM assets WHERE project_id = ? AND user_id = ? ORDER BY updated_at DESC",
                (project_id, user["user_id"]),
            ).fetchall()
        return {"assets": [enterprise._serialize_asset(r) for r in rows]}

    @application.post("/api/projects/{project_id}/enterprise/assets")
    def api_enterprise_upsert_asset(project_id: str, body: schemas.AssetUpsertRequest, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "asset_registry")
        try:
            return {"asset": enterprise.create_or_version_asset(user, project_id, body.model_dump())}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @application.post("/api/projects/{project_id}/enterprise/recorded-replay/{dataset_id}")
    def api_enterprise_recorded_replay(project_id: str, dataset_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "recorded_replay")
        try:
            return enterprise.replay_recorded_measurements(user, project_id, dataset_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.get("/api/projects/{project_id}/enterprise/experiments")
    def api_enterprise_list_experiments(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "experiment_management")
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM research_experiments WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC",
                (project_id, user["user_id"]),
            ).fetchall()
        return {"experiments": [enterprise._serialize_experiment(r, include_manifest=True) for r in rows]}

    @application.post("/api/projects/{project_id}/enterprise/experiments")
    def api_enterprise_run_experiment(project_id: str, body: schemas.ResearchExperimentRunRequest, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, "experiment_management")
        try:
            return {"experiment": enterprise.run_research_experiment(user, project_id, body.model_dump())}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.get("/api/benchmarks/power-systems")
    def api_benchmark_power_systems(project_id: Optional[str] = None, case_id: Optional[str] = None, user: dict = Depends(get_current_user)):
        if project_id:
            _require_project_and_capability(user, project_id, "benchmark_lab")
        from bess.validation_lab import run_benchmark_suite
        return run_benchmark_suite(case_id)

    @application.post("/api/projects/{project_id}/research/timeseries-network")
    def api_research_timeseries_network(project_id: str, body: schemas.TimeSeriesNetworkRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "timeseries_powerflow", require_write=True, action_label="run sequential time-series network analysis")
        world = _load_or_default_world(user["user_id"], project_id, body.world_id)
        ds = None
        if body.dataset_id:
            ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
            if (ds.get("validation") or {}).get("has_unresolved_missing"):
                raise HTTPException(status_code=400, detail="Dataset contains unresolved missing observations; resolve missing values before running power flow.")
            profs, sched = engine.profiles_from_dataset(ds, horizon=body.max_steps)
        elif body.allow_synthetic_benchmark:
            from bess.synthetic import synthetic_day
            profs, sched = synthetic_day(60)
        else:
            raise HTTPException(status_code=400, detail="Select a site dataset_id or explicitly pass allow_synthetic_benchmark=true.")
        bat, init_soc = engine.battery_from_dict(project.get("battery_config"))
        from bess.validation_lab import run_timeseries_network_analysis
        try:
            res = run_timeseries_network_analysis(
                world, profs, bat, init_soc,
                schedule_kw=sched,
                max_steps=body.max_steps,
                allow_schedule_clipping=body.allow_schedule_clipping,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"], project_id=project_id, analysis_type="timeseries_network",
            title="Sequential Time-Series AC Power Flow", edition_used=project["edition"],
            dataset_id=body.dataset_id, dataset=ds, config=body.model_dump(), result=res,
            status_text=f"{res['status']} ({res['converged_steps']}/{res['steps']} converged)",
            feasible=bool(res["feasible"]),
            runtime_ms=float(res["runtime_ms"]),
        )
        return {"analysis": analysis}

    @application.post("/api/projects/{project_id}/research/network-constrained-dispatch")
    def api_research_net_constrained(project_id: str, body: schemas.NetworkConstrainedDispatchRequest, user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "network_constrained_dispatch", require_write=True, action_label="run network-constrained dispatch")
        world = _load_or_default_world(user["user_id"], project_id, body.world_id)
        ds = None
        if body.dataset_id:
            ds = _load_project_dataset(user["user_id"], project_id, body.dataset_id)
            if (ds.get("validation") or {}).get("has_unresolved_missing"):
                raise HTTPException(status_code=400, detail="Dataset contains unresolved missing observations.")
            profs, _ = engine.profiles_from_dataset(ds, horizon=body.max_steps)
        elif body.allow_synthetic_benchmark:
            from bess.synthetic import synthetic_day
            profs, _ = synthetic_day(60)
        else:
            raise HTTPException(status_code=400, detail="Select a site dataset_id or explicitly pass allow_synthetic_benchmark=true.")
        bat, init_soc = engine.battery_from_dict(project.get("battery_config"))
        if bat is None or init_soc is None:
            raise HTTPException(status_code=400, detail="Enable and configure a battery specification on the project before running network-constrained dispatch.")
        gl = engine.grid_from_dict(project.get("grid_config"))
        tariff, _, _ = engine.build_tariff(profs, project.get("tariff_config"))
        from bess.validation_lab import solve_network_constrained_dispatch
        try:
            res = solve_network_constrained_dispatch(world, profs, bat, init_soc, gl, tariff)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        analysis = _save_analysis(
            user_id=user["user_id"], project_id=project_id, analysis_type="network_constrained",
            title="Network-Constrained Energy Dispatch", edition_used=project["edition"],
            dataset_id=body.dataset_id, dataset=ds, config=body.model_dump(), result=res,
            status_text=res["status"], feasible=bool(res["accepted_by_ac_verification"]),
            runtime_ms=float(res["runtime_ms"]),
        )
        return {"analysis": analysis}

    @application.get("/api/research/public-data-audit")
    def api_research_public_data_audit(user: dict = Depends(get_current_user)):
        return enterprise.get_public_data_and_battery_validation_audit()

    # ---- ZENNOFAB V10 Research Edition Endpoints (Assurance, 4-Arm Experiment, Snapshots, Benchmarks) ----
    @application.post("/api/projects/{project_id}/assurance/evaluate")
    def api_assurance_evaluate(project_id: str, body: dict[str, Any], user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "uncertainty_lab", require_write=True, action_label="run decision assurance")
        ds_id = str(body.get("dataset_id") or "")
        ds = _load_project_dataset(user["user_id"], project_id, ds_id) if ds_id else None
        if ds is None:
            raise HTTPException(status_code=400, detail="Explicit dataset_id required for Decision Assurance evaluation.")
        try:
            res, ok, rt = engine.run_decision_assurance_service(project, ds, body)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        anl = _save_analysis(
            user_id=user["user_id"], project_id=project_id, analysis_type="decision_assurance",
            title=f"Decision Assurance · {res['assurance']['classification']}", edition_used=project["edition"],
            dataset_id=ds["id"], dataset=ds, config=body, result=res,
            status_text=res["assurance"]["classification"], feasible=ok, runtime_ms=rt,
        )
        return {"analysis": anl}

    @application.post("/api/projects/{project_id}/assurance/experiment")
    def api_assurance_experiment(project_id: str, body: dict[str, Any], user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "experiment_management", require_write=True, action_label="run 4-arm experiment")
        ds_id = str(body.get("dataset_id") or "")
        ds = _load_project_dataset(user["user_id"], project_id, ds_id) if ds_id else None
        if ds is None:
            raise HTTPException(status_code=400, detail="Explicit dataset_id required for 4-Arm Research Experiment.")
        try:
            res, ok, rt = engine.run_data_quality_experiment_service(project, ds, body)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        anl = _save_analysis(
            user_id=user["user_id"], project_id=project_id, analysis_type="research_experiment_abcd",
            title=f"4-Arm Data Quality Experiment · {res['injected_disturbance']}", edition_used=project["edition"],
            dataset_id=ds["id"], dataset=ds, config=body, result=res,
            status_text=f"Completed ({res['injected_disturbance']})", feasible=ok, runtime_ms=rt,
        )
        return {"analysis": anl}

    @application.post("/api/projects/{project_id}/assurance/sensitivity")
    def api_assurance_sensitivity(project_id: str, body: dict[str, Any], user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id, "uncertainty_lab", require_write=True, action_label="run sensitivity analysis")
        ds_id = str(body.get("dataset_id") or "")
        ds = _load_project_dataset(user["user_id"], project_id, ds_id) if ds_id else None
        if ds is None:
            raise HTTPException(status_code=400, detail="Explicit dataset_id required for Sensitivity & Resilience analysis.")
        try:
            res, ok, rt = engine.run_sensitivity_resilience_service(project, ds, body)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        anl = _save_analysis(
            user_id=user["user_id"], project_id=project_id, analysis_type="sensitivity_resilience",
            title="Central-Difference Sensitivity & ENS Resilience", edition_used=project["edition"],
            dataset_id=ds["id"], dataset=ds, config=body, result=res,
            status_text="Completed", feasible=ok, runtime_ms=rt,
        )
        return {"analysis": anl}

    @application.get("/api/projects/{project_id}/snapshots")
    def api_list_snapshots(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id)
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT id, analysis_id, canonical_spec_hash, snapshot_json, software_commit, created_at FROM analysis_snapshots WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 50",
                (project_id, user["user_id"]),
            ).fetchall()
        return {
            "snapshots": [
                {
                    "id": r["id"],
                    "analysis_id": r["analysis_id"],
                    "canonical_spec_hash": r["canonical_spec_hash"],
                    "software_commit": r["software_commit"],
                    "created_at": r["created_at"],
                    "snapshot": json.loads(r["snapshot_json"]),
                }
                for r in rows
            ]
        }

    @application.get("/api/v10/benchmarks")
    def api_v10_benchmarks(user: dict = Depends(get_current_user)):
        from bess.benchmarks_v10 import run_analytical_fixtures, run_independent_benchmark_suite
        return {
            "analytical_fixtures": run_analytical_fixtures(),
            "independent_benchmarks": run_independent_benchmark_suite(),
        }

    @application.get("/api/v10/schema-info")
    def api_v10_schema_info(user: dict = Depends(get_current_user)):
        return db_models.get_schema_summary()

    # ---- ZENNOFAB Final Completeness Endpoints (Applicability, Debugger, Failure Diagnosis, Evidence, Academy, Timeline, Peer Review, Feedback, SBOM, Readiness) ----
    @application.post("/api/projects/{project_id}/applicability-check")
    def api_applicability_check(project_id: str, body: dict[str, Any], user: dict = Depends(get_current_user)):
        project = _require_project_and_capability(user, project_id)
        model_id = str(body.get("model_id") or "ac_simulation")
        ds_id = body.get("dataset_id")
        ds = _load_project_dataset(user["user_id"], project_id, str(ds_id)) if ds_id else None
        return completeness.check_model_applicability(model_id, project, ds)

    @application.get("/api/projects/{project_id}/analyses/{analysis_id}/debug")
    def api_debug_analysis(project_id: str, analysis_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id)
        with db.connect() as conn:
            row = conn.execute("SELECT * FROM analyses WHERE id = ? AND project_id = ? AND user_id = ?", (analysis_id, project_id, user["user_id"])).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Analysis not found.")
            anl = db.serialize_analysis(row, include_result=True)
        return completeness.inspect_calculation_trace(anl)

    @application.post("/api/v10/diagnose-failure")
    def api_diagnose_failure(body: dict[str, Any], user: dict = Depends(get_current_user)):
        return completeness.classify_failure(str(body.get("error_text") or ""), body.get("verification"))

    @application.get("/api/v10/evidence-library")
    def api_evidence_library(q: str = "", user: dict = Depends(get_current_user)):
        query = q.strip().lower()
        items = [
            item for item in completeness.EVIDENCE_LIBRARY
            if not query or query in item["title"].lower() or query in item["authors"].lower() or query in item["module"].lower() or query in item["id"].lower()
        ]
        return {"references": items, "total": len(completeness.EVIDENCE_LIBRARY)}

    @application.get("/api/v10/academy")
    def api_academy(user: dict = Depends(get_current_user)):
        return {"lessons": completeness.ACADEMY_LESSONS}

    @application.get("/api/projects/{project_id}/timeline")
    def api_project_timeline(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id)
        with db.connect() as conn:
            snaps = conn.execute(
                "SELECT id, analysis_id, canonical_spec_hash, snapshot_json, software_commit, created_at FROM analysis_snapshots WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 50",
                (project_id, user["user_id"]),
            ).fetchall()
            anls = conn.execute(
                "SELECT id, analysis_type, title, edition_used, status, feasible, runtime_ms, created_at FROM analyses WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 50",
                (project_id, user["user_id"]),
            ).fetchall()
        anl_map = {a["id"]: dict(a) for a in anls}
        timeline = []
        for s in snaps:
            meta = anl_map.get(s["analysis_id"], {})
            timeline.append({
                "snapshot_id": s["id"],
                "analysis_id": s["analysis_id"],
                "analysis_type": meta.get("analysis_type"),
                "title": meta.get("title"),
                "status": meta.get("status"),
                "feasible": meta.get("feasible"),
                "canonical_spec_hash": s["canonical_spec_hash"],
                "software_commit": s["software_commit"],
                "created_at": s["created_at"],
                "snapshot": json.loads(s["snapshot_json"]),
            })
        return {"timeline": timeline}

    @application.post("/api/projects/{project_id}/snapshots/{snapshot_id}/restore")
    def api_restore_snapshot(project_id: str, snapshot_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, require_write=True, action_label="restore project configuration from snapshot")
        with db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM analysis_snapshots WHERE id = ? AND project_id = ? AND user_id = ?",
                (snapshot_id, project_id, user["user_id"]),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Snapshot not found.")
        snap = json.loads(row["snapshot_json"])
        return {"restored_snapshot_id": snapshot_id, "immutable_note": "Historical completed runs remain untouched.", "config": snap.get("config", {})}

    @application.get("/api/projects/{project_id}/peer-reviews")
    def api_list_peer_reviews(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id)
        with db.connect() as conn:
            rows = conn.execute("SELECT * FROM peer_reviews WHERE project_id = ? ORDER BY created_at DESC LIMIT 100", (project_id,)).fetchall()
        return {"reviews": [dict(r) for r in rows]}

    @application.post("/api/projects/{project_id}/peer-reviews")
    def api_create_peer_review(project_id: str, body: dict[str, Any], user: dict = Depends(get_current_user)):
        # Reviewers/analysts/administrators may post structured review notes on authorized projects
        _require_project_and_capability(user, project_id)
        comment = str(body.get("comment") or "").strip()
        if len(comment) < 3:
            raise HTTPException(status_code=400, detail="Peer review comment must be at least 3 characters.")
        rid = db.new_id("rev")
        now = db.utc_now_iso()
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO peer_reviews (id, project_id, analysis_id, reviewer_user_id, reviewer_name, reviewer_role, status, comment, expected_value, observed_value, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid, project_id, body.get("analysis_id"), user["user_id"], user.get("display_name", "Reviewer"),
                    user.get("rbac_role", "reviewer"), str(body.get("status") or "open"),
                    comment, str(body.get("expected_value") or ""), str(body.get("observed_value") or ""), now,
                ),
            )
            r = conn.execute("SELECT * FROM peer_reviews WHERE id = ?", (rid,)).fetchone()
        return {"review": dict(r)}

    @application.get("/api/feedback")
    def api_list_feedback(user: dict = Depends(get_current_user)):
        with db.connect() as conn:
            rows = conn.execute("SELECT * FROM tester_feedback WHERE user_id = ? ORDER BY created_at DESC LIMIT 50", (user["user_id"],)).fetchall()
        return {"feedback": [dict(r) for r in rows]}

    @application.post("/api/feedback")
    def api_submit_feedback(body: dict[str, Any], user: dict = Depends(get_current_user)):
        fid = db.new_id("fb")
        now = db.utc_now_iso()
        attach_diag = bool(body.get("consent_attach_diagnostics", False))
        diag = {}
        if attach_diag:
            diag = {
                "edition": str(body.get("edition") or ""),
                "route": str(body.get("route") or ""),
                "client_ua": str(body.get("user_agent") or "")[:120],
                "secrets_stripped": True,
            }
        with db.connect() as conn:
            conn.execute(
                """
                INSERT INTO tester_feedback (id, user_id, project_id, module, category, severity, expected_behavior, actual_behavior, repro_steps, run_id, diagnostics_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fid, user["user_id"], body.get("project_id"), str(body.get("module") or "general"),
                    str(body.get("category") or "bug"), str(body.get("severity") or "medium"),
                    str(body.get("expected_behavior") or ""), str(body.get("actual_behavior") or ""),
                    str(body.get("repro_steps") or ""), body.get("run_id"), db.dump_json_field(diag), now,
                ),
            )
            row = conn.execute("SELECT * FROM tester_feedback WHERE id = ?", (fid,)).fetchone()
        return {"feedback": dict(row)}

    @application.get("/api/v10/sbom")
    def api_v10_sbom(user: dict = Depends(get_current_user)):
        return completeness.generate_sbom_inventory()

    @application.get("/api/v10/readiness")
    def api_v10_readiness(user: dict = Depends(get_current_user)):
        return completeness.get_readiness_dashboard()

    @application.get("/api/projects/{project_id}/jobs")
    def api_list_jobs(project_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id)
        with db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM analysis_jobs WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT 50",
                (project_id, user["user_id"]),
            ).fetchall()
        return {"jobs": [dict(r) for r in rows]}

    @application.post("/api/projects/{project_id}/jobs/{job_id}/cancel")
    def api_cancel_job(project_id: str, job_id: str, user: dict = Depends(get_current_user)):
        _require_project_and_capability(user, project_id, require_write=True, action_label="cancel job")
        with db.connect() as conn:
            cur = conn.execute(
                "UPDATE analysis_jobs SET cancel_requested = 1, status = 'CANCELLED', updated_at = ? WHERE id = ? AND project_id = ? AND user_id = ?",
                (db.utc_now_iso(), job_id, project_id, user["user_id"]),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Job not found.")
        return {"cancelled": True, "job_id": job_id}

    @application.get("/api/enterprise/audit")
    def api_enterprise_audit_log(project_id: Optional[str] = None, user: dict = Depends(get_current_user)):
        try:
            events = enterprise.list_enterprise_audit(user, project_id=project_id)
            return {"audit_events": events}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @application.patch("/api/enterprise/rbac/role")
    def api_enterprise_rbac_role(body: schemas.RbacRolePatchRequest, user: dict = Depends(get_current_user)):
        target_id = body.target_user_id or user["user_id"]
        try:
            updated = auth.update_user_rbac_role(user, target_id, body.rbac_role)
            enterprise.record_enterprise_audit(
                actor_user_id=user["user_id"], actor_role=user.get("rbac_role", "administrator"),
                action="rbac_role_update", target_type="user", target_id=target_id,
                details={"new_role": body.rbac_role},
            )
            return {"user": updated}
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except (ValueError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ---- Offline SPA Static Hosting (resolved dynamically so builds after app import still serve) ----
    @application.get("/assets/{asset_path:path}")
    def serve_assets(asset_path: str):
        if ".." in asset_path.replace("\\", "/").split("/"):
            return JSONResponse({"detail": "Asset not found"}, status_code=404)
        assets_dir = (FRONTEND_DIST / "assets").resolve()
        target = (assets_dir / asset_path).resolve()
        if target.is_file() and target.is_relative_to(assets_dir):
            return FileResponse(str(target))
        return JSONResponse({"detail": "Asset not found"}, status_code=404)

    @application.get("/{full_path:path}")
    def serve_spa(full_path: str):
        norm = full_path.replace("\\", "/")
        if norm.startswith(("api/", "assets/")) or ".." in norm.split("/") or Path(norm).suffix.lower() in {".py", ".sqlite3", ".db", ".env", ".ps1"}:
            return JSONResponse({"detail": "Not found"}, status_code=404)
        dist_root = FRONTEND_DIST.resolve()
        target = (dist_root / full_path).resolve()
        if full_path and target.is_file() and target.is_relative_to(dist_root):
            return FileResponse(str(target))
        index_file = dist_root / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file))
        return JSONResponse({"detail": "ZENNO frontend bundle not built yet."}, status_code=503)

    return application


app = create_app()
