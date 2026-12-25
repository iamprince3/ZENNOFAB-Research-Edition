"""Centralized four-edition capability registry for ZENNOFAB (Basic, Pro, Ultra Pro, Ultra Pro Max)."""

from dataclasses import dataclass

BASIC = "BASIC"
PRO = "PRO"
ULTRA_PRO = "ULTRA PRO"
ULTRA_PRO_MAX = "ULTRA PRO MAX"

# Backward-compatible aliases so legacy or temporary 5-tier preferences migrate without capability loss
LEGACY_EDITION_ALIASES = {
    "ADVANCED": PRO,
    "ULTRA": ULTRA_PRO,
    "ULTRA_PRO": ULTRA_PRO,
    "PRO MAX": ULTRA_PRO_MAX,
    "PRO_MAX": ULTRA_PRO_MAX,
    "ULTRA_PRO_MAX": ULTRA_PRO_MAX,
}

# Preserve helper constant names if external scripts import them
ADVANCED = PRO
ULTRA = ULTRA_PRO
PRO_MAX = ULTRA_PRO_MAX

EDITION_ORDER = (BASIC, PRO, ULTRA_PRO, ULTRA_PRO_MAX)

# Canonical 13-section IA for ZENNOFAB
NAV_ITEMS = (
    "home",
    "projects",
    "data",
    "enterprise",
    "simulation",
    "optimization",
    "predictive",
    "battery_intelligence",
    "digital_twin",
    "reports",
    "copilot",
    "research",
    "settings",
)


@dataclass(frozen=True)
class EditionSpec:
    id: str
    label: str
    tagline: str
    focus: str
    nav_sections: tuple[str, ...]
    workspaces: tuple[str, ...]
    capabilities: frozenset[str]
    models: tuple[str, ...]
    report_modes: tuple[str, ...]
    export_formats: tuple[str, ...]


_BASIC_CAPS = frozenset({
    "project_management",
    "battery_config",
    "manual_data_entry",
    "file_import",
    "measurement_import",
    "planning_sizing",
    "site_simulation",
    "battery_step",
    "soc_analysis",
    "energy_flow_viz",
    "basic_results",
    "quick_report",
    "export_csv",
    "export_json",
    "export_html",
    "export_pdf",
    "knowledge_search",
    "settings",
})

_PRO_CAPS = _BASIC_CAPS | frozenset({
    "energy_economics",
    "inr_tariff",
    "tariff_sheet_import",
    "planning_economics",
    "planning_configs",
    "predictive_counterfactual",
    "economic_dispatch",
    "degradation_analysis",
    "economic_comparison",
    "financial_reporting",
    "copilot_basic",
    "agent_limited",
    "workflow_builder",
    "asset_registry",
    "export_xlsx",
    "export_docx",
})

_ULTRA_PRO_CAPS = _PRO_CAPS | frozenset({
    "enterprise_command",
    "multi_site_compare",
    "recorded_replay",
    "carbon_emissions",
    "predictive_forecasting",
    "predictive_probabilistic",
    "predictive_trust",
    "predictive_anomaly",
    "predictive_decision",
    "predictive_retraining",
    "uncertainty_lab",
    "adaptive_dispatch",
    "stress_testing",
    "robust_optimization",
    "battery_ml",
    "hybrid_model",
    "decision_failure_analysis",
    "spatial_basic",
    "spatial_configure",
    "spatial_clone",
    "spatial_powerflow",
    "spatial_network",
    "spatial_weather",
    "nl_to_world",
    "project_memory",
    "timeseries_powerflow",
    "digital_twin_sim",
    "digital_twin_soc",
    "advanced_visualization",
})

_ULTRA_PRO_MAX_CAPS = _ULTRA_PRO_CAPS | frozenset({
    "planning_pareto",
    "planning_sensitivity",
    "digital_twin_estimation",
    "digital_twin_validation",
    "digital_twin_degradation",
    "predictive_model_promotion",
    "spatial_vpp",
    "spatial_hosting",
    "spatial_resilience",
    "spatial_ev",
    "future_lab",
    "physics_verify",
    "copilot_pro",
    "multi_agent_orchestration",
    "llm_optional_adapter",
    "research_studio",
    "benchmark_lab",
    "network_constrained_dispatch",
    "enterprise_governance",
    "twin_comparison_lab",
    "scientific_validation",
    "risk_intelligence",
    "experiment_management",
    "dataset_laboratory",
    "model_comparison",
    "detailed_report",
    "presentation_studio",
    "export_pptx",
    "ai_research_export",
    "agent_architecture",
})

EDITION_REGISTRY: dict[str, EditionSpec] = {
    BASIC: EditionSpec(
        id=BASIC,
        label="Basic",
        tagline="Clean Site & Storage Foundation",
        focus="Guided project setup, universal data ingestion, analytical battery sizing, AC energy ledger simulation, and quick reports.",
        nav_sections=("home", "projects", "data", "simulation", "reports", "settings"),
        workspaces=("command_center", "projects", "data_center", "simulation_lab", "battery_step", "energy_planning", "report_studio", "settings"),
        capabilities=_BASIC_CAPS,
        models=("AC Energy Ledger", "Single-Step Battery Model", "Site Utilization Metrics", "Analytical & Ledger Battery Sizing"),
        report_modes=("quick",),
        export_formats=("csv", "json", "html", "pdf"),
    ),
    PRO: EditionSpec(
        id=PRO,
        label="Pro",
        tagline="Energy Economics, Dispatch & Workflow Studio",
        focus="Basic capabilities plus INR & custom tariff settlement, HiGHS S1/S2/S3 economic dispatch, Rainflow/Arrhenius degradation, Copilot, Workflow Builder & Asset Registry.",
        nav_sections=("home", "projects", "data", "simulation", "optimization", "battery_intelligence", "reports", "copilot", "settings"),
        workspaces=(
            "command_center", "projects", "data_center", "simulation_lab", "battery_step",
            "economic_dispatch", "energy_planning", "degradation_lab", "predictive_counterfactual",
            "copilot", "workflow_builder", "report_studio", "settings",
        ),
        capabilities=_PRO_CAPS,
        models=(
            "AC Energy Ledger", "Single-Step Battery Model", "Analytical & Ledger Battery Sizing",
            "Solar + BESS Lifecycle Economics (INR)", "S1 Rule-Based, S2 Cost-Optimal & S3 Degradation MILP",
            "Rainflow D2 & Arrhenius D3 Degradation Models", "Dataset-Grounded Copilot & Audited Workflows",
        ),
        report_modes=("quick",),
        export_formats=("csv", "json", "html", "pdf", "xlsx", "docx"),
    ),
    ULTRA_PRO: EditionSpec(
        id=ULTRA_PRO,
        label="Ultra Pro",
        tagline="Spatial Grid, Predictive ML, Assurance & Foundational Twin",
        focus="Pro capabilities plus Enterprise multi-site normalization, Causal/Conformal forecasting, Decision Assurance (Wilson CI/CVaR), Robust S4, Cell ML, Digital Twin EKF/UKF & AC/DC/OPF Power Flow.",
        nav_sections=(
            "home", "projects", "data", "enterprise", "simulation", "optimization",
            "predictive", "battery_intelligence", "digital_twin", "reports", "copilot", "settings",
        ),
        workspaces=(
            "command_center", "projects", "data_center", "enterprise_hub",
            "simulation_lab", "economic_dispatch", "robust_lab", "predictive_lab", "predictive_counterfactual",
            "degradation_lab", "ml_intelligence", "hybrid_lab", "adaptive_lab", "uncertainty_lab",
            "digital_twin_sim", "digital_twin_soc", "spatial_world", "spatial_powerflow",
            "copilot", "workflow_builder", "report_studio", "settings",
        ),
        capabilities=_ULTRA_PRO_CAPS,
        models=(
            "AC Energy Ledger & S1–S4 Robust Minimax/CVaR Dispatch", "Decision Assurance (Wilson CI, CVaR & Multi-Model)",
            "Causal Walk-Forward Forecasting & Conformal Uncertainty", "AI Trust & Anomaly Engine + Cell Capacity ML",
            "AR(1) Monte Carlo Stress & S3-A Receding-Horizon MPC", "AC Newton-Raphson, DC Linear & DC OPF Power Flow",
            "Electro-Thermal ECM (Rint/1RC/2RC) + Causal EKF/UKF SOC",
        ),
        report_modes=("quick",),
        export_formats=("csv", "json", "html", "pdf", "xlsx", "docx"),
    ),
    ULTRA_PRO_MAX: EditionSpec(
        id=ULTRA_PRO_MAX,
        label="Ultra Pro Max",
        tagline="Full Research Studio, Benchmarks & Presentation Suite",
        focus="Complete ZENNOFAB flagship: 4-Arm Research Experiments, KaTeX Model Studio, Analytical Fixtures, Pareto/Tornado, ECM Parameter ID, VPP/EV/Hosting/N-1 Resilience, 8-Agent Orchestration & 16:9 PPTX Studio.",
        nav_sections=NAV_ITEMS,
        workspaces=(
            "command_center", "projects", "data_center", "enterprise_hub",
            "simulation_lab", "economic_dispatch", "robust_lab", "energy_planning",
            "predictive_lab", "degradation_lab", "ml_intelligence", "hybrid_lab", "uncertainty_lab", "adaptive_lab",
            "digital_twin_sim", "digital_twin_soc", "digital_twin_estimation", "digital_twin_degradation",
            "spatial_world", "spatial_powerflow", "spatial_vpp", "spatial_hosting", "spatial_resilience", "spatial_ev",
            "copilot", "nexus_agents", "research_studio", "benchmark_lab", "future_lab", "scientific_validation",
            "report_studio", "presentation_studio", "ai_export", "settings",
        ),
        capabilities=_ULTRA_PRO_MAX_CAPS,
        models=(
            "Complete AC Ledger, S1–S4 MILP, Rolling-Horizon & Network-Constrained Dispatch",
            "4-Arm Data-Quality Research Experiments & Decision Assurance",
            "Capacity Pareto Frontier, Tornado Sensitivity & VPP/EV/Hosting/N-1 Resilience",
            "Causal Forecasting + Conformal Uncertainty + Versioned Model Promotion",
            "ECM (Rint/1RC/2RC) + EKF/UKF + Parameter ID + Cell SOH/RUL ML",
            "Clean-Room Analytical Benchmarks & Independent Ledger Certification",
            "8-Agent Orchestration & 16:9 Executive Presentation Studio",
        ),
        report_modes=("quick", "detailed", "presentation", "ai_research"),
        export_formats=("csv", "json", "html", "pdf", "xlsx", "docx", "pptx", "ai_json", "ai_md"),
    ),
}


def validate_edition(edition: str) -> str:
    """Validate and normalize a requested edition identifier (with lossless legacy migration)."""
    raw = (edition or "").strip().upper()
    normalized = LEGACY_EDITION_ALIASES.get(raw, raw)
    if normalized not in EDITION_REGISTRY:
        raise ValueError(f"Unsupported edition '{edition}'. Choose one of {', '.join(EDITION_ORDER)}.")
    return normalized


def get_edition_spec(edition: str) -> EditionSpec:
    return EDITION_REGISTRY[validate_edition(edition)]


def has_capability(edition: str, capability: str) -> bool:
    return capability in get_edition_spec(edition).capabilities


def serialize_edition(spec: EditionSpec) -> dict:
    return {
        "id": spec.id,
        "label": spec.label,
        "tagline": spec.tagline,
        "focus": spec.focus,
        "nav_sections": list(spec.nav_sections),
        "workspaces": list(spec.workspaces),
        "capabilities": sorted(spec.capabilities),
        "models": list(spec.models),
        "report_modes": list(spec.report_modes),
        "export_formats": list(spec.export_formats),
    }


def serialize_all_editions() -> dict:
    return {
        "order": list(EDITION_ORDER),
        "editions": {key: serialize_edition(EDITION_REGISTRY[key]) for key in EDITION_ORDER},
    }
