# Changelog

## ZENNOFAB 10.0.0 · V10 Research Edition, Soft-Day Architecture & Final Product Completeness · 8 December 2026

- **Product Identity & 5-Tier IA (`ZENNOFAB`)**: Transformed UI/UX to Soft-Day Light-first canvas (`CinematicIntro.tsx`, email-first `LoginScreen.tsx`, `Layout.tsx` sticky project selector + Guided/Expert toggle, `ModelAssumptionsBar.tsx`, `DataCenterWorkspace.tsx` 4-state quality taxonomy) with 5-tier editions (`BASIC -> ADVANCED -> ULTRA -> PRO -> PRO MAX` plus automatic normalization for `ULTRA PRO` / `ULTRA PRO MAX`).
- **V10 Mathematical & Decision Assurance Engine**:
  - Added `bess/assurance.py` (Wilson 95% confidence intervals `wilson_ci`, Rockafellar-Uryasev `compute_cvar`, `classify_decision_assurance`, `evaluate_multimodel_disagreement`, controlled 4-arm data-quality experiment `run_data_quality_experiment`, `compute_sensitivity_and_resilience`).
  - Added `rainflow_cycles` (Downing & Socie 1982 D2) and Arrhenius calendar+cycle coupling (D3) in `bess/degradation.py`, plus `bess/solar_wind.py` PV AC and wind turbine power models with post-rounding physical bounds.
  - Added `bess/benchmarks_v10.py` implementing Section 33 analytical fixtures A–I (`13/13` pass) and Section 34 independent reference comparators (PyPSA-LP, PyBaMM-ODE, MATPOWER-NR, SAM NPV/IRR, QuESt).
- **Portable 27-Entity Schema, Solver Validation & Immutable Snapshots**: Added SQLAlchemy ORM (`zenno/db_models.py`, 27 logical entities, UUID PKs, SQLite/PostgreSQL via `ZENNO_DATABASE_URL`), `analysis_snapshots`, `solver_validation`, `completeness` quality checks (`zenno/verifier.py`), and `deploy/` container/Nginx/env templates.
- **Final Product Completeness (`zenno/completeness.py`, `TesterFeedbackModal.tsx`, `CompletenessPanels.tsx`)**: Added pre-flight Model Applicability Checker, Mathematical Debugger, 9-category Failure Intelligence Engine, searchable primary Evidence Library (DOI-backed), 9-module Academy linking directly to workspaces, Peer Review workspace, Snapshot Timeline + Config Restore, 8-step interactive Onboarding, Extended `Ctrl+K` Command Palette, Secret-free Tester Feedback Modal, SBOM/License inventory, honest uninflated Readiness Matrix, and Section 22 repository documentation suite.

## ZENNO 9.0.0 · Annual Workbook Acceptance & Stabilization (`d273f65`) · 8 December 2026

- Fixed rolling-horizon `baseline["costs"]` key mismatch in `zenno/engine.py` and `zenno/charts_render.py` (`bill_{unit}`).
- Verified full 35,040-interval (15-min annual) ingestion, simulation, rolling dispatch, 3 forecast horizons, digital twin, sequential AC power flow, and 8 live HTTP `200` export formats with independent `openpyxl` verification (`ZENNO_V9_ANNUAL_DATASET_VALIDATION.md`, `ZENNO_V9_DEFECT_RESOLUTION_MATRIX.csv`, `ZENNO_V9_RELEASE_ACCEPTANCE.md`).

## ZENNO 8.0.0 · Enterprise Energy Intelligence, Research Studio & Benchmarks · 6 December 2026

- Added `bess/validation_lab.py` implementing generalized Slack/PV/PQ polar AC Newton-Raphson + independent `scipy.optimize.root(method="hybr")` cross-verification (`analytical_2bus`, `wscc_case9`, Baran & Wu `ieee_33bus`), sequential time-series AC power flow, staged HiGHS MILP + AC tightening (`solve_network_constrained_dispatch`), non-certified operational Scope 2 carbon estimator, and `Rint`/`1RC`/`2RC` Digital Twin comparison (`compare_digital_twin_models`).
- Added `zenno/enterprise.py` and updated `zenno/db.py`, `zenno/auth.py`, `zenno/editions.py`, `zenno/schemas.py`, `zenno/api.py`, and `zenno/reports.py` with `sites`, `assets` (`version_num`), `research_experiments` (bounded sweeps, `config_hash` deduplication, lag-1 autocorrelation `r1` notice, `zenno.reproducibility_manifest/1.0`), `enterprise_audit_events`, server-side RBAC (`administrator`, `engineer`, `researcher`, `analyst`, `viewer`), **12-sheet XLSX** Sheet 12 (`Network & Research`), and PPTX summary slide.
- Added `EnterpriseHubWorkspace.tsx` and `ResearchBenchmarksWorkspace.tsx` (`enterprise_hub`, `research_lab`) with Chrome E2E (`ZENNO_8_0_E2E_ALL_GATES_PASSED`), 120-frame multi-scale 3D benchmarks (`59.9 FPS` median across 10/25/45 nodes), and `tests/test_zenno_enterprise_and_benchmarks.py` bringing the regression suite to **178 passing tests** (`zenno-v8.0.0`).

## ZENNO 7.0.0 · Agentic Engineering Intelligence · 6 December 2026

- Added `zenno/nexus_agents.py`, `zenno/knowledge.py`, and `zenno/llm_adapter.py` implementing the 8 specialized engineering agents (`ZENNO Architect`, `Scientist`, `Optimizer`, `Predictor`, `Auditor`, `Researcher`, `Analyst`, `Report`), SQLite FTS5 documentation search with prompt-injection defense, constrained `nl_to_virtual_world`, 11-node Workflow DAG validator/executor, project-isolated memory, and disabled-by-default localhost LLM adapter.
- Added `/api/knowledge/search`, `/api/llm/*`, `/api/copilot/ask`, and `/api/projects/{id}/nexus/*` endpoints (`zenno/api.py`, `zenno/schemas.py`, `zenno/editions.py`, `zenno/db.py`) with pre-migration DB backups.
- Built collapsible deterministic `CopilotDrawer.tsx` and 4-tab `NexusAgentsWorkspace.tsx` (`Agent Command Center`, `@xyflow/react` Workflow Builder, NL-to-World, Knowledge/Memory/Local LLM), expanding regression coverage to **176 passing tests** (`tests/test_zenno_nexus_agents.py`) and Chrome E2E verification (`zenno-v7.0.0`).

## ZENNO 6.0.0 · Spatial Engineering & Smart Grid Intelligence · 6 December 2026

- Added `bess/powerflow.py` implementing native `NumPy 2.5`/`SciPy 1.18` (HiGHS) steady-state AC polar Newton-Raphson power flow, linearized DC angle approx (explicitly distinguishing neglected reactive/loss terms), HiGHS DC OPF, `COMPONENT_REGISTRY` (enforcing zero electrical connections on decorative objects), Virtual Weather scaling, EV Fleet Smart/V2G simulation, VPP & Microgrid islanding coordinator, iterative AC Hosting Capacity sweep, N-1 Resilience contingency testing, and `verify_system_physics`.
- Added SQLite `spatial_worlds` persistence + Scenario Cloning, `/api/spatial/*`, `/api/projects/{id}/worlds*`, and `/api/projects/{id}/future-lab/run` endpoints (`zenno/api.py`, `zenno/engine.py`, `zenno/schemas.py`, `zenno/db.py`), four-edition gating (`zenno/editions.py`), **11-sheet XLSX** (`Spatial Grid & Physics` Sheet 11), and **PPTX** Spatial Grid slide (`zenno/reports.py`).
- Built `SpatialCanvas3D.tsx` (`three` / `@react-three/fiber` / `@react-three/drei` + automatic/manual SVG `2D Fallback`), `NetworkFlowEditor.tsx` (`@xyflow/react`), `SpatialWorldWorkspace.tsx` (Component Library, Visual Scale invariance, Undo/Redo `Ctrl+Z`/`Ctrl+Y`, Spatial Time Machine, 5 synchronized views), and `FutureLabWorkspace.tsx` (`3.0 -> 4.0 -> 5.0 -> 6.0` stack), expanding the regression suite to **174 passing tests** + Chrome DevTools E2E verification (`zenno-v6.0.0`).

## ZENNO 5.0.0 · Predictive Intelligence & Experience Transformation · 6 December 2026

- Added `bess/predictive.py` implementing causal rolling-origin forecasting (`run_forecasting_lab`), empirical Conformal prediction intervals & block-bootstrap paths, deterministic `AI Trust Engine` applicability auditing (`evaluate_ai_trust`), statistical battery anomaly screening (`analyze_battery_anomalies`), `run_counterfactual_studio`, and flagship closed-loop `evaluate_prediction_to_decision` replay.
- Added `/api/projects/{id}/predictive/*` and `/api/workspace/prefs` FastAPI endpoints (`zenno/api.py`, `zenno/engine.py`, `zenno/schemas.py`, `zenno/db.py`), SQLite `forecast_models` versioning with explicit user promotion, `XLSX` Sheet 10 (`Predictive Intel`), and `PPTX` Predictive slide (`zenno/reports.py`).
- Redesigned geometric spatial `ZENNO 5.0` emblem & custom vector wordmark (`ZennoLogo.tsx`, `favicon.svg`), bundled local `Space Grotesk` / `Manrope` / `JetBrains Mono` typography (`@fontsource/*`), built `CommandPalette` (`Ctrl+K`), `SmartInspectorDrawer`, `BottomWorkspaceDock`, `PredictiveWorkspace.tsx`, and expanded suite to 170 passing tests + Chromium E2E acceptance (`zenno-v5.0.0`).

## ZENNO 4.0.0 · Battery Digital Twin · 5 December 2026

- Added `bess/digital_twin.py` implementing simulation-verified `Rint` / `1RC` / `2RC` ECM + lumped electro-thermal ODE dynamics (`simulate_ecm_thermal`), strictly causal `Coulomb Counting` / Joseph-PSD `EKF` / sigma-point `UKF` SOC estimators (`compare_soc_estimators`), Trust-Region bounded parameter identification (`identify_ecm_parameters`) with chronological holdout & flat-current rejection, coupled degradation stress link (`run_twin_degradation_link`), and honest local dataset provenance inspection (`get_validation_audit`).
- Added Digital Twin FastAPI endpoints (`/api/digital-twin/validation-status`, `/api/projects/{id}/digital-twin/{simulate,soc-estimate,identify}`), `ULTRA PRO` vs `ULTRA PRO MAX` edition gating (`zenno/editions.py`), `battery_telemetry_vit` upload validation & templates (`zenno/importer.py`), `XLSX` Sheet 9 (`Digital Twin`) + `PPTX` slide + multi-format exports (`zenno/reports.py`), and `DigitalTwinWorkspace.tsx` + `BatteryTwinSchematic.tsx`.
- Expanded test suite from 162 to 166 passing regression tests (`tests/test_zenno_digital_twin.py`), updated `tests/test_zenno_math_and_coldstart.py` (`4.0.0`), and verified `tsc -b && vite build` (`2.91s`) and Chromium E2E (`ZENNO_4_0_E2E_ALL_GATES_PASSED`).

## ZENNO 3.0.0 · Energy Planning Intelligence · 5 December 2026

- Added `bess/planning.py` implementing three-tier battery sizing with AC ledger verification (`size_battery`), Solar + BESS architecture comparison (`compare_configurations`), INR lifecycle cash-flow engine (`NPV`, root-guarded `IRR`, payback, `LCOS`, `CRF`, anti-double-counting guard in `evaluate_lifecycle`), bounded 4-objective capacity Pareto optimization (`optimize_capacity_pareto`), and Base/Optimistic/Pessimistic + Tornado sensitivity (`run_sensitivity_analysis`).
- Added edition-gated planning APIs (`/api/projects/{id}/planning/*`), downloadable planning templates (`planning_site_profile`, `economic_assumptions`), `Energy Planning` XLSX sheet + PPTX slide + HTML/PDF/DOCX/CSV planning exports (`zenno/reports.py`, `zenno/charts_render.py`), and `EnergyPlanningWorkspace.tsx` (`BASIC` -> `ULTRA PRO MAX`).
- Expanded test suite from 157 to 162 passing regression tests (`tests/test_zenno_planning.py`) and verified full Vite production build (`2.93s`) and Chromium E2E (`ZENNO_3_0_E2E_ALL_GATES_PASSED`).

## ZENNO 2.0.0 · Final Release Experience, Code-Split Bundles & Settings Workspace · 5 December 2026

- Added offline 20.0-second 4-scene canvas + synchronized procedural stereo WAV brand intro (`CinematicIntro.tsx`, `frontend/public/audio/zenno-intro-20s.wav`) with mute/volume persistence, `Enable Synchronized Sound` autoplay unlock, Pause/Restart, Reduced Motion mode, and `Skip Intro`.
- Added chamfered octagonal `ZENNO 2.0` favicon (`favicon.svg`), vector SVG/PDF/PPTX report badges (`zenno/reports.py`), and `Settings` workspace (`SettingsWorkspace.tsx`) accessible across all four editions (`BASIC` through `ULTRA PRO MAX`).
- Implemented Vite route-level `React.lazy` code splitting and async `PlotlyChart` loading (`plotly-engine`, `motion-vendor`, `react-vendor`), reducing the initial entry JS payload from `5,206.49 kB` (`1.0.1`) to `52.75 kB` (`15.52 kB` gzip) with zero external CDN requests.
- Fixed sub-tab active pill vertical overshoot under alert banners across Reports, Data Center, Intelligence, and Optimization workspaces; added Question 6 (`Were constraints satisfied?`) to `ResultsCenterWorkspace.tsx`; removed raw env-var names from ordinary user auth messages (`zenno/auth.py`) into `AUTHENTICATION_SETUP.md`.
- Rewrote `launch_zenno.ps1` `Test-ZennoHealth` using `[System.Net.HttpWebRequest]` (`Timeout = 1500 ms`, `Proxy = $null`) for Windows PowerShell 5.1 reliability, port-conflict abort protection, and existing-server reuse; hardened `serve_assets` & `serve_spa` traversal rejection (`404`) and download header slug sanitization.

## ZENNO 1.0.1 · UI/UX & Engineering Workstation Polish · 4 December 2026

- Redesigned chamfered octagonal `ZENNO 1.0` vector logo lockup (`ZennoLogo.tsx`), grouped sidebar sections with live dataset counter badges and engineer monogram card (`Layout.tsx`), and animated four-edition magnetic switcher with `<MotionConfig reducedMotion="user">` (`App.tsx`).
- Added `TechnicalOutputPanel.tsx` (`Summary` | `Technical Output` with collapsible raw JSON, Copy, Download | `Limitations` | `Audit Trail`) and refined AI Agent Architecture cards with `Analyzes`, `Data Used`, `Output`, `Scope Limit`, approval controls, and live execution state (`IntelligenceWorkspace.tsx`, `ResultsCenterWorkspace.tsx`).
- Added `EmptyStateCard.tsx` next-step workflows, animated modals (`ProjectsWorkspace.tsx`), dark-mode SVG energy-flow node contrast and bus glow (`EnergySystemDiagram.tsx`), and clean `zenno-1.0.1` production build verified end-to-end across desktop, mobile, Light/Dark themes, and live `http://127.0.0.1:8000`.

## ZENNO 1.0.0 · Complete Engineering Product Transformation · 4 December 2026

Transformed the BESS Decision Reliability Engine (`v5.0.1` baseline preserved intact under `bess/*` and `app.py`) into the unified **ZENNO** Energy Engineering & Decision Intelligence Platform on branch `zenno-migration`.

- Added FastAPI + Pydantic + SQLite platform backend (`zenno/*`), HMAC-SHA256 Local Profile and gated SMTP Passwordless authentication, strict `user_id` isolation, and server-side capability enforcement across `BASIC`, `PRO`, `ULTRA PRO`, and `ULTRA PRO MAX`.
- Built offline-first React + TypeScript + Vite + Tailwind CSS + Plotly + Framer Motion frontend (`frontend/`) with Tesla Energy & Apple-inspired design system, Light/Dark themes, circular `ⓘ` assistance tooltips, and data-bound interactive SVG energy flow visualization.
- Added untrusted CSV/XLSX/JSON/UConn importer with formula sanitization and macro rejection, 7+ downloadable templates, read-only measurement adapter (`to-site-energy`), parsed tariff confirmation flow, and real-data `ProjectRiskExperiment` adapters connecting user datasets to economic dispatch, forecast uncertainty, adaptive MPC, and S4 robust optimization.
- Added Quick and Detailed Technical Report builders, verified `CSV`, `JSON`, `HTML`, `PDF`, 7-sheet `XLSX`, `DOCX`, 4-theme 16:9 editable `PPTX` Presentation Studio, AI-ready sanitized exports, and read-only AI agent extension contracts with explicit approval logging.
- Added `API_REFERENCE.md`, updated platform documentation and `requirements-zenno.txt`, and expanded regression coverage from 149 to 157 passing tests plus full Chromium E2E acceptance verification.

## 5.0.1 · BESS Intelligence interface · 4 December 2026

Applied the approved visual reference, with project navigation, manual and CSV data intake, a live view of selected simulation intervals, and edition-gated lab reports. Reused the validated site simulation and existing reporting and research modules.

## 5.0.0 · Milestones 14 and 15 · 4 December 2026

Added categorized workstation navigation, Basic through Pro Max editions, bounded Experiment Studio input and deterministic replay, joint tariff and operating stress evidence, and technical report formats. The Studio and the financial laboratories export CSV, JSON and offline HTML with browser PDF printing. Added the five-minute demonstration and competition package. The release retains the validated AC simulation and measured UConn split. It remains a competition-ready research prototype.

## 4.0.0 · Sprint checkpoints 11 and 12 · 4 December 2026

Added measured cell capacity validation, an experimental hybrid comparison, INR-first tariffs and display, capability/version selection, Research, Industry and Judge modes, and local/deployment configuration with opt-in dataset retrieval. Pack dispatch retains its independently verified physical accounting and uses explicitly labeled wear hypotheses.

## 4.0.0.dev0 · Milestone 10 · 4 December 2026

Added fixed finite-set S4 minimax optimization, mean and mean–CVaR alternatives, reserve and headroom constraints, common-priced reliability trade-offs, separate pilot and held-out screening, reproducible reports, and the offline Robust Optimization Laboratory. V4.0.0 remains untagged.

## 3.0.0 · Milestone 09 · 4 December 2026

Added adaptive degradation-aware dispatch with timestamped causal updates and meter-peak carry-forward. Added structured diagnostics, explicitly evaluated fallback schedules, common-subset financial risk, recovery counts, and the reproducible offline Grand Challenge.

## 3.0.0.dev0 · Milestone 08 · 4 December 2026

Added paired forecast uncertainty, cloned-information perfect-foresight benchmarks, explicit installed-idle aging, empirical financial risk and feasibility metrics, versioned INR/USD tariffs, a partial MSEDCL HT preset, and reproducible local JSON reports. Added the Uncertainty and Stress Testing workspace. V3.0.0 remains reserved for Milestone 09.

## 2.0.0 · Day 07 · 4 December 2026

Added offline rule-based, minimum-bill and degradation-aware dispatch, matched terminal requirements, tariff and window-demand settlement, independently replayed financial comparisons and nine synthetic benchmarks. Added the Economic Optimization Laboratory, forced-idle reoptimization and reproducible JSON export. The Basic release remains available at `v1.0.0`.

## 2.0.0.dev0 · Day 06 · 4 December 2026

- Added a bounded post-processing engine for hypothetical calendar fade, incremental cycle fade, EFC, internal throughput, projected SOH and optional wear cost.
- Added the Battery Degradation Laboratory with temperature, duty profile repetition and coefficient controls.
- Reviewed published LFP models and experimental data permissions. BLAST-Lite remains unavailable on the verified Python 3.14 host.

## 1.0.0 · 4 December 2026

- Released the offline Basic interface with seven workspaces, interactive charts, battery and grid inputs, and eight paired industrial scenarios plus a synthetic 24-hour case.
- Added reproducible CSV and standalone HTML exports, including input profiles, assumptions, residuals and constraint violations.
- Gated comparative changes on feasibility of both cases and labeled requested trajectories for diagnostic replays.
- Preserved the Day 01–04 model and test suites. Added release and UI integration tests.

## Foundations delivered before the Basic release

- Day 01 established the single-step energy balance, SOC and fixed SOH.
- Day 02 added time-series site simulation and a no-battery baseline.
- Day 03 added utilization, conversion losses, throughput, EFC and matched-cycle efficiency.
- Day 04 added utility limits, solar curtailment and explicit infeasibility diagnostics.
