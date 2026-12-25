# ZENNOFAB V10 Research Edition — Verified Screenshot Index

All screenshots in `docs/screenshots/` were captured directly from a running ZENNOFAB V10 instance (`CPython 3.14.7` FastAPI backend + `Vite` production `frontend/dist` build) inside headless Google Chrome via Chrome DevTools Protocol (CDP) at `1920x1080` desktop viewport against an isolated temporary SQLite database and a clearly labeled synthetic microgrid project (**`ZENNOFAB Synthetic Microgrid 100kWh`**, signed in under a local `"Synthetic Research Engineer"` profile — zero personal emails, API keys, or private user datasets captured).

Primary presentation uses the **Day Theme** (`#F8FAF9`, `01`–`28`, `30`), with `29-dark-theme.png` capturing the **Dark Engineering Canvas** (`#071D25`).

## Capture Telemetry Summary
- **Resolution / Viewport:** `1920x1080` desktop (`deviceScaleFactor = 1`), zero horizontal overflow across all captured views.
- **Browser Console Errors / HTTP 500s:** `0` console errors and `0` HTTP `>= 500` responses during screenshot capture (`screenshot_manifest.json` & `screenshot_manifest_21_30.json`).
- **Observed Minor UI Exception Note:** Clicking `Debug Trace` inside `Timeline & Math Debugger` (`CompletenessPanels.tsx:310`) populated the debugger card (`22-mathematical-debugger.png`), but logged one non-fatal `TypeError: (n.verification_checks || []).filter is not a function` when `verification_checks` returned a dictionary object; tracked for follow-up hardening without modifying frozen source build (`9a58884`) during publication.
- **Unverified / Unavailable Endpoint Disclosed:** `POST /api/projects/{id}/uncertainty` checks capability key `"forecast_uncertainty"` whereas `zenno/editions.py` defines `"uncertainty_lab"` (`HTTP 403` even in `ULTRA PRO MAX`); Adaptive S3-A (`POST /adaptive`), Robust S4 (`POST /robust`), and Decision Assurance Monte Carlo (`POST /assurance/evaluate`) all execute cleanly (`HTTP 200`).

---

## Inventory (`30 / 30` Captured Screens)

| No. | Screen / Module | Path | Synthetic Run / Verification Reference | Status |
|---|---|---|---|---|
| 01 | Welcome & Brand Identity (`7.5s` Intro) | [01-welcome.png](screenshots/01-welcome.png) | `CinematicIntro` Beat 1 (`ZennofabLogo` ribbon SVG); V10 Chrome CDP (`run_v10_audit_browser.py`) | Captured & Visually Inspected |
| 02 | Passwordless Email & Local Workstation Gate | [02-login.png](screenshots/02-login.png) | `LoginScreen.tsx`; `tests/test_zennofab_v10_research.py` (`ZENNO_PUBLIC_MODE=1` gate verified) | Captured & Verified |
| 03 | Home Command Center Dashboard | [03-dashboard.png](screenshots/03-dashboard.png) | `ZENNOFAB Synthetic Microgrid 100kWh` (`ULTRA PRO MAX`, 1 dataset, 13 hydrated runs) | Captured & Visually Inspected |
| 04 | Project Portfolio & Lifecycle Config | [04-projects.png](screenshots/04-projects.png) | `ProjectsWorkspace.tsx`; isolated `user_id` project persistence (`POST /api/projects`) | Captured & Verified |
| 05 | Intelligent Data Center (Battery & Grid Specs) | [05-data-center.png](screenshots/05-data-center.png) | `100 kWh`, `25/25 kW`, `0.95/0.90` eff, `SOH 0.95`, `250/100 kW` grid (`PATCH /api/projects/{id}`) | Captured & Visually Inspected |
| 06 | Site Energy Upload, Validation & Taxonomy | [06-data-validation.png](screenshots/06-data-validation.png) | `synthetic_site_24h.csv` (`site_energy`, `24` rows, 4-state zero/missing taxonomy, 12 templates) | Captured & Visually Inspected |
| 07 | Mathematical Studio (KaTeX) | [07-mathematical-studio.png](screenshots/07-mathematical-studio.png) | `ModelStudioPanel.tsx` (`trust: false` local KaTeX rendering across AC, SOC, MILP, PowerFlow, Twin) | Captured & Verified |
| 08 | AC Energy Ledger Simulation | [08-energy-simulation.png](screenshots/08-energy-simulation.png) | `POST /simulate` (`200 OK`, balanced `-6.0/+5.13 kW` schedule, `Residual ~ 0 kWh`) | Captured & Visually Inspected |
| 09 | Battery Intelligence (S3-A Adaptive & Risk) | [09-battery-intelligence.png](screenshots/09-battery-intelligence.png) | `runAdaptive`: `12/12` feasible draws comparing `S1`, `S2`, `S3`, `S3-A Adaptive`, Idle, No-Battery, Oracle | Captured & Visually Inspected |
| 10 | Energy Planning (Sizing, Pareto & Tornado) | [10-energy-planning.png](screenshots/10-energy-planning.png) | `POST /planning/size`, `/planning/pareto`, `/planning/sensitivity` (`200 OK`) | Captured & Verified |
| 11 | Economic MILP Dispatch & Degradation | [11-optimization.png](screenshots/11-optimization.png) | `POST /dispatch` + `/degradation` (`200 OK`: `S1`, `S2 INR 800.63`, `S3 INR 801.50`, Peak `98.03 kW`) | Captured & Visually Inspected |
| 12 | Predictive Intelligence & AI Trust Studio | [12-predictive-intelligence.png](screenshots/12-predictive-intelligence.png) | `POST /predictive/forecast` (`200 OK`, walk-forward persistence & domain-trust notice) | Captured & Verified |
| 13 | Decision Assurance Engine & CVaR | [13-decision-assurance.png](screenshots/13-decision-assurance.png) | `POST /assurance/evaluate` (`200 OK`: `100.0%` feasibility, `95% Wilson CI [87.5%, 100.0%]`, `CVaR 26839.74 INR`, Spread `1028.08 INR`) | Captured & Visually Inspected |
| 14 | 4-Arm Research Experiment & V10 Fixtures | [14-model-comparison.png](screenshots/14-model-comparison.png) | `POST /assurance/experiment` + `GET /v10/benchmarks` (`13/13` analytical fixtures, `5/5` clean-room comparators) | Captured & Visually Inspected |
| 15 | Battery Pack Digital Twin (ECM & EKF/UKF) | [15-digital-twin.png](screenshots/15-digital-twin.png) | `POST /digital-twin/simulate` & `/soc-estimate` (`200 OK`: `Peak T 68.569 C`, PSD-stable EKF/UKF) | Captured & Verified |
| 16 | ZENNO World 3D & AC Power Flow | [16-spatial-world.png](screenshots/16-spatial-world.png) | Three.js WebGL scene + `POST /spatial/powerflow` (`Converged AC Newton-Raphson`, `Min V 0.98913 pu`) | Captured & Visually Inspected |
| 17 | Enterprise Command Center & Multi-Site | [17-enterprise.png](screenshots/17-enterprise.png) | `GET /enterprise/command-center` + UUID-bound `Synthetic Microgrid Block A` (`200 OK`) | Captured & Verified |
| 18 | AI Scientist & 8-Agent Command Center | [18-ai-scientist.png](screenshots/18-ai-scientist.png) | `POST /nexus/orchestrate` (`200 OK`: Architect through Report, `parity diff = 0.0 kWh`, `472.78 ms`) | Captured & Visually Inspected |
| 19 | Nexus Agents Workflow DAG Builder | [19-nexus-agents.png](screenshots/19-nexus-agents.png) | `@xyflow/react` 6-stage DAG executed (`POST /nexus/workflows/execute`: `Parity diff=0.0 kWh`) | Captured & Visually Inspected |
| 20 | Unified Sequential Future Lab | [20-future-lab.png](screenshots/20-future-lab.png) | `POST /future-lab/run` (`Planning -> Twin 41.914 C -> Predictive -> AC PowerFlow`, `3/3 Passed`) | Captured & Visually Inspected |
| 21 | Research Studio & IEEE/33-Bus Benchmarks | [21-research.png](screenshots/21-research.png) | `GET /benchmarks/power-systems` (`analytical_2bus 7.77e-16`, `wscc_case9 2.28e-13`, `ieee_33bus 2.25e-9 pu` vs SciPy) | Captured & Visually Inspected |
| 22 | Mathematical Conservation Debugger | [22-mathematical-debugger.png](screenshots/22-mathematical-debugger.png) | `GET /analyses/{id}/debug` (dimensional units, dataset `v1` ID, canonical SHA, solver trace) | Captured & Visually Inspected |
| 23 | Scientific Evidence Library & Academy | [23-evidence-library.png](screenshots/23-evidence-library.png) | `GET /v10/evidence-library` + `/v10/academy` (`13` cited papers with DOIs, `9` curriculum cards) | Captured & Verified |
| 24 | Reports Studio & Multi-Format Export | [24-reports.png](screenshots/24-reports.png) | `POST /reports` (`CSV/JSON/HTML/PDF/XLSX/DOCX` + offline `AI JSON / AI Markdown` pack) | Captured & Visually Inspected |
| 25 | Computational Job Manager | [25-job-manager.png](screenshots/25-job-manager.png) | `GET /jobs` (`5` completed jobs in SQLite ledger with record coverage and wall-clock ms) | Captured & Visually Inspected |
| 26 | Immutable Experiment Snapshot Timeline | [26-experiment-timeline.png](screenshots/26-experiment-timeline.png) | `GET /timeline` + `/snapshots/{id}/restore` (non-destructive config restore with immutable hashes) | Captured & Visually Inspected |
| 27 | Scientific Peer Review Workspace | [27-peer-review.png](screenshots/27-peer-review.png) | `POST /peer-reviews` (`Independent QA Reviewer (Synthetic)` annotation persisted in SQLite) | Captured & Visually Inspected |
| 28 | Four Engineering Editions & Readiness | [28-editions.png](screenshots/28-editions.png) | `GET /editions` + `/v10/readiness` (`Basic`, `Pro`, `Ultra Pro`, `Ultra Pro Max` without inflated `%`) | Captured & Visually Inspected |
| 29 | Dark Engineering Theme Canvas | [29-dark-theme.png](screenshots/29-dark-theme.png) | Dark mode (`#071D25`) verified on Mission Control Dashboard | Captured & Visually Inspected |
| 30 | Settings & Governance (Day Theme) | [30-settings.png](screenshots/30-settings.png) | `SettingsWorkspace.tsx`: Day/Dark/System themes, Guided/Expert toggle, Reduced Motion, Audio, SBOM | Captured & Verified |
