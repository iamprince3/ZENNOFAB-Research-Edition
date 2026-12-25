export type EditionId = "BASIC" | "PRO" | "ULTRA PRO" | "ULTRA PRO MAX";

export type NavSection =
  | "home"
  | "projects"
  | "data"
  | "enterprise"
  | "simulation"
  | "optimization"
  | "predictive"
  | "battery_intelligence"
  | "digital_twin"
  | "reports"
  | "copilot"
  | "research"
  | "settings";

export interface EditionSpec {
  id: EditionId;
  label: string;
  tagline: string;
  focus: string;
  nav_sections: NavSection[];
  workspaces: string[];
  capabilities: string[];
  models: string[];
  report_modes: string[];
  export_formats: string[];
}

export interface EditionsPayload {
  order: EditionId[];
  editions: Record<EditionId, EditionSpec>;
}

export interface GlossaryEntry {
  label: string;
  meaning: string;
  why_it_matters: string;
  unit: string;
  example: string;
  source_hint: string;
  valid_range: string;
  calculation_effect: string;
}

export interface AuthCapabilities {
  local_mode_enabled: boolean;
  local_mode_label: string;
  online_mode_enabled: boolean;
  online_mode_label: string;
  online_disabled_reason: string | null;
  session_ttl_hours: number;
  e2e_encryption_claimed: boolean;
  security_note: string;
}

export interface AuthSession {
  user_id: string;
  email: string | null;
  display_name: string;
  organization: string;
  role_title: string;
  auth_mode: "local" | "online";
  identity_verified: boolean;
  expires_at: string;
  access_badge: string;
}

export interface LocalProfileSummary {
  id: string;
  display_name: string;
  organization: string;
  role_title: string;
  created_at: string;
  last_login_at: string;
}

export interface BatteryConfig {
  enabled: boolean;
  nominal_energy_kwh: number;
  max_charge_kw: number;
  max_discharge_kw: number;
  charge_efficiency: number;
  discharge_efficiency: number;
  soh: number;
  min_soc: number;
  max_soc: number;
  initial_soc: number;
  temperature_c: number;
  replacement_inr_per_kwh: number;
}

export interface GridConfig {
  max_import_kw: number | null;
  max_export_kw: number | null;
}

export interface TariffConfig {
  tariff_kind: string;
  off_peak: number;
  peak: number;
  peak_start_utc: number;
  peak_end_utc: number;
  export_credit: number;
  demand_charge: number;
  replacement_per_kwh: number;
  power_factor: number;
}

export interface Project {
  id: string;
  user_id: string;
  name: string;
  objective: string;
  site_name: string;
  location: string;
  researcher: string;
  description: string;
  analysis_type: string;
  analysis_period: string;
  data_source: string;
  notes: string;
  edition: EditionId;
  archived: boolean;
  battery_config: BatteryConfig | null;
  grid_config: GridConfig;
  tariff_config: TariffConfig | null;
  created_at: string;
  updated_at: string;
  dataset_count?: number;
  analysis_count?: number;
  report_count?: number;
}

export type ResultLifecycleState =
  | "EMPTY"
  | "READY"
  | "RUNNING"
  | "COMPLETED"
  | "STALE"
  | "INFEASIBLE"
  | "FAILED"
  | "CANCELLED";

export interface DatasetSummary {
  id: string;
  project_id: string;
  name: string;
  dataset_kind: "site_energy" | "cell_capacity" | "measurement_record" | "tariff_sheet" | "battery_telemetry_vit";
  filename: string;
  source_format: string;
  provenance: string;
  row_count: number;
  interval_minutes: number | null;
  start_utc: string | null;
  end_utc: string | null;
  sha256: string;
  version_num?: number;
  site_id?: string | null;
  worksheet?: string;
  normalized_sha256?: string;
  source_timezone?: string;
  validation: Record<string, any>;
  quality?: Record<string, any>;
  transformation_history?: string[];
  unmapped_channels?: string[];
  created_at: string;
  payload?: Record<string, any>;
}

export interface AnalysisSummary {
  id: string;
  project_id: string;
  analysis_type: string;
  title: string;
  edition_used: EditionId;
  dataset_id: string | null;
  dataset_version?: number;
  dataset_sha256?: string;
  canonical_spec_hash?: string;
  software_version?: string;
  git_commit?: string;
  config: Record<string, any>;
  verification?: Record<string, any>;
  result_status?: ResultLifecycleState;
  status: string;
  feasible: boolean | null;
  runtime_ms: number;
  created_at: string;
  result?: Record<string, any>;
}

export interface ReportSummary {
  id: string;
  project_id: string;
  title: string;
  mode: string;
  style: string;
  narrative: Record<string, string>;
  created_at: string;
  snapshot?: Record<string, any>;
}

export interface IntervalFlow {
  start_utc: string;
  end_utc: string;
  duration_h: number;
  solar_kw: number;
  solar_to_bus_kw: number;
  grid_import_kw: number;
  grid_export_kw: number;
  battery_request_kw: number;
  battery_discharge_kw: number | null;
  battery_charge_kw: number | null;
  load_requested_kw: number;
  load_served_kw: number;
  curtailed_solar_kw: number;
  unserved_load_kwh: number;
  unserved_charge_kwh: number;
  unallocated_surplus_kwh: number;
  start_soc: number | null;
  end_soc: number | null;
  battery_loss_kwh: number;
  balance_ok: boolean;
  feasible: boolean;
}

export interface SpatialNode {
  id: string;
  type: string;
  name: string;
  position: [number, number, number];
  rotation: [number, number, number];
  scale: [number, number, number];
  params: Record<string, any>;
}

export interface SpatialEdge {
  id: string;
  from: string;
  to: string;
  r_pu: number;
  x_pu: number;
  rating_kva: number;
  in_service: boolean;
}

export interface SpatialWeather {
  irradiance_w_m2: number;
  wind_ms: number;
  ambient_temp_c: number;
  cloud_cover_pct: number;
}

export interface SpatialWorld {
  id?: string;
  project_id?: string;
  name: string;
  version_tag?: string;
  is_cloned_from?: string | null;
  nodes: SpatialNode[];
  edges: SpatialEdge[];
  weather: SpatialWeather;
  last_powerflow?: Record<string, any> | null;
}
