import type {
  AuthCapabilities,
  AuthSession,
  EditionsPayload,
  GlossaryEntry,
  LocalProfileSummary,
  Project,
} from "../types/zenno";

let authToken: string | null = localStorage.getItem("zenno_token");

export function setAuthToken(token: string | null) {
  authToken = token;
  if (token) {
    localStorage.setItem("zenno_token", token);
  } else {
    localStorage.removeItem("zenno_token");
  }
}

export function getAuthToken(): string | null {
  return authToken;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers || {});
  if (authToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${authToken}`);
  }
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const resp = await fetch(path, {
    ...init,
    headers,
    credentials: "include",
  });
  if (!resp.ok) {
    let detail = `Request failed (${resp.status})`;
    try {
      const data = await resp.json();
      detail = data.detail || data.message || detail;
    } catch {
      // ignore non-json body
    }
    throw new ApiError(resp.status, detail);
  }
  return (await resp.json()) as T;
}

export async function downloadBlob(path: string, fallbackName: string, init: RequestInit = {}): Promise<void> {
  const headers = new Headers(init.headers || {});
  if (authToken) headers.set("Authorization", `Bearer ${authToken}`);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const resp = await fetch(path, { ...init, headers, credentials: "include" });
  if (!resp.ok) {
    let detail = `Download failed (${resp.status})`;
    try {
      const err = await resp.json();
      detail = err.detail || detail;
    } catch {
      // ignore
    }
    throw new ApiError(resp.status, detail);
  }
  const blob = await resp.blob();
  const disp = resp.headers.get("Content-Disposition") || "";
  const match = disp.match(/filename="([^"]+)"/);
  const filename = match ? match[1] : fallbackName;
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const api = {
  health: () => request<{ status: string; product: string; tagline: string; offline_ready: boolean }>("/api/health"),
  version: () => request<Record<string, any>>("/api/version"),
  editions: () => request<EditionsPayload>("/api/editions"),
  glossary: () => request<{ parameters: Record<string, GlossaryEntry> }>("/api/glossary"),

  authStatus: () =>
    request<{ capabilities: AuthCapabilities; authenticated: boolean; session: AuthSession | null }>("/api/auth/status"),
  listLocalProfiles: () => request<{ profiles: LocalProfileSummary[] }>("/api/auth/local/profiles"),
  createLocalProfile: (body: { display_name: string; organization?: string; role_title?: string }) =>
    request<AuthSession & { session_token: string }>("/api/auth/local/profiles", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  loginLocalProfile: (user_id: string) =>
    request<AuthSession & { session_token: string }>("/api/auth/local/login", {
      method: "POST",
      body: JSON.stringify({ user_id }),
    }),
  requestOnlineOtp: (email: string) =>
    request<{ challenge_id: string; email: string; expires_at: string }>("/api/auth/online/request", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  verifyOnlineOtp: (body: { challenge_id: string; otp_code?: string; link_token?: string; display_name?: string }) =>
    request<AuthSession & { session_token: string }>("/api/auth/online/verify", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  logout: () => request<{ logged_out: boolean }>("/api/auth/logout", { method: "POST" }),

  listProjects: (includeArchived = false) =>
    request<{ projects: Project[] }>(`/api/projects?include_archived=${includeArchived}`),
  createProject: (body: Partial<Project> & { name: string }) =>
    request<{ project: Project }>("/api/projects", { method: "POST", body: JSON.stringify(body) }),
  getProject: (id: string) =>
    request<{ project: Project; datasets: any[]; analyses: any[]; reports: any[] }>(`/api/projects/${id}`),
  updateProject: (id: string, body: Record<string, any>) =>
    request<{ project: Project }>(`/api/projects/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  duplicateProject: (id: string) =>
    request<{ project: Project }>(`/api/projects/${id}/duplicate`, { method: "POST" }),
  deleteProject: (id: string) =>
    request<{ deleted: boolean }>(`/api/projects/${id}`, { method: "DELETE" }),

  inspectUpload: (file: File, sheetName?: string) => {
    const fd = new FormData();
    fd.append("file", file);
    if (sheetName) fd.append("sheet_name", sheetName);
    return request<Record<string, any>>("/api/imports/inspect", { method: "POST", body: fd });
  },
  importDataset: (
    projectId: string,
    params: {
      file: File;
      dataset_name: string;
      dataset_kind: string;
      sheet_name?: string;
      column_mapping?: Record<string, string>;
      interval_minutes?: number | null;
      assume_naive_utc?: boolean;
      source_timezone?: string;
      power_unit?: string;
      channel_units?: Record<string, string>;
      missing_data_policy?: string;
      extraction_confirmed?: boolean;
      site_id?: string;
      confirm_save?: boolean;
    }
  ) => {
    const fd = new FormData();
    fd.append("file", params.file);
    fd.append("dataset_name", params.dataset_name);
    fd.append("dataset_kind", params.dataset_kind);
    if (params.sheet_name) fd.append("sheet_name", params.sheet_name);
    if (params.column_mapping) fd.append("column_mapping_json", JSON.stringify(params.column_mapping));
    if (params.interval_minutes) fd.append("interval_minutes", String(params.interval_minutes));
    fd.append("assume_naive_utc", String(Boolean(params.assume_naive_utc)));
    if (params.source_timezone) fd.append("source_timezone", params.source_timezone);
    fd.append("power_unit", params.power_unit || "kW");
    if (params.channel_units) fd.append("channel_units_json", JSON.stringify(params.channel_units));
    if (params.missing_data_policy) fd.append("missing_data_policy", params.missing_data_policy);
    if (params.extraction_confirmed !== undefined) {
      fd.append("extraction_confirmed", String(Boolean(params.extraction_confirmed)));
    }
    if (params.site_id) fd.append("site_id", params.site_id);
    fd.append("confirm_save", String(params.confirm_save ?? true));
    return request<Record<string, any>>(`/api/projects/${projectId}/datasets/import`, { method: "POST", body: fd });
  },
  getDatasetRows: (projectId: string, datasetId: string, offset = 0, limit = 100) =>
    request<{ total_rows: number; offset: number; limit: number; columns: string[]; rows: Record<string, any>[] }>(
      `/api/projects/${projectId}/datasets/${datasetId}/rows?offset=${offset}&limit=${limit}`
    ),
  listMappingTemplates: () => request<{ templates: any[] }>("/api/mapping-templates"),
  saveMappingTemplate: (body: { name: string; dataset_kind: string; mapping: Record<string, string>; source_timezone?: string }) =>
    request<{ template: any }>("/api/mapping-templates", { method: "POST", body: JSON.stringify(body) }),
  saveManualDataset: (projectId: string, body: Record<string, any>) =>
    request<Record<string, any>>(`/api/projects/${projectId}/datasets/manual`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  loadSyntheticBenchmark: (projectId: string, body: { scenario_name: string; interval_minutes: number; include_battery_preset: boolean }) =>
    request<Record<string, any>>(`/api/projects/${projectId}/datasets/synthetic-demo`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getDataset: (projectId: string, datasetId: string) =>
    request<{ dataset: any }>(`/api/projects/${projectId}/datasets/${datasetId}`),
  confirmTariffSheet: (projectId: string, body: Record<string, any>) =>
    request<{ project: Project }>(`/api/projects/${projectId}/datasets/confirm-tariff`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  convertMeasurementToSite: (projectId: string, datasetId: string, body: { interval_minutes: number; assume_solar_zero?: boolean }) =>
    request<Record<string, any>>(`/api/projects/${projectId}/datasets/${datasetId}/to-site-energy`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  batteryStep: (projectId: string, body: { power_kw: number; duration_minutes: number }) =>
    request<{ step: Record<string, any> }>(`/api/projects/${projectId}/battery-step`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  runSimulation: (projectId: string, body: Record<string, any>, signal?: AbortSignal) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/simulate`, { method: "POST", body: JSON.stringify(body), signal }),
  reproduceAnalysis: (projectId: string, analysisId: string) =>
    request<{
      reproducible: boolean;
      original_analysis_id: string;
      canonical_spec_hash: string;
      original_settlement_diff: number | null;
      reproduced_settlement_diff: number | null;
      reproduced_result: Record<string, any>;
    }>(`/api/projects/${projectId}/analyses/${analysisId}/reproduce`, {
      method: "POST",
    }),
  listJobs: (projectId: string) => request<{ jobs: any[] }>(`/api/projects/${projectId}/jobs`),
  cancelJob: (projectId: string, jobId: string) =>
    request<{ job: any }>(`/api/projects/${projectId}/jobs/${jobId}/cancel`, { method: "POST" }),
  runDispatch: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/dispatch`, { method: "POST", body: JSON.stringify(body) }),
  runDegradation: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/degradation`, { method: "POST", body: JSON.stringify(body) }),
  runUncertainty: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/uncertainty`, { method: "POST", body: JSON.stringify(body) }),
  runAdaptive: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/adaptive`, { method: "POST", body: JSON.stringify(body) }),
  runRobust: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/robust`, { method: "POST", body: JSON.stringify(body) }),
  runMlHealth: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/ml-health`, { method: "POST", body: JSON.stringify(body) }),
  runValidation: (projectId: string) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/scientific-validation`, { method: "POST" }),
  runPlanningSize: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/planning/size`, { method: "POST", body: JSON.stringify(body) }),
  runPlanningConfigs: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/planning/configs`, { method: "POST", body: JSON.stringify(body) }),
  runPlanningPareto: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/planning/pareto`, { method: "POST", body: JSON.stringify(body) }),
  runPlanningSensitivity: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/planning/sensitivity`, { method: "POST", body: JSON.stringify(body) }),
  getTwinValidationStatus: (projectId: string) =>
    request<Record<string, any>>(`/api/projects/${projectId}/digital-twin/validation-status`),
  runTwinSimulate: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/digital-twin/simulate`, { method: "POST", body: JSON.stringify(body) }),
  runTwinSocEstimate: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/digital-twin/soc-estimate`, { method: "POST", body: JSON.stringify(body) }),
  runTwinIdentify: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/digital-twin/identify`, { method: "POST", body: JSON.stringify(body) }),

  // ZENNO 5.0 Predictive Intelligence & Model Governance
  runPredictiveForecast: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/predictive/forecast`, { method: "POST", body: JSON.stringify(body) }),
  runPredictiveAnomaly: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/predictive/anomaly`, { method: "POST", body: JSON.stringify(body) }),
  runPredictiveCounterfactual: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/predictive/counterfactual`, { method: "POST", body: JSON.stringify(body) }),
  runPredictiveDecision: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/predictive/decision-impact`, { method: "POST", body: JSON.stringify(body) }),
  listForecastModels: (projectId: string) =>
    request<{ models: any[] }>(`/api/projects/${projectId}/predictive/models`),
  retrainForecastModel: (projectId: string, body: Record<string, any>) =>
    request<{ candidate: any }>(`/api/projects/${projectId}/predictive/models/retrain`, { method: "POST", body: JSON.stringify(body) }),
  promoteForecastModel: (projectId: string, modelId: string, userConfirmed: boolean) =>
    request<Record<string, any>>(`/api/projects/${projectId}/predictive/models/${modelId}/promote`, {
      method: "POST",
      body: JSON.stringify({ user_confirmed: userConfirmed }),
    }),
  getWorkspacePrefs: () =>
    request<{ prefs: Record<string, any>; updated_at: string | null }>("/api/workspace/prefs"),
  patchWorkspacePrefs: (prefs: Record<string, any>) =>
    request<{ prefs: Record<string, any>; updated_at: string }>("/api/workspace/prefs", {
      method: "PATCH",
      body: JSON.stringify({ prefs }),
    }),

  // ZENNO 6.0 Spatial Worlds, Smart Grid Power Flow & Unified Future Lab
  spatialComponents: () =>
    request<{ components: Record<string, any>; default_world: Record<string, any> }>("/api/spatial/components"),
  listWorlds: (projectId: string) =>
    request<{ worlds: any[] }>(`/api/projects/${projectId}/worlds`),
  createWorld: (projectId: string, body: Record<string, any>) =>
    request<{ world: any }>(`/api/projects/${projectId}/worlds`, { method: "POST", body: JSON.stringify(body) }),
  updateWorld: (projectId: string, worldId: string, body: Record<string, any>) =>
    request<{ world: any }>(`/api/projects/${projectId}/worlds/${worldId}`, { method: "PATCH", body: JSON.stringify(body) }),
  cloneWorld: (projectId: string, worldId: string) =>
    request<{ world: any }>(`/api/projects/${projectId}/worlds/${worldId}/clone`, { method: "POST" }),
  runSpatialPowerflow: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/spatial/powerflow`, { method: "POST", body: JSON.stringify(body) }),
  runSpatialVpp: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/spatial/vpp`, { method: "POST", body: JSON.stringify(body) }),
  runSpatialEv: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/spatial/ev-fleet`, { method: "POST", body: JSON.stringify(body) }),
  runSpatialHosting: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/spatial/hosting-capacity`, { method: "POST", body: JSON.stringify(body) }),
  runSpatialResilience: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/spatial/resilience`, { method: "POST", body: JSON.stringify(body) }),
  runFutureLab: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/future-lab/run`, { method: "POST", body: JSON.stringify(body) }),
  getAnalysis: (projectId: string, analysisId: string) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/analyses/${analysisId}`),

  createReport: (projectId: string, body: { title: string; mode: string; style: string; narrative: Record<string, string> }) =>
    request<{ report: any; slides: any[] | null }>(`/api/projects/${projectId}/reports`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  listAgents: (projectId: string) =>
    request<{ agents: any[]; audit_logs: any[] }>(`/api/projects/${projectId}/agents`),
  executeAgent: (projectId: string, body: { agent_id: string; tool_name: string; user_approved: boolean }) =>
    request<Record<string, any>>(`/api/projects/${projectId}/agents/execute`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  // ZENNO 7.0 Nexus Agents, Workflows, Copilot, NL-to-World, Knowledge, Memory & Optional Local LLM
  searchKnowledge: (q: string, limit = 8) =>
    request<{ query: string; engine: string; results: any[]; total_indexed_chunks: number }>(
      `/api/knowledge/search?q=${encodeURIComponent(q)}&limit=${limit}`
    ),
  getLlmSettings: () => request<{ settings: Record<string, any> }>("/api/llm/settings"),
  patchLlmSettings: (body: Record<string, any>) =>
    request<{ settings: Record<string, any> }>("/api/llm/settings", { method: "PATCH", body: JSON.stringify(body) }),
  probeLlm: () => request<Record<string, any>>("/api/llm/probe", { method: "POST" }),
  copilotAsk: (projectId: string | null, message: string) =>
    request<Record<string, any>>("/api/copilot/ask", {
      method: "POST",
      body: JSON.stringify({ project_id: projectId, message }),
    }),
  nexusOverview: (projectId: string) =>
    request<Record<string, any>>(`/api/projects/${projectId}/nexus/overview`),
  nexusOrchestrate: (projectId: string, body: Record<string, any>) =>
    request<Record<string, any>>(`/api/projects/${projectId}/nexus/orchestrate`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  nexusCancelRun: (projectId: string, runId: string) =>
    request<{ run_id: string; status: string }>(`/api/projects/${projectId}/nexus/runs/${runId}/cancel`, {
      method: "POST",
    }),
  nexusNlToWorld: (projectId: string, description: string) =>
    request<Record<string, any>>(`/api/projects/${projectId}/nexus/nl-to-world`, {
      method: "POST",
      body: JSON.stringify({ description }),
    }),
  nexusApplyNlWorld: (projectId: string, body: Record<string, any>) =>
    request<{ world: any }>(`/api/projects/${projectId}/nexus/nl-to-world/apply`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  nexusSaveWorkflow: (projectId: string, body: Record<string, any>) =>
    request<{ workflow: any }>(`/api/projects/${projectId}/nexus/workflows`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  nexusCloneWorkflow: (projectId: string, wfId: string) =>
    request<{ workflow: any }>(`/api/projects/${projectId}/nexus/workflows/${wfId}/clone`, {
      method: "POST",
    }),
  nexusExecuteWorkflow: (projectId: string, body: Record<string, any>) =>
    request<Record<string, any>>(`/api/projects/${projectId}/nexus/workflows/execute`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  nexusListMemory: (projectId: string) =>
    request<{ memories: any[] }>(`/api/projects/${projectId}/nexus/memory`),
  nexusAddMemory: (projectId: string, body: Record<string, any>) =>
    request<{ memory: any }>(`/api/projects/${projectId}/nexus/memory`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  nexusDeleteMemory: (projectId: string, memoryId: string) =>
    request<{ deleted: string }>(`/api/projects/${projectId}/nexus/memory/${memoryId}`, {
      method: "DELETE",
    }),

  // ZENNO 8.0 Enterprise Command Center, Sites, Assets, Research Studio, Benchmarks & RBAC
  enterpriseCommandCenter: (params?: { project_id?: string; asset_category?: string; analysis_type?: string }) => {
    const qs = new URLSearchParams();
    if (params?.project_id) qs.set("project_id", params.project_id);
    if (params?.asset_category) qs.set("asset_category", params.asset_category);
    if (params?.analysis_type) qs.set("analysis_type", params.analysis_type);
    const q = qs.toString();
    return request<Record<string, any>>(`/api/enterprise/command-center${q ? `?${q}` : ""}`);
  },
  listSites: (projectId: string) => request<{ sites: any[] }>(`/api/projects/${projectId}/enterprise/sites`),
  createSite: (projectId: string, body: Record<string, any>) =>
    request<{ site: any }>(`/api/projects/${projectId}/enterprise/sites`, { method: "POST", body: JSON.stringify(body) }),
  assignSiteDataset: (projectId: string, siteId: string, body: { dataset_id: string; production_period_hours?: number; production_period_label?: string }) =>
    request<{ site: any }>(`/api/projects/${projectId}/enterprise/sites/${siteId}/dataset`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  compareSites: (projectId: string, allowModeled = false) =>
    request<Record<string, any>>(
      `/api/projects/${projectId}/enterprise/sites/compare${allowModeled ? "?allow_modeled=true" : ""}`
    ),
  listAssets: (projectId: string) => request<{ assets: any[] }>(`/api/projects/${projectId}/enterprise/assets`),
  upsertAsset: (projectId: string, body: Record<string, any>) =>
    request<{ asset: any }>(`/api/projects/${projectId}/enterprise/assets`, { method: "POST", body: JSON.stringify(body) }),
  recordedReplay: (projectId: string, datasetId: string) =>
    request<Record<string, any>>(`/api/projects/${projectId}/enterprise/recorded-replay/${datasetId}`, { method: "POST" }),
  listResearchExperiments: (projectId: string) =>
    request<{ experiments: any[] }>(`/api/projects/${projectId}/enterprise/experiments`),
  runResearchExperiment: (projectId: string, body: Record<string, any>) =>
    request<{ experiment: any }>(`/api/projects/${projectId}/enterprise/experiments`, { method: "POST", body: JSON.stringify(body) }),
  benchmarkPowerSystems: (projectId?: string, caseId?: string) => {
    const qs = new URLSearchParams();
    if (projectId) qs.set("project_id", projectId);
    if (caseId) qs.set("case_id", caseId);
    const q = qs.toString();
    return request<Record<string, any>>(`/api/benchmarks/power-systems${q ? `?${q}` : ""}`);
  },
  runTimeSeriesNetwork: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/research/timeseries-network`, { method: "POST", body: JSON.stringify(body) }),
  runNetworkConstrainedDispatch: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/research/network-constrained-dispatch`, { method: "POST", body: JSON.stringify(body) }),
  researchPublicDataAudit: () => request<Record<string, any>>("/api/research/public-data-audit"),
  listEnterpriseAudit: (projectId?: string) =>
    request<{ audit_events: any[] }>(`/api/enterprise/audit${projectId ? `?project_id=${encodeURIComponent(projectId)}` : ""}`),
  patchRbacRole: (body: { target_user_id?: string; rbac_role: string }) =>
    request<{ user: any }>("/api/enterprise/rbac/role", { method: "PATCH", body: JSON.stringify(body) }),
  runAssuranceEvaluate: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/assurance/evaluate`, { method: "POST", body: JSON.stringify(body) }),
  runAssuranceExperiment: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/assurance/experiment`, { method: "POST", body: JSON.stringify(body) }),
  runAssuranceSensitivity: (projectId: string, body: Record<string, any>) =>
    request<{ analysis: any }>(`/api/projects/${projectId}/assurance/sensitivity`, { method: "POST", body: JSON.stringify(body) }),
  listSnapshots: (projectId: string) => request<{ snapshots: any[] }>(`/api/projects/${projectId}/snapshots`),
  getV10Benchmarks: () => request<Record<string, any>>("/api/v10/benchmarks"),
  getV10SchemaInfo: () => request<Record<string, any>>("/api/v10/schema-info"),
  checkApplicability: (projectId: string, modelId: string, datasetId?: string) =>
    request<Record<string, any>>(`/api/projects/${projectId}/applicability-check`, {
      method: "POST",
      body: JSON.stringify({ model_id: modelId, dataset_id: datasetId }),
    }),
  debugAnalysis: (projectId: string, analysisId: string) =>
    request<Record<string, any>>(`/api/projects/${projectId}/analyses/${analysisId}/debug`),
  diagnoseFailure: (body: { error_text: string; verification?: Record<string, any> }) =>
    request<Record<string, any>>("/api/v10/diagnose-failure", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getEvidenceLibrary: (q?: string) =>
    request<{ references: any[]; total: number }>(q ? `/api/v10/evidence-library?q=${encodeURIComponent(q)}` : "/api/v10/evidence-library"),
  getAcademyLessons: () => request<{ lessons: any[] }>("/api/v10/academy"),
  getProjectTimeline: (projectId: string) =>
    request<{ timeline: any[] }>(`/api/projects/${projectId}/timeline`),
  restoreSnapshot: (projectId: string, snapshotId: string) =>
    request<Record<string, any>>(`/api/projects/${projectId}/snapshots/${snapshotId}/restore`, {
      method: "POST",
    }),
  listPeerReviews: (projectId: string) =>
    request<{ reviews: any[] }>(`/api/projects/${projectId}/peer-reviews`),
  createPeerReview: (projectId: string, body: Record<string, any>) =>
    request<{ review: any }>(`/api/projects/${projectId}/peer-reviews`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  listFeedback: () => request<{ feedback: any[] }>("/api/feedback"),
  submitFeedback: (body: Record<string, any>) =>
    request<{ feedback: any }>("/api/feedback", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getV10Sbom: () => request<Record<string, any>>("/api/v10/sbom"),
  getV10Readiness: () => request<Record<string, any>>("/api/v10/readiness"),
};

export function formatINR(value: number | null | undefined, compact = false, places = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "Unavailable";
  const sign = value < 0 ? "−" : "";
  const abs = Math.abs(value);
  if (compact && abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(places)} Cr`;
  if (compact && abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(places)} L`;
  return `${sign}₹${abs.toLocaleString("en-IN", { minimumFractionDigits: places, maximumFractionDigits: places })}`;
}

export function formatMoney(value: number | null | undefined, currency = "INR", compact = false, places = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "Unavailable";
  if (currency === "USD") {
    const sign = value < 0 ? "−" : "";
    return `${sign}$${Math.abs(value).toLocaleString("en-US", { minimumFractionDigits: places, maximumFractionDigits: places })}`;
  }
  return formatINR(value, compact, places);
}
