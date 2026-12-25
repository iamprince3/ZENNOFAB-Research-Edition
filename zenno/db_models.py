"""Declarative SQLAlchemy schema for ZENNOFAB V10 Research Edition (PostgreSQL & SQLite portable, 27 entities per Section 24)."""

from __future__ import annotations

from datetime import datetime, timezone
import os
import uuid
from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import declarative_base

metadata = MetaData()
Base = declarative_base(metadata=metadata)


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class UserORM(Base):
    __tablename__ = "users"
    id = Column(String(36), primary_key=True, default=_uuid)
    email = Column(String(255), unique=True, nullable=True)
    display_name = Column(String(120), nullable=False)
    auth_mode = Column(String(24), nullable=False, default="online")
    rbac_role = Column(String(32), nullable=False, default="engineer")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class OrganizationORM(Base):
    __tablename__ = "organizations"
    id = Column(String(36), primary_key=True, default=_uuid)
    name = Column(String(160), nullable=False)
    slug = Column(String(80), unique=True, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class MembershipORM(Base):
    __tablename__ = "memberships"
    id = Column(String(36), primary_key=True, default=_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(32), nullable=False, default="researcher")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class ProjectORM(Base):
    __tablename__ = "projects"
    id = Column(String(36), primary_key=True, default=_uuid)
    organization_id = Column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True)
    owner_user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(180), nullable=False)
    edition = Column(String(24), nullable=False, default="BASIC")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class SiteORM(Base):
    __tablename__ = "sites"
    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(160), nullable=False)
    timezone_iana = Column(String(64), nullable=False, default="UTC")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class AssetORM(Base):
    __tablename__ = "assets"
    id = Column(String(36), primary_key=True, default=_uuid)
    site_id = Column(String(36), ForeignKey("sites.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(160), nullable=False)
    asset_type = Column(String(48), nullable=False)


class AssetVersionORM(Base):
    __tablename__ = "asset_versions"
    id = Column(String(36), primary_key=True, default=_uuid)
    asset_id = Column(String(36), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    version_num = Column(Integer, nullable=False, default=1)
    parameters_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class DatasetORM(Base):
    __tablename__ = "datasets"
    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    site_id = Column(String(36), ForeignKey("sites.id", ondelete="SET NULL"), nullable=True)
    name = Column(String(180), nullable=False)
    dataset_kind = Column(String(48), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class DatasetVersionORM(Base):
    __tablename__ = "dataset_versions"
    id = Column(String(36), primary_key=True, default=_uuid)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    version_num = Column(Integer, nullable=False, default=1)
    raw_sha256 = Column(String(64), nullable=False)
    normalized_sha256 = Column(String(64), nullable=False)
    row_count = Column(Integer, nullable=False)
    interval_seconds = Column(Float, nullable=True)
    completeness = Column(Float, nullable=False, default=1.0)
    duplicate_rate = Column(Float, nullable=False, default=0.0)
    imputation_fraction = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class DatasetMappingORM(Base):
    __tablename__ = "dataset_mappings"
    id = Column(String(36), primary_key=True, default=_uuid)
    dataset_version_id = Column(String(36), ForeignKey("dataset_versions.id", ondelete="CASCADE"), nullable=False)
    mapping_json = Column(Text, nullable=False)
    timezone_iana = Column(String(64), nullable=False, default="UTC")


class DataQualityIssueORM(Base):
    __tablename__ = "data_quality_issues"
    id = Column(String(36), primary_key=True, default=_uuid)
    dataset_version_id = Column(String(36), ForeignKey("dataset_versions.id", ondelete="CASCADE"), nullable=False)
    severity = Column(String(24), nullable=False)
    category = Column(String(64), nullable=False)
    detail = Column(Text, nullable=False)
    blocking = Column(Boolean, nullable=False, default=False)


class TariffVersionORM(Base):
    __tablename__ = "tariff_versions"
    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    utility_name = Column(String(120), nullable=False, default="Custom / Partial")
    rules_json = Column(Text, nullable=False)
    currency = Column(String(8), nullable=False, default="INR")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class ModelORM(Base):
    __tablename__ = "models"
    id = Column(String(36), primary_key=True, default=_uuid)
    slug = Column(String(80), unique=True, nullable=False)
    title = Column(String(160), nullable=False)
    domain = Column(String(64), nullable=False)


class ModelVersionORM(Base):
    __tablename__ = "model_versions"
    id = Column(String(36), primary_key=True, default=_uuid)
    model_id = Column(String(36), ForeignKey("models.id", ondelete="CASCADE"), nullable=False)
    version_tag = Column(String(32), nullable=False)
    equations_latex = Column(Text, nullable=False, default="")
    assumptions_json = Column(Text, nullable=False, default="[]")


class ScenarioSetORM(Base):
    __tablename__ = "scenario_sets"
    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    sampling_method = Column(String(64), nullable=False)
    random_seed = Column(Integer, nullable=False, default=42)
    scenario_count = Column(Integer, nullable=False, default=100)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class ScenarioORM(Base):
    __tablename__ = "scenarios"
    id = Column(String(36), primary_key=True, default=_uuid)
    scenario_set_id = Column(String(36), ForeignKey("scenario_sets.id", ondelete="CASCADE"), nullable=False)
    probability = Column(Float, nullable=False)
    parameters_json = Column(Text, nullable=False)


class ExperimentORM(Base):
    __tablename__ = "experiments"
    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(180), nullable=False)
    hypothesis = Column(Text, nullable=False)
    arms_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class SimulationRunORM(Base):
    __tablename__ = "simulation_runs"
    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    snapshot_hash = Column(String(64), nullable=False)
    residual_kwh = Column(Float, nullable=False)
    feasible = Column(Boolean, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class OptimizationRunORM(Base):
    __tablename__ = "optimization_runs"
    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    snapshot_hash = Column(String(64), nullable=False)
    solver_name = Column(String(48), nullable=False)
    solver_status = Column(String(32), nullable=False)
    objective_value = Column(Float, nullable=True)
    runtime_seconds = Column(Float, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class ForecastRunORM(Base):
    __tablename__ = "forecast_runs"
    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    target = Column(String(64), nullable=False)
    mae = Column(Float, nullable=True)
    rmse = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class AssuranceRunORM(Base):
    __tablename__ = "assurance_runs"
    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    classification = Column(String(48), nullable=False)
    empirical_feasibility = Column(Float, nullable=True)
    cvar_alpha = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class ResultArtifactORM(Base):
    __tablename__ = "result_artifacts"
    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    artifact_type = Column(String(48), nullable=False)
    storage_uri = Column(String(512), nullable=False)
    sha256 = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class ReportORM(Base):
    __tablename__ = "reports"
    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False)
    mode = Column(String(48), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class CitationORM(Base):
    __tablename__ = "citations"
    id = Column(String(36), primary_key=True, default=_uuid)
    ref_code = Column(String(24), nullable=False)
    doi_or_url = Column(String(300), nullable=False)
    summary = Column(Text, nullable=False)


class JobORM(Base):
    __tablename__ = "jobs"
    id = Column(String(36), primary_key=True, default=_uuid)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    status = Column(String(24), nullable=False, default="queued")
    progress_processed = Column(Integer, nullable=False, default=0)
    progress_total = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class AuditEventORM(Base):
    __tablename__ = "audit_events"
    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), nullable=True)
    action = Column(String(64), nullable=False)
    detail_json = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


class FeedbackORM(Base):
    __tablename__ = "feedback"
    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    project_id = Column(String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    category = Column(String(48), nullable=False)
    observation = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_now)


def get_sqlalchemy_database_url() -> str:
    configured = os.environ.get("ZENNO_DATABASE_URL", "").strip()
    if configured:
        return configured
    from .db import get_db_path
    return f"sqlite:///{get_db_path().as_posix()}"


def get_schema_summary() -> dict[str, Any]:
    url = get_sqlalchemy_database_url()
    dialect = url.split(":", 1)[0].split("+", 1)[0]
    tables = sorted(metadata.tables.keys())
    return {
        "entity_count": len(tables),
        "tables": tables,
        "configured_dialect": dialect,
        "postgresql_ready": True,
        "uuid_primary_keys": True,
    }


def create_orm_schema(url: str | None = None):
    engine = create_engine(url or get_sqlalchemy_database_url(), future=True)
    metadata.create_all(engine)
    return engine
