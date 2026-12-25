# ZENNO Energy Engineering & Decision Intelligence Platform · User Guide

> *ZENNO `8.0.0` (ZENNO Nexus · wrapping BESS Engine `5.0.1`) is a research and engineering decision-support platform, not a certified industrial control system or regulatory compliance tool.*

## 1. Launching, Intro Experience & Logging Into ZENNO

1. Start the unified FastAPI + React platform from the repository root:
   ```powershell
   python -m zenno
   ```
   Or via the safe PowerShell helper (`.\launch_zenno.ps1`, which reuses an already-healthy ZENNO instance or fails cleanly if a foreign process holds the port):
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000).
2. On first launch (or whenever replayed via **Settings** or **Replay 20s Brand Intro**), ZENNO plays an offline 20-second 4-scene canvas + synchronized PCM soundtrack (`zenno-intro-20s.wav`) with **Enable Synchronized Sound**, **Mute / Pause / Restart**, **Reduced Motion**, and **Skip Intro** controls.
3. Choose an authentication mode on the Entry screen (see [Authentication Setup](AUTHENTICATION_SETUP.md) for hosted SMTP configuration):
   - **Local Mode (Offline)**: Create or select a local engineer profile (for example, `Prince Kumar · ZENNO Research Lab`). Projects remain strictly isolated by user ID in `.zenno_data/zenno.sqlite3` with no internet dependency.
   - **Online Passwordless Mode**: Enter your email and verify the one-time code or verification link when an operator has configured SMTP. Unconfigured local sessions display a plain-language offline notice plus collapsible operator guidance.
4. Open **Settings** from the left navigation rail at any time to change Light/Dark theme, Reduced Motion, edition profile, intro audio volume/mute state, and review platform boundaries.

## 2. Creating Projects & Switching Editions

1. Open **Projects** (or use **New Project** from the **Command Center**). Specify site name, location, researcher, objective, and starting Edition (`BASIC`, `PRO`, `ULTRA PRO`, or `ULTRA PRO MAX`).
2. Switch editions cleanly from the top header switcher or project settings:
   - `BASIC`: Site Simulation (`bess.simulation`), Single-Step Battery Lab (`bess.battery.step`), Data Center, Quick Reports (`CSV`, `JSON`, `HTML`, `PDF`).
   - `PRO`: Economic Dispatch (`S1`, `S2`, `S3`), INR & MSEDCL ToD/Demand Tariffs, Linear Calendar & Cycle Degradation Lab (`+ XLSX`, `+ DOCX`).
   - `ULTRA PRO`: AR(1) Monte Carlo Uncertainty, S3-A Causal Adaptive MPC, S4 Minimax & Mean-CVaR Robust Optimization, UConn/Custom Cell Capacity ML & Hybrid Residual Models.
   - `ULTRA PRO MAX`: Scientific Ledger Validation, Detailed Technical Reports, 4-Theme 16:9 Presentation Studio (`+ PPTX`), AI-Ready Research Exports, Read-Only AI Agent Extension Contracts.
3. Click any circular **`ⓘ`** assistance icon beside technical inputs to read unit definitions, physical constraints, and valid numerical ranges.

## 3. Data Center: Templates, Multi-Stage File Import & Measurement Adapter

New projects begin with zero synthetic telemetry until you supply data:

1. **Templates**: Download sample `CSV`, `XLSX`, or `JSON` templates for site energy, industrial load, solar generation, battery specs, tariffs, measurement logs, or cell checkup series.
2. **Untrusted File Import**: Upload `.csv`, `.xlsx`, `.json`, or `.csv.gz` (UConn format). ZENNO blocks macro-enabled `.xlsm`/`.xlsb` files and neutralizes spreadsheet formula prefixes (`=`, `+`, `-`, `@`). Review detected sheets, column mappings, cadence, unit scaling (`kW`/`W`/`MW`), missing/extra fields, and preview rows before saving.
3. **Measurement Adapter**: Imported meter/equipment measurement tables (`measurement_record`) are stored read-only and converted into uniform-cadence `site_energy` profiles via **Convert to Site Energy Profile**.
4. **Tariff Sheet Import**: Imported electricity tariff spreadsheets extract suggested ToD rates and require explicit engineer confirmation before updating project pricing.
5. **Explicit Synthetic Demo**: Load a labeled synthetic scenario (`Normal`, etc.) only via explicit button click (`SYNTHETIC ONLY` provenance tag retained across charts and exports).

## 4. Scientific Engineering & Intelligence Workspaces

- **Energy Planning Intelligence (`BASIC` -> `ULTRA PRO MAX`)**: Open **Energy Planning** from the left rail to run Analytical & AC-Ledger Battery Sizing (`BASIC+`), compare `Grid only`, `Solar only`, `Battery only`, and `Solar + Battery` with 15-year INR lifecycle NPV/IRR/Payback/LCOS cash flows (`PRO+`), explore bounded 4-objective Capacity Pareto trade-offs (`ULTRA PRO+`), and inspect Base/Optimistic/Pessimistic scenarios + 6-driver NPV Tornado charts (`ULTRA PRO+`).
- **Battery Digital Twin Studio (`ULTRA PRO` / `ULTRA PRO MAX`)**: Open **Digital Twin** from the left rail to simulate `Rint`/`1RC`/`2RC` electrical + lumped thermal battery trajectories with interactive SVG schematic timeline playback (`ULTRA PRO+`), benchmark strictly causal `Coulomb Counting`, `EKF`, and `UKF` SOC estimation (`ULTRA PRO+`), run bounded Trust-Region ECM parameter identification with chronological fit/holdout splits (`ULTRA PRO MAX`), and review dataset V-I-T audit provenance. Upload measured V-I-T telemetry (`battery_telemetry_vit`) in **Data Center** or download `battery_telemetry_vit` / `battery_model_params` templates.
- **Simulation Lab**: Run full AC energy balance replay (`simulate` + `analyze`), inspect live interval metrics, interactive Plotly time-series charts, and the dynamic SVG **System Energy Flow Diagram** (animated paths and kW/kWh/SOC values tied strictly to executed interval outputs).
- **Optimization (`PRO`)**: Run `S1`, `S2`, and `S3` optimization with INR settlement (`Custom INR` or `MSEDCL Partial`) and force-idle sensitivity probes; explore multi-year `Degradation Lab` calendar/cycle projections.
- **Intelligence (`ULTRA PRO` / `ULTRA PRO MAX`)**: Run `Forecast Uncertainty`, `Adaptive MPC`, and `Robust S4` directly on your active project dataset via `ProjectRiskExperiment`; evaluate `Ridge`/`RF`/`GBR`/Hybrid cell aging models on `cell_capacity` datasets; run `Scientific Validation` checks and audit `Agent Architecture` read-only tools (requires explicit user approval checkbox).

## 5. Results Center, Report Studio & Presentation Studio

- Review every timestamped SQLite analysis run in **Results Center** with status badges (`FEASIBLE`, `INFEASIBLE`, `EXPERIMENTAL`, `SYNTHETIC ONLY`).
- Open **Report & Presentation Studio** to freeze **Quick** or **Detailed** engineering reports and export verified `CSV`, `JSON`, `HTML`, `PDF`, 7-sheet `XLSX`, `DOCX`, or AI-Ready Research Packs (`json`/`markdown`, credentials stripped).
- Select any of the four **Presentation Studio** visual themes (*Academic Research*, *Technical Engineering*, *Competition Presentation*, *Industrial Management Summary*) to preview slide structure and download editable 16:9 PowerPoint (`.pptx`) decks.

---

## Legacy Streamlit Workstation Reference (Preserved `app.py`)

### Workstation workflow

Choose an edition above the workspace. The sidebar groups site and storage, dispatch and risk, research, and evidence. Select a mode to find its starting point. **Apply profile demo** opens the selected edition's demonstration and resets the scenario settings to their defaults.

In **Pro Max → Experiment Studio**, set a synthetic scenario, cadence, battery and grid limits in the sidebar. To replay site-specific powers, upload a UTF-8 CSV with exactly `start_utc,load_kw,solar_kw,battery_power_kw`. Use timezone-aware UTC timestamps at 15- or 60-minute intervals and average powers in kW. Negative battery power charges and positive battery power discharges. The limit is 64 KB and 96 rows. Uploaded site data have unverified provenance.

Run the experiment, then follow **Simulate**, **Compare**, **Validate** and **Export**. The saved configuration JSON contains inputs and any uploaded site rows. To repeat it offline, open **Replay a saved configuration** in Configure. Replay uses the file's settings. An invalid import leaves the previous active result available under its own identifier.

The Studio's technical report prices feasible ledgers using the documented hypothetical INR rates and requires matching terminal storage for a financial difference. Its exact ledger is available in CSV and JSON. The economic, uncertainty, adaptive and robust labs also offer technical CSV and HTML alongside their JSON. Open any standalone report in a browser and select **Print → Save as PDF**. For reproducibility use the JSON rather than the PDF.

## Pro edition starter route

Choose a capability profile and an experience mode in the sidebar. **Apply profile demo** loads a suitable scenario. Indian rupees are the active financial default. Select **Custom USD** explicitly when following an earlier benchmark that quotes dollars. See the [competition guide](COMPETITION_GUIDE.md) for a guided challenge, or [deployment instructions](DEPLOYMENT_GUIDE.md) for the full ML environment.

## Grand Challenge with S4

1. Open **Robust Optimization Laboratory**, choose **Normal** with 60-minute intervals, a 75 kW import cap and zero export. Use 12 draws for a demo or 100 for the benchmark. Keep seed 810 and design scale 0.75.
2. Click **Run robust comparison**. Inspect the held-out feasibility counts and the frontier. Each plotted cost uses the same priced draws across displayed strategies. The paired table compares each candidate directly with S3-A.
3. Under **Grand Challenge**, choose the solar outage, load surge and combined stress. Read the grid and energy diagnostics. The design-view expander shows the cost and bound slack of each declared point. The higher-reserve comparator shows whether that option helped on the selected realization.
4. Change battery reserve, power headroom, grid margin or CVaR weight. A tighter margin can make the scenario set jointly infeasible. At 30 kW requested import headroom, the reference S4 setup cannot produce a schedule. Try the MSEDCL partial preset to demonstrate a case where S4 serves more draws and costs more on common priced cases.
5. Download a JSON report and replay it offline. Run `python -m examples.robust_benchmark --suite` for all eight verification variants, `--output result.json` to save the reference report or `--replay result.json` to reproduce one saved configuration.

## Grand Challenge with adaptive dispatch

1. Open **Adaptive Decision Laboratory**. Choose the **Normal** synthetic scenario, 60-minute intervals and the normal battery. In the sidebar apply a 75 kW import cap and zero export.
2. Keep the synthetic USD tariff, choose four intervals, seed 810 and a forecast revision every interval. Start with 12 draws for a live demo or 100 for the reference settings. Click **Run adaptive comparison**.
3. Choose **Stress · load surge** under **Introduce a disturbance or inspect a draw**. Compare the initial frozen plan with the revised commands and identify when measurements became available. The frozen S3 misses 5 kWh of site load in the reference configuration. The adaptive S3 meets the cap and terminal target for this stress.
4. Switch to **Stress · solar outage** and **Stress · combined**. Review the failure timeline. The late observation of a missing solar contribution prevents recovery in the former case. In the latter even the hindsight optimizer fails in the reference configuration.
5. Inspect **Cost dispersion and paired downside risk**. For paired savings, use the cases in which both frozen and adaptive have costs. Download the JSON and upload it using **Replay adaptive experiment** to repeat the same study offline.

Use `python -m examples.adaptive_benchmark --suite` for all eight verification variants and `--output result.json` for the reference report. To replay a saved configuration run `python -m examples.adaptive_benchmark --replay result.json`. See the [one-page research contribution](RESEARCH_CONTRIBUTION.md).

## Run a forecast challenge

1. Choose **Normal** in the sidebar and open **Uncertainty and Stress Testing**. Select a tariff currency, forecast horizon, seed and error assumptions. To recreate the reference case, set a 75 kW grid-import limit and zero export, and run 100 draws with a four-interval horizon and seed 810.
2. Select a strategy and a challenge realization. The solid load and solar traces show the synthetic conditions after the plan was issued. The frozen battery trace shows what the strategy actually requested. The hindsight S3 trace shows what was possible if the realized conditions were known before dispatch.
3. Select **Stress · solar outage** to see how a grid cap can leave charging unsupplied even when the original plan met every forecast constraint. Missing energy is itemized. A failed replay has no priced operating result.
4. Compare installed-idle and no-battery references. Idle storage still ages with time. A dispatch benefit calculation charges the extra wear relative to that installed-idle storage.
5. Download the JSON report and load it using **Replay saved configuration**. The software rebuilds the same draw sequence and outcomes from saved inputs. The CLI equivalents are `python -m examples.uncertainty_benchmark --output result.json` and `python -m examples.uncertainty_benchmark --replay result.json`.

**Competition explanation.** First we plan with a forecast. Then we conceal the future from the planner and apply the frozen schedule to many possible realizations. A hindsight optimizer sees each whole realized window and gives a benchmark for avoidable cost. The ledger tells us when the original decision cannot deliver the requested energy. The financial table only compares cases that can physically run.

## Demonstrate economic dispatch

1. Launch with `python -m streamlit run app.py`. Choose **Economic Optimization Laboratory** and the **Normal** synthetic scenario. Set 60-minute intervals. The default battery begins at 40% SOC. Keep terminal SOC at 40% for a matched comparison.
2. Keep the import rates at $0.10 and $0.50/kWh, peak hours 11–13 UTC, export credit $0.04/kWh and demand rate $0.50/kW for the four-hour billing window. Keep replacement cost at $200/kWh. Select all three strategies and click **Run dispatch comparison**.
3. Read the utility bill and net benefit separately. The no-battery bill is $97.60 in this example. Select S2 to see the charge/discharge timeline and SOC. The peak drops from 70 to 40 kW. Hover over a chart or open the meter and wear details for units and quantities.
4. For the **extreme wear stress test**, set replacement cost to $12,000/kWh and rerun. Under **Inspect dispatch**, select S3, select an interval and click **Re-solve with this interval idle** to see whether that action affected the whole-window objective. A zero difference can indicate another equally good schedule.
5. Download the JSON experiment for the scenario, profiles, exact prices, strategy status, interval decisions and engineering and financial quantities. For a scripted comparison of nine cases run `python -m examples.dispatch_benchmarks`. The command and installed app work offline.

The **Limited import** case has an infeasible no-battery baseline and withholds savings. To demonstrate an infeasible optimized case, choose Normal, apply a zero import and zero export cap, then run the comparison. A change to terminal inventory also suppresses savings because the bill then includes an energy transfer across the experiment boundary.

## Start on Windows

Open PowerShell in the repository folder and run:

```powershell
python -m streamlit run app.py
```

Open [the local application](http://127.0.0.1:8501) in your browser. Press **Ctrl+C** in PowerShell when finished. The app listens on loopback and uses the installed Python packages, local assets, and bundled synthetic profiles. For setup on a different machine, see the [README](README.md).

## Run an experiment

1. Choose a **Synthetic scenario** in the sidebar. The 24-hour case shows a full day. Each named industrial case is a four-hour window designed to demonstrate a specific operating condition.
2. Select **60** or **15** minutes. The 15-minute inputs repeat each hourly average across four intervals. They contain no additional measurements.
3. Expand **Battery and grid settings**. Enter the battery's new-condition capacity in kWh, its two power limits in kW, and the SOC, SOH and efficiencies as percentages. Initial SOC is a percentage of current available capacity. For example, a nominal 100 kWh battery at 80% SOH has 80 kWh available, and 50% initial SOC means 40 kWh.
4. A utility direction is unrestricted if its checkbox is off. For zero export, turn on **Limit grid export** and enter **0 kW**. The grid limits apply to both cases.
5. Select **Apply settings and run**. Scenario or cadence selection loads that scenario's reference settings. If a setting makes the requested schedule invalid, the app shows the engine's error and clears that run until the inputs are corrected.

## Use the workspaces

| Workspace | What to do |
| --- | --- |
| Overview | Check the active case's grid peak, curtailed PV and number of flagged intervals. |
| Battery Laboratory | Enter signed AC battery power and an interval length. Negative power charges the battery and positive power discharges it. The result shows ending SOC, transfers, losses and the one-step balance. |
| Time-Series Energy Simulation | Inspect either case. Hover over the charts for interval-average power or SOC and expand the interval ledger to see the underlying values. Grid export is plotted below zero. |
| Industrial Scenario Laboratory | Review the applied settings, generated case totals and unresolved quantities. |
| Comparative Analysis | Compare the scheduled and no-battery cases with identical profiles and grid caps. A negative scheduled-minus-baseline grid import change means the scheduled case imported less energy. |
| Scientific Validation | Inspect horizon and interval residuals and the separate feasibility status. Read the assumptions before interpreting a result. |
| Report Export | Download the current experiment as CSV or standalone HTML. |
| Battery Degradation Laboratory | Explore hypothetical calendar and cycle fade from the scheduled battery profile. |

## Interpret an infeasible case

A result can balance mathematically while asking the site to do something its connection cannot support. An import limit can leave load or scheduled charging unserved. An export limit can leave discharge without a destination after all available PV has been curtailed. The diagnostic warning and shaded chart intervals identify these cases. Their SOC and battery flows describe requests. The application withholds benefit deltas if either case is infeasible.

Try **Limited import**. The no-battery baseline cannot serve 10 kWh of load under the limit. Try **Infeasible discharge** to see 10 kWh of unallocated surplus on the scheduled side. For a feasible comparison, try **Zero export**. Curtailment falls from 70 to 50 kWh in that synthetic example.

## Read the exports

CSV columns identify the section, case, interval bounds in UTC, quantity, value and unit. Use the `input` and `interval` sections to recover the applied settings and profiles. A fraction of `0.8` means 80%. A blank value means the quantity was unavailable. The HTML report contains the same model context and case results, with expandable interval ledgers. For equivalent inputs on the same release, both report formats reproduce byte for byte.

The inputs are synthetic. Weather, load and battery response are illustrative, so use results to study the model and its bookkeeping. See [EQUATIONS.md](EQUATIONS.md) for definitions and [TEST_REPORT.md](TEST_REPORT.md) for verification evidence.

## Use the Battery Degradation Laboratory

1. Select a feasible battery scenario. The default synthetic 24-hour day returns to its starting stored energy and can be repeated. A feasible profile that ends at another stored energy can be analyzed once.
2. Open **Battery Degradation Laboratory**. Select the hypothetical baseline. The BLAST-Lite option explains its host compatibility and qualification blocker.
3. Enter an effective cell temperature between 10 and 40 °C, a repetition count, and the aging coefficients. The default calendar loss is 2% of nominal capacity per year at 25 °C and 50% SOC. The default incremental cycle loss is 0.004% of nominal capacity per EFC. These are illustrative inputs with no measured calibration.
4. If useful, enable **Estimate degradation cost** and enter a hypothetical USD/kWh rate. This multiplies the estimated capacity loss by the rate. It estimates a proportional wear cost rather than a future replacement bill.
5. Select **Estimate degradation**. The summary shows the final capacity loss and SOH under the chosen assumptions. The plots show the separate aging terms, the original profile's SOC and throughput, and SOH at each repeated-profile boundary. The horizon is limited to 365 days and up to 10 percentage points of added fade.

The original energy ledger always uses its starting SOH and power limits. A repeated-exposure projection does not recheck dispatch using progressively lower capacity. Use it to explore how assumptions affect the estimates. The Day 05 report exports still describe the engineering replay. To reproduce the worked aging example offline, run `python -m examples.degradation_projection`.

## ZENNO 5.0 Predictive Intelligence & Spatial Workstation UX

- **Quick Navigation (`Ctrl+K`)**: Press `Ctrl+K` anywhere outside an input field to jump to any engineering workspace, switch projects, or locate datasets/analyses.
- **Guided vs Expert Mode & Smart Inspector**: Toggle **Guided / Expert** in the top bar and use the collapsible right Smart Inspector for active solver equations and next-step checklists, plus the bottom Event & Telemetry Dock.
- **Predictive Lab (`predictive`)**: Select a chronological site dataset (≥ 12 intervals) or battery telemetry to run Energy Future Simulator conformal forecasts, CUSUM/IsolationForest anomaly detection, Counterfactual sensitivity cards, Prediction-to-Decision regret analysis, and versioned model governance promotion.

## ZENNO 6.0 Spatial World (`spatial`) & Future Lab (`future_lab`)

1. Open **ZENNO World** in the left rail (`spatial`). Add electrical assets (`Solar Array`, `BESS Pack`, `Wind Turbine`, `EV Charger`, `Building Load`, `Transformer`) or site decor (`Road`, `Green Space`, `Building Decor`) from the searchable Component Library.
2. Adjust X/Z coordinates, Y rotation, or **Visual 3D Scale** (`0.5x–2.0x`, purely visual — never mutates electrical kW/kWh ratings). Use `Ctrl+Z` / `Ctrl+Y` for Undo/Redo, and toggle **2D Fallback** or `LOW`/`MEDIUM`/`HIGH` Graphics Quality anytime.
3. Switch between **3D World**, **Electrical Network** (`@xyflow/react` graph — decorative assets cannot carry electrical connections), **Heatmap & Weather** (Voltage/Loading overlay + Virtual Weather sliders), **Smart Grid Analytics** (AC Newton-Raphson vs DC Approx vs DC OPF, EV Smart/V2G, VPP Islanding, Hosting Capacity Sweep, N-1 Resilience), and **Physics Verification**.
4. Use **Save** / **Clone** to persist or duplicate scenarios cleanly into SQLite (`spatial_worlds`), scrub or play the 24-hour **Spatial Time Machine**, or open **ZENNO Future Lab** (`future_lab`, ULTRA PRO MAX) to execute the unified 3.0 → 4.0 → 5.0 → 6.0 stack.

## ZENNO 7.0 Copilot, Nexus Agents & Visual Workflow Builder (`nexus_agents`)

1. **Collapsible ZENNO Copilot (`CopilotDrawer`)**: Available from the top utility bar in all editions. Ask grounded engineering questions, search the offline SQLite FTS5 knowledge base, verify cited sources (`Knowledge Base` vs `Project Data` vs `Model Output`), or request multi-agent diagnostics. Missing project datasets halt explicitly rather than synthesizing hidden values.
2. **Nexus Agents (`Agent Command Center`, ULTRA PRO MAX)**: Submit an engineering objective. The orchestrator plans and runs specialized deterministic agents (`ZENNO Architect`, `Scientist`, `Optimizer`, `Predictor`, `Auditor`, `Researcher`, `Analyst`, `Report`), validates independent ledger parity (`0.0 kWh` residual tolerance), and enforces human approval checkpoints (`approved_by_user=true`) before world-mutating actions.
3. **11-Node Workflow Builder (`Workflow Builder`, PRO+)**: Drag, connect, validate (acyclic DAG + compatible port schema), save, clone, and execute repeatable engineering pipelines (`@xyflow/react`).
4. **NL -> Virtual World (`ULTRA PRO+`)**: Generate constrained topological asset layouts strictly from `COMPONENT_REGISTRY` (supporting `microgrid`, `ev_hub`, `solar_bess`, and `campus` patterns), inspect diffs, and apply changes only with explicit user approval.
5. **Project Memory & Optional Local LLM (`ULTRA PRO+` / `ULTRA PRO MAX`)**: Save project-isolated engineering memory notes (secrets stripped automatically). Optionally configure an isolated `localhost` / `127.0.0.1` Ollama or local OpenAI-compatible server in the Knowledge/Memory/Local LLM tab (disabled by default; external remote endpoints are rejected).

## ZENNO 8.0 Enterprise Hub (`enterprise_hub`) & Research Studio / Benchmarks (`research_lab`)

1. **Enterprise Command Center (`ULTRA PRO+`)**: Monitor portfolio sites, versioned assets (`v1`, `v2`, ...), active experiments, recent audits, and user-approved RBAC roles (`administrator`, `engineer`, `researcher`, `analyst`, `viewer`).
2. **Multi-Site Normalized Comparison & Scope 2 Carbon (`ULTRA PRO+`)**: Register sites and run cross-site normalized comparisons with automated mismatch warnings whenever modeled and measured series or unit bases differ. Inspect operational Scope 2 grid import emissions (`estimate_operational_carbon`) — clearly marked as modeled operational estimates, not certified carbon credits.
3. **Versioned Asset Registry & Historical Replay (`PRO+` / `ULTRA PRO+`)**: Track equipment specifications with immutable version increments (`version_num`) and replay uploaded chronological measurement logs (`recorded_replay`) without fabrication.
4. **Independent Power System Benchmark Lab (`ULTRA PRO MAX`)**: Solve the Analytical 2-Bus, WSCC 9-Bus, and Baran & Wu IEEE 33-Bus radial distribution benchmarks in Python and cross-verify against independent `scipy.optimize.root(method="hybr")` residuals (`< 2.3e-9 pu`).
5. **Time-Series AC Power Flow, Network-Constrained Dispatch & Twin Comparison (`ULTRA PRO+` / `ULTRA PRO MAX`)**: Step 24h AC Newton-Raphson feasibility across horizons, execute staged MILP + AC branch/voltage tightening loops, compare `Rint` vs `1RC` vs `2RC` Digital Twin dynamics + `EKF`/`UKF` accuracy, and launch bounded Research Studio parameter sweeps (`budget_limit > 12` requires explicit approval) with `zenno.reproducibility_manifest/1.0` exports and lag-1 autocorrelation (`r1`) disclosures.
