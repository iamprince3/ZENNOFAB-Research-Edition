# Test report

## ZENNOFAB 10.0.0 Autonomous Audit, Brand Correction & Release Verification · 8 December 2026

Windows 11 x64 (`CPython 3.14.7`, `Node v24.20.0`, `npm 11.19.0`) passed all post-audit verification suites:

- **Full Python Unit & Integration Suite (`python -m unittest discover -s tests -v`)**: Passed **`189 / 189` tests in `59.110s` (`OK`)** with `0` failures, `0` errors, and `0` skips across core physics, HiGHS MILP, V9/V10 regressions, 4-edition gating & lossless migration (`BASIC -> PRO -> ULTRA PRO -> ULTRA PRO MAX`), `ZENNO_PUBLIC_MODE=1` 403 offline rejection, Computational Job Manager recording, and completeness APIs.
- **V10 1,000+ Parametric Suite (`ZENNOFAB_V10_1000_PLUS_TESTS.csv`)**: Passed **`1,050 / 1,050` cases in `194.75 ms`**.
- **Frontend Build (`cd frontend; npx tsc --noEmit; npm run build`)**: Exited `0` in `1.98s` (`3,255` modules transformed, initial JS entry `100.84 kB` / `26.97 kB` gzip).
- **Live Headless Chrome CDP Audit (`run_v10_audit_browser.py` -> `V10_AUDIT_BROWSER_ALL_PASSED`)**:
  - Verified approved Z-ribbon SVG across Intro (`120 px`), Login (`64 px`), Desktop Sidebar (`36 px`), Mobile Header (`28 px`), Dark Settings, and HTML reports via rendered PNG inspection (`audit_after/*.png`).
  - Verified restored 4 editions (`BASIC=6`, `PRO=9`, `ULTRA PRO=12`, `ULTRA PRO MAX=13`), `Day`/`Dark`/`System` theme resolution (`data-theme`), zero overflow across `1280`, `1440`, `1536`, `1920` desktop & `412` mobile viewports, `CONFIG REQUIRED` simulation gate, post-reload chart hydration + CSV/SVG/PNG/Fullscreen controls, Computational Job Manager (`COMPLETED`), **`0` console errors**, **`0` JS exceptions**, and **`0` HTTP 500s**.
  - Observed server startup `4,090.85 ms`, initial page ready `1,315.76 ms`, and server working set `272.34 MiB` (`168h` API benchmarks: CSV import `38.51 ms`, sim `192.95 ms`, dispatch MILP `859.69 ms`, 20-scenario assurance `2,278.65 ms`).

## ZENNOFAB 10.0.0 V10 Research Edition & Final Completeness Verification · 8 December 2026

Windows 11 x64 (`CPython 3.14.7`, `Node v24.20.0`, `npm 11.19.0`) passed every post-edit verification gate across backend physics, APIs, production frontend bundle, parametric benchmarks, and live headless Google Chrome:

- **Full Python Unit & Integration Suite (`python -m unittest discover -s tests -v`)**: Passed **`188 / 188` tests in `56.172s` (`OK`)** with `0` failures, `0` errors, and `0` skips (verified `tests/test_zennofab_v10_research.py` including Analytical Fixtures A–I, Section 34 comparators, Wilson/CVaR gates, 4-Arm experiment, 27-entity ORM schema, Fixture J isolation, Model Applicability, Math Debugger conservation trace, Failure Diagnosis, Evidence/Academy, Snapshot Timeline & Config Restore, Peer Reviews, Secret-Free Feedback, SBOM, and Honest Readiness Matrix).
- **V10 1,000+ Parametric Stress Suite (`ZENNOFAB_V10_1000_PLUS_TESTS.csv`)**: Passed **`1,050 / 1,050` cases in `178.56 ms`** across AC conservation, battery steps, Rainflow/Arrhenius monotonicity, PV/Wind output bounds, and Decision Assurance invariants.
- **Frontend TypeScript & Production Build (`cd frontend; npx tsc --noEmit; npm run build`)**: Exited `0` in `1.99s` (`zennofab-frontend@10.0.0`, `3,253` modules transformed cleanly with offline KaTeX & Fontsource assets).
- **Live Headless Chrome CDP Verification (`run_zennofab_chrome_e2e.py`)**: Exited `0` (**`ZENNOFAB_CHROME_E2E_ALL_PASSED`**):
  - Verified Soft-Day Light-first default (`dark_mode_default = false`), `7.5s` skippable intro, email-first OTP UI, 8-step Onboarding guide, and Topbar Feedback Modal submission (`feedback_modal_ok = true`).
  - Verified 5-tier navigation progression (`BASIC = 6`, `ADVANCED = 8`, `ULTRA = 11`, `PRO = 12`, `PRO MAX = 13`), zero desktop (`1440px`) or mobile (`412px`) horizontal overflow, Applicability Badge, KaTeX equations rendered (`2+`), V10 Benchmarks pass, Evidence/Academy/Peer Review panel, Snapshot Timeline & Math Debugger panel, Readiness Matrix (no artificial %), and SBOM (`0` console errors, `0` JS exceptions, `0` HTTP 500s).

## ZENNOFAB 10.0.0 Platform Verification · 8 December 2026

Windows 11 x64 (`CPython 3.14.7`, `Node v24.20.0`, `npm 11.19.0`) passed all post-redesign build, live browser, and backend verification gates after the final edits:

- **Frontend TypeScript & Production Build (`cd frontend; npx tsc --noEmit; npm run build`)**: Exited `0` in `2.02s` (`zennofab-frontend@10.0.0`, `3,246` modules transformed, lazy workspace chunks built cleanly with local Fontsource typography).
- **Live Headless Chrome CDP Verification (`run_zennofab_chrome_e2e.py`)**: Exited `0` (**`ZENNOFAB_CHROME_E2E_ALL_PASSED`**):
  - Verified Soft-Day Light-first default (`dark_mode_default = false`), `7.5s` skippable intro, email-first OTP UI framing, and Local Workstation sign-in.
  - Verified exact 5-tier edition gating progression across the 13-section IA: `BASIC = 6`, `ADVANCED = 8`, `ULTRA = 11`, `PRO = 12`, `PRO MAX = 13` visible navigation modules.
  - Rendered all sections (`data`, `simulation`, `optimization`, `predictive`, `battery_intelligence`, `digital_twin`, `reports`, `copilot`, `research`, `settings`) with `0` horizontal overflow at `1440px` desktop and `412px` mobile, verified Dark mode toggle, **`0` console errors**, **`0` uncaught JS exceptions**, and **`0` HTTP 500 responses**.
- **Full Python Unit & Integration Suite (`python -m unittest discover -s tests -v`)**: Passed **`184 / 184` tests in `55.287s` (`OK`)** with zero failures, errors, or skips across all core physics/MILP/powerflow/twin/predictive/V9 defect checks and 5-tier edition capability contracts.

## ZENNO 9.0.0 Forensic Repair & Annual Acceptance · 8 December 2026

Windows 11 x64 (`CPython 3.14.7`, `Node v24.20.0`, `npm 11.19.0`) passed **`python -m unittest discover -s tests -v`: 184 tests in 64.754s (OK)** (`0` failures, `0` errors, `0` skips) after all backend and chart-render fixes (`zenno/charts_render.py`, `zenno/engine.py`), including all `6` permanent regressions in `tests/test_zenno_v9_defects.py`:

- **Annual Stress Test Workbook (`ZENNO_Engineering_Stress_Test.xlsx`, 35,040 rows)**: Completed in `5m 29s` (`exit 0`); independent `openpyxl` sums (`1,821,981.56 kWh` load, `514,228.67 kWh` solar, `251,679.58 kWh` wind, `377.302 kW` peak, `INR 10,479,690.00` grid net-of-solar energy cost) matched ZENNO simulation (`60.72s`, balance residual `1.536e-10 kWh`, `VERIFIED_PASS`) and rolling-horizon dispatch (`101.19s`, `88.57 MiB` peak traced memory, `VERIFIED_PASS`), plus 3 causal forecasts, twin SOC, 672-step sequential AC (`1.68s`), and all 8 export formats (`json`, `html`, `csv`, `xlsx`, `docx`, `pdf`, `pptx`, `markdown` all `200`). See [ZENNO_V9_ANNUAL_DATASET_VALIDATION.md](ZENNO_V9_ANNUAL_DATASET_VALIDATION.md).
- **Retest & Scenario Suites**: `ZENNO_V9_ORIGINAL_1000_RETEST.csv` (`960 + 40` V9 contract pass, `0` failures) and `ZENNO_V9_NEW_1000_TEST_RESULTS.csv` (`1,000 / 1,000 PASS`).
- **Frontend Build & Headless Chrome CDP E2E**: `npx tsc --noEmit && npm run build` (`zenno-frontend@9.0.0`, `3,239` modules, `4.17s`); Chrome CDP 7-group workflow verification (`PASS`, `0` console errors, `0` JS exceptions, `0` HTTP 500s).

## ZENNO 8.0.0 Enterprise Intelligence, Research Studio & Benchmark Release · 6 December 2026

Windows 11 x64 (`CPython 3.14.7`, `Node v24.20.0`, `npm 11.19.0`) passed **`python -m unittest discover -s tests -v`: 178 tests in 50.018s (OK)** with zero failures, errors, or skips across all 176 prior tests plus `tests/test_zenno_enterprise_and_benchmarks.py` and updated `tests/test_zenno_math_and_coldstart.py` (`8.0.0` version/edition parity):

- **Independent Power-System Benchmarks & Dispatch (`test_canonical_benchmarks_independent_scipy_and_network_dispatch`)**: Verified Slack/PV/PQ AC Newton-Raphson convergence and independent `scipy.optimize.root(method="hybr")` agreement across `analytical_2bus` (`max ΔV = 7.77e-16 pu`, `min V = 0.99192 pu`), `wscc_case9` (`max ΔV = 2.28e-13 pu`, `min V = 0.99563 pu`), and Baran & Wu `ieee_33bus` (`max ΔV = 2.25e-09 pu`, `min V = 0.91309 pu`), alongside sequential multi-step AC power flow, staged HiGHS MILP + AC branch/voltage cap tightening, non-certified Scope 2 carbon accounting, and `Rint`/`1RC`/`2RC` Digital Twin comparison (`0.0 kJ` thermal residuals).
- **Enterprise Portfolio, Research Studio, Exports & RBAC (`test_multisite_assets_replay_experiments_manifest_reports_and_rbac`)**: Verified multi-site normalized comparisons with modeled-vs-measured warnings, versioned Asset Registry (`v1` -> `v2`), recorded measurement replay, Research Studio budget/approval guard (`> 12` trials blocked without `approved_by_user=True`), config-hash deduplication, lag-1 autocorrelation (`r1`) notice, `zenno.reproducibility_manifest/1.0` provenance, **12-sheet XLSX** Sheet 12 + **PPTX**, and strict server-side RBAC (`viewer` blocked `403` on writes; non-`administrator` blocked `403` on RBAC updates and `/api/enterprise/audit`).
- **Production Build, Live Chrome E2E & Sustained 120-Frame 3D Benchmarks (`zenno_v8_e2e.py`)**: `tsc -b && vite build` passed in `2.07s` (`ResearchBenchmarksWorkspace` `14.04 kB` / `4.28 kB` gzip; `EnterpriseHubWorkspace` `14.63 kB` / `4.30 kB` gzip). Live E2E passed **`ZENNO_8_0_E2E_ALL_GATES_PASSED`**: `46` local requests, `0` external requests, `0` console/JS/500 errors, mobile `390x844` zero horizontal overflow (`scrollW=390 === innerW=390`), Win32 server memory `254.42 MiB` working set (`254.42 MiB` peak), and sustained 120-frame 3D performance across Small (`10` nodes: `59.9 FPS`, `p95=16.8 ms`, `max=266.6 ms`), Medium (`25` nodes: `59.9 FPS`, `p95=16.8 ms`, `max=16.8 ms`), and Large (`45` nodes: `59.9 FPS`, `p95=16.8 ms`, `max=33.3 ms`) scenes.

## ZENNO 7.0.0 Agentic Engineering Intelligence Release · 6 December 2026

Windows 11 x64 (`CPython 3.14.7`, `Node v24.20.0`, `npm 11.19.0`) passed **`python -m unittest discover -s tests -v`: 176 tests in 25.496s (OK)** with zero failures, errors, or skips, including all 20 Agent Acceptance requirements in `tests/test_zenno_nexus_agents.py` and `ZENNO 7.0.0` metadata parity:

- **Agentic Orchestration & Independent Parity (`tests/test_zenno_nexus_agents.py`)**: Verified deterministic `ZENNO Architect`, `Scientist`, `Optimizer`, `Predictor`, `Auditor` (independent `bess.simulation.simulate` check confirming `0.0 kWh` parity diff and rejecting tampered residuals), `Researcher` (`FTS5`), `Analyst`, and `Report` collaboration; refusal of unsupported objectives (`Model incompatibility`); halt on missing site datasets (`Missing data`); mandatory approval gating (`awaiting_approval` / `403` on unapproved `nl-to-world/apply`); cycle/incompatible-port rejection in Workflow Builder; cancellation; isolated `project_memory` with secret stripping; prompt-injection defense; optional Local LLM disabled/localhost-only guard; `BASIC` `403` enforcement; and automatic pre-migration SQLite backup.
- **Production Build & Chrome E2E (`zenno_v7_e2e.py`)**: `tsc -b && vite build` succeeded in `1.33s` (`NexusAgentsWorkspace` `20.54 kB` / `5.79 kB` gzip). Live E2E passed **`ZENNO_7_0_E2E_PASSED`**: `36` local requests, `0` external requests, `0` console/JS/500 errors, verifying `CopilotDrawer`, multi-agent orchestration trace, and `@xyflow/react` Visual Workflow Builder execution.

## ZENNO 6.0.0 Spatial Engineering & Smart Grid Intelligence Release · 6 December 2026

Windows 11 x64 (`CPython 3.14.7`, `Node v24.20.0`, `npm 11.19.0`) passed **`python -m unittest discover -s tests -v`: 174 tests in 31.165s (OK)** with zero failures, errors, or skips across all prior suites, updated `tests/test_zenno_math_and_coldstart.py` (`6.0.0` version, `"spatial"` & `"future_lab"` edition parity), and 4 new `tests/test_zenno_spatial.py` suites:

- **AC/DC/OPF Power Flow & Smart Grid Physics (`tests/test_zenno_spatial.py`)**: Verified full polar AC Newton-Raphson convergence (`< 1e-8 pu` mismatch, `total_loss_kw = 0.263 kW`, `min_v_pu = 0.99462 pu`, `max_branch_loading_pct = 51.72%`), explicit lossless DC linear approx voltage/loss delta disclosure, HiGHS LP DC OPF feasibility, rejection of decorative connections (`road`/`green_space`/`building_decor`), isolated-bus detection, EV Smart/V2G peak shaving (`35.32%`), VPP Grid-Connected & Islanded dispatch, iterative AC Hosting Capacity sweep, N-1 contingency stress suite, and Shared Physics Verification (`3/3 Passed`).
- **Persistence, Cloning, Future Lab & Multi-Format Reports**: Verified SQLite `spatial_worlds` CRUD + A/B cloning, reload restoration, strict edition gating (`BASIC` -> `ULTRA PRO MAX`), unified `ZENNO Future Lab` execution across `3.0` + `4.0` + `5.0` + `6.0`, **11-sheet XLSX** (Sheet 11 `Spatial Grid & Physics`), and **PPTX** Spatial Grid slide.
- **Production Build & Live Chrome E2E (`zenno_v6_e2e.py`)**: Passed `tsc -b && vite build` in `1.50s` (`SpatialWorldWorkspace` chunk `51.76 kB` / `13.66 kB` gzip; `FutureLabWorkspace` `8.24 kB` / `2.78 kB` gzip; lazy `spatial-3d-vendor` `933.31 kB`; `network-flow-vendor` `250.51 kB`) with zero external CDNs. Live E2E passed **`ZENNO_6_0_E2E_ALL_GATES_PASSED`**: `total_local_network_requests: 47`, `external_requests: []`, `console_errors: []`, `js_exceptions: []`, `http_500s: []`, `fps_sample: 62.8 FPS` (`25` frames in `0.398s`), `Visual 3D Scale` invariance check (`rated_kw` preserved at `120`), 2D fallback toggle, mobile `390x844` zero overflow (`scrollW=390 === innerW=390`), and Win32 server memory `WorkingSet=249.89 MiB`, `PeakWorkingSet=251.09 MiB`.

## ZENNO 5.0.0 Predictive Intelligence & Spatial Experience Release · 6 December 2026

Windows 11 x64 (`CPython 3.14.7`, `Node v24.20.0`, `npm 11.19.0`) passed **`python -m unittest discover -s tests -v`: 170 tests in 42.945s (OK)** with zero failures, errors, or skips across all prior tests, updated `tests/test_zenno_math_and_coldstart.py` (`5.0.0` version, `"predictive"` edition parity), and 4 new `tests/test_zenno_predictive.py` scientific & API governance suites:

- **Predictive Intelligence Verification (`tests/test_zenno_predictive.py`)**: Verified causal walk-forward evaluation comparing `Persistence`, `Seasonal Naive`, `Statistical Trend`, `Ridge`, `Random Forest`, and `Gradient Boosting`, empirical 90%/80% Conformal prediction intervals & history guards (rejecting `168h` horizon on `<72h` history), deterministic `AI Trust Engine` regime-shift diagnostics, ECM-residual + thermal CUSUM + `IsolationForest` battery anomaly detection (distinct from physical faults), counterfactual scenarios, and closed-loop Prediction-to-Decision HiGHS replay exposing Accuracy-Decision Paradoxes.
- **Model Governance, Edition Gating & Exports**: Verified `BASIC` (`403` counterfactual/forecast), `PRO` (`counterfactual` allowed, `forecast` `403`), `ULTRA PRO` (`forecast`/`anomaly`/`decision`/`retrain` allowed, model promotion `403`), `ULTRA PRO MAX` (`user_confirmed=true` & anti-regression promotion guard), `XLSX` Sheet 10 (`Predictive Intel`), and `PPTX` Predictive slide.
- **Frontend Build & Live Chromium E2E (`zenno_v5_e2e.py`)**: Passed `tsc -b && vite build` bundling `@fontsource/space-grotesk`, `@fontsource/manrope`, and `@fontsource/jetbrains-mono` offline, and **`ZENNO_5_0_E2E_ALL_GATES_PASSED`** (`total_local_network_requests: 36`, `external_requests: []`, `console_errors: []`, `js_exceptions: []`, `http_500s: []`).

## ZENNO 4.0.0 Battery Digital Twin Release · 5 December 2026

Windows 11 x64 (`Windows-11-10.0.26300-SP0`, `CPython 3.14.7`, `Node v24.20.0`, `npm 11.19.0`) passed **`python -m unittest discover -s tests -v`: 166 tests in 38.519s (OK)** (`UNITTEST_EXIT=0`, wrapper `40,913.1 ms`, `PEAK_WORKING_SET_MIB=148.51` via Win32 `kernel32.K32GetProcessMemoryInfo`) with zero failures, errors, or skips across all prior tests, updated `tests/test_zenno_math_and_coldstart.py` (`4.0.0` version/edition parity), and 4 new `tests/test_zenno_digital_twin.py` suites:

- **Electro-Thermal ECM Physics & Conservation (`tests/test_zenno_digital_twin.py`)**: Verified exact `1RC` step-response analytical agreement (`|V_rc1 - I*R1*(1 - exp(-dt/tau1))| < 1e-12`), `0.0 kJ` lumped thermal energy conservation balance residual (`Q_gen = Delta_Stored + Q_rejected`), and strictly causal `CC`/`EKF`/`UKF` invariant checks (`dt <= 0` rejection, future-tail mutation yields `0.0` delta on earlier steps, Joseph/sigma-point covariance PSD clamping, EKF & UKF RMSE recovery against biased Coulomb Counting).
- **Bounded Parameter Identification & Local Data Honesty**: Verified Trust-Region `scipy.optimize.least_squares` parameter recovery over `[R0, R1, tau1]` on synthetic noisy HPPC telemetry (`< 6 mV` holdout RMSE), strict flat-current identifiability rejection (`ValueError`), zero dynamic `(t, V, I, T)` local experimental waveform claim in `/api/digital-twin/validation-status`, and coupled aging proxy scaling (`stress_factor > 1.0` at elevated temperature/C-rate).
- **Edition Gating, V-I-T Intake & Exports**: Verified `BASIC`/`PRO` (`403`), `ULTRA PRO` (`simulate`/`soc-estimate` allowed, `identify`/`aging` `403`), `ULTRA PRO MAX` full access, untrusted `battery_telemetry_vit` upload & `battery_telemetry_vit` / `battery_model_params` templates, `XLSX` Sheet 9 (`Digital Twin`), and `PPTX` Digital Twin slide.
- **Frontend Build (`tsc -b && vite build`) & Live Chromium E2E (`zenno_v4_e2e.py`)**: Exited `0` in `2.91s` (`DigitalTwinWorkspace` chunk `31.52 kB` / `7.87 kB` gzip; entry bundle `54.50 kB`). Live E2E passed **`ZENNO_4_0_E2E_ALL_GATES_PASSED`** (`total_local_network_requests: 33`, `external_requests: []`, `console_errors: []`, `js_exceptions: []`, `http_500s: []`, `desktop_dims: [1425, 1440]`, `mobile_dims: [412, 412]`), with visual screenshot inspection of the live `1RC` SVG schematic, causal SOC chart, parameter ID residual fit, and validation audit tab.

## ZENNO 3.0.0 Energy Planning Intelligence Release · 5 December 2026

Windows 11 x64 (`CPython 3.14.7`, `Node v24.20.0`, `npm 11.19.0`) passed **`python -m unittest discover -s tests -v`: 162 tests in 81.369s (OK)** (`UNITTEST_EXIT=0`, wrapper `87,601.7 ms`, `PEAK_WORKING_SET_MIB=154.20` via Win32 `psapi.GetProcessMemoryInfo`) with zero failures, errors, or skips across all prior tests and 5 new `tests/test_zenno_planning.py` scientific & API suites:

- **Scientific Unit Verification (`tests/test_zenno_planning.py`)**: Verified hand-calculated 3-tier sizing (nominal vs SOH-available vs SOC-usable + reserve), zero-battery & infeasible grid-limit diagnostics, exact discrete cash-flow `NPV` / root-guarded `IRR` / payback / `LCOS` parity, anti-double-counting rejection, strict sub-24h window rejection, natural Solar-only beating Solar+expensive-battery (`-₹81,542.09` marginal battery NPV in synthetic Normal fixture), pairwise exhaustive verification of 4-objective Pareto frontier non-dominance, and descending sensitivity Tornado sorting.
- **Edition Gating, Templates & Planning Deliverables**: Verified `BASIC` (`sizing` allowed, `configs` `403`), `PRO` (`configs` allowed, `pareto` `403`), `ULTRA PRO MAX` (`pareto`, `sensitivity`, CPU budget `400` guard), `planning_site_profile` & `economic_assumptions` template downloads, XLSX Sheet 8 `Energy Planning`, and PPTX Energy Planning slides.
- **Frontend Build (`vite build`) & Live Chromium E2E (`zenno_v3_e2e.py`)**: TypeScript + Vite production build exited `0` in `2.93s` (`EnergyPlanningWorkspace` chunk `26.36 kB` / `6.22 kB` gzip; entry bundle `53.64 kB`). Live E2E passed **`ZENNO_3_0_E2E_ALL_GATES_PASSED`** (`total_local_network_requests: 31`, `external_requests: []`, `console_errors: []`, `js_exceptions: []`, `http_500s: []`, `desktop_dims: [1440, 1440]`, `mobile_dims: [412, 412]`).

## ZENNO 2.0.0 Final Release, Cinematic Experience & QA · 5 December 2026

Windows 11 x64 (`CPython 3.14.7`, `Node v24.20.0`, `npm 11.19.0`) passed **`python -m unittest discover -s tests -v`: 157 tests in 66.679s (OK)** (`UNITTEST_EXIT=0`, wrapper `71,937.8 ms`) with zero failures, errors, or skips after all code-splitting, auth-message, sub-tab CSS, traversal hardening, and launcher updates. Standalone `zenno.api.create_app()` FastAPI process measured `PeakWorkingSetSize = 117.02 MiB` via Win32 `psapi.GetProcessMemoryInfo`.

- **TypeScript & Code-Split Production Build (`cd frontend; npx tsc --noEmit; npm run build`)**: Exited `0` in `3.80s`; split entry bundle `dist/assets/index-cA3TNqHq.js` down to **`52.75 kB` (`15.52 kB` gzip)** alongside lazy `plotly-engine` (`4,636.90 kB`), `motion-vendor`, `react-vendor`, and 9 workspace chunks, with offline SVG favicon (`/favicon.svg`) and procedural stereo PCM WAV (`/audio/zenno-intro-20s.wav`, `1,764,044` bytes).
- **Windows PowerShell 5.1 Launcher Acceptance (`launch_zenno.ps1`)**: Verified foreign port-conflict abort (`CONFLICT_EXIT: 1`, unrelated listener preserved) and healthy running ZENNO reuse (`REUSE_EXIT: 0`, `ZENNO 2.0.0` health handshake via `[System.Net.HttpWebRequest]`).
- **Chrome DevTools End-to-End Acceptance Suite (`zenno_v2_release_e2e.py`)**: Passed **`ZENNO_2_0_E2E_ALL_GATES_PASSED`** (`initial_load_ms: 255.8`, `intro_audio_duration_s: 20`, `total_local_network_requests: 44`, `external_requests: []`, `console_errors: []`, `js_exceptions: []`, `http_500s: []`, `desktop_dims: [1440, 1440]`, `mobile_dims: [412, 412]`, `xlsx_sheets: 7`, `pptx_slides: 10`, `online_smtp_test_otp_verified: true`), with visual inspection of desktop/mobile/dark screenshots confirming crisp tab rendering and Question 6 constraint explanation.
- **Path Traversal & Bundle Security (`tests/test_zenno_math_and_coldstart.py`)**: Verified `/assets/../../zenno/api.py` and `/assets/%2e%2e/%2e%2e/zenno/api.py` both return `404` without escaping `dist_root`, alongside `/api/version == 2.0.0` and `"settings"` in every edition.

## ZENNO 1.0.1 UI/UX refinement pass · 4 December 2026

Windows 11 x64 (CPython 3.14.7, Node v24.20.0, npm 11.19.0) passed **`python -m unittest discover -s tests -v`: 157 tests in 27.384s (OK)** with zero failures, errors, or skips after rebuilding the refined React/TypeScript frontend.

- **TypeScript & Vite production build**: `cd frontend; npx tsc --noEmit; npm run build` exited `0` (`dist/index.html` `0.46 kB`, `dist/assets/index-cM4kH53l.css` `51.33 kB`, `dist/assets/index-B-KzDNhU.js` `5,206.49 kB` in `1.66s`).
- **Updated Chrome DevTools E2E acceptance suite**: Passed (`E2E_ALL_GATES_PASSED`, `total_local_network_requests: 22`, `external_requests: []`, `console_errors: []`, `js_exceptions: []`, `http_500s: []`, `desktop_dims: [1440, 1440]`, `mobile_dims: [412, 412]`, `xlsx_sheets: 7`, `pptx_slides: 10`), verifying:
  - Redesigned octagonal `ZENNO 1.0` SVG logo, grouped sidebar navigation with live dataset count badge (`1 DS` / `2 DS`), magnetic four-edition pill switcher, dark-mode SVG flow diagram, and smart empty states.
  - Collapsed raw JSON in `TechnicalOutputPanel` across Intelligence, Agent Architecture, and Results Center (`Summary`, `Technical Output`, `Limitations`, `Audit Trail`) with Copy/Download JSON actions.
  - Live `http://127.0.0.1:8000` check serving updated `index-B-KzDNhU.js` with zero console errors, zero JS exceptions, and zero HTTP `>=400` responses.

## ZENNO platform transformation (1.0.0) · 4 December 2026

Windows 11 x64 with CPython 3.14.7 and Node v24.20.0 (npm 11.19.0) passed **`python -m unittest discover -s tests -v`: 157 tests in 65.047s (OK)** with zero failures, zero errors, and zero skips (process wrapper elapsed `69.487s`, Win32 kernel `PeakWorkingSetSize = 332.76 MiB`).

- **Dependency compatibility**: `python -m pip check` passed (`No broken requirements found.`), confirming `fastapi==0.141.1`, `uvicorn==0.52.4`, `pydantic==2.13.5`, `SQLAlchemy==2.0.52`, `openpyxl==3.1.5`, `python-docx==1.2.0`, `python-pptx==1.0.2`, `reportlab==4.4.10`, `pillow==11.3.0`, and `streamlit==1.63.0` coexist without conflicts.
- **Isolated cold-start & import checks**: `python -I` (with repository root explicitly inserted on `sys.path`) verified `zenno.api.app` (`ZENNO API 1.0.0`), `bess.capabilities.DEMO_WORKSPACES`, and `bess.studio.decode_studio`.
- **ZENNO backend integration & security suite** (`tests/test_zenno_backend.py`, `tests/test_zenno_math_and_coldstart.py` — 8 tests):
  - Verified user-isolated SQLite project persistence across sessions, HMAC-SHA256 signed cookies/bearer tokens, expired token `401` rejection, clean logout revocation, `503` gating when SMTP is unconfigured, and mocked SMTP OTP verification.
  - Verified untrusted CSV/XLSX/JSON/measurement uploads reject macro workbooks (`.xlsm`) and formula injection, parse `openpyxl` read-only data safely, convert `measurement_record` logs to `site_energy`, and require explicit confirmation on parsed tariff sheets.
  - Verified server-side four-edition gating (`403` on locked routes/formats), real-data simulation matching `bess.simulation.simulate` (`atol`), dispatch (`S1`, `S2`, `S3`), degradation, Monte Carlo uncertainty, adaptive MPC, robust `S4`, ML health/hybrid, scientific validation, read-only agent approval audit, and reopenable exports (`CSV`, `JSON`, `HTML`, `PDF`, 7-sheet `XLSX`, `DOCX`, 10-slide `PPTX`, and sanitized AI research exports).
- **Frontend production build**: `cd frontend; npm run build` succeeded (`dist/index.html` 0.46 kB, `dist/assets/index-inS1sR-d.css` 39.39 kB, `dist/assets/index-CG5BDcmo.js` 5,165.53 kB, zero external CDNs).
- **Live server & Win32 memory check**: `python -m zenno --port 8593` served `/api/health`, `/api/version`, `/api/editions` (`BASIC`, `PRO`, `ULTRA PRO`, `ULTRA PRO MAX`), and SPA HTML in `11.091s`–`11.766s` with `PeakWorkingSetSize = 119.19 MiB` and clean shutdown.
- **Full Chrome DevTools headless E2E acceptance test**: Executed live interactive 33-step verification (`E2E_ALL_GATES_PASSED`) with zero console errors, zero JS exceptions, zero HTTP 500s, zero external network requests (`total_local_network_requests: 19`, `external_requests: []`), desktop (`1440px`) and mobile (`412px`) horizontal-overflow checks (`0` overflow), real data uploads including UConn `.csv.gz` (`Ridge 0.1231 pp` MAE), 7-sheet `XLSX` & 10-slide `PPTX` downloads verified with `openpyxl`/`python-pptx`, SQLite persistence verified across server restart, and visual inspection across Light & Dark modes.

## BESS Intelligence interface · 4 December 2026

Windows CPython 3.14.7 passed **149 tests in 54.319 seconds** with zero failures, errors or skips. The new workflow checks cover a blank project, manual data, deterministic replay, signed AC flow, infeasibility, independent edition gating, and report availability. The startup test imports the app and capability registry in an isolated Python process before rendering a workspace.

Fresh loopback Chromium checks accepted manual input and a separate CSV upload, configured a battery, and displayed an AC-ledger residual of zero in the two-interval fixture. All five editions retained the same project and simulation, Basic removed the Pro Max-only lab report, and the downloaded standalone HTML contained the settlement and engineering results. Browser recordings used local copies of the approved decorative artwork. The illustration uses the engineering sign convention, with negative AC battery power flowing into storage. At 412 px the layout showed no horizontal document overflow and the sidebar opened. No external browser requests or application exceptions occurred in the checked workflows.

## V5 startup verification · 4 December 2026

The `v5.0.0` source correctly defines and imports `DEMO_WORKSPACES`. Preloading the V4 capability module and then loading the V5 entry point reproduced the exact ImportError. A fresh Python process resolved both modules from the V5 checkout. The previously reported browser session was unavailable for inspection, so its exact module origin could not be confirmed.

Added a cold-start regression that checks import origins and renders the workstation in a separate isolated Python process. The full Windows CPython 3.14.7 suite passed **145 tests in 45.699 s**, with zero failures, errors or skips. After restarting the loopback Streamlit process, a fresh Chrome session verified the selected scenario and destination for every edition's guided demo, then rendered the workstation and chart without exceptions.

## Milestone 15 · 4 December 2026

Final Windows 11 and CPython 3.14.7 verification passed **144 tests in 43.131 s** with zero failures, errors or skips. Elapsed process time was 44.707 s and peak sampled Windows process working set was **229.26 MiB**. The earlier full preflight found two degradation screen tests invoking the retired workspace radio. Migrating both to the categorized controls preserved their original SOC, throughput and validation checks. Streamlit emitted the inherited `general.email` configuration warning.

The workstation tests covered all five editions, all 18 workspace routes, three user modes, INR and partial-tariff report scope, deterministic Studio replay, uploaded study JSON validation and CSV/JSON/standalone HTML. The original test coverage for energy conservation, grid constraints, terminal SOC, information leakage and feasible financial comparisons remains in the suite.

Local hosted-mode Chrome verification exercised the workstation, Studio, robust study, measured UConn upload and hybrid analysis with network retrieval disabled. It observed 167 local resources and zero external requests. The viewport and document both measured 412 px in the mobile check. Printable HTML was exported to a three-page A4 PDF in Chrome and all pages were rendered and inspected. Public hosting, TLS and identity-provider integration remain deployment-site work.

The V5 rerun of all three joint-risk studies took 21.842 s. The standalone joint scenario report replayed in 10.741 s and matched the saved JSON byte for byte by SHA-256 (`87d5e8b2838a43c44e39587c095b132b0c3fd89f6f4f04d922728c6655e40c28`). This is deterministic study evidence, including its reported failed operating cases.

## Milestone 14 · 4 December 2026

The targeted UI, export, engineering and uncertainty regression ran **58 tests in 11.097 s** with no failures or skips after adapting navigation events to the categorized controls. Five additions cover all edition demos, Studio outputs, invalid uploads, deterministic replay and shared conditions in the joint risk experiment.

Three held-out configurations with 100 draws and three stresses each completed in **8.449 s**. Both policies missed the 90% feasibility target under the partial MSEDCL tariff in the new seed study. See [Scientific audit](SCIENTIFIC_AUDIT.md) for outcomes and paired costs.

## Milestone 13 · 4 December 2026

The audit reran exported trees for v1.0.0, v2.0.0, v3.0.0 and v4.0.0 with 70, 92, 111 and 130 tests respectively. All passed without failures or skips. The current code plus audit suite passed **134 tests in 15.756 s**, also with zero failures or skips. Four additions cover independent INR and timezone settlement, loopback/hosted config values, checksum gating and reproducible INR holdout comparisons.

Six held-out INR studies completed in **48.587 s**, with **99.35 MiB peak process working set** for that process on Windows. The full primary INR report reproduced byte for byte from its embedded configuration. Two data workflows had separate output measurements. UConn ingestion and ML evaluation used 5.931 s and 202.89 MiB peak, and the independently measured hybrid run took 8.178 s. These are observations on the existing environment rather than hardware guarantees.

The headless browser exercised Version History, INR robust comparison, the 7,053,887-byte UConn upload and hybrid view using hosted configuration on loopback with online retrieval disabled. It observed **165 local resource URLs** and no external page requests. At a 412 px mobile viewport the page scroll width was 412 px. The initial automation click raced the file transfer. Waiting for the upload before triggering evaluation completed the workflow.

The independent TUM comparison reported 0.7774 pp MAE across 17 published condition points, versus 1.5868 pp for anchored persistence. It was evaluated separately from the UConn cell forecast and site energy tests. See [Scientific audit](SCIENTIFIC_AUDIT.md) for equations, failures and numerical results.

## Milestone 12 · 4 December 2026

The release checkpoint passed **130 tests** in 21.724 s with zero failures or skips. An existing USD UI regression now explicitly selects the original USD tariff. A new INR test exercises report export and wear settlement. Other additions verify local session isolation, the version selector, hybrid physical bounds and consent-gated access. Existing Streamlit warnings about a host email setting did not affect the checks.

Measured hybrid evaluation used the same 11 held-out cells and 454 causal forecast pairs, took 8.178 s in the recorded run, and returned 0.1238 pp MAE. The direct Ridge model remained validation-selected at 0.1231 pp test MAE.

A 100-draw synthetic INR hypothesis comparison took 15.929 s. Raising cycle fade from 0.00004 to 0.001 per EFC increased paired cost by ₹646.80 for S3, ₹635.82 for S3-A, and ₹695.46 for S4 across 99 common priced cases each. The corresponding changes in incremental modeled wear were +₹403.69, +₹428.17 and +₹519.60. The screened mean-cost candidate remained the same under both hypotheses. These amounts reflect the configured study window and do not come from cell-model predictions.

## Milestone 11 · 4 December 2026

The starting commit passed 120 tests. The first sprint checkpoint passed 124 tests in 27.241 s with no failures or skips. The measured UConn derivative benchmark ran in 5.931 s with 202.89 MiB peak process working set on Windows CPython 3.14.7 and scikit-learn 1.9.0. Ridge was validation-selected, with 0.1231 pp cell-balanced test MAE across 11 independent test cells and 454 causal forecast pairs. Metadata, baselines, empirical coverage and limitations are recorded in [Dataset card](DATASET_CARD.md) and [Model card](MODEL_CARD.md).

## Milestone 10 · 4 December 2026

Windows 11 x64, CPython 3.14.7, existing SciPy 1.18.1 / HiGHS, Streamlit 1.63.0 and Plotly 7.0.0. The baseline at `d59d6c5` passed all 111 tests. Final `python -m unittest discover -s tests -v` passed **120 tests in 9.731 s** with zero failures, errors or skips. The offline AppTest blocks external socket calls and checks the comparison metric and frontier chart against the report. Headless Chrome loaded all 157 observed resources locally. Streamlit continues to log the inherited host `general.email` setting warning.

### Independent checks

- In a lossless 10 kWh system with 10 kWh of second-hour demand, two opposing price cases give costs $5 − $0.40x and $1 + $0.40x for shifting x kWh. Minimax shifts 5 kWh and settles both cases at $3. For a three-point version with two copies of the first price case, λ=0.25 and α=0.50, shifting 10 kWh gives costs $1, $1, $5, mean $7/3, CVaR $11/3 and objective $8/3. Increasing λ to 0.75 returns the 5 kWh schedule.
- In a separate two-hour fixture with an initially full 10 kWh battery, high-price load of 8 kWh and $0.40/kWh arbitrage spread, the unrestricted optimum shifts 8 kWh and costs $0.80. A 5 kWh reserve reduces shifting to 5 kWh and adds $1.20. A 2 kW import margin alone reduces shifting to 6 kWh and adds $0.80. Separate charge and discharge headroom restrictions limit shifting to 4 or 3 kWh as calculated by hand.
- A solar fixture exports the physically available 3 kWh over two capped intervals at $0.10/kWh, reaches zero imports, and settles at −$0.30. A scenario with 30 kW load and only 5 kW grid plus 10 kW battery support gives no certified design. A simulated solver timeout also yields no priced plan.

### Held-out studies

Run `python -m examples.robust_benchmark --suite`. Each configuration uses 100 held-out draws at seed 810, a separate 40-draw screening pilot, and three individually reported deterministic stress cases. Shared reference limits are 75 kW import and zero export over four hourly intervals with matched terminal SOC. USD reference has 0 held-out draws that are exact design members. The zero-error run has 100, with the same inputs as the nominal feasibility check. The S4 optimizer never receives the held-out or pilot paths. Replay from the final JSON generated identical bytes.

| Study | S3-A feasible | S4 feasible | Paired prices | S4 minus S3-A mean cost |
| --- | ---: | ---: | ---: | ---: |
| USD reference | 100 | 100 | 100 | −$0.912 |
| Zero error | 100 | 100 | 100 | $0.000 |
| −20% solar and +10% load bias | 92 | 97 | 92 | −$1.455 |
| 60% SOH | 99 | 99 | 99 | +$0.399 |
| High cycle wear | 100 | 100 | 100 | −$0.791 |
| MSEDCL partial | 65 | 82 | 60 | +INR 58.388 |
| 15 kWh reserve, 5 kW each battery direction, 30 kW grid headroom | 100 | Design infeasible | 0 | Unavailable |
| Same guards, 40 kW grid headroom | 100 | Design infeasible | 0 | Unavailable |

USD reference S4 minimized a design worst cost of $82.191. Held-out mean/CVaR80 were $71.905/$89.985 for S4 and $72.818/$91.405 for S3-A. The S4-minus-S3-A cost difference had CVaR80 +$1.902 and mean incremental wear difference +$0.009. Both policies had zero expected unserved load. Their average regret versus the feasible oracle was $2.246 and $3.158. The actionable frontier used 36 common priced draws, including the site reference cases. Hindsight was shown separately as a benchmark. The pilot nominated the mean-cost design, which passed the independent screens.

In the partial MSEDCL run S4 gained 22 S3-A failures and lost five S3-A successes. The mean–CVaR variant likewise served 82 draws and had a +INR 14.264 mean difference versus S3-A on 60 common priced draws. Adding 3.75 kW of grid headroom to minimax served 86 draws instead of 82, with a −INR 12.536 mean cost change and +INR 3.513 incremental wear on those 82 paired draws. None passed the 90% default empirical target. S4's expected unserved demand was 1.292 kWh per draw. S3-A had usable full-window shortfall records for 70 draws, so its all-draw expected value was unavailable.

Neither reference USD policy served the solar outage or combined stress. S3-A served the USD load surge, whereas S4 failed. For MSEDCL, S4 served the solar outage and S3-A did not. S4 missed 29.125 kWh of demand in the load surge that S3-A served. In the guarded studies, relaxing only the grid margin restored a feasible design in the tested variants. The finite-set uncertainty budget and constraints can leave no common fixed schedule.

Measured eight-variant runtime was **28.188 s** summed across per-study timers, with **89.19 MiB peak process working set**. The reference took **4.145 s** in that run. Machine-specific timing is kept outside the deterministic JSON.

## Milestone 09 · 4 December 2026

Windows 11 x64, CPython 3.14.7, existing SciPy 1.18.1 / HiGHS, NumPy 2.5.2 and Streamlit 1.63.0. Before implementation, 102 tests passed at `c5d8d9e`. Final `python -m unittest discover -s tests -v` passed **111 tests in 15.726 s**, with zero failures, errors or skips. The new tests cover the information clock, decision invariance to unreleased actuals, repeated state propagation, terminal reachability, optimizer fallback, paired risk, seeded JSON replay and offline UI traces. The browser ran the adaptive workspace with all 157 observed URLs local. Streamlit still logs the inherited unrecognized `general.email` host setting during tests.

Independent fixture A has 10 kWh ideal storage, initial and terminal energy zero, 10 kW power, zero first-hour load and 10 kWh second-hour load. Charging 10 kWh at $0.10 and discharging it against $0.50 load costs $1 and moves through stored energy 0 → 10 → 0 kWh. Fixture B has loads 10, 0 and 8 kW, flat $0.20/kWh energy and $1/kW demand. The first interval sets a 10 kW peak, so later cycling cannot reduce demand cost. The optimizer held zero power and the settlement was $13.60 with zero incremental wear. Both analytical checks matched the replay.

Protocol: `python -m examples.adaptive_benchmark --suite`. Each row below uses 100 draws and retains the three deterministic stresses separately. Seed 810, Normal, 4 hourly intervals, 75 kW import, zero export, 40% initial and terminal SOC. Reference forecast error, prices and wear match Milestone 08. Positive paired savings means the adaptive strategy cost less. The reduced-SOH case has 60% available capacity relative to nominal. The high-wear case uses 0.001 fade fraction per EFC at USD 200/kWh. The INR case uses the partial MSEDCL HT I(A) tariff at PF 0.95 with INR 18,000/kWh hypothetical replacement.

| Experiment | Frozen S3 feasible | S3-A feasible | Common priced pairs | Mean paired savings | Recovery | Newly failed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| USD reference, hourly revision | 100 | 100 | 100 | −$0.459 | — | 0 |
| USD revision every 2 intervals | 100 | 100 | 100 | −$0.334 | — | 0 |
| USD revision every 4 intervals | 100 | 100 | 100 | −$0.040 | — | 0 |
| Zero forecast error | 100 | 100 | 100 | $0.000 | — | 0 |
| −20% solar and +10% load bias | 92 | 92 | 92 | +$0.036 | 0/8 | 0 |
| 60% SOH | 99 | 99 | 99 | +$0.224 | 0/1 | 0 |
| High wear | 100 | 100 | 100 | −$0.338 | — | 0 |
| MSEDCL partial | 50 | 65 | 49 | −INR 1.901 | 16/50 | 1 |

In the USD reference, conditional means for S1, S2, frozen S3, S3-A, installed idle, no battery and hindsight S3 were $100.20, $72.36, $72.36, $72.82, $90.23, $90.23 and $69.66. Their feasibility counts were 38, 100, 100, 100, 61, 61 and 100. Both S3 policies matched terminal SOC in 100 draws and had 0/61 negative-benefit cases against installed idle. Their mean hindsight regret was $2.70 frozen and $3.16 adaptive. The 95% VaR/CVaR for **adaptive minus frozen** cost was $3.45/$4.45. Expected unserved load was 0 kWh for either S3 and 2.78 kWh for installed idle and no battery. The INR adaptive-minus-frozen VaR/CVaR was INR 18.24/21.74, with zero infeasible hindsight draws in the Monte Carlo batch.

In draw MC 073, the 12:00 UTC revised load was 47.24 kW and realized load was 57.62 kW. After discharging 38.18 kW in the preceding hour, the adaptive schedule had only 0.31 kW left for the final hour at the matched terminal state. Frozen S3 discharged 10.00 kW in that last interval. The adaptive peak reached 57.31 kW versus 47.62 kW frozen and the adaptive operating cost was $5.37 higher. A lagged ratio update can misread a transient as persistent. In the four-interval refresh case, the optimizer still re-solves each interval with measured stored energy and the realized peak, even when the load and solar forecast remains unchanged.

In the reference stresses, S3-A recovered the load surge at $120.232 with no unserved energy, versus the frozen 5 kWh unmet load. In the solar outage S3-A stopped on 15 kWh unmet charge. In the combined stress it stopped on 35 kWh unmet charge and hindsight reported infeasibility. The frozen combined ledger projects an additional 15 kWh of unmet load at a later interval. This later failure has no corresponding executed adaptive interval and the quantities should not be treated as directly comparable.

The isolated eight-variant benchmark used **84.72 MiB peak process working set** and about **66.3 s** of reported study time. Its reference variant took **9.841 s**. The 305 additional rolling solves in that run had **17.0 ms median and 31.2 ms p95** latency. A separate saved-configuration replay produced the same SHA-256 as the final reference report. Timings are excluded from the deterministic JSON.

## Milestone 08 · 4 December 2026

Windows 11 x64, CPython 3.14.7, existing SciPy 1.18.1, NumPy 2.5.2, Streamlit 1.63.0 and Plotly 7.0.0. Baseline `9593d82` passed 92 tests before changes. The full suite passed **102 tests** in 13.948 s, with zero skips or failures. The new AppTest blocks socket connections and compares the UI chart payload with paired backend data. The headless browser ran the lab with all observed resources served locally. The Streamlit host still logs an existing `general.email` configuration warning during test startup.

The primary benchmark used Normal, four one-hour intervals, 75 kW import, zero export, seed 810, 100 independent draws, then three deterministic stresses. Load σ 15%, solar σ 25%, bias 0, ρ 0.65, aging σ 30%, temperature σ 3 °C and fixed USD prices. The run took 3.151 s in the initial check; the measured replay took 6.097 s with an 82.33 MiB peak process working set. Saved configuration replay reproduced the final JSON byte for byte.

| Policy | Feasible / 100 | Mean cost (USD) | Median | SD | p95 | Worst | Negative benefit / idle pairs | Mean regret |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Forecast S1 | 38 | 100.20 | 100.73 | 8.00 | 112.56 | 113.48 | 36 / 36 | 40.64 |
| Forecast S2 | 100 | 72.36 | 73.00 | 13.55 | 92.54 | 107.18 | 0 / 61 | 2.70 |
| Forecast S3 | 100 | 72.36 | 73.00 | 13.55 | 92.54 | 107.18 | 0 / 61 | 2.70 |
| Installed idle | 61 | 90.23 | 91.67 | 10.45 | 105.67 | 108.46 | 0 / 61 | 27.84 |
| No battery | 61 | 90.23 | 91.67 | 10.45 | 105.67 | 108.46 | — | — |
| Hindsight S1 | 100 | 108.31 | 111.05 | 8.65 | 117.74 | 119.30 | 61 / 61 | 38.65 |
| Hindsight S2 | 100 | 69.66 | 71.00 | 12.90 | 89.73 | 101.96 | 0 / 61 | 0.00115 |
| Hindsight S3 | 100 | 69.66 | 71.00 | 12.90 | 89.73 | 101.96 | 0 / 61 | 0.00 |

Conditional means on different feasible sets should be compared through paired differences, not by subtracting the table means. S2/S3 paired loss VaR/CVaR at 95% was −$18.20/−$14.16. S1 loss VaR/CVaR was +$19.23/+$21.06. The load MAE/RMSE was 5.79/7.72 kW and solar 2.97/6.19 kW. Temperature MAE/RMSE was 2.59/3.31 °C. The four rates are fixed, so price error was zero. In the solar outage, forecast S2/S3 had 15 kWh of unsupplied charge. In the load surge those plans left 5 kWh of load unmet. Oracle S3 remained feasible in both. In the combined stress it had no feasible schedule; forecast S2/S3 had 15 kWh unmet load and 35 kWh unsupplied charge.

Under the partial MSEDCL import schedule at PF 0.95 and a hypothetical INR 18,000/kWh replacement basis, the same draw configuration produced 38/50/50 feasible forecast S1/S2/S3 replays, versus 100/100 for each hindsight strategy. S2/S3 had 6 negative-benefit outcomes in 50 valid idle pairs.

Hand checks: 8 kWh imported at PF 0.8 from 16:30–17:30 IST in December gives 10 kVAh. Half is charged at INR 7.14/kVAh and half at INR 10.938/kVAh, totaling **INR 90.39**. A 1 kWh interval at unity PF in April solar hours costs **INR 7.984**. For the losses [1,2,3,4] at 62.5% confidence, VaR is 3 and CVaR is (4 + ½×3)/1.5 = 3.6667. The tests independently verify these results and use the pre-existing analytical dispatch checks.

## Day 07 · verified 4 December 2026

Before implementation, all 82 previous tests passed at `d85a3ef`. After integration, `python -m unittest discover -s tests -v` passed **92 tests** in 5.566 s with zero skips, errors or failures on the Windows host. Ten Day 07 tests cover the matched baseline, terminal energy, locked directions, grid caps, conservation, billing, wear, input rejection, failed solver status, repeated export, forced-idle counterfactual and actual Streamlit controls and chart data. An AppTest blocked outgoing socket connections. Headless Chrome loaded the local laboratory, executed the comparison and rendered three charts with 150 observed resource URLs, all local. Streamlit also logged a host configuration warning for an unrecognized general.email setting.

Independent checks used two one-hour intervals, 10 kWh of ideal storage initially empty, a 10 kW limit and 10 kWh of load in the second hour. With buy rates $0.10/$0.50 and zero demand rate, shifting 10 kWh lowers the $5 bill to $1, yields one EFC and incurs $0.089132 modeled wear at $200/kWh. With a flat $0.20 price and $3/kW demand rate, importing 5 kW in each hour minimizes the peak. Energy costs $2 and peak demand costs $15, giving $17 versus $32 without storage. Both optimized strategies matched these independent values.

Observed four-hour benchmark bills in USD (hourly resolution). The final column is S3 net benefit in USD after estimated wear.

| Synthetic experiment | No battery | S1 | S2 | S3 | S3 net |
|---|---:|---:|---:|---:|---:|
| Flat tariff | 14.60 | 15.21 | 14.28 | 14.28 | 0.09 |
| High peak tariff | 97.60 | 115.33 | 67.56 | 67.56 | 29.45 |
| High solar | 97.20 | 96.93 | 62.28 | 62.28 | 34.30 |
| Zero export | 98.00 | 97.33 | 62.68 | 62.68 | 34.70 |
| Limited import | Infeasible | 82.40 | 62.68 | 62.68 | Withheld |
| High wear | 97.60 | 115.33 | 67.56 | 79.78 | −4.73 |
| Reduced SOH | 98.00 | 93.55 | 76.78 | 76.78 | 20.65 |
| No economic benefit | 20.00 | 20.93 | 20.00 | 20.00 | −0.16 |
| Infeasible conditions | Infeasible | Infeasible | Infeasible | Infeasible | Withheld |

Quarter-hour high-solar S2 settlement also gave $62.28. All enabled-battery built-in site presets ran at both available cadences using their original battery and grid settings and the default demonstration tariff. The preset named Infeasible discharge identifies a failed *prescribed* schedule. Scheduling a new battery trajectory for the same site is feasible.

## Day 06

Run date 4 December 2026 (Asia/Calcutta). Windows 11 x64 and CPython 3.14.7 with the existing Streamlit 1.63.0 and Plotly 7.0.0 UI packages. The starting commit was `e37c3f5`. No packages were installed and Windows security settings stayed in place.

| Check | Observed result |
| --- | --- |
| Host `python -m unittest discover -s tests -v` | 82 passed, including all 70 prior tests, with 0 failures, errors or skips |
| Same suite in zero-package environment | 75 passed and seven UI-dependent tests skipped, with 0 failures or errors |
| `python -m examples.degradation_projection` | Identical synthetic projection on the host and zero-package environment |
| BLAST-Lite compatibility | Distribution absent. Import raised `ModuleNotFoundError`. CPython 3.14.7 does not satisfy 1.1.3's declared `>=3.9,<=3.13` requirement. No published-model projection was run. |
| Tag and energy regression evidence | All earlier test files and the battery, grid, simulation and metric ledgers are unchanged from Day 05. The Basic tag still resolves to `e37c3f5`. |

Independent fixtures check idle aging at reduced initial SOH, zero coefficients, incremental cycling with asymmetric efficiency, elapsed-time and SOC weighting, calendar temperature sensitivity, the optional cost proxy, monotonic repeated fade, cadence equivalence, invalid data, and open or infeasible profile handling. Streamlit AppTest compares the actual displayed metric and Plotly series to the backend and checks that unsupported temperatures and the unavailable LFP option return no projection. Analytical cross-cadence and energy-residual assertions use an absolute tolerance of `1e-12` for the small fixtures.

| 30 repetitions of the synthetic day at 25 °C | Actual result |
| --- | ---: |
| Battery-side throughput | 540.00 kWh |
| Equivalent full cycles | 2.700 |
| Calendar fade | 0.169007 percentage points |
| Incremental cycle fade | 0.010800 percentage points |
| Estimated capacity loss | 0.179807 kWh |
| Initial → projected SOH | 80.000000% → 79.820193% |
| Cost proxy at USD 200/kWh | USD 35.96 |
| Original replay conversion loss | 2.80 kWh |
| Original replay site residual | −4.53 × 10⁻¹⁴ kWh |

The results are arithmetic checks using hypothetical coefficients and synthetic duty. No cell or pack measurements were used.

## Day 05

Run date 4 December 2026 (Asia/Calcutta). Windows 11 x64 build 26300 and CPython 3.14.7. Started at `dfce640`. Installed Streamlit 1.63.0 and Plotly 7.0.0 passed a compatibility probe that rendered a chart with outbound socket connections blocked. No packages were installed and Windows security settings were left in place.

| Run | Command or probe | Observed result |
| --- | --- | --- |
| Host suite | `python -m unittest discover -s tests -v` | 70 passed (58 prior, 12 new), 0 failures, 0 errors, 0 skips, 8.306 s |
| Isolated standard-library suite | `<venv-python> -m unittest discover -s tests -v` | 65 passed, five Streamlit/Plotly tests skipped, 0 failures, 0 errors, 0.097 s |
| Loopback health | `python -m streamlit run app.py --server.port 8502` then HTTP GET to `/_stcore/health` on 127.0.0.1 | Uvicorn bound to loopback. Health returned HTTP 200 and `ok`. |
| Browser rendering | Headless Chrome at 1440 × 1080 and a 412 px mobile viewport | Overview metrics and interactive chart rendered. No page-level horizontal overflow at 412 px. All 125 observed page resource URLs were local. |
| Offline and repeatability tests | Block outgoing Python socket connections inside backend/export and Streamlit AppTest cases | Simulations, CSV/HTML exports and infeasible comparison output completed. Paired CSV and HTML bytes matched across repeated identical runs. |
| Industrial scenario replay | Application adapter over eight cases at each of two cadences | 16 paired comparisons. The original tests independently verify the expected imports, exports, curtailment, peak and conservation values. |

### Engineering audit

- Battery power is positive on discharge at the battery's AC terminals. Utility import and export are separate, nonnegative magnitudes at the site boundary. Charts convert interval kWh to average kW and plot export below zero for display. UI percentages are converted to fractions before the engine runs.
- SOC uses available energy at the configured SOH. Normalized battery power rates and EFC use nominal capacity. The single-step balance, site residual, numerical tolerances and matched-cycle efficiency rules are unchanged. The figures and exports reuse the existing ledgers and report actual residuals.
- The comparison layer requires both cases to be feasible. An error from the battery schedule clears the active run. An unresolved grid condition yields a flagged diagnostic ledger, suppresses benefit deltas in both exports and on screen, and retains requested SOC for diagnosis.

The default UI showed a scheduled peak of 60 kW and zero curtailed PV for the synthetic day. The corresponding engineering ledger imports 892.8 kWh, compared with 900.0 kWh in the matched unrestricted baseline. Conversion loss is 2.8 kWh and the scheduled horizon residual is `-4.53e-14` kWh. In Zero export at 15 minutes, the UI showed 50 kWh of curtailment and its SOC series matched all 17 backend states. For Infeasible discharge, four intervals showed a combined 10 kWh of unallocated surplus and no benefit cards were presented.

The release verification uses artificial profiles and analytical expectations. It does not establish accuracy on a physical asset. The host's pre-existing Streamlit configuration emitted an obsolete `general.email` warning and did not prevent the tested runs.

## Day 04

Run date 4 December 2026 (Asia/Calcutta). Windows 11 x64 build 26300 and CPython 3.14.7. Started at `dc9c08f`. No packages were installed and Windows security settings were left in place.

| Run | Command from repository root | Observed result |
| --- | --- | --- |
| Host unit suite | `python -m unittest discover -s tests -v` | 58 passed (44 existing, 14 new), 0 failures, 0 errors, 0 skips, 0.049 s |
| Isolated unit suite | `<venv-python> -m unittest discover -s tests -v` | 58 passed, 0 failures, 0 errors, 0 skips, 0.052 s, zero third-party distributions |
| Synthetic comparison | `python -m examples.industrial_scenarios --minutes 60` and `--minutes 15` | Both exited 0. Scenario energy totals and peak kW agreed at displayed precision. |

New tests use independent arithmetic for both caps, exact zero export, flow direction, curtailment, load priority, infeasible charging and blocked discharge, rejected limit values, AC and internal rates, and all paired comparisons. The cases check balance within `1e-12` kWh and repeat deterministically. The worst absolute reported horizon residual across example runs was `7.11e-15` kWh.

### Synthetic comparisons

Each cell with two numbers shows baseline → scheduled. Import, export and curtailment are kWh. Peak is interval-average utility import in kW. Both cadences use the same four hourly power blocks, so subdivision changes the violation count but does not change the energy reported.

| Scenario | Import | Export | Curtailed PV | Peak | Unresolved energy |
| --- | ---: | ---: | ---: | ---: | --- |
| Normal | 150 → 145.6 | 10 → 0 | 0 → 0 | 70 → 55.6 | None |
| Excess solar, 20 kW export cap | 150 → 135.6 | 20 → 20 | 50 → 30 | 70 → 55.6 | None |
| Zero export | 150 → 135.6 | 0 → 0 | 70 → 50 | 70 → 55.6 | None |
| Limited import, 60 kW | 140 → 135.6 | 0 → 0 | 70 → 50 | 60 → 55.6 | Baseline unserved load 10 kWh |
| Peak demand | 150 → 128.4 | 0 → 0 | 70 → 40 | 70 → 50 | None |
| Reduced SOH, 60% | 150 → 135.6 | 0 → 0 | 70 → 50 | 70 → 55.6 | None. Scheduled peak SOC 80%. |
| Battery unavailable | 150 → 150 | 0 → 0 | 70 → 70 | 70 → 70 | None |
| Infeasible discharge | 150 → 150 | 0 → 0 | 70 → 110 | 70 → 70 | Scheduled unallocated surplus 10 kWh |

Zero-export renewable utilization increased from 41.7% to 58.3% with the battery schedule. Each of the two unresolved cases flagged one hourly interval or four 15-minute intervals. A balanced diagnostic ledger does not make those intervals feasible. All values are simulated from synthetic inputs. No experimental measurements were used.

## Day 03

Run date 4 December 2026 (Asia/Calcutta). Windows 11 x64 build 26300 and CPython 3.14.7. Started at `0aea041`. The isolated environment contained zero installed third-party distributions. No security settings changed and no packages were installed.

| Run | Command from repository root | Observed result |
| --- | --- | --- |
| Host unit suite | `python -m unittest discover -s tests -v` | 44 passed (29 existing, 15 new), 0 failures, 0 errors, 0 skips, 0.027 s |
| Isolated unit suite | `<venv-python> -m unittest discover -s tests -v` | 44 passed (29 existing, 15 new), 0 failures, 0 errors, 0 skips, 0.028 s |
| Isolated performance example | `<venv-python> -m examples.battery_performance` | Exit 0. Hourly and 15-minute results agreed at displayed precision. |

New tests check hand-calculated hourly and 15-minute examples, one-way and bidirectional unmatched operation, idle and sub-resolution transfers, reduced SOH, different nominal capacities, preserved internal transfers near numerical boundaries, continuity at UTC midnight, invalid parameters, and repeated-run reproducibility. The initial suite run exposed an assertion that used exact equality for a rounded floating-point rate. The final assertion uses the same `1e-12` absolute tolerance as the other analytical comparisons.

| Observed synthetic-day metric | Hourly | 15-minute |
| --- | ---: | ---: |
| AC charge / discharge / throughput (kWh) | 10 / 7.2 / 17.2 | 10 / 7.2 / 17.2 |
| Battery-side charge / discharge / throughput (kWh) | 9 / 9 / 18 | 9 / 9 / 18 |
| SOC minimum / maximum | 50% / 61.25% | 50% / 61.25% |
| Maximum DoD / SOC swing | 50% / 11.25 percentage points | 50% / 11.25 percentage points |
| Peak charge / discharge energy rates (h⁻¹) | 0.100 / 0.072 | 0.100 / 0.072 |
| Active hours / coverage | 2 / 24 | 2 / 24 |
| Equivalent full cycles | 0.090 | 0.090 |
| Matched round-trip efficiency | 72% | 72% |
| Utility peak demand (kW) | 60 | 60 |
| Conversion loss (kWh) | 2.8 | 2.8 |
| Site energy residual (kWh) | −4.53 × 10⁻¹⁴ | −4.53 × 10⁻¹⁴ |

These are synthetic arithmetic checks. No measured asset data was used.

## Day 02

Run date 4 December 2026 (Asia/Calcutta). Windows 11 x64 build 26300 and CPython 3.14.7. Started from `536d093`. The isolated environment contained zero installed third-party distributions.

| Run | Command from repository root | Observed result |
| --- | --- | --- |
| Host unit suite | `python -m unittest discover -s tests` | 29 passed (12 existing, 17 new), 0 failures, 0 errors, 0 skips, 0.024 s |
| Isolated unit suite | `<venv-python> -m unittest discover -s tests` | 29 passed (12 existing, 17 new), 0 failures, 0 errors, 0 skips, 0.029 s |
| Day 01 example | `python -m examples.basic_cycle` | Exit 0, same energy and SOC results as Day 01 |
| Day 02 example and dataset export | `<venv-python> -m examples.synthetic_day --csv data/processed/day02_synthetic_24h.csv` | Exit 0, 24 synthetic input rows, matching SHA-256 across host and isolated exports |

New tests check interval and horizon energy balances within `1e-12` kWh for analytical fixtures. They cover a baseline with imports and exports in different intervals, nonzero storage changes in both directions, grid charging and solar charging, directional power and SOC limits, 15-minute and 30-minute intervals, invalid timestamps and fields, numeric overflow, and reproducible 24-hour inputs and CSV bytes. The original battery source and tests were retained.

### Observed synthetic case

| Scenario | Load (kWh) | Solar (kWh) | Grid import (kWh) | Grid export (kWh) | Battery loss (kWh) | Storage change (kWh) | Residual (kWh) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| No battery | 1,320 | 480 | 900.0 | 60 | 0 | 0 | 0 |
| With battery schedule | 1,320 | 480 | 892.8 | 50 | 2.8 | 0 | −4.53 × 10⁻¹⁴ |

SOC starts at 50%, peaks at 61.25% (displayed as 61.3%), and ends at 50%. The battery history contains 25 timestamped samples. The inputs are synthetic and the reported values are computed. The generated CSV stays out of Git and can be reproduced with the command above. Observed SHA-256 is `4fca439737ccf499f734e8f3c005ba1a6d866b068855ba04ced8ba3d2efa15a4`.

### Optional dependency runtime checks

Each installed package was probed twice in a fresh child process using the host Python. Each attempt had a 45-second timeout. No packages were installed and Windows Application Control settings were left in place.

| Package | Version | Probe and observed result |
| --- | --- | --- |
| NumPy | 2.5.2 | Vector dot product returned 11. Both runs exited 0. |
| SciPy | 1.18.1 | In-memory MAT round trip returned the input and a one-variable HiGHS linear program returned the expected optimum 2.0. Both runs exited 0. |
| pandas | 3.0.5 | A two-value series summed to 3. Both runs exited 0. |
| scikit-learn | 1.9.0 | Import and version lookup succeeded. Both runs exited 0. |
| `highspy`, PyBaMM, BLAST-Lite | Absent | Runtime unverified on this host. |

The Day 01 Application Control failure did not recur in these probes. The checks establish compatibility for the operations exercised on this host. The simulator has no optional dependency path.

## Day 01

Run date: 4 December 2026 (Asia/Calcutta). Host: Windows 11 x64, build 26300. Interpreter: CPython 3.14.7. The isolated run used a `venv --without-pip` environment and confirmed zero installed third-party distributions.

| Run | Command from repository root | Observed result |
| --- | --- | --- |
| Host unit suite | `python -m unittest discover -s tests -v` | 12 passed, 0 failures, 0 errors, 0 skips, 0.001 s |
| Isolated unit suite | `<venv-python> -m unittest discover -s tests -v` | 12 passed, 0 failures, 0 errors, 0 skips, 0.002 s |
| Isolated example | `<venv-python> -m examples.basic_cycle` | Exit code 0 and output below |

The suite checks fractional timesteps, charge and discharge losses, idle behaviour, SOC at different SOH values, inclusive bounds, power limits, infeasibility, roundoff, invalid inputs, overflow and both ideal and lossy cycles. Conservation is checked for individual steps and for a closed cycle. Tests use absolute energy tolerance of 10⁻¹² kWh for these small analytical fixtures.

| Example step | Stored energy (kWh) | SOC | Import (kWh) | Export (kWh) | Loss (kWh) | Residual (kWh) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Charge | 58.00 | 72.5% | 20.00 | 0.00 | 2.00 | 0.00e+00 |
| Idle | 58.00 | 72.5% | 0.00 | 0.00 | 0.00 | 0.00e+00 |
| Discharge | 40.00 | 50.0% | 0.00 | 14.40 | 3.60 | 0.00e+00 |

The example starts and finishes at 40.00 kWh with 80.00 kWh available capacity. Total modeled loss is 5.60 kWh and round-trip efficiency is 72%. All values come from synthetic inputs. The runs verify implementation against the equations and do not establish accuracy on a physical asset.
