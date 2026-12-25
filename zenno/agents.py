"""Extensible read-only AI agent contracts, permissions, resource limits, and audit log (Section 29)."""

from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Any, Optional

from . import db


@dataclass(frozen=True)
class AgentToolContract:
    name: str
    description: str
    permission_scope: str
    read_only: bool
    requires_user_approval: bool
    max_rows_returned: int
    timeout_ms: int
    input_schema: dict[str, str]
    output_schema: dict[str, str]


@dataclass(frozen=True)
class AgentBlueprint:
    id: str
    name: str
    domain: str
    description: str
    default_permission: str
    hardware_control_allowed: bool
    external_sharing_allowed: bool
    tools: tuple[AgentToolContract, ...]
    status: str


AGENT_BLUEPRINTS: dict[str, AgentBlueprint] = {
    "zenno-research-agent": AgentBlueprint(
        id="zenno-research-agent",
        name="ZENNO Research Agent",
        domain="Scientific Literature, Provenance & Methodology",
        description="Summarizes dataset provenance, model cards, equations, and peer-reviewed evidence bounds for active project runs.",
        default_permission="read_only",
        hardware_control_allowed=False,
        external_sharing_allowed=False,
        status="Extension contract registered · deterministic local read-only audit active · external LLM unconfigured",
        tools=(
            AgentToolContract(
                name="inspect_project_provenance",
                description="Audit dataset provenance, assumptions, and limitations in the active project.",
                permission_scope="read_only:project_metadata",
                read_only=True,
                requires_user_approval=True,
                max_rows_returned=100,
                timeout_ms=2000,
                input_schema={"project_id": "string"},
                output_schema={"provenance": "list[str]", "limitations": "list[str]", "secret_fields_redacted": "bool"},
            ),
        ),
    ),
    "zenno-energy-analyst": AgentBlueprint(
        id="zenno-energy-analyst",
        name="ZENNO Energy Analyst",
        domain="AC Energy Ledger & Site Utilization",
        description="Inspects simulation totals, energy residuals, solar curtailment, and constraint violation timestamps.",
        default_permission="read_only",
        hardware_control_allowed=False,
        external_sharing_allowed=False,
        status="Extension contract registered · deterministic local read-only audit active",
        tools=(
            AgentToolContract(
                name="audit_simulation_conservation",
                description="Verify AC conservation residuals and identify peak import/curtailment intervals.",
                permission_scope="read_only:analyses",
                read_only=True,
                requires_user_approval=True,
                max_rows_returned=200,
                timeout_ms=2000,
                input_schema={"project_id": "string"},
                output_schema={"checked_runs": "int", "max_residual_kwh": "float", "violations_found": "int"},
            ),
        ),
    ),
    "zenno-battery-intel-agent": AgentBlueprint(
        id="zenno-battery-intel-agent",
        name="ZENNO Battery Intelligence Agent",
        domain="SOH, Degradation & Cell Capacity ML",
        description="Reviews battery health assumptions, conformal intervals, OOD flags, and boundary distinctions between cell Ah and pack kWh.",
        default_permission="read_only",
        hardware_control_allowed=False,
        external_sharing_allowed=False,
        status="Extension contract registered · deterministic local read-only audit active",
        tools=(
            AgentToolContract(
                name="check_battery_health_scope",
                description="Summarize cell ML accuracy, OOD warnings, and pack SOH boundaries.",
                permission_scope="read_only:ml_analyses",
                read_only=True,
                requires_user_approval=True,
                max_rows_returned=100,
                timeout_ms=2000,
                input_schema={"project_id": "string"},
                output_schema={"ml_runs": "int", "selected_models": "list[str]", "warnings": "list[str]"},
            ),
        ),
    ),
    "zenno-data-quality-agent": AgentBlueprint(
        id="zenno-data-quality-agent",
        name="ZENNO Data Quality Agent",
        domain="Ingestion Integrity & Timestamp Audits",
        description="Inspects imported datasets for missing values, duplicate timestamps, cadence consistency, and unit conversion records.",
        default_permission="read_only",
        hardware_control_allowed=False,
        external_sharing_allowed=False,
        status="Extension contract registered · deterministic local read-only audit active",
        tools=(
            AgentToolContract(
                name="audit_project_datasets",
                description="Summarize validation diagnostics and SHA-256 integrity across project datasets.",
                permission_scope="read_only:datasets",
                read_only=True,
                requires_user_approval=True,
                max_rows_returned=100,
                timeout_ms=2000,
                input_schema={"project_id": "string"},
                output_schema={"dataset_count": "int", "datasets": "list[dict]"},
            ),
        ),
    ),
    "zenno-optimization-analyst": AgentBlueprint(
        id="zenno-optimization-analyst",
        name="ZENNO Optimization Analyst",
        domain="MILP Dispatch, Adaptive MPC & Robust Frontiers",
        description="Compares S1/S2/S3/S3-A/S4 outcomes, recovery rates, CVaR tails, and feasibility failures honestly.",
        default_permission="read_only",
        hardware_control_allowed=False,
        external_sharing_allowed=False,
        status="Extension contract registered · deterministic local read-only audit active",
        tools=(
            AgentToolContract(
                name="summarize_strategy_tradeoffs",
                description="Extract completed optimization metrics and failed stress scenarios.",
                permission_scope="read_only:optimization_analyses",
                read_only=True,
                requires_user_approval=True,
                max_rows_returned=100,
                timeout_ms=2000,
                input_schema={"project_id": "string"},
                output_schema={"optimization_runs": "int", "highlights": "list[str]"},
            ),
        ),
    ),
    "zenno-report-assistant": AgentBlueprint(
        id="zenno-report-assistant",
        name="ZENNO Report Assistant",
        domain="Technical Synthesis & Reproducibility Packs",
        description="Assembles structured AI-ready summaries from completed project runs without transmitting secrets.",
        default_permission="read_only",
        hardware_control_allowed=False,
        external_sharing_allowed=False,
        status="Extension contract registered · deterministic local read-only audit active",
        tools=(
            AgentToolContract(
                name="compile_readiness_checklist",
                description="Check which analyses and sections are populated for Quick/Detailed/PPTX export.",
                permission_scope="read_only:reports",
                read_only=True,
                requires_user_approval=True,
                max_rows_returned=50,
                timeout_ms=2000,
                input_schema={"project_id": "string"},
                output_schema={"ready_for_quick": "bool", "ready_for_detailed": "bool", "missing_sections": "list[str]"},
            ),
        ),
    ),
}


def list_agent_blueprints() -> list[dict[str, Any]]:
    return [asdict(bp) for bp in AGENT_BLUEPRINTS.values()]


def execute_readonly_agent_tool(
    *,
    user_id: str,
    project_id: str,
    agent_id: str,
    tool_name: str,
    user_approved: bool,
    db_path: Optional[Path] = None,
) -> dict[str, Any]:
    """Execute a strictly read-only deterministic inspection tool with explicit approval & SQLite audit log."""
    if agent_id not in AGENT_BLUEPRINTS:
        raise ValueError(f"Unknown agent blueprint '{agent_id}'.")
    bp = AGENT_BLUEPRINTS[agent_id]
    tool = next((t for t in bp.tools if t.name == tool_name), None)
    if tool is None:
        raise ValueError(f"Unknown tool '{tool_name}' for agent '{agent_id}'.")
    if tool.requires_user_approval and not user_approved:
        raise PermissionError("Explicit user approval is required before executing an agent tool.")
    if bp.hardware_control_allowed or bp.external_sharing_allowed or not tool.read_only:
        raise PermissionError("Policy violation: agents are restricted to read-only local execution.")

    with db.connect(db_path) as conn:
        proj_row = db.fetch_project_for_user(conn, project_id, user_id)
        project = db.serialize_project(proj_row)
        ds_rows = conn.execute(
            "SELECT * FROM datasets WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT ?",
            (project_id, user_id, tool.max_rows_returned),
        ).fetchall()
        datasets = [db.serialize_dataset(r, include_payload=False) for r in ds_rows]
        an_rows = conn.execute(
            "SELECT * FROM analyses WHERE project_id = ? AND user_id = ? ORDER BY created_at DESC LIMIT ?",
            (project_id, user_id, tool.max_rows_returned),
        ).fetchall()
        analyses = [db.serialize_analysis(r, include_result=True) for r in an_rows]

        if tool_name == "inspect_project_provenance":
            payload = {
                "project_name": project["name"],
                "provenance": [d["provenance"] for d in datasets] or [project["data_source"]],
                "limitations": [
                    "Research prototype; no hardware control or certified utility billing.",
                    "Secrets, auth tokens, and private emails are stripped from agent context.",
                ],
                "secret_fields_redacted": True,
            }
        elif tool_name == "audit_simulation_conservation":
            sims = [a for a in analyses if a["analysis_type"] == "simulation"]
            residuals = [
                abs(q["value"])
                for s in sims
                for q in (s["result"].get("scheduled_summary") or [])
                if q.get("key") == "balance_residual" and isinstance(q.get("value"), (int, float))
            ]
            violations = sum(len(s["result"].get("violations") or []) for s in sims)
            payload = {
                "checked_runs": len(sims),
                "max_residual_kwh": max(residuals) if residuals else None,
                "violations_found": violations,
            }
        elif tool_name == "check_battery_health_scope":
            mls = [a for a in analyses if a["analysis_type"] in ("ml_health", "hybrid")]
            payload = {
                "ml_runs": len(mls),
                "selected_models": [m["result"].get("selected_model") for m in mls],
                "warnings": [
                    "Cell Ah forecasts apply to next scheduled checkups under tested cell protocols only.",
                    "Cell ML outputs do not feed into operational pack dispatch.",
                ],
            }
        elif tool_name == "audit_project_datasets":
            payload = {
                "dataset_count": len(datasets),
                "datasets": [
                    {
                        "name": d["name"],
                        "kind": d["dataset_kind"],
                        "rows": d["row_count"],
                        "sha256": d["sha256"][:12],
                        "valid": d["validation"].get("valid", True),
                    }
                    for d in datasets
                ],
            }
        elif tool_name == "summarize_strategy_tradeoffs":
            opts = [a for a in analyses if a["analysis_type"] in ("dispatch", "adaptive", "robust", "uncertainty")]
            payload = {
                "optimization_runs": len(opts),
                "highlights": [f"{a['analysis_type']}: {a['title']} ({a['status']})" for a in opts],
            }
        else:
            types_done = {a["analysis_type"] for a in analyses}
            missing = [t for t in ("simulation", "dispatch", "degradation", "adaptive", "robust") if t not in types_done]
            payload = {
                "ready_for_quick": "simulation" in types_done,
                "ready_for_detailed": len(types_done) >= 2,
                "missing_sections": missing,
            }

        audit_id = db.new_id("agt")
        now = db.utc_now_iso()
        summary = json.dumps(payload, ensure_ascii=False)[:400]
        conn.execute(
            """
            INSERT INTO agent_audit_log (
                id, user_id, project_id, agent_id, action, permission_scope,
                approved_by_user, request_json, response_summary, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                audit_id,
                user_id,
                project_id,
                agent_id,
                tool_name,
                tool.permission_scope,
                1,
                json.dumps({"project_id": project_id, "tool": tool_name}),
                summary,
                now,
            ),
        )

    return {
        "audit_id": audit_id,
        "agent_id": agent_id,
        "tool_name": tool_name,
        "permission_scope": tool.permission_scope,
        "read_only": True,
        "executed_at": now,
        "output": payload,
    }


def list_agent_audit_logs(user_id: str, project_id: Optional[str] = None, db_path: Optional[Path] = None) -> list[dict]:
    with db.connect(db_path) as conn:
        if project_id:
            rows = conn.execute(
                "SELECT * FROM agent_audit_log WHERE user_id = ? AND project_id = ? ORDER BY created_at DESC LIMIT 50",
                (user_id, project_id),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM agent_audit_log WHERE user_id = ? ORDER BY created_at DESC LIMIT 50",
                (user_id,),
            ).fetchall()
    return [dict(r) for r in rows]
