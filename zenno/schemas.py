"""Pydantic request schemas for the ZENNO FastAPI backend."""

from typing import Any, Optional
from pydantic import BaseModel, Field


class LocalProfileCreateRequest(BaseModel):
    display_name: str = Field(..., min_length=2, max_length=64)
    organization: str = Field(default="", max_length=80)
    role_title: str = Field(default="", max_length=80)


class LocalLoginRequest(BaseModel):
    user_id: str = Field(..., min_length=3, max_length=64)


class OnlineRequestOtpRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=254)


class OnlineVerifyOtpRequest(BaseModel):
    challenge_id: str = Field(..., min_length=4, max_length=64)
    otp_code: Optional[str] = Field(default=None, max_length=16)
    link_token: Optional[str] = Field(default=None, max_length=128)
    display_name: Optional[str] = Field(default=None, max_length=64)


class BatteryConfigModel(BaseModel):
    enabled: bool = True
    nominal_energy_kwh: float = Field(..., gt=0, le=100_000_000)
    max_charge_kw: float = Field(..., gt=0, le=10_000_000)
    max_discharge_kw: float = Field(..., gt=0, le=10_000_000)
    charge_efficiency: float = Field(default=0.90, gt=0, le=1.0)
    discharge_efficiency: float = Field(default=0.80, gt=0, le=1.0)
    soh: float = Field(default=0.80, gt=0, le=1.0)
    min_soc: float = Field(default=0.10, ge=0.0, lt=1.0)
    max_soc: float = Field(default=0.90, gt=0.0, le=1.0)
    initial_soc: float = Field(default=0.50, ge=0.0, le=1.0)
    temperature_c: float = Field(default=25.0, ge=10.0, le=40.0)
    replacement_inr_per_kwh: float = Field(default=18000.0, ge=0.0)


class GridConfigModel(BaseModel):
    max_import_kw: Optional[float] = Field(default=None, ge=0.0)
    max_export_kw: Optional[float] = Field(default=None, ge=0.0)


class TariffConfigModel(BaseModel):
    tariff_kind: str = Field(default="Custom INR")
    off_peak: float = Field(default=7.0, ge=0.0)
    peak: float = Field(default=12.0, ge=0.0)
    peak_start_utc: int = Field(default=11, ge=0, lt=24)
    peak_end_utc: int = Field(default=13, gt=0, le=24)
    export_credit: float = Field(default=2.0, ge=0.0)
    demand_charge: float = Field(default=35.0, ge=0.0)
    replacement_per_kwh: float = Field(default=18000.0, ge=0.0)
    power_factor: float = Field(default=0.95, gt=0.0, le=1.0)


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=96)
    objective: str = Field(default="", max_length=1500)
    site_name: str = Field(default="", max_length=120)
    location: str = Field(default="", max_length=120)
    researcher: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=2000)
    analysis_type: str = Field(default="Site Energy & BESS Evaluation", max_length=120)
    analysis_period: str = Field(default="", max_length=120)
    data_source: str = Field(default="User Project Input (Pending Import)", max_length=240)
    notes: str = Field(default="", max_length=4000)
    edition: str = Field(default="BASIC")


class ProjectUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=96)
    objective: Optional[str] = Field(default=None, max_length=1500)
    site_name: Optional[str] = Field(default=None, max_length=120)
    location: Optional[str] = Field(default=None, max_length=120)
    researcher: Optional[str] = Field(default=None, max_length=100)
    description: Optional[str] = Field(default=None, max_length=2000)
    analysis_type: Optional[str] = Field(default=None, max_length=120)
    analysis_period: Optional[str] = Field(default=None, max_length=120)
    data_source: Optional[str] = Field(default=None, max_length=240)
    notes: Optional[str] = Field(default=None, max_length=4000)
    edition: Optional[str] = None
    archived: Optional[bool] = None
    battery_config: Optional[BatteryConfigModel] = None
    grid_config: Optional[GridConfigModel] = None
    tariff_config: Optional[TariffConfigModel] = None


class ManualSiteRow(BaseModel):
    start_utc: str
    load_kw: float
    solar_kw: Optional[float] = 0.0
    battery_power_kw: Optional[float] = 0.0


class ManualDatasetRequest(BaseModel):
    name: str = Field(default="Manual Site Profile", min_length=1, max_length=100)
    interval_minutes: int = Field(default=60, gt=0, le=1440)
    assume_naive_utc: bool = False
    source_timezone: str = Field(default="UTC", max_length=64)
    rows: list[ManualSiteRow] = Field(..., min_length=1, max_length=150000)


class MappingTemplateCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    dataset_kind: str = Field(default="site_energy", max_length=40)
    mapping: dict[str, str] = Field(default_factory=dict)
    timezone_name: str = Field(default="UTC", max_length=64)
    unit_policy: dict[str, Any] = Field(default_factory=dict)


class ExplicitSyntheticLoadRequest(BaseModel):
    scenario_name: str = Field(default="Normal")
    interval_minutes: int = Field(default=60)
    include_battery_preset: bool = True


class ConfirmTariffSheetRequest(BaseModel):
    dataset_id: str
    off_peak: float = Field(..., ge=0.0)
    peak: float = Field(..., ge=0.0)
    export_credit: float = Field(..., ge=0.0)
    demand_charge: float = Field(..., ge=0.0)
    peak_start_utc: int = Field(default=11, ge=0, lt=24)
    peak_end_utc: int = Field(default=13, gt=0, le=24)
    replacement_per_kwh: float = Field(default=18000.0, ge=0.0)
    confirmed: bool = True


class BatteryStepRequest(BaseModel):
    power_kw: float
    duration_minutes: float = Field(..., gt=0, le=1440)


class SimulationRunRequest(BaseModel):
    dataset_id: str
    title: Optional[str] = Field(default=None, max_length=120)
    start_index: int = Field(default=0, ge=0)
    horizon: Optional[int] = Field(default=None, ge=1, le=150000)
    schedule_override: Optional[list[float]] = None
    allow_clipping: bool = False


class DispatchRunRequest(BaseModel):
    dataset_id: str
    title: Optional[str] = Field(default=None, max_length=120)
    start_index: int = Field(default=0, ge=0)
    horizon: Optional[int] = Field(default=None, ge=1, le=35040)
    scalable_mode: str = Field(default="auto")
    terminal_soc: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    temperature_c: float = Field(default=25.0, ge=10.0, le=40.0)
    strategies: Optional[list[str]] = None
    tariff_override: Optional[dict[str, Any]] = None
    aging: Optional[dict[str, Any]] = None
    idle_probe_interval: Optional[int] = Field(default=None, ge=0)
    idle_probe_strategy: Optional[str] = None


class DegradationRunRequest(BaseModel):
    dataset_id: str
    title: Optional[str] = Field(default=None, max_length=120)
    model_name: str = Field(default="Hypothetical linear baseline")
    temperature_c: float = Field(default=25.0, ge=10.0, le=40.0)
    profile_repetitions: int = Field(default=1, ge=1, le=365)
    calendar_loss_per_year: float = Field(default=0.02, ge=0.0, le=1.0)
    cycle_loss_per_efc: float = Field(default=0.00004, ge=0.0, le=0.5)
    calendar_q10: float = Field(default=2.0, ge=1.0, le=4.0)
    calendar_soc_slope: float = Field(default=1.0, ge=0.0, le=2.0)
    replacement_inr_per_kwh: Optional[float] = Field(default=None, ge=0.0)
    schedule_kw: Optional[list[float]] = None


class RiskStudyRequest(BaseModel):
    dataset_id: str
    title: Optional[str] = Field(default=None, max_length=120)
    start_index: int = Field(default=0, ge=0)
    horizon: int = Field(default=4, ge=1, le=96)
    count: int = Field(default=25, ge=1, le=300)
    seed: int = Field(default=810, ge=0)
    solar_sigma: float = Field(default=0.25, ge=0.0, le=2.0)
    load_sigma: float = Field(default=0.15, ge=0.0, le=2.0)
    solar_bias: float = Field(default=0.0, ge=-1.0, le=2.0)
    load_bias: float = Field(default=0.0, ge=-1.0, le=2.0)
    correlation: float = Field(default=0.65, ge=0.0, le=0.99)
    aging_sigma: float = Field(default=0.30, ge=0.0, le=2.0)
    temperature_sigma: float = Field(default=3.0, ge=0.0, le=20.0)
    price_sigma: float = Field(default=0.0, ge=0.0, le=2.0)
    temperature_c: float = Field(default=25.0, ge=10.0, le=40.0)
    update_every: int = Field(default=1, ge=1, le=96)
    cost_overrun: float = Field(default=300.0, ge=0.0)
    severity: float = Field(default=0.75, ge=0.0, le=3.0)
    reserve_kwh: float = Field(default=0.0, ge=0.0)
    charge_headroom_kw: float = Field(default=0.0, ge=0.0)
    discharge_headroom_kw: float = Field(default=0.0, ge=0.0)
    import_headroom_kw: float = Field(default=0.0, ge=0.0)
    min_feasibility: float = Field(default=0.90, ge=0.0, le=1.0)
    confidence: float = Field(default=0.80, gt=0.0, lt=1.0)
    tail_weight: float = Field(default=0.5, ge=0.0, le=1.0)
    priority: str = Field(default="mean")
    max_tail_cost: Optional[float] = None
    tariff_override: Optional[dict[str, Any]] = None


class MlHealthRequest(BaseModel):
    dataset_id: str
    title: Optional[str] = Field(default=None, max_length=120)
    include_hybrid: bool = False


class ReportCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=140)
    mode: str = Field(default="quick")
    style: str = Field(default="Technical Engineering")
    narrative: dict[str, str] = Field(default_factory=dict)
    selected_analysis_ids: Optional[list[str]] = None


class AiExportRequest(BaseModel):
    sections: list[str] = Field(default_factory=lambda: ["metadata", "inputs", "results", "limitations"])
    format: str = Field(default="json")


class AgentExecuteRequest(BaseModel):
    agent_id: str
    tool_name: str
    user_approved: bool = False


class LifecycleAssumptionsPayload(BaseModel):
    currency: str = Field(default="INR")
    battery_capex_per_kwh: float = Field(default=18000.0, ge=0.0)
    pcs_capex_per_kw: float = Field(default=4500.0, ge=0.0)
    solar_capex_per_kwp: float = Field(default=42000.0, ge=0.0)
    fixed_bos_capex: float = Field(default=50000.0, ge=0.0)
    annual_om_per_kw_yr: float = Field(default=450.0, ge=0.0)
    annual_om_fraction_of_capex: float = Field(default=0.015, ge=0.0, le=0.5)
    analysis_horizon_years: int = Field(default=15, ge=1, le=50)
    discount_rate: float = Field(default=0.10, gt=-0.95, le=2.0)
    tariff_escalation_rate: float = Field(default=0.03, gt=-0.5, le=1.0)
    replacement_year: Optional[int] = Field(default=10, ge=1, le=50)
    replacement_cost_fraction: float = Field(default=0.65, ge=0.0, le=2.0)
    residual_value_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    include_degradation_wear_in_cashflow: bool = False
    require_min_window_hours: float = Field(default=0.0, ge=0.0)


class PlanningSizingRequest(BaseModel):
    dataset_id: str
    title: Optional[str] = Field(default=None, max_length=120)
    start_index: int = Field(default=0, ge=0)
    horizon: Optional[int] = Field(default=None, ge=1, le=2880)
    peak_demand_target_kw: Optional[float] = Field(default=None, ge=0.0)
    backup_hours: float = Field(default=0.0, ge=0.0, le=720.0)
    critical_load_kw: Optional[float] = Field(default=None, ge=0.0)
    solar_surplus_capture_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    reserve_kwh: float = Field(default=0.0, ge=0.0)
    soh: float = Field(default=0.80, gt=0.0, le=1.0)
    min_soc: float = Field(default=0.10, ge=0.0, lt=1.0)
    max_soc: float = Field(default=0.90, gt=0.0, le=1.0)
    initial_soc: float = Field(default=0.50, ge=0.0, le=1.0)
    charge_efficiency: float = Field(default=0.90, gt=0.0, le=1.0)
    discharge_efficiency: float = Field(default=0.85, gt=0.0, le=1.0)
    max_c_rate_charge: float = Field(default=1.0, gt=0.0, le=10.0)
    max_c_rate_discharge: float = Field(default=1.0, gt=0.0, le=10.0)
    min_duration_hours: float = Field(default=1.0, gt=0.0, le=48.0)


class PlanningConfigsRequest(BaseModel):
    dataset_id: str
    title: Optional[str] = Field(default=None, max_length=120)
    start_index: int = Field(default=0, ge=0)
    horizon: Optional[int] = Field(default=None, ge=1, le=2880)
    solar_kwp: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    solar_scale: float = Field(default=1.0, ge=0.0, le=100.0)
    terminal_soc: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    temperature_c: float = Field(default=25.0, ge=10.0, le=40.0)
    tariff_override: Optional[dict[str, Any]] = None
    assumptions: LifecycleAssumptionsPayload = Field(default_factory=LifecycleAssumptionsPayload)


class PlanningParetoRequest(BaseModel):
    dataset_id: str
    title: Optional[str] = Field(default=None, max_length=120)
    start_index: int = Field(default=0, ge=0)
    horizon: Optional[int] = Field(default=None, ge=1, le=2880)
    candidate_energy_kwh: list[float] = Field(default_factory=lambda: [0.0, 50.0, 100.0, 150.0, 200.0], min_length=1, max_length=12)
    candidate_power_kw: Optional[list[float]] = Field(default=None, max_length=6)
    candidate_solar_scales: list[float] = Field(default_factory=lambda: [1.0], min_length=1, max_length=6)
    base_solar_kwp: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    temperature_c: float = Field(default=25.0, ge=10.0, le=40.0)
    tariff_override: Optional[dict[str, Any]] = None
    assumptions: LifecycleAssumptionsPayload = Field(default_factory=LifecycleAssumptionsPayload)


class PlanningSensitivityRequest(BaseModel):
    dataset_id: str
    title: Optional[str] = Field(default=None, max_length=120)
    start_index: int = Field(default=0, ge=0)
    horizon: Optional[int] = Field(default=None, ge=1, le=2880)
    solar_kwp: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    solar_scale: float = Field(default=1.0, ge=0.0, le=100.0)
    terminal_soc: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    temperature_c: float = Field(default=25.0, ge=10.0, le=40.0)
    tariff_override: Optional[dict[str, Any]] = None
    assumptions: LifecycleAssumptionsPayload = Field(default_factory=LifecycleAssumptionsPayload)


class TwinECMConfigPayload(BaseModel):
    model_type: str = Field(default="1RC")
    chemistry: str = Field(default="LFP")
    nominal_capacity_ah: float = Field(default=100.0, gt=0.0, le=100_000.0)
    soh: float = Field(default=1.0, gt=0.0, le=1.0)
    coulombic_efficiency: float = Field(default=0.998, gt=0.0, le=1.0)
    series_cells: int = Field(default=1, ge=1, le=1000)
    r0_ohm: float = Field(default=0.015, gt=0.0, le=10.0)
    r1_ohm: float = Field(default=0.012, ge=0.0, le=10.0)
    c1_farad: float = Field(default=1800.0, ge=0.0, le=1_000_000.0)
    r2_ohm: float = Field(default=0.0, ge=0.0, le=10.0)
    c2_farad: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    r0_temp_coeff_per_k: float = Field(default=0.015, ge=0.0, le=0.2)
    ref_temp_c: float = Field(default=25.0, ge=-20.0, le=75.0)


class TwinThermalConfigPayload(BaseModel):
    c_th_j_per_k: float = Field(default=1200.0, gt=0.0, le=1_000_000.0)
    r_th_k_per_w: float = Field(default=1.8, gt=0.0, le=100.0)
    ambient_temp_c: float = Field(default=25.0, ge=-20.0, le=60.0)
    initial_temp_c: float = Field(default=25.0, ge=-20.0, le=60.0)
    include_reversible_heat: bool = False
    entropic_dudt_v_per_k: float = Field(default=0.0, ge=-0.01, le=0.01)


class TwinSimulateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    dataset_id: Optional[str] = None
    protocol: str = Field(default="HPPC Pulse")
    duration_s: int = Field(default=1800, ge=30, le=14400)
    dt_s: float = Field(default=5.0, gt=0.05, le=300.0)
    initial_soc: float = Field(default=0.72, ge=0.0, le=1.0)
    cycles_per_year_repeat: float = Field(default=365.0, gt=0.0, le=5000.0)
    include_degradation_link: bool = False
    ecm: TwinECMConfigPayload = Field(default_factory=TwinECMConfigPayload)
    thermal: TwinThermalConfigPayload = Field(default_factory=TwinThermalConfigPayload)


class TwinSocEstimateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    dataset_id: Optional[str] = None
    protocol: str = Field(default="HPPC Pulse")
    duration_s: int = Field(default=1800, ge=60, le=14400)
    dt_s: float = Field(default=5.0, gt=0.05, le=300.0)
    true_initial_soc: float = Field(default=0.72, ge=0.0, le=1.0)
    initial_soc_guess: float = Field(default=0.55, ge=0.0, le=1.0)
    voltage_noise_mv: float = Field(default=4.0, ge=0.0, le=200.0)
    current_bias_a: float = Field(default=1.0, ge=-50.0, le=50.0)
    seed: int = Field(default=42, ge=0)
    ecm: TwinECMConfigPayload = Field(default_factory=TwinECMConfigPayload)
    thermal: TwinThermalConfigPayload = Field(default_factory=TwinThermalConfigPayload)


class TwinIdentifyRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    dataset_id: Optional[str] = None
    protocol: str = Field(default="HPPC Pulse")
    duration_s: int = Field(default=1800, ge=60, le=14400)
    dt_s: float = Field(default=5.0, gt=0.05, le=300.0)
    initial_soc: float = Field(default=0.72, ge=0.0, le=1.0)
    fit_fraction: float = Field(default=0.70, ge=0.3, le=0.9)
    model_type: str = Field(default="1RC")
    chemistry: str = Field(default="LFP")
    nominal_capacity_ah: float = Field(default=100.0, gt=0.0, le=100_000.0)
    series_cells: int = Field(default=1, ge=1, le=1000)
    voltage_noise_mv: float = Field(default=3.0, ge=0.0, le=100.0)
    seed: int = Field(default=42, ge=0)


class PredictiveForecastRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    dataset_id: str
    target: str = Field(default="load_kw")
    horizon_hours: int = Field(default=24, ge=1, le=168)
    bootstrap_paths: int = Field(default=12, ge=4, le=24)
    seed: int = Field(default=42, ge=0)


class PredictiveAnomalyRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    dataset_id: Optional[str] = None
    protocol: str = Field(default="HPPC Pulse")
    inject_synthetic_anomaly: bool = True
    duration_s: int = Field(default=600, ge=60, le=7200)
    dt_s: float = Field(default=5.0, gt=0.05, le=300.0)


class PredictiveCounterfactualRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    dataset_id: str
    start_index: int = Field(default=0, ge=0)
    horizon: Optional[int] = Field(default=None, ge=4, le=288)
    scenarios: Optional[list[dict[str, Any]]] = None


class PredictiveDecisionRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    dataset_id: str
    start_index: int = Field(default=0, ge=0)
    horizon: Optional[int] = Field(default=None, ge=8, le=288)


class PredictiveRetrainRequest(BaseModel):
    dataset_id: str
    target: str = Field(default="load_kw")
    horizon_hours: int = Field(default=24, ge=1, le=168)
    seed: int = Field(default=42, ge=0)


class PredictivePromoteRequest(BaseModel):
    user_confirmed: bool = False


class WorkspacePrefsRequest(BaseModel):
    prefs: dict[str, Any] = Field(default_factory=dict)


class SpatialWorldCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    nodes: Optional[list[dict[str, Any]]] = None
    edges: Optional[list[dict[str, Any]]] = None
    weather: Optional[dict[str, Any]] = None


class SpatialWorldUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    nodes: Optional[list[dict[str, Any]]] = None
    edges: Optional[list[dict[str, Any]]] = None
    weather: Optional[dict[str, Any]] = None


class SpatialPowerFlowRequest(BaseModel):
    world_id: Optional[str] = None
    world: Optional[dict[str, Any]] = None
    method: str = Field(default="ac_newton")
    s_base_mva: float = Field(default=1.0, gt=0.05, le=100.0)


class SpatialVppRequest(BaseModel):
    world_id: Optional[str] = None
    dataset_id: Optional[str] = None
    islanded: bool = False


class SpatialEvRequest(BaseModel):
    num_chargers: int = Field(default=8, ge=1, le=200)
    charger_kw: float = Field(default=22.0, gt=1.0, le=500.0)
    v2g_enabled: bool = False
    seed: int = Field(default=42, ge=0)


class SpatialHostingRequest(BaseModel):
    world_id: Optional[str] = None
    resource_type: str = Field(default="solar_pv")
    step_kw: float = Field(default=50.0, gt=5.0, le=500.0)
    max_added_kw: float = Field(default=400.0, gt=10.0, le=5000.0)


class SpatialResilienceRequest(BaseModel):
    world_id: Optional[str] = None


class FutureLabRunRequest(BaseModel):
    world_id: Optional[str] = None
    dataset_id: Optional[str] = None
    horizon_hours: int = Field(default=24, ge=1, le=168)
    allow_synthetic_benchmark: bool = False


class PredictiveForecastRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    dataset_id: str
    target: str = Field(default="load_kw")
    horizon_hours: float = Field(default=24.0, gt=0.0, le=168.0)
    bootstrap_paths: int = Field(default=12, ge=4, le=24)
    seed: int = Field(default=42, ge=0)


class PredictiveAnomalyRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    dataset_id: Optional[str] = None
    protocol: str = Field(default="HPPC Pulse")
    inject_synthetic_anomaly: bool = True
    seed: int = Field(default=42, ge=0)


class PredictiveCounterfactualRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    dataset_id: str
    start_index: int = Field(default=0, ge=0)
    horizon: Optional[int] = Field(default=None, ge=4, le=2880)
    scenarios: Optional[list[dict[str, Any]]] = None


class PredictiveDecisionRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    dataset_id: str
    start_index: int = Field(default=0, ge=0)
    horizon: Optional[int] = Field(default=None, ge=8, le=2880)


class PredictiveRetrainRequest(BaseModel):
    dataset_id: str
    target: str = Field(default="load_kw")
    horizon_hours: int = Field(default=24, ge=1, le=168)
    version_tag: Optional[str] = Field(default=None, max_length=40)


class PredictivePromoteRequest(BaseModel):
    user_confirmed: bool = False


class WorkspacePrefsPayload(BaseModel):
    experience_mode: str = Field(default="guided")
    graphics_quality: str = Field(default="MEDIUM")
    sound_effects: bool = False
    right_panel_open: bool = True
    bottom_dock_open: bool = True
    saved_layout_preset: str = Field(default="Engineering Default")


# ---- ZENNO 7.0 Nexus Intelligence, Copilot, Workflows, Memory & Optional Local LLM ----


class CopilotAskRequest(BaseModel):
    project_id: Optional[str] = None
    message: str = Field(..., min_length=1, max_length=1000)


class NexusOrchestrateRequest(BaseModel):
    objective: str = Field(..., min_length=1, max_length=1000)
    approved_by_user: bool = False
    allow_synthetic_if_missing: bool = False
    cancel_requested: bool = False
    max_runtime_s: float = Field(default=20.0, gt=0.5, le=60.0)
    save_report: bool = False


class NlToWorldRequest(BaseModel):
    description: str = Field(..., min_length=3, max_length=1000)


class NlToWorldApplyRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    weather: dict[str, Any] = Field(default_factory=dict)
    user_approved: bool = False


class WorkflowSaveRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]] = Field(default_factory=list)


class WorkflowExecuteRequest(BaseModel):
    workflow_id: Optional[str] = None
    nodes: Optional[list[dict[str, Any]]] = None
    edges: Optional[list[dict[str, Any]]] = None
    dataset_id: Optional[str] = None
    world_id: Optional[str] = None
    approved_by_user: bool = False
    allow_synthetic: bool = True
    max_runtime_s: float = Field(default=20.0, gt=0.5, le=60.0)


class ProjectMemoryCreateRequest(BaseModel):
    memory_kind: str = Field(default="objective")
    title: str = Field(..., min_length=1, max_length=160)
    content: dict[str, Any] = Field(default_factory=dict)
    is_fact: bool = True
    source_ref: str = Field(default="", max_length=240)


class LlmSettingsPatchRequest(BaseModel):
    enabled: Optional[bool] = None
    provider: Optional[str] = None
    endpoint_url: Optional[str] = None
    model_name: Optional[str] = None
    context_size: Optional[int] = Field(default=None, ge=1024, le=32768)
    timeout_s: Optional[float] = Field(default=None, ge=1.0, le=20.0)
    max_tokens: Optional[int] = Field(default=None, ge=64, le=2048)


# ---- ZENNO 8.0 Enterprise Energy Intelligence, Research Studio & Benchmarks ----


class SiteCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    region: str = Field(default="India", max_length=80)
    data_mode: str = Field(default="modeled")
    dataset_id: Optional[str] = None
    annual_production_units: float = Field(default=1000.0, gt=0.0)
    production_unit_label: str = Field(default="MWh_eq", max_length=40)
    production_period_label: str = Field(default="annual_365d", max_length=40)
    production_period_hours: float = Field(default=8760.0, gt=0.0, le=100000.0)
    grid_emission_factor_kg_kwh: float = Field(default=0.716, ge=0.0, le=5.0)
    emission_source: str = Field(default="User / CEA Baseline Factor", max_length=120)
    emission_ref_year: int = Field(default=2024, ge=1990, le=2050)
    metadata: dict[str, Any] = Field(default_factory=dict)


class SiteAssignDatasetRequest(BaseModel):
    dataset_id: Optional[str] = None
    production_period_label: Optional[str] = Field(default=None, max_length=40)
    production_period_hours: Optional[float] = Field(default=None, gt=0.0, le=100000.0)
    annual_production_units: Optional[float] = Field(default=None, gt=0.0)


class AssetUpsertRequest(BaseModel):
    asset_id: Optional[str] = None
    site_id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=120)
    asset_type: str = Field(..., min_length=1, max_length=60)
    model_type: str = Field(default="bess.simulation", max_length=80)
    provenance: str = Field(default="USER_REGISTERED_SPEC", max_length=120)
    world_node_id: Optional[str] = None
    dataset_id: Optional[str] = None
    rated_kw: float = Field(default=0.0, ge=0.0)
    rated_kwh: float = Field(default=0.0, ge=0.0)
    config: dict[str, Any] = Field(default_factory=dict)
    assumptions: list[str] = Field(default_factory=list)


class ResearchExperimentRunRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=140)
    question: str = Field(..., min_length=1, max_length=400)
    hypothesis: str = Field(default="", max_length=400)
    strategy_type: str = Field(default="sensitivity")
    dataset_id: Optional[str] = None
    variable_grid: dict[str, Any] = Field(default_factory=dict)
    seed: int = Field(default=42, ge=0)
    budget_limit: int = Field(default=8, ge=2, le=48)
    approved_by_user: bool = False


class RbacRolePatchRequest(BaseModel):
    target_user_id: Optional[str] = None
    rbac_role: str


class TimeSeriesNetworkRequest(BaseModel):
    world_id: Optional[str] = None
    dataset_id: Optional[str] = None
    max_steps: Optional[int] = Field(default=None, ge=1, le=2880)
    allow_schedule_clipping: bool = False
    allow_synthetic_benchmark: bool = False


class NetworkConstrainedDispatchRequest(BaseModel):
    world_id: Optional[str] = None
    dataset_id: Optional[str] = None
    max_steps: Optional[int] = Field(default=None, ge=1, le=168)
    allow_synthetic_benchmark: bool = False
