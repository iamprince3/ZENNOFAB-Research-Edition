"""SQLite persistence layer for ZENNO with strict user-level project isolation."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import sqlite3
from typing import Any, Optional
import uuid

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = REPO_ROOT / ".zenno_data"
DEFAULT_DB_PATH = DEFAULT_DATA_DIR / "zenno.sqlite3"


def get_db_path() -> Path:
    configured = os.environ.get("ZENNO_DB_PATH", "").strip()
    path = Path(configured) if configured else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str = "") -> str:
    token = uuid.uuid4().hex
    return f"{prefix}_{token}" if prefix else token


@contextmanager
def connect(db_path: Optional[Path] = None):
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE,
    display_name TEXT NOT NULL,
    auth_mode TEXT NOT NULL CHECK (auth_mode IN ('local', 'online')),
    organization TEXT NOT NULL DEFAULT '',
    role_title TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    last_login_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    auth_mode TEXT NOT NULL CHECK (auth_mode IN ('local', 'online')),
    verified INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS email_challenges (
    id TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    otp_hash TEXT NOT NULL,
    link_token_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    consumed INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    objective TEXT NOT NULL DEFAULT '',
    site_name TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    researcher TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    analysis_type TEXT NOT NULL DEFAULT 'Site Energy & BESS Evaluation',
    analysis_period TEXT NOT NULL DEFAULT '',
    data_source TEXT NOT NULL DEFAULT 'User Project Input (Pending Import)',
    notes TEXT NOT NULL DEFAULT '',
    edition TEXT NOT NULL DEFAULT 'BASIC',
    archived INTEGER NOT NULL DEFAULT 0,
    battery_json TEXT,
    grid_json TEXT,
    tariff_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS datasets (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    dataset_kind TEXT NOT NULL,
    filename TEXT NOT NULL,
    source_format TEXT NOT NULL,
    provenance TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    interval_minutes INTEGER,
    start_utc TEXT,
    end_utc TEXT,
    sha256 TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS analyses (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    analysis_type TEXT NOT NULL,
    title TEXT NOT NULL,
    edition_used TEXT NOT NULL,
    dataset_id TEXT,
    config_json TEXT NOT NULL,
    result_json TEXT NOT NULL,
    status TEXT NOT NULL,
    feasible INTEGER,
    runtime_ms REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    mode TEXT NOT NULL,
    style TEXT NOT NULL DEFAULT 'Technical Engineering',
    narrative_json TEXT NOT NULL,
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS agent_audit_log (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    project_id TEXT,
    agent_id TEXT NOT NULL,
    action TEXT NOT NULL,
    permission_scope TEXT NOT NULL,
    approved_by_user INTEGER NOT NULL,
    request_json TEXT NOT NULL,
    response_summary TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS forecast_models (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    version_tag TEXT NOT NULL,
    target TEXT NOT NULL,
    model_name TEXT NOT NULL,
    horizon_steps INTEGER NOT NULL,
    dataset_id TEXT,
    provenance TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    config_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('candidate', 'promoted', 'archived')),
    promoted_by_user INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    promoted_at TEXT,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS workspace_prefs (
    user_id TEXT PRIMARY KEY,
    prefs_json TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS spatial_worlds (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    version_tag TEXT NOT NULL DEFAULT 'v1',
    is_cloned_from TEXT,
    nodes_json TEXT NOT NULL,
    edges_json TEXT NOT NULL,
    weather_json TEXT NOT NULL,
    last_powerflow_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS agent_workflows (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    nodes_json TEXT NOT NULL,
    edges_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS agent_runs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    objective TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'orchestration',
    workflow_id TEXT,
    plan_json TEXT NOT NULL,
    steps_json TEXT NOT NULL,
    status TEXT NOT NULL,
    evidence_state TEXT NOT NULL,
    cancel_requested INTEGER NOT NULL DEFAULT 0,
    max_runtime_s REAL NOT NULL DEFAULT 20.0,
    approved_by_user INTEGER NOT NULL DEFAULT 0,
    result_json TEXT NOT NULL,
    error_text TEXT,
    runtime_ms REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL,
    completed_at TEXT,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS project_memory (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    memory_kind TEXT NOT NULL CHECK (memory_kind IN ('objective', 'assumption', 'decision', 'dataset_note', 'fact', 'interpretation')),
    title TEXT NOT NULL,
    content_json TEXT NOT NULL,
    is_fact INTEGER NOT NULL DEFAULT 1,
    source_ref TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS llm_settings (
    user_id TEXT PRIMARY KEY,
    enabled INTEGER NOT NULL DEFAULT 0,
    provider TEXT NOT NULL DEFAULT 'disabled',
    endpoint_url TEXT NOT NULL DEFAULT 'http://127.0.0.1:11434',
    model_name TEXT NOT NULL DEFAULT 'qwen2.5:7b-instruct',
    context_size INTEGER NOT NULL DEFAULT 4096,
    timeout_s REAL NOT NULL DEFAULT 8.0,
    max_tokens INTEGER NOT NULL DEFAULT 512,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sites (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    region TEXT NOT NULL DEFAULT 'India',
    data_mode TEXT NOT NULL CHECK (data_mode IN ('modeled', 'measured')),
    dataset_id TEXT,
    dataset_version INTEGER NOT NULL DEFAULT 1,
    annual_production_units REAL NOT NULL DEFAULT 1000.0,
    production_unit_label TEXT NOT NULL DEFAULT 'MWh_eq',
    production_period_label TEXT NOT NULL DEFAULT 'annual_365d',
    production_period_hours REAL NOT NULL DEFAULT 8760.0,
    grid_emission_factor_kg_kwh REAL NOT NULL DEFAULT 0.716,
    emission_source TEXT NOT NULL DEFAULT 'User / CEA Baseline Factor',
    emission_ref_year INTEGER NOT NULL DEFAULT 2024,
    metadata_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS mapping_templates (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    dataset_kind TEXT NOT NULL,
    mapping_json TEXT NOT NULL,
    timezone_name TEXT NOT NULL DEFAULT 'UTC',
    unit_policy_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS analysis_jobs (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL,
    stage TEXT NOT NULL,
    progress_note TEXT NOT NULL DEFAULT '',
    records_total INTEGER NOT NULL DEFAULT 0,
    records_processed INTEGER NOT NULL DEFAULT 0,
    elapsed_ms REAL NOT NULL DEFAULT 0.0,
    spec_hash TEXT NOT NULL DEFAULT '',
    spec_json TEXT NOT NULL DEFAULT '{}',
    result_analysis_id TEXT,
    error_detail TEXT,
    cancel_requested INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS assets (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    site_id TEXT,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    asset_type TEXT NOT NULL,
    model_type TEXT NOT NULL,
    provenance TEXT NOT NULL DEFAULT 'SYNTHETIC_SPEC',
    world_node_id TEXT,
    dataset_id TEXT,
    rated_kw REAL NOT NULL DEFAULT 0.0,
    rated_kwh REAL NOT NULL DEFAULT 0.0,
    config_json TEXT NOT NULL,
    assumptions_json TEXT NOT NULL,
    version_num INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS research_experiments (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL,
    question TEXT NOT NULL,
    hypothesis TEXT NOT NULL DEFAULT '',
    strategy_type TEXT NOT NULL CHECK (strategy_type IN ('grid_search', 'random_search', 'sensitivity', 'monte_carlo', 'ablation')),
    variable_grid_json TEXT NOT NULL,
    seed INTEGER NOT NULL DEFAULT 42,
    budget_limit INTEGER NOT NULL DEFAULT 12,
    config_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    approved_by_user INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL,
    manifest_json TEXT NOT NULL,
    runtime_ms REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL,
    completed_at TEXT,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS enterprise_audit_events (
    id TEXT PRIMARY KEY,
    actor_user_id TEXT NOT NULL,
    actor_role TEXT NOT NULL,
    project_id TEXT,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS analysis_snapshots (
    id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    canonical_spec_hash TEXT NOT NULL,
    snapshot_json TEXT NOT NULL,
    software_commit TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS peer_reviews (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    analysis_id TEXT,
    reviewer_user_id TEXT NOT NULL,
    reviewer_name TEXT NOT NULL,
    reviewer_role TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    comment TEXT NOT NULL,
    expected_value TEXT NOT NULL DEFAULT '',
    observed_value TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (reviewer_user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS tester_feedback (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    project_id TEXT,
    module TEXT NOT NULL,
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    expected_behavior TEXT NOT NULL,
    actual_behavior TEXT NOT NULL,
    repro_steps TEXT NOT NULL DEFAULT '',
    run_id TEXT,
    diagnostics_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
"""


def backup_db_before_migration(target_path: Path) -> Optional[Path]:
    """Create a timestamped safety backup before applying schema migrations to an existing DB."""
    if not target_path.is_file() or target_path.stat().st_size == 0:
        return None
    try:
        probe = sqlite3.connect(str(target_path), timeout=5.0)
        tables = {r[0] for r in probe.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        user_cols = {r[1] for r in probe.execute("PRAGMA table_info(users)").fetchall()} if "users" in tables else set()
        site_cols = {r[1] for r in probe.execute("PRAGMA table_info(sites)").fetchall()} if "sites" in tables else set()
        probe.close()
        required = {
            "agent_runs", "agent_workflows", "project_memory", "llm_settings",
            "sites", "assets", "research_experiments", "enterprise_audit_events",
            "mapping_templates", "analysis_jobs",
        }
        if required.issubset(tables) and "rbac_role" in user_cols and "dataset_id" in site_cols:
            return None
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        backup_path = target_path.with_name(f"{target_path.stem}.pre_migration_backup_{stamp}{target_path.suffix}")
        shutil.copy2(target_path, backup_path)
        return backup_path
    except Exception:
        return None


def _ensure_column(conn: sqlite3.Connection, table: str, col: str, ddl: str) -> None:
    cols = {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def init_db(db_path: Optional[Path] = None) -> None:
    target = db_path or get_db_path()
    backup_db_before_migration(target)
    with connect(target) as conn:
        conn.executescript(SCHEMA_SQL)
        _ensure_column(conn, "users", "rbac_role", "TEXT NOT NULL DEFAULT 'administrator'")
        _ensure_column(conn, "sites", "dataset_id", "TEXT")
        _ensure_column(conn, "sites", "dataset_version", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(conn, "sites", "production_period_label", "TEXT NOT NULL DEFAULT 'annual_365d'")
        _ensure_column(conn, "sites", "production_period_hours", "REAL NOT NULL DEFAULT 8760.0")
        _ensure_column(conn, "datasets", "version_num", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(conn, "datasets", "site_id", "TEXT")
        _ensure_column(conn, "datasets", "worksheet", "TEXT")
        _ensure_column(conn, "datasets", "normalized_sha256", "TEXT")
        _ensure_column(conn, "datasets", "source_timezone", "TEXT NOT NULL DEFAULT 'UTC'")
        _ensure_column(conn, "datasets", "quality_json", "TEXT NOT NULL DEFAULT '{}'")
        _ensure_column(conn, "datasets", "transformation_json", "TEXT NOT NULL DEFAULT '[]'")
        _ensure_column(conn, "datasets", "unmapped_channels_json", "TEXT NOT NULL DEFAULT '{}'")
        _ensure_column(conn, "analyses", "canonical_spec_hash", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "analyses", "dataset_version", "INTEGER NOT NULL DEFAULT 1")
        _ensure_column(conn, "analyses", "dataset_sha256", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "analyses", "software_version", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "analyses", "git_commit", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(conn, "analyses", "verification_json", "TEXT NOT NULL DEFAULT '{}'")
        _ensure_column(conn, "analyses", "result_status", "TEXT NOT NULL DEFAULT 'COMPLETED'")
        # Non-destructive migration from prior 5-edition labels to the approved 4 editions
        conn.execute("UPDATE projects SET edition = 'PRO' WHERE UPPER(TRIM(edition)) = 'ADVANCED'")
        conn.execute("UPDATE projects SET edition = 'ULTRA PRO' WHERE UPPER(TRIM(edition)) IN ('ULTRA', 'ULTRA_PRO')")
        conn.execute("UPDATE projects SET edition = 'ULTRA PRO MAX' WHERE UPPER(TRIM(edition)) IN ('PRO MAX', 'PRO_MAX', 'ULTRA_PRO_MAX')")


def _json_loads(text: Optional[str], default: Any = None) -> Any:
    if not text:
        return default
    return json.loads(text)


def _json_default(obj: Any) -> Any:
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    if hasattr(obj, "total_seconds"):
        return obj.total_seconds()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _json_dumps(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, allow_nan=False, default=_json_default)


def _normalize_stored_edition(raw: Any) -> str:
    val = str(raw or "BASIC").strip().upper()
    return {
        "ADVANCED": "PRO",
        "ULTRA": "ULTRA PRO",
        "ULTRA_PRO": "ULTRA PRO",
        "PRO MAX": "ULTRA PRO MAX",
        "PRO_MAX": "ULTRA PRO MAX",
        "ULTRA_PRO_MAX": "ULTRA PRO MAX",
    }.get(val, val)


def serialize_project(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "name": row["name"],
        "objective": row["objective"],
        "site_name": row["site_name"],
        "location": row["location"],
        "researcher": row["researcher"],
        "description": row["description"],
        "analysis_type": row["analysis_type"],
        "analysis_period": row["analysis_period"],
        "data_source": row["data_source"],
        "notes": row["notes"],
        "edition": _normalize_stored_edition(row["edition"]),
        "archived": bool(row["archived"]),
        "battery_config": _json_loads(row["battery_json"]),
        "grid_config": _json_loads(row["grid_json"], {"max_import_kw": None, "max_export_kw": None}),
        "tariff_config": _json_loads(row["tariff_json"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def serialize_dataset(row: sqlite3.Row, include_payload: bool = False) -> dict:
    keys = set(row.keys())
    item = {
        "id": row["id"],
        "project_id": row["project_id"],
        "name": row["name"],
        "dataset_kind": row["dataset_kind"],
        "filename": row["filename"],
        "source_format": row["source_format"],
        "provenance": row["provenance"],
        "row_count": row["row_count"],
        "interval_minutes": row["interval_minutes"],
        "start_utc": row["start_utc"],
        "end_utc": row["end_utc"],
        "sha256": row["sha256"],
        "version_num": int(row["version_num"]) if "version_num" in keys and row["version_num"] else 1,
        "site_id": row["site_id"] if "site_id" in keys else None,
        "worksheet": row["worksheet"] if "worksheet" in keys else row["source_format"],
        "normalized_sha256": row["normalized_sha256"] if "normalized_sha256" in keys and row["normalized_sha256"] else row["sha256"],
        "source_timezone": row["source_timezone"] if "source_timezone" in keys and row["source_timezone"] else "UTC",
        "validation": _json_loads(row["validation_json"], {}),
        "quality": _json_loads(row["quality_json"], {}) if "quality_json" in keys else {},
        "transformation_history": _json_loads(row["transformation_json"], []) if "transformation_json" in keys else [],
        "unmapped_channels": _json_loads(row["unmapped_channels_json"], {}) if "unmapped_channels_json" in keys else {},
        "created_at": row["created_at"],
    }
    if include_payload:
        item["payload"] = _json_loads(row["payload_json"], {})
    return item


def serialize_analysis(row: sqlite3.Row, include_result: bool = True) -> dict:
    keys = set(row.keys())
    item = {
        "id": row["id"],
        "project_id": row["project_id"],
        "analysis_type": row["analysis_type"],
        "title": row["title"],
        "edition_used": row["edition_used"],
        "dataset_id": row["dataset_id"],
        "dataset_version": int(row["dataset_version"]) if "dataset_version" in keys and row["dataset_version"] else 1,
        "dataset_sha256": row["dataset_sha256"] if "dataset_sha256" in keys else "",
        "canonical_spec_hash": row["canonical_spec_hash"] if "canonical_spec_hash" in keys else "",
        "software_version": row["software_version"] if "software_version" in keys else "",
        "git_commit": row["git_commit"] if "git_commit" in keys else "",
        "config": _json_loads(row["config_json"], {}),
        "verification": _json_loads(row["verification_json"], {}) if "verification_json" in keys else {},
        "result_status": row["result_status"] if "result_status" in keys and row["result_status"] else "COMPLETED",
        "status": row["status"],
        "feasible": None if row["feasible"] is None else bool(row["feasible"]),
        "runtime_ms": row["runtime_ms"],
        "created_at": row["created_at"],
    }
    if include_result:
        item["result"] = _json_loads(row["result_json"], {})
    return item


def serialize_report(row: sqlite3.Row, include_snapshot: bool = True) -> dict:
    item = {
        "id": row["id"],
        "project_id": row["project_id"],
        "title": row["title"],
        "mode": row["mode"],
        "style": row["style"],
        "narrative": _json_loads(row["narrative_json"], {}),
        "created_at": row["created_at"],
    }
    if include_snapshot:
        item["snapshot"] = _json_loads(row["snapshot_json"], {})
    return item


def fetch_project_for_user(conn: sqlite3.Connection, project_id: str, user_id: str) -> sqlite3.Row:
    row = conn.execute(
        "SELECT * FROM projects WHERE id = ? AND user_id = ?",
        (project_id, user_id),
    ).fetchone()
    if row is None:
        raise KeyError("Project not found or access denied.")
    return row


def dump_json_field(data: Any) -> str:
    return _json_dumps(data)
