# ZENNO API Reference

**Product:** ZENNO (`8.0.0` · ZENNO Nexus) · **Engine Baseline:** `5.0.1` (`bess.*`) · **Owner:** Prince Kumar

ZENNO exposes its authoritative Python scientific engine and SQLite persistence layer through a typed FastAPI service (`zenno.api:app`). Default local origin is `http://127.0.0.1:8000`, with interactive OpenAPI schemas served locally at `/docs` and `/openapi.json`. Offline static brand assets (`/favicon.svg`, `/audio/zenno-intro-20s.wav`) and code-split React/Plotly bundles (`frontend/dist`) are served strictly inside `dist_root` with traversal checks.

> [!NOTE]
> All mathematical calculations (AC energy ledger, HiGHS MILP optimization, Monte Carlo risk, causal MPC, robust minimax/CVaR, scikit-learn ML, and ledger certification) run exclusively in Python. The frontend never duplicates engineering equations.

---

## 1. Authentication & Session Security

Authenticated requests accept **either**:
- `HttpOnly` cookie `zenno_session` (set automatically on login, `SameSite=Lax`, HMAC-SHA256 signed), **or**
- Header `Authorization: Bearer <token>`.

Sessions expire cleanly after `ZENNO_SESSION_TTL_HOURS` (default `24`, clamped `[1, 168]`) or on explicit `POST /api/auth/logout`. Only SHA-256 token hashes are stored in SQLite (`sessions`). Every project, dataset, analysis, report, and agent audit entry enforces `user_id` ownership isolation (`404` on cross-user access).

| Method | Path | Auth Required | Description |
|---|---|---|---|
| `GET` | `/api/health` | No | Liveness, edition list, and auth capability flags. |
| `GET` | `/api/version` | No | Returns `product_name`, `tagline`, `description`, `owner`, `zenno_version`, `engine_baseline_version`, `prototype_notice`. |
| `GET` | `/api/editions` | No | Full four-edition registry (`BASIC`, `PRO`, `ULTRA PRO`, `ULTRA PRO MAX`), workspaces, models, capabilities, report modes, and export formats. |
| `GET` | `/api/glossary` | No | 23 circular `ⓘ` assistance definitions mapped to engineering parameters. |
| `GET` | `/api/auth/status` | Optional | Current authenticated user (or `authenticated: false`) plus Local/Online mode flags. |
| `GET` | `/api/auth/local/profiles` | No | List offline local profiles stored in SQLite. |
| `POST` | `/api/auth/local/profiles` | No | Create a local profile (`display_name`, `organization`, `role_title`). Marked as unverified offline local identity. |
| `POST` | `/api/auth/local/login` | No | Authenticate an existing `user_id` into Local Mode and issue a signed session cookie + bearer token. |
| `POST` | `/api/auth/online/request` | No | Initiate SMTP passwordless OTP/link login (`email`). Returns `503` when `ZENNO_SMTP_HOST` / `ZENNO_SMTP_FROM` are unconfigured. |
| `POST` | `/api/auth/online/verify` | No | Verify `challenge_id` + (`otp_code` or `link_token`) with HMAC comparison and attempt limit (`MAX_OTP_ATTEMPTS = 5`). |
| `POST` | `/api/auth/logout` | Optional | Revoke active session in SQLite and clear `zenno_session` cookie. |

---

## 2. Server-Side Edition Capability Enforcement (`403 Forbidden`)

Each project carries an `edition` (`BASIC`, `PRO`, `ULTRA PRO`, `ULTRA PRO MAX`). Routes verify both project ownership (`404` if absent) and required capability (`403` if locked in the project's active edition):

- **BASIC**: `project_management`, `battery_config`, `manual_data_entry`, `file_import`, `measurement_import`, `planning_sizing`, `site_simulation`, `battery_step`, `soc_analysis`, `energy_flow_viz`, `basic_results`, `quick_report`, `export_csv`, `export_json`, `export_html`, `export_pdf`, `settings`
- **PRO** (+ BASIC): `energy_economics`, `inr_tariff`, `tariff_sheet_import`, `planning_economics`, `planning_configs`, `economic_dispatch`, `degradation_analysis`, `economic_comparison`, `financial_reporting`, `export_xlsx`, `export_docx`
- **ULTRA PRO** (+ PRO): `forecast_uncertainty`, `planning_pareto`, `planning_sensitivity`, `digital_twin_sim`, `digital_twin_soc`, `adaptive_dispatch`, `stress_testing`, `robust_optimization`, `battery_ml`, `hybrid_model`, `decision_failure_analysis`, `advanced_visualization`
- **ULTRA PRO MAX** (+ ULTRA PRO): `digital_twin_estimation`, `digital_twin_validation`, `digital_twin_degradation`, `scientific_validation`, `risk_intelligence`, `experiment_management`, `dataset_laboratory`, `model_comparison`, `detailed_report`, `presentation_studio`, `export_pptx`, `ai_research_export`, `agent_architecture`

---

## 3. Projects

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/projects` | List all projects owned by the authenticated user (with dataset/analysis/report counts). |
| `POST` | `/api/projects` | Create a project (`name`, `objective`, `site_name`, `location`, `researcher`, `description`, `analysis_type`, `analysis_period`, `data_source`, `notes`, `edition`). Defaults to pending-import status unless data is loaded. |
| `GET` | `/api/projects/{project_id}` | Fetch project details, config (`battery_config`, `grid_config`, `tariff_config`), datasets, analyses, and reports. |
| `PATCH` | `/api/projects/{project_id}` | Update metadata, switch `edition`, archive, or validate/persist `battery_config`, `grid_config`, and `tariff_config`. |
| `POST` | `/api/projects/{project_id}/duplicate` | Clone project metadata, configs, and datasets for comparative scenarios. |
| `DELETE` | `/api/projects/{project_id}` | Permanently delete a user-owned project and cascade-delete its child records. |

---

## 4. Data Center: Templates, Untrusted Imports, Measurements & Tariff Confirmation

Upload security guards reject macro-enabled workbooks (`.xlsm`, `.xlsb`, `.xltm`, `.xlam`), strip Excel formula prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`), parse `.xlsx` strictly with `openpyxl(..., read_only=True, data_only=True)`, and bound raw payload bytes (`MAX_UPLOAD_BYTES = 2,000,000`, `MAX_ARCHIVE_BYTES = 8,000,000`).

| Method | Path | Capability | Description |
|---|---|---|---|
| `GET` | `/api/templates/{kind}?format=csv\|xlsx\|json` | Public | Download sample templates (`battery_config`, `industrial_load`, `solar_generation`, `site_combined`, `site_energy`, `electricity_tariff`, `cell_capacity`, `measurement_record`, `experiment_config`). |
| `POST` | `/api/imports/inspect` | Auth | Multipart file + optional `sheet_name`; returns sheets, detected columns, inferred cadence, suggested mappings, missing/extra fields, and bounded preview rows. |
| `POST` | `/api/projects/{project_id}/datasets/import` | `file_import` | Multipart (`file`, `dataset_name`, `dataset_kind`, `sheet_name`, `column_mapping_json`, `interval_minutes`, `assume_naive_utc`, `power_unit`, `confirm_save`). Supports preview-only (`confirm_save=false`) and SHA-256 checksum persistence. |
| `POST` | `/api/projects/{project_id}/datasets/manual` | `manual_data_entry` | Save validated row-by-row `ManualDatasetRequest` (`start_utc`, `load_kw`, `solar_kw`, `battery_power_kw`). |
| `POST` | `/api/projects/{project_id}/datasets/synthetic-demo` | `project_management` | Explicitly load a labeled synthetic benchmark scenario (`Normal`, etc.) only when invoked by the user. |
| `GET` | `/api/projects/{project_id}/datasets/{dataset_id}` | Auth | Fetch persisted dataset summary, validation metadata, and stored payload. |
| `GET` | `/api/projects/{project_id}/datasets/{dataset_id}/validation-report` | Auth | Download JSON import provenance and validation audit (`zenno.validation_report/1`). |
| `POST` | `/api/projects/{project_id}/datasets/confirm-tariff` | `tariff_sheet_import` | Confirm reviewed ToD tariff parameters extracted from an imported tariff sheet and persist them to `project.tariff_config`. |
| `POST` | `/api/projects/{project_id}/datasets/{dataset_id}/to-site-energy` | `measurement_import` | Convert a read-only `measurement_record` dataset into a uniform-cadence `site_energy` series for simulation/optimization without altering raw rows. |

---

## 5. Engineering Computation Engines & Analyses

All computations run against user-selected project datasets (`dataset_id`) using `bess.*` and real-data adapters (`zenno.engine.ProjectRiskExperiment`), persisting immutable JSON results in `analyses`.

| Method | Path | Capability | Underlying Engine |
|---|---|---|---|
| `POST` | `/api/projects/{project_id}/battery-step` | `battery_step` | `bess.battery.step` single-interval AC charge/discharge energy balance. |
| `POST` | `/api/projects/{project_id}/simulate` | `site_simulation` | `bess.simulation.simulate` + `bess.metrics.analyze` + horizon/interval ledger totals and SVG telemetry stream. |
| `POST` | `/api/projects/{project_id}/dispatch` | `economic_dispatch` | `bess.dispatch.dispatch` (`S1` rule-based, `S2` cost-optimal HiGHS MILP, `S3` degradation-aware MILP) + optional forced-idle re-solve probe. |
| `POST` | `/api/projects/{project_id}/degradation` | `degradation_analysis` | `bess.degradation.estimate_degradation` linear calendar + EFC proxy across repeated duty cycles (max 365 days). |
| `POST` | `/api/projects/{project_id}/uncertainty` | `forecast_uncertainty` | `bess.risk.evaluate` Monte Carlo AR(1) forecast error study on user site profiles. |
| `POST` | `/api/projects/{project_id}/adaptive` | `adaptive_dispatch` | `bess.reliability.evaluate_adaptive` causal receding-horizon `S3-A` vs frozen `S3` & hindsight benchmark. |
| `POST` | `/api/projects/{project_id}/robust` | `robust_optimization` | `bess.robust_experiment.evaluate_robust` `S4` minimax and mean-CVaR held-out reliability frontier. |
| `POST` | `/api/projects/{project_id}/ml-health` | `battery_ml` (or `hybrid_model` when `include_hybrid=true`) | `bess.health` (Ridge / Random Forest / GBR with group CV + conformal 90% radius) & `bess.hybrid` residual correction on `cell_capacity` datasets. |
| `POST` | `/api/projects/{project_id}/scientific-validation` | `scientific_validation` | `bess.technical.build_scientific_validation` independent ledger residual and constraint audit across stored runs. |
| `POST` | `/api/projects/{project_id}/planning/size` | `planning_sizing` | `bess.planning.size_battery` analytical three-tier capacity decomposition + AC ledger feasibility check. |
| `POST` | `/api/projects/{project_id}/planning/configs` | `planning_economics` | `bess.planning.compare_configurations` Solar + BESS vs Grid-only / Solar-only / Battery-only + INR DCF cashflows. |
| `POST` | `/api/projects/{project_id}/planning/pareto` | `planning_pareto` | `bess.planning.optimize_capacity_pareto` bounded discrete search producing 4-objective nondominated Pareto frontier. |
| `POST` | `/api/projects/{project_id}/planning/sensitivity` | `planning_sensitivity` | `bess.planning.run_sensitivity_analysis` Base/Optimistic/Pessimistic scenarios + 6-driver NPV Tornado sweep. |
| `GET` | `/api/projects/{project_id}/digital-twin/validation-status` | `digital_twin_sim` | Provenance audit reporting simulation-verified status vs uploaded `battery_telemetry_vit` datasets. |
| `POST` | `/api/projects/{project_id}/digital-twin/simulate` | `digital_twin_sim` | `bess.digital_twin.simulate_ecm_thermal` Rint/1RC/2RC ECM + lumped thermal ODE + optional `digital_twin_degradation` link. |
| `POST` | `/api/projects/{project_id}/digital-twin/soc-estimate` | `digital_twin_soc` | Strictly causal `Coulomb Counting` vs Joseph-PSD `EKF` vs sigma-point `UKF` SOC estimator comparison. |
| `POST` | `/api/projects/{project_id}/digital-twin/identify` | `digital_twin_estimation` | Bounded `scipy.optimize.least_squares` `(R0, R1, C1)` identification on chronological split with holdout RMSE. |
| `GET` | `/api/projects/{project_id}/analyses` | Auth | List persisted project analysis runs (`id`, `analysis_type`, `status`, `feasible`, `runtime_ms`, `created_at`). |
| `GET` | `/api/projects/{project_id}/analyses/{analysis_id}` | Auth | Fetch complete stored configuration and result payload for an analysis run. |

---

## 6. Report Studio, Multi-Format Exports, Presentation Studio & Agent Contracts

| Method | Path | Capability | Description |
|---|---|---|---|
| `POST` | `/api/projects/{project_id}/reports` | `quick_report` / `detailed_report` / `presentation_studio` | Build and store a frozen report snapshot (`mode`: `quick` \| `detailed` \| `presentation`; `style`: `Academic Research` \| `Technical Engineering` \| `Competition Presentation` \| `Industrial Management Summary`). |
| `GET` | `/api/projects/{project_id}/reports/{report_id}/download?format=...` | `export_<fmt>` | Export snapshot as `csv`, `json`, `html`, `pdf`, `xlsx` (7 structured sheets), `docx`, or editable 16:9 `pptx`. |
| `POST` | `/api/projects/{project_id}/reports/ai-export` | `ai_research_export` | Generate sanitized AI/LLM research pack (`format`: `json` or `markdown`) with credentials stripped. |
| `GET` | `/api/projects/{project_id}/agents` | `agent_architecture` | Return 6 registered read-only agent extension blueprints (`zenno-research-agent`, `zenno-energy-analyst`, `zenno-battery-intel-agent`, `zenno-data-quality-agent`, `zenno-optimization-analyst`, `zenno-report-assistant`) and SQLite audit history. |
| `POST` | `/api/projects/{project_id}/agents/execute` | `agent_architecture` | Execute a deterministic local read-only audit tool (`user_approved=True` required; returns `400` otherwise). Enforces `hardware_control_allowed=False` and `external_sharing_allowed=False`. |

---

## 7. Standard Error Semantics

- `400 Bad Request`: Invalid physical bounds, inconsistent cadence, invalid battery parameters, macro-enabled spreadsheet upload, unconfirmed approval (`user_approved=false`), or mathematical infeasibility in input spec.
- `401 Unauthorized`: Missing, tampered, revoked, or expired `zenno_session` token.
- `403 Forbidden`: Requested endpoint or export format exceeds the project's active ZENNO edition, or the authenticated user's `rbac_role` lacks write/admin permission (e.g., `viewer` write attempt -> `403`; non-`administrator` RBAC update -> `403`).
- `404 Not Found`: Missing resource or resource owned by a different user account.
- `503 Service Unavailable`: Online passwordless email login requested without `ZENNO_SMTP_HOST` and `ZENNO_SMTP_FROM` configured.

## ZENNO 5.0 Predictive Intelligence & Workspace Governance Routes

- `POST /api/projects/{project_id}/predictive/forecast` *(PRO+)* — Causal Ridge / Fourier AR Energy Future Simulator with split conformal 90% intervals and deterministic Trust Tier metrics.
- `POST /api/projects/{project_id}/predictive/anomaly` *(ULTRA PRO+)* — Multivariate telemetry & energy Z-score / CUSUM / IsolationForest anomaly detector.
- `POST /api/projects/{project_id}/predictive/counterfactual` *(ULTRA PRO MAX)* — Deterministic what-if battery sizing, tariff, or solar sensitivity replay.
- `POST /api/projects/{project_id}/predictive/decision-impact` *(ULTRA PRO MAX)* — Prediction-to-decision MILP regret evaluation comparing forecast-driven vs hindsight schedules.
- `GET /api/projects/{project_id}/predictive/models` / `POST .../models/retrain` / `POST .../models/{model_id}/promote` *(ULTRA PRO MAX)* — Versioned offline model governance requiring explicit `user_confirmed: true` promotion.
- `GET /api/workspace/prefs` / `PATCH /api/workspace/prefs` — Persist Guided/Expert mode, graphics quality, and drawer preferences per user.

## ZENNO 6.0 Spatial Worlds, Smart Grid & Unified Future Lab Routes

- `GET /api/spatial/components` — Searchable Spatial Component Registry metadata and default microgrid world template.
- `GET /api/projects/{project_id}/worlds` / `POST .../worlds` / `PATCH .../worlds/{world_id}` / `POST .../worlds/{world_id}/clone` — SQLite-persisted 3D/2D site topologies (`spatial_worlds` table), validation rejecting decorative electrical connections (`road`, `green_space`, `building_decor`), and one-click Scenario Cloning *(PRO+)*.
- `POST /api/projects/{project_id}/spatial/powerflow` *(ULTRA PRO+)* — Solves `ac_newton` (Full AC polar Newton-Raphson), `dc_approx` (linearized angle approx), or `dc_opf` (HiGHS LP dispatch) and returns per-bus voltages, branch thermal loading, losses, and Shared Physics Verification checks.
- `POST /api/projects/{project_id}/spatial/vpp` *(ULTRA PRO MAX)* — Grid-connected or Islanded VPP & Microgrid critical-load coordination.
- `POST /api/projects/{project_id}/spatial/ev-fleet` *(ULTRA PRO MAX)* — Dumb uncoordinated EV charging vs Smart V2G valley-filling comparison.
- `POST /api/projects/{project_id}/spatial/hosting-capacity` *(ULTRA PRO MAX)* — Iterative incremental solar / EV injection sweep until first voltage (`< 0.95` or `> 1.05 pu`) or branch thermal (`> 100%`) limit.
- `POST /api/projects/{project_id}/spatial/resilience` *(ULTRA PRO MAX)* — Sequential N-1 branch outage contingency sweep.
- `POST /api/projects/{project_id}/future-lab/run` *(ULTRA PRO MAX)* — Orchestrates ZENNO 3.0 Planning + 4.0 Digital Twin + 5.0 Predictive + 6.0 AC Power Flow + Shared Physics Verification in one traceable workflow.
- **Reports (`POST /api/projects/{project_id}/reports`)**: Workbook (`XLSX`) exports now include **12 sheets** (including Sheet 11 `Spatial Grid & Physics` and Sheet 12 `Network & Research`), and 16:9 PowerPoint (`PPTX`) exports include the `Spatial Grid, Power Flow & Physics Verification` and `Enterprise, Network Benchmarks & Research` slides from saved worlds/analyses.

## ZENNO 7.0 Nexus Intelligence, Copilot, Workflows, Knowledge & Local LLM Routes

- `GET /api/knowledge/search?q=...&limit=...` — Search offline SQLite FTS5 engineering corpus (`docs` + glossary + `COMPONENT_REGISTRY`) with prompt-injection screening and explicit sanitization flags.
- `GET /api/llm/settings` / `PATCH /api/llm/settings` / `POST /api/llm/probe` *(ULTRA PRO MAX for probe)* — Inspect or configure optional disabled-by-default localhost LLM settings (`ollama` or `openai_local` on `127.0.0.1` / `localhost` only; remote endpoints rejected `400`).
- `POST /api/copilot/ask` — Grounded engineering Copilot assistant returning source citations, confidence tier, next actions, and explicit missing-data disclosure across all editions (`copilot_basic` / `copilot_pro`).
- `GET /api/projects/{project_id}/nexus/overview` — Return registered 8 agent profiles (`ZENNO Architect`, `Scientist`, `Optimizer`, `Predictor`, `Auditor`, `Researcher`, `Analyst`, `Report`), recent orchestrations, saved workflows, memory count, and LLM state.
- `POST /api/projects/{project_id}/nexus/orchestrate` *(ULTRA PRO MAX)* / `POST .../nexus/runs/{run_id}/cancel` — Dependency-aware multi-agent DAG execution with independent ledger parity verification (`0.0 kWh` residual tolerance), budget guards, and approval gates (`awaiting_approval` when world changes are requested without approval).
- `POST /api/projects/{project_id}/nexus/nl-to-world` / `POST .../nexus/nl-to-world/apply` *(ULTRA PRO+)* — Synthesize a strictly `COMPONENT_REGISTRY`-validated world layout proposal from natural language; applying to a project requires `approved_by_user=True` (`403` otherwise).
- `GET` / `POST` `/api/projects/{project_id}/nexus/workflows`, `POST .../workflows/{workflow_id}/clone`, `POST .../workflows/execute` *(PRO+)* — Persist, clone, validate (acyclic + typed port matching), and execute visual `@xyflow/react` 11-node engineering workflows.
- `GET` / `POST` / `DELETE` `/api/projects/{project_id}/nexus/memory` *(ULTRA PRO+)* — User- and project-isolated structured engineering memory with automatic credential redaction.

## ZENNO 8.0 Enterprise Intelligence, Research Studio, Benchmarks & RBAC Routes

- `GET /api/enterprise/command-center?project_id=...` *(ULTRA PRO+)* — Portfolio summary across owned sites, versioned assets, Research Studio experiments, recent audit events, and caller `rbac_role`.
- `GET` / `POST` `/api/projects/{project_id}/enterprise/sites` *(ULTRA PRO+)* — List or register portfolio sites (`modeled` vs `measured` provenance tagged explicitly).
- `GET /api/projects/{project_id}/enterprise/sites/compare?site_ids=...` *(ULTRA PRO+)* — Normalized cross-site comparison returning explicit `warnings` on modeled-vs-measured or unit basis mismatches.
- `GET` / `POST` `/api/projects/{project_id}/enterprise/assets` *(PRO+)* — Versioned equipment registry (`version_num` auto-incremented per named asset within project/site).
- `POST /api/projects/{project_id}/enterprise/recorded-replay/{dataset_id}` *(ULTRA PRO+)* — Chronological replay verification over uploaded measurement series.
- `GET` / `POST` `/api/projects/{project_id}/enterprise/experiments` *(ULTRA PRO MAX)* — Bounded Research Studio parameter sweeps (`budget_limit > 12` requires `approved_by_user=True`, config-hash deduplication, lag-1 autocorrelation `r1` check, `zenno.reproducibility_manifest/1.0`).
- `GET /api/benchmarks/power-systems?case_id=...` *(ULTRA PRO MAX)* — Independent Analytical 2-Bus, WSCC 9-Bus, and Baran & Wu IEEE 33-Bus AC Newton-Raphson benchmarks cross-verified against `scipy.optimize.root(method="hybr")`.
- `POST /api/projects/{project_id}/research/timeseries-network` *(ULTRA PRO+)* — Multi-step sequential AC power flow over time-series site intervals + operational Scope 2 carbon estimation (`estimate_operational_carbon`).
- `POST /api/projects/{project_id}/research/network-constrained-dispatch` *(ULTRA PRO MAX)* — Staged HiGHS MILP dispatch coupled to AC Newton-Raphson verification with iterative grid cap tightening + Scope 2 non-certified delta estimate.
- `GET /api/research/public-data-audit` *(Auth)* — Empirical UConn LFP checkup summary, OPSD public dataset catalog disclosure, and side-by-side `Rint` / `1RC` / `2RC` Digital Twin comparison benchmark.
- `GET /api/enterprise/audit?project_id=...&limit=...` & `PATCH /api/enterprise/rbac/role` *(Admin-only)* — Immutable enterprise governance audit stream and administrator RBAC assignment (`administrator`, `engineer`, `researcher`, `analyst`, `viewer`).
