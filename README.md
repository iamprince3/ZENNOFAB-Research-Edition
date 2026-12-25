<div align="center">

<img src="docs/architecture/zennofab-logo.svg" alt="ZENNOFAB Logo" width="82" />

# ZENNOFAB

### **Intelligence Beyond Energy**

**Energy Engineering Decision Assurance & Simulation Platform — V10 Research Edition (`10.0.0`)**

*Design · Build · Simulate · Assure · Discover*

![Version](https://img.shields.io/badge/Version-10.0.0-0B6E52?style=flat-square)
![Status](https://img.shields.io/badge/Status-Academic%20Research%20Beta%20Candidate-D97706?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.14.7-3776AB?style=flat-square&logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-19.3-61DAFB?style=flat-square&logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.8-3178C6?style=flat-square&logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.141-009688?style=flat-square&logo=fastapi&logoColor=white)
![Optimization](https://img.shields.io/badge/Optimization-SciPy%20%2F%20HiGHS%20MILP-174D49?style=flat-square)

[Screenshot Index](docs/SCREENSHOT_INDEX.md) · [Mathematical Models](MATHEMATICAL_MODELS.md) · [Equations](EQUATIONS.md) · [Test Report](TEST_REPORT.md) · [Benchmark Report](BENCHMARK_REPORT.md) · [Model Limitations](MODEL_LIMITATIONS.md) · [Security Verification](SECURITY_VERIFICATION.md)

</div>

> **Research & Engineering Scope Notice:** ZENNOFAB (`v10.0.0`) is an **Academic Research Beta Candidate** intended for computational research, teaching laboratories, virtual power/BESS modeling, and reproducible decision-support experiments. It performs software-only simulations and **never** connects to physical BMS hardware, inverters, protection relays, or live utility SCADA controls. Project Owner: **Prince Kumar**.

---

## Explore the research workflow

![Documented engineering workflow](docs/showcase/workflow.svg)

[Engineering case study](docs/showcase/CASE_STUDY.md) · [Synthetic workflow screenshot gallery](docs/showcase/GALLERY.md)

![Synthetic microgrid energy simulation](docs/showcase/08-energy-simulation.png)

The display is a crop from the existing synthetic experiment evidence. It is not a fresh test run.

## 1. Product Overview

Conventional battery sizing tools often report optimistic cost savings from a single deterministic run, silently drop missing timestamps or fill gaps with zeros, clip infeasible schedules without warning, or conflate numerical solver convergence with real-world engineering reliability.

**ZENNOFAB** addresses this reliability gap by combining deterministic AC energy accounting, HiGHS mixed-integer linear optimization, equivalent-circuit battery digital twins, steady-state AC/DC/OPF nodal power flow, walk-forward conformal forecasting, and quantitative **Decision Assurance** into a unified, provenance-tracked platform.

### Core Research Direction & Workflow
- **What users can do:** Import multi-format operational or cell telemetry (`CSV`, `XLSX`, legacy `BIFF8 XLS`, `JSON`, `PDF`), validate timestamp cadence and 4-state value taxonomy (never silently turning missing observations into `0`), run physics-checked dispatch/sizing/twin/network engines, evaluate sensitivity and tail risk, inspect every equation in a KaTeX Studio or Mathematical Debugger, and export auditable multi-format research bundles.
- **Proposed Research Hypothesis (`bess.assurance` / `research/`):** *Data-quality-aware, multi-model uncertainty assessment can improve identification of unreliable BESS decisions compared with conventional single-model decision evaluation.* Implemented and evaluated via controlled 4-arm disturbance injection experiments (`Method_A` naive -> `Method_D` quality-gated + multi-model) rather than assumed true a priori.
- **Scientific Discipline:** Every numerical output preserves dataset UUID + SHA-256 lineage, explicit unit/denominator conventions, zero-tolerance or bounded conservation checks, and explicit non-certification boundaries. See [`KNOWN_LIMITATIONS.md`](KNOWN_LIMITATIONS.md) and [`MODEL_LIMITATIONS.md`](MODEL_LIMITATIONS.md).

---

## 2. Product Preview

Captured directly from the running application at `1920x1080` (**Day Theme**, `ULTRA PRO MAX` capability edition) on an isolated synthetic microgrid demonstration project (`0` console errors, `0` HTTP `500`s). See all **30** verified workspace screens in [`docs/SCREENSHOT_INDEX.md`](docs/SCREENSHOT_INDEX.md).

![ZENNOFAB Command Center Dashboard](docs/screenshots/03-dashboard.png)

---

## 3. Engineering Architecture

```mermaid
flowchart TD
    UI["React 19 + TypeScript Spatial UI<br/>(Day/Dark/System · Guided & Expert · KaTeX · Three.js)"]
    API["FastAPI REST Layer + Auth/RBAC<br/>(HMAC Cookies · UUID Scoping · Rate Limits)"]
    DI["Data Intelligence & Importer<br/>(CSV/XLSX/JSON/PDF · UTC · 4-State Quality Taxonomy)"]
    DB[("SQLite / SQLAlchemy ORM<br/>27-Entity Schema · Snapshots · Job Manager")]
    MATH["Mathematical Engines<br/>(bess.simulation · planning · dispatch · robust · degradation)"]
    DT["Physical Twins & Network<br/>(bess.digital_twin · powerflow · solar_wind · health)"]
    UQ["Uncertainty & Decision Assurance<br/>(Wilson 95% CI · Mean-CVaR · Regret · 4-Arm Experiment)"]
    VER["Scientific Verification & Debug<br/>(bess.verifier · completeness · Math Debugger · Failure Diagnosis)"]
    REP["Reports & Reproducibility Studio<br/>(CSV/JSON/HTML/PDF/DOCX/12-Sheet XLSX/16:9 PPTX)"]

    UI <-->|JSON / Multipart| API
    API --> DI
    DI --> DB
    API <--> DB
    API --> MATH
    API --> DT
    MATH --> UQ
    DT --> VER
    UQ --> VER
    VER --> DB
    VER --> REP
```

---

## 4. Verified Working Features

Only features backed by tested Python engines, automated regression tests, and live screenshot captures appear below. Features that are blocked by external infrastructure or unimplemented remain cleanly isolated in [Section 9 (Known Limitations)](#9-known-limitations--excluded-scopes).

### 4.1 Decision Assurance Engine (`bess.assurance`)
- **Purpose:** Quantify whether a recommended BESS dispatch/sizing decision remains physically feasible and economically robust under operating uncertainty and structural model differences, preventing brittle over-confident recommendations.
- **Required Inputs:** Registered `site_energy` dataset UUID, configured `BatterySpec`, grid interconnection caps, uncertainty draw count (`n_scenarios`), CVaR confidence (`alpha`), and optional synthetic disturbance mode.
- **Computational Method:** Monte Carlo uncertainty stress evaluation, finite-sample **Wilson score `95%` confidence intervals** on empirical feasibility, exact LP **Rockafellar–Uryasev Conditional Value-at-Risk (`CVaR`)**, paired perfect-foresight oracle regret (`C_method - C_oracle`), and cross-model spread across `S1`–`S4` formulations.
- **Actual Outputs:** Decision classification (`Accept for computational review` / `Reject` / `Inspect`), feasibility CI, mean cost & CVaR, regret spread, and inter-model cost/dispatch divergence metrics.
- **Verification Status:** Verified in `tests/test_zennofab_v10_research.py` (`test_milestone_decision_assurance_wilson_cvar_and_experiment`) and live Chrome execution (`13-decision-assurance.png`).

![Decision Assurance Engine](docs/screenshots/13-decision-assurance.png)

### 4.2 Controlled 4-Arm Research Experiment & Analytical Fixtures
- **Purpose:** Test the central research hypothesis under reproducible quality disturbances (`missing_intervals`, `timezone_shift`, `battery_derate`, `combined`) alongside automated analytical reference benchmarks.
- **Required Inputs:** Base `site_energy` dataset, battery spec, and selectable disturbance type; standalone `GET /api/v10/benchmarks` requires zero external data.
- **Computational Method:** Paired Arms `A` (naive single model) through `D` (quality-gated + multi-model spread + Wilson/CVaR gates) computing False Accept Rate (`FAR`), False Reject Rate (`FRR`), coverage, and mean regret; plus 13 analytical checks (`A`–`I`) and 5 independent clean-room SciPy reference comparators (`PyPSA`-, `PyBaMM`-, `MATPOWER`-, `SAM`-, and `QuESt`-equivalent mathematical benchmarks).
- **Actual Outputs:** Comparative Arm A–D decision audit table + `13/13` fixture & `5/5` comparator error tolerances.
- **Verification Status:** Verified via `189`-test suite (`0` failures) and live UI execution (`14-model-comparison.png`).

![Controlled 4-Arm Experiment & Benchmarks](docs/screenshots/14-model-comparison.png)

### 4.3 AC Site Energy Conservation Simulation (`bess.simulation`)
- **Purpose:** Simulate interval-by-interval AC bus power flows across load, solar PV, grid import/export, and battery charge/discharge without silent schedule clipping.
- **Required Inputs:** UTC-aligned `site_energy` dataset (`load_kw`, `solar_kw`, optional `battery_power_kw`), `BatterySpec` (with explicit `SOH` denominator), `GridLimits`, and explicit `allow_clipping` opt-in (`False` by default — infeasible schedules reject cleanly).
- **Computational Method:** Explicit interval duration calculation (`dt_hours = interval_seconds / 3600`), lossless AC bus balance checking (`SUM(|Residual_t| * dt_t)` rather than signed cancellations), and SOC transition `E_{t+1} = E_t + eta_ch * P_ch * dt - P_dis * dt / eta_dis`.
- **Actual Outputs:** Interval-by-interval ledger, interactive visual power flow schematic, Plotly trajectories, total kWh/INR settlement, and conservation residual (`~0 kWh`).
- **Verification Status:** Verified across Analytical Fixtures `A`–`C`, `35,040`-row annual `openpyxl` parity (`1.536e-10 kWh` residual), V9 defect regressions (`N01`/`N02`), and live UI (`08-energy-simulation.png`).

![AC Energy Ledger Simulation](docs/screenshots/08-energy-simulation.png)

### 4.4 Economic MILP Dispatch & Battery Degradation (`bess.dispatch`, `bess.degradation`)
- **Purpose:** Compare rule-based dispatch (`S1`), electricity cost-optimal HiGHS MILP (`S2`), and degradation-aware MILP (`S3`) alongside multi-year Q10 Arrhenius + Rainflow aging projections.
- **Required Inputs:** Validated `site_energy` profile, Custom INR or partial MSEDCL ToD tariff config, terminal SOC parity target (`50%` matched boundary), and Q10/Rainflow coefficients.
- **Computational Method:** HiGHS MILP solver (`scipy.optimize.milp`) over `<= 168` horizons (`96`-step disclosed rolling horizon for annual series) with binary mutually-exclusive charge/discharge enforcement (`z_t in {0, 1}`); paired D2 Rainflow depth cycling and D3 temperature-dependent calendar fade.
- **Actual Outputs:** Window settlement bill (INR), gross savings, modeled wear cost, net benefit, peak kW, EFC count, and SOC/power trajectory charts.
- **Verification Status:** Verified in `test_dispatch.py`, `test_degradation.py`, `test_zenno_v9_defects.py`, and live UI (`11-optimization.png`).

![Economic Dispatch Optimization](docs/screenshots/11-optimization.png)

### 4.5 Battery Intelligence, S3-A Causal MPC & Robust S4 (`bess.adaptive`, `bess.robust`, `bess.health`)
- **Purpose:** Stress-test frozen MILP policies against AR(1) load/solar/price shocks, run causal receding-horizon Model Predictive Control (`S3-A`), compute finite-scenario Minimax Robust schedules (`S4`), and evaluate separate cell-level Ah health models.
- **Required Inputs:** `site_energy` dataset, disturbance standard deviations (`solar_sigma`, `load_sigma`, `price_sigma`), reserve kWh, or cell capacity cycle CSV (`UConn`/`TUM`/`CityU`).
- **Computational Method:** AR(1) correlated shock sampling (`rho = 0.65`), rolling causal MPC re-optimization per step, epigraph Minimax LP/MILP (`S4`), and decoupled Ridge/RF/GBR regression on cell checkups (`0.1231` percentage point MAE on 11 held-out UConn LFP cells — strictly never substituted for pack kWh `SOH`).
- **Actual Outputs:** Policy feasibility ratios (`12/12`), Loss VaR `95%`, mean regret against hindsight oracle, and causal cell SOH diagnostics.
- **Verification Status:** Verified across `test_adaptive.py`, `test_robust.py`, `test_health.py`, and live UI (`09-battery-intelligence.png`).

![Battery Intelligence & Adaptive MPC](docs/screenshots/09-battery-intelligence.png)

### 4.6 Battery Digital Twin (`bess.digital_twin`) & Spatial 3D AC Power Flow (`bess.powerflow`, `bess.validation_lab`)
- **Purpose:** Model DC electro-thermal pack transients (`Rint`/`1RC`/`2RC` Equivalent Circuit + lumped thermal ODE) and spatial multi-bus distribution feeders (`Three.js` 3D canvas + interactive network editor).
- **Required Inputs:** Current/ambient pulse settings or uploaded `V-I-T` telemetry (`Digital Twin`); spatial component placement, impedances `r_pu`/`x_pu`, transformer tap ratios, and bus loads (`Spatial World`).
- **Computational Method:** Exact zero-order-hold RC polarization discretization (`v_rc[k+1]`), strictly causal `EKF` (Joseph covariance update) & `UKF` scaled sigma points (`>= 1e-12` PSD eigenvalue clamping), bounded Trust-Region Reflective parameter identification (`scipy.optimize.least_squares`), full polar AC Newton-Raphson power flow (`< 1e-9 pu` convergence verified against `scipy.optimize.root`), DC approx, HiGHS DC OPF, VPP/EV V2G, Hosting Capacity, and N-1 contingencies.
- **Actual Outputs:** Terminal voltage/SOC/temperature trajectories, EKF/UKF estimation RMSE, 3D topological health overlays, bus voltages (`pu`), line thermal loading (`%`), and active losses (`kW`).
- **Verification Status:** Verified in `test_zenno_digital_twin.py`, `test_zenno_spatial.py`, `test_zenno_enterprise_and_benchmarks.py` (`2-bus 7.77e-16 pu`, `WSCC 9-bus 2.28e-13 pu`, `IEEE 33-bus 2.25e-9 pu` vs SciPy), and live WebGL Chrome renders (`15-digital-twin.png`, `16-spatial-world.png`, `21-research.png`).

![ZENNO Spatial World 3D & AC Power Flow](docs/screenshots/16-spatial-world.png)

![IEEE & 33-Bus Power System Benchmarks](docs/screenshots/21-research.png)

### 4.7 Unified Future Lab, Nexus 8-Agent Orchestrator & Reproducibility Studio
- **Purpose:** Orchestrate deterministic multi-agent workflows (`Architect`, `Scientist`, `Optimizer`, `Predictor`, `Auditor`, `Researcher`, `Analyst`, `Report`) with SQLite FTS5 knowledge retrieval, immutable experiment snapshots, mathematical equation debugging, computational job tracking, scientific peer reviews, and multi-format exports.
- **Required Inputs:** Engineering objective text (with mandatory user approval gate before mutating state), registered site/grid inputs, and completed analysis records.
- **Computational Method:** Directed acyclic workflow execution (`@xyflow/react`), independent solver parity audit by `ZENNO Auditor` (able to reject tampered residuals), SHA-256 canonical spec hashing (`POST /analyses/{id}/reproduce`), and offline Python deliverable builders (`matplotlib`, `reportlab`, `python-docx`, `openpyxl`, `python-pptx`).
- **Actual Outputs:** Auditable multi-stage DAG traces, 4-stage cascaded Future Lab scorecard (`3/3 Passed`), Computational Job ledger, Math Debugger inspection, Peer Review logs, and `CSV`/`JSON`/`HTML`/`PDF`/`DOCX`/`12-sheet XLSX`/`16:9 PPTX` + AI Research bundles.
- **Verification Status:** Verified in `test_zenno_nexus_agents.py`, `test_zennofab_v10_research.py`, and live UI captures (`18-ai-scientist.png`, `19-nexus-agents.png`, `20-future-lab.png`, `22-mathematical-debugger.png`, `24-reports.png`, `25-job-manager.png`, `27-peer-review.png`).

![AI Scientist & 8-Agent Orchestrator](docs/screenshots/18-ai-scientist.png)

![Unified Sequential Future Lab](docs/screenshots/20-future-lab.png)

### 4.8 Intelligent Data Center, Predictive Trust, Enterprise Registry & Day/Dark UX
- **Purpose:** Provide universal dataset ingestion (eliminating Defect `B01` zero-filling via 4-state value taxonomy & UUID dataset/site binding eliminating Defect `S01`), walk-forward forecasting (`bess.predictive`), normalized multi-site fleet comparison (`zenno.enterprise`), KaTeX Model Studio, Evidence Library/Academy, and accessible Day/Dark/System workspace UX.
- **Verification Status:** Verified across `test_zenno_v9_defects.py`, `test_zenno_predictive.py`, `test_zenno_enterprise_and_benchmarks.py`, and captures (`01`–`07`, `10`, `12`, `17`, `23`, `28`–`30`).

| Data Validation & Taxonomy | Mathematical Debugger & Snapshots | Dark Engineering Theme |
|---|---|---|
| ![Data Validation](docs/screenshots/06-data-validation.png) | ![Math Debugger](docs/screenshots/22-mathematical-debugger.png) | ![Dark Theme](docs/screenshots/29-dark-theme.png) |

---

## 5. Four Engineering Editions

Derived directly from `EDITION_REGISTRY` in [`zenno/editions.py`](zenno/editions.py). Editions control interface progressive complexity and backend capability gates cleanly without subscription billing or payment features (`BASIC`, `PRO`, `ULTRA PRO`, `ULTRA PRO MAX` — with automatic lossless migration from legacy 5-tier labels `ADVANCED -> PRO`, `ULTRA -> ULTRA PRO`, `PRO MAX -> ULTRA PRO MAX`).

| Feature / Capability Area | `BASIC` | `PRO` | `ULTRA PRO` | `ULTRA PRO MAX` |
|---|---|---|---|---|
| **Sidebar Navigation Modules** | `6 / 13` | `9 / 13` | `12 / 13` | `13 / 13` |
| **Projects, Data Center & 4-State Quality Taxonomy** | Yes | Yes | Yes | Yes |
| **AC Site Ledger (`bess.simulation`) & Single-Step Battery** | Yes | Yes | Yes | Yes |
| **Analytical Battery Sizing & Utilization Metrics** | Yes | Yes | Yes | Yes |
| **INR & Custom Tariffs + HiGHS MILP Dispatch (`S1`/`S2`/`S3`)** | — | Yes | Yes | Yes |
| **Lifecycle DCF Economics (NPV, Brent IRR, LCOS)** | — | Yes | Yes | Yes |
| **Rainflow D2 & Arrhenius D3 Degradation (`bess.degradation`)** | — | Yes | Yes | Yes |
| **Dataset-Grounded Copilot & 11-Node Workflow Builder** | — | Yes | Yes | Yes |
| **Enterprise Multi-Site Command Center & Scope 2 Proxy** | — | Asset Registry | Yes | Yes |
| **Causal Walk-Forward Forecasting & Conformal Intervals** | — | Counterfactuals | Yes | Yes |
| **Adaptive S3-A MPC, Robust S4 MILP & Cell Capacity ML** | — | — | Yes | Yes |
| **Decision Assurance (Wilson CI, CVaR & Multi-Model Audit)** | — | — | Yes | Yes |
| **Electro-Thermal Twin (`Rint`/`1RC`/`2RC`, `EKF`/`UKF`)** | — | — | Yes | Yes |
| **3D Spatial World + AC/DC/OPF Nodal Power Flow** | — | — | Yes | Yes |
| **4-Arm Research Experiments & KaTeX Model Studio** | — | — | — | Yes |
| **Pareto/Tornado, ECM Parameter ID & IEEE/33-Bus Benchmarks** | — | — | — | Yes |
| **VPP, EV V2G, Hosting Capacity & N-1 Resilience** | — | — | — | Yes |
| **8-Agent Orchestrator, Unified Future Lab & Peer Review** | — | — | — | Yes |
| **Supported Report Exports** | `CSV, JSON, HTML, PDF` | `+ XLSX, DOCX` | `+ XLSX, DOCX` | `+ PPTX, AI_JSON, AI_MD` |

---

## 6. Mathematical Foundation

Full derivations, variable conventions, tolerances, and evidence scopes live in [`MATHEMATICAL_MODELS.md`](MATHEMATICAL_MODELS.md) and [`EQUATIONS.md`](EQUATIONS.md).

1. **AC Site Energy Conservation (`bess.simulation`):**
   $$\Delta E^{\text{res}}_t = \left(G^{\text{imp}}_t + \mathrm{PV}^{\text{used}}_t + W^{\text{used}}_t + P^{\text{dis}}_t - L^{\text{served}}_t - P^{\text{ch}}_t - G^{\text{exp}}_t\right), \quad E^{\text{abs}}_{\text{res}} = \sum_{t=0}^{T-1} |\Delta E^{\text{res}}_t| \Delta t_h$$
   Verified strictly via absolute magnitude summation so opposite-sign numerical errors cannot cancel.

2. **Battery Energy & SOC Dynamics (`bess.battery`):**
   $$E_{t+1} = E_t (1 - \sigma)^{\Delta t_h} + \eta_{\text{ch}} P^{\text{ch}}_t \Delta t_h - \frac{P^{\text{dis}}_t \Delta t_h}{\eta_{\text{dis}}}, \quad \mathrm{SOC}_t = \frac{E_t}{E_{\text{rated}} \cdot \mathrm{SOH}_t}, \quad \mathrm{SOC}_{\min} \le \mathrm{SOC}_t \le \mathrm{SOC}_{\max}$$

3. **Degradation & Equivalent Full Cycles (`bess.degradation`):**
   $$\mathrm{EFC} = \frac{\sum_t \left(\eta_{\text{ch}} P^{\text{ch}}_t \Delta t_h + \frac{P^{\text{dis}}_t \Delta t_h}{\eta_{\text{dis}}}\right)}{2 E_{\text{ref}}}, \quad \Delta \mathrm{SOH}_{\text{tot}} = \Delta \mathrm{SOH}_{\text{cal}}(t, T, \overline{\mathrm{SOC}}) + \Delta \mathrm{SOH}_{\text{cyc}}(\mathrm{DOD}_k, \text{Rainflow})$$

4. **Economic MILP Dispatch (`bess.dispatch`, `bess.robust`):**
   $$\min \sum_{t=0}^{T-1} \left( c^{\text{imp}}_t G^{\text{imp}}_t - c^{\text{exp}}_t G^{\text{exp}}_t + c^{\text{wear}} P^{\text{dis}}_t \right)\Delta t_h + c^{\text{dem}} P^{\text{peak}} \quad \text{s.t. } z_t \in \{0, 1\}, \; E_T = E_0$$
   And for finite-scenario robust dispatch (`S4`), epigraph minimax $\min z \;\text{s.t. } z \ge C_s \;\forall s$.

5. **Polar AC Nodal Power Flow (`bess.powerflow`, `bess.validation_lab`):**
   $$P_i = \sum_j |V_i||V_j|(G_{ij}\cos\theta_{ij} + B_{ij}\sin\theta_{ij}), \quad Q_i = \sum_j |V_i||V_j|(G_{ij}\sin\theta_{ij} - B_{ij}\cos\theta_{ij})$$
   Solved via damped Newton–Raphson to $\max(|\Delta P|, |\Delta Q|) < 10^{-9}\text{ pu}$ and cross-checked against `scipy.optimize.root(method="hybr")`.

6. **Walk-Forward Conformal Forecasting (`bess.predictive`):**
   $$\hat{y}_{t+h} \in \left[\hat{y}_{t+h} + q_{\alpha/2}(\mathcal{R}_{\text{cal}}), \; \hat{y}_{t+h} + q_{1-\alpha/2}(\mathcal{R}_{\text{cal}})\right]$$
   Where residuals $\mathcal{R}_{\text{cal}}$ and scaling are strictly fit on chronological prefix windows without future leakage.

7. **Scenario Feasibility & Wilson `95%` Confidence Interval (`bess.assurance`):**
   $$\hat{p}_{\text{feas}} = \frac{k}{n}, \quad \mathrm{CI}_{95\%} = \frac{\hat{p} + \frac{z^2}{2n} \pm z\sqrt{\frac{\hat{p}(1-\hat{p})}{n} + \frac{z^2}{4n^2}}}{1 + \frac{z^2}{n}} \quad (z = 1.96)$$

8. **Rockafellar–Uryasev Conditional Value-at-Risk (`CVaR`):**
   $$\mathrm{CVaR}_\alpha(C) = \min_{\zeta \in \mathbb{R}} \left\{ \zeta + \frac{1}{(1-\alpha) S} \sum_{s=1}^S \max(0, C_s - \zeta) \right\}$$

9. **Paired Perfect-Foresight Regret & Multi-Model Disagreement:**
   $$R_s = C_s^{\text{policy}} - C_s^{\text{oracle}}, \quad \Delta_{\text{spread}} = \max_{m \in \{S1..S4\}} C^{(m)} - \min_{m \in \{S1..S4\}} C^{(m)}$$

---

## 7. Research, Benchmarks & Testing Verification

ZENNOFAB maintains strict distinctions between verification tiers in [`BENCHMARK_REPORT.md`](BENCHMARK_REPORT.md), [`RESEARCH_REFERENCES.md`](RESEARCH_REFERENCES.md), [`RELEASE_EVIDENCE.json`](RELEASE_EVIDENCE.json), and [`TEST_REPORT.md`](TEST_REPORT.md):

| Verification Category | Latest Verified Result | Scope & Explicit Distinction |
|---|---|---|
| **Python Unit & Integration Suite** | **`189 / 189` Passed** (`59.110s`, `0` fail, `0` skip) | Covers physics, MILP, powerflow, twin, V9 defect regressions (`S01`–`L01`), 4-edition gating, `ZENNO_PUBLIC_MODE=1` auth checks, Jobs & Completeness (`python -m unittest discover -s tests -v`). |
| **V10 Parametric Stress Suite** | **`1,050 / 1,050` Passed** (`194.75 ms`) | Parameter-space formula & bound sweeps (`ZENNOFAB_V10_1000_PLUS_TESTS.csv`). *Does not replace full end-to-end UI workflows.* |
| **Analytical Reference Fixtures (`A`–`I`)** | **`13 / 13` Passed** (`<= 1e-9` error) | Exact closed-form analytical verifications in `bess.benchmarks_v10`. |
| **Clean-Room Reference Comparators** | **`5 / 5` Passed** | Independent SciPy/NumPy reference checks conceptually mirroring PyPSA, PyBaMM, MATPOWER, SAM, and QuESt formulations (`direct_external_library_executed = false` — external packages not installed per minimal-deps policy). |
| **IEEE / MATPOWER AC Power Flow Cross-Check** | **Converged (`< 2.3e-9 pu` vs SciPy)** | `analytical_2bus` (`7.77e-16 pu`), `wscc_case9` (`2.28e-13 pu`), `ieee_33bus` (`2.25e-9 pu`). |
| **Annual Stress Workbook (`35,040` rows)** | **Verified Parity** (`1.536e-10 kWh` residual) | Matched independent `openpyxl` sums across full-year `ZENNO_Engineering_Stress_Test.xlsx`; rolling-horizon MILP dispatch (`88.57 MiB` traced peak). |
| **Recorded Laboratory Data Benchmarks** | **0.1231 pp MAE** (Hybrid Ridge) | Evaluated on `11` held-out LFP cells (UConn-ISU dataset); explicitly kept decoupled from synthetic site profiles (`MODEL_LIMITATIONS.md`). |
| **Frontend Production Build** | **Exited `0`** (`3,255` modules, `1.98s`) | `npx tsc --noEmit && npm run build` with locally bundled fonts (`Space Grotesk`, `Manrope`, `JetBrains Mono`) and KaTeX. |
| **Headless Chrome CDP Verification** | **`0` Console Errors, `0` HTTP `500`s** | Verified across `run_v10_audit_browser.py` (`V10_AUDIT_BROWSER_ALL_PASSED`) and 30 `1920x1080` captures (`1` non-fatal `Debug Trace` `.filter` exception disclosed in `docs/SCREENSHOT_INDEX.md`). |

---

## 8. Installation & Launching

Tested baseline environment: **Windows 11 x64**, **CPython 3.14.7**, **Node v24.20.0**, **npm 11.19.0**.

### Step 1 — Clone & Create Python Virtual Environment
```powershell
git clone https://github.com/iamprince3/ZENNOFAB-Research-Edition.git ZENNOFAB
cd ZENNOFAB
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-zenno.txt
```

### Step 2 — Configure Environment Variables (Optional for Local Workstation)
Copy `.env.example` to `.env` and adjust values as needed. In default local workstation mode (`ZENNO_PUBLIC_MODE=0`), SQLite persists cleanly to `.zenno_data/zenno.sqlite3`. Never commit real `.env` secrets.
```powershell
Copy-Item .env.example .env
```

### Step 3 — Build Frontend Bundle
`frontend/dist/` and `node_modules/` are excluded from version control. Build the offline React/TypeScript UI bundle before launch:
```powershell
cd frontend
npm ci
npm run build
cd ..
```

### Step 4 — Launch ZENNOFAB Workstation
Run the verified Windows PowerShell launcher (checks Python, reuses an already-healthy server without duplicating processes, detects port conflicts safely, and launches the browser):
```powershell
.\launch_zenno.ps1
```
Or start FastAPI directly:
```powershell
python -m zenno --host 127.0.0.1 --port 8000
```
Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** in Chrome/Edge.

### Step 5 — Run Backend Test Suite & CLI Engineering Examples
```powershell
python -m unittest discover -s tests -v
python -m examples.basic_cycle
python -m examples.dispatch_benchmarks
python -m examples.synthetic_day --csv data/processed/day02_synthetic_24h.csv
python -m examples.industrial_scenarios --minutes 15
```

---

## 9. Known Limitations & Excluded Scopes

ZENNOFAB strictly reports unresolved blockers and architectural boundaries rather than overclaiming readiness:

- **Online Hosted Email / SMTP Auth (`Blocked — Infra Required`):** `ZENNO_PUBLIC_MODE=1` cleanly blocks offline local profiles (`403`), while passwordless Email OTP returns `HTTP 503` until `ZENNO_SMTP_HOST` and SMTP credentials are provisioned by an infrastructure operator.
- **PostgreSQL & HTTPS TLS Deployment (`Templates Ready — Host Unprovisioned`):** `zenno/db_models.py` (`ZENNO_DATABASE_URL`) and [`deploy/`](deploy) provide PostgreSQL/Nginx TLS configuration templates; local development defaults to SQLite.
- **External Commercial/Open Simulators (`Unavailable by Design`):** Heavy packages (`PyPSA`, `PyBaMM`, `MATLAB/MATPOWER`, `PySAM`) are not installed (`direct_external_library_executed = false`); benchmark parity checks run independent clean-room SciPy/NumPy formulations documented in [`RESEARCH_REFERENCES.md`](RESEARCH_REFERENCES.md).
- **Security Penetration Assessment (`Not Yet Performed`):** Automated tests verify user/project scoping, RBAC write enforcement, upload formula sanitization, and loopback LLM constraints ([`SECURITY_VERIFICATION.md`](SECURITY_VERIFICATION.md)), without formal third-party penetration testing or OWASP certification claims.
- **UI Defect Note Disclosed (`V10 Publication Check`):** `/api/projects/{id}/uncertainty` checks capability `"forecast_uncertainty"` (`HTTP 403` even under `ULTRA PRO MAX`; use `/assurance/evaluate`, `/adaptive`, and `/robust` instead), and clicking `Debug Trace` in `Timeline & Math Debugger` logs one client-side `TypeError` on `verification_checks.filter` after rendering the debugger card cleanly.
- **No Physical Hardware Control or Trademark Clearance:** Strictly computational research & advisory software (`AGENTS.md`); no commercial trademark registration clearance has been conducted on the `ZENNOFAB` name or vector logo mark.
- **Experimental Domain Boundaries:** Cell-capacity Ah ML (11 UConn LFP cells) never extrapolates commercial pack kWh warranties; Scope 2 carbon (`0.716 kg CO2e/kWh`) is an uncertified operational proxy; >168h MILP optimization solves sequential 96-step rolling horizons. See [`KNOWN_ISSUES.md`](KNOWN_ISSUES.md).

---

## 10. Repository Structure

```text
ZENNOFAB/
├── bess/                              # Core deterministic physics, MILP, twin, powerflow & assurance engines
│   ├── assurance.py                   # Wilson 95% CI, Rockafellar-Uryasev CVaR, Oracle regret & 4-Arm trials
│   ├── benchmarks_v10.py              # 13 analytical fixtures (A-I) & 5 clean-room reference comparators
│   ├── battery.py, simulation.py      # AC bus energy ledger & SOC state transitions
│   ├── dispatch.py, robust.py         # HiGHS S1-S4 & rolling-horizon MILP dispatch
│   ├── planning.py, finance.py        # Sizing decomposition, DCF/NPV/IRR/LCOS & Pareto/Tornado
│   ├── degradation.py, health.py      # D2 Rainflow, D3 Arrhenius & decoupled Cell Ah Ridge/RF/GBR ML
│   ├── digital_twin.py, powerflow.py  # Rint/1RC/2RC ECM, EKF/UKF SOC, Polar AC Newton-Raphson & DC OPF
│   ├── predictive.py, validation_lab.py # Walk-forward conformal forecasting, IEEE cases & sequential AC
│   └── solar_wind.py, tariffs.py, ... # Generation profiles, custom/MSEDCL tariffs & UI helpers
├── zenno/                             # FastAPI backend, persistence, importers, agents & reporting
│   ├── api.py, schemas.py, engine.py  # REST endpoints, Pydantic validation & compute orchestration
│   ├── auth.py, editions.py           # Passwordless OTP/workstation auth, RBAC & 4-tier edition registry
│   ├── db.py, db_models.py            # SQLite store & 27-entity portable SQLAlchemy ORM schema
│   ├── completeness.py, verifier.py   # Model applicability, Math debugger, Failure intelligence & peer review
│   ├── enterprise.py, nexus_agents.py # UUID multi-site registry, 8-agent orchestrator & FTS5 knowledge
│   └── importer.py, reports.py, ...   # Universal ingestion + CSV/JSON/HTML/PDF/DOCX/12-sheet XLSX/PPTX
├── frontend/                          # React 19 + TypeScript + Tailwind v4 + Three.js + Plotly + KaTeX UI
│   ├── public/                        # Offline logo favicon & 20s synthesized ambient audio intro
│   └── src/                           # 13 workspaces, ZennofabLogo SVG, Network/Workflow editors & stores
├── tests/                             # 189+ automated unit, integration, regression & V10 fixture tests
├── research/                          # Literature review, gap matrix, model references & benchmark protocol
├── docs/
│   ├── architecture/                  # Official ZENNOFAB vector SVG mark (zennofab-logo.svg)
│   ├── screenshots/                   # 30 verified 1920x1080 application screenshots
│   └── SCREENSHOT_INDEX.md            # Traceability index mapping all 30 screenshots to test/API evidence
├── data/processed/                    # Locally regenerated synthetic sample CSV (not tracked)
├── examples/                          # Standalone runnable CLI engineering benchmarks
├── deploy/                            # Deployment configuration templates (Docker Compose, Nginx)
├── launch_zenno.ps1                   # Windows PowerShell safe server launcher
├── .env.example                       # Placeholder environment variable template (no real secrets)
├── ARCHITECTURE.md                    # System architecture & module boundaries
├── EQUATIONS.md, MATHEMATICAL_MODELS.md # Complete mathematical equations, units & boundary proofs
├── TEST_REPORT.md, RELEASE_EVIDENCE.json # Executed test & Chrome verification records
├── BENCHMARK_REPORT.md, MODEL_LIMITATIONS.md # Reference comparator & scientific scope disclosures
└── SECURITY_VERIFICATION.md, KNOWN_ISSUES.md # Controls audit, open blockers & honest readiness record
```

---

## 11. Development & Research Status

- **Classification:** **Academic Research Beta Candidate** (`v10.0.0`, public snapshot from `zenno-migration`).
- **License Notice:** Original software and documentation by **Prince Kumar** are released under the [MIT License](LICENSE). [Third-party rights and scope](NOTICE.md).
- **Attribution & Integrity:** Built for academic demonstration and transparent engineering evaluation; makes zero claims of production certification, commercial deployment readiness, or institutional affiliation beyond Prince Kumar's independent project ownership.

## Public source snapshot and restore

This clean portfolio edition preserves the audited current research source and genuine evidence from the original project; old private release history and contact metadata are intentionally not copied. See [PUBLIC_SNAPSHOT.md](PUBLIC_SNAPSHOT.md), [MIT license](LICENSE) and [scope notices](NOTICE.md). The original private repository is retained separately. Do not commit real environment secrets or private telemetry. No raw external data are redistributed. Use the synthetic-generation command in Section 8 to create a local demonstration CSV.

