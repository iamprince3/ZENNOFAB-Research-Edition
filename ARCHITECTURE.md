# Architecture

## Sprint capacity intelligence and product architecture

- `health_data.py` parses bounded normalized CSV or verifies a pinned compressed cohort by size and hashes. It separates capacity diagnostics from cumulative cycling throughput.
- `health.py` forms next-diagnostic rows from observed measurements, splits entire cells, trains CPU models, selects on validation and calibrates on separate cells. `hybrid.py` fits an empirical residual and assesses bounded local sensitivity independently of site dispatch.
- `finance.py` supplies explicit INR assumptions and Indian number formatting. The original USD benchmarks keep their recorded inputs. `capabilities.py` and `product_ui.py` provide version and experience profiles. `runtime.py` validates deployment settings and scientific input limits and provides a consent-gated pinned download.
- `health_ui.py` and `hybrid_ui.py` keep data and results in session state. The pack experiment reuses the robust and adaptive engines with explicit hypothetical aging hypotheses.

## Milestone 10 robust dispatch

- `bess.robust.design_set` constructs named forecast-based cases before the optimizer sees any held-out draw. `_limits` intersects permitted signed battery power at each interval. `_reserve_case` reserves stored energy above the physical floor and deducts requested headroom from the power ratings and finite import limit.
- `_solve` builds one battery schedule and separate scenario settlement variables. For S4, a worst-cost variable ranks the shared schedules. The mean and mean–CVaR variants use the same feasible set with a different objective. `robust_dispatch` checks power and terminal reachability before solving, then independently replays every design case and certifies the engineering and objective values.
- `bess.robust_experiment.evaluate_robust` creates the point designs, nominates a candidate with a separate seeded pilot, replays the independent evaluation scenarios and validates the nominated candidate once. The adaptive and frozen plans still come from the Milestone 09 engine. `tradeoff` plots cost on one common priced set and feasibility across all draws. Hindsight is evaluated as a reference and excluded from policy dominance. `paired_comparison` reports exact two-policy cost and wear differences.
- `bess.robust_ui` exposes the priorities and margins, shows the empirical frontier, inspects a realization against S3-A, and exports the complete JSON. `examples.robust_benchmark` runs the fixed release protocol. No additional solver or package is needed.

## Milestone 09 adaptive workflow

```mermaid
flowchart LR
  F[Issued forecast and tariff] --> R[Timestamped forecast revision]
  M[Completed-interval meter snapshot] --> R
  R --> P[Plan remaining window]
  S[Verified stored energy and incurred peak] --> P
  P --> A[Apply one AC command in the simulator]
  W[Realized current interval] --> A
  A --> V{Feasible replay?}
  V -->|Yes, at interval end| M
  V -->|Yes, at interval end| S
  V -->|Failure| D[Stop and report diagnostic ledger]
```

- `bess.adaptive.window` slices profiles and prices together. `revise` uses only completed observations to update the remaining forecast. This gives the optimizer an explicit information cut-off at each decision.
- `adaptive_dispatch` reuses the issued S3 schedule's first command, then optimizes each remaining window from verified stored energy and the peak already incurred. It checks terminal reachability, reuses the validated energy model one interval at a time and records each decision and forecast version.
- `_fallback` evaluates the previous suffix or an idle remainder against the latest forecast, current state, grid caps and final energy. A fallback is named in the trace. When the realized interval itself fails, the adaptive experiment stops at that interval. It carries no conditional stored energy into another decision.
- `diagnose` describes the failed engineering constraint, timestamp, magnitude when defined, and reason. Hindsight feasibility refers to the original initial state. A local fallback evaluation refers to the state and forecast at that decision.
- `bess.reliability.evaluate_adaptive` shares the same realization across seven policies. `compare` derives the feasibility counts and common priced pairs. `load_adaptive` verifies a saved configuration and regenerates the experiment. `examples.adaptive_benchmark` runs the release protocol.
- `bess.adaptive_ui` displays the original plan, observed conditions, forecast versions, revised commands, requested SOC on diagnostic intervals and reproducible outcome records. Machine-dependent latency is displayed separately from deterministic export.

## Milestone 08 uncertainty workflow

1. `risk_experiment.py` takes the selected site, crops an issued forecast window, converts tariff units and rebuilds saved JSON configurations. The JSON stores the exact inputs and all results. Replay reconstructs the result from configuration and seed.
2. `tariffs.py` compiles the scoped MERC schedule to INR/kWh using Asia/Kolkata tariff periods and an assumed grid import power factor. `dispatch.settle` prices the physical import/export ledger in one explicit currency. The MILP uses the same prices and accepts the scenario's calendar and cycle coefficients and temperature.
3. `forecast.py` keeps the issued load, solar, prices and aging assumptions fixed. Its seeded generator makes paired realizations after plans are frozen. Random draws and named extreme scenarios are kept distinct.
4. `risk.plan_dispatch` produces one signed schedule per strategy. `risk.replay_plan` feeds that schedule unchanged into the energy ledger. Each realized input also gets three hindsight schedules. Independent installed-idle and no-battery ledgers preserve the same grid constraints.
5. `risk.summarize` counts all attempted outcomes, then uses explicit feasible pairs for costs, benefit and regret. `risk_ui.py` renders those outputs and explains the challenge using realized load, PV and the frozen battery power.

## Economic dispatch workspace

- `bess.dispatch.time_tariff` assigns prices by the UTC hour at interval start. `Tariff` checks each rate. `dispatch` builds a common baseline, keeps the scenario and terminal state fixed across strategies, and returns a status for each strategy.
- `_corridor` works backward from the final energy to identify which states can still reach it. `_change` and `_power` translate between a change in stored energy and AC power. `_schedule` uses those bounds to track net demand for S1 and to check solver roundoff for S2 and S3.
- `_optimize` builds a sparse matrix with five variables per interval and one common peak. It asks the local HiGHS solver for a minimum. `_bill` prices the resulting physical meter readings independently. The existing simulator and degradation analyzer verify the schedule before any benefit is shown.
- `idle_alternative` repeats an optimized experiment with the selected interval forced idle. Its objective difference quantifies the value of permitting battery operation there while allowing all other intervals to adjust.
- `bess.dispatch_report.decision_rows` joins interval prices, flows, aging increments and binding limits. `experiment_record` combines those rows with inputs, physical assumptions, billing results and diagnostics. `report_json` serializes the record without a run timestamp.
- `bess.dispatch_ui.render_dispatch` runs on demand, invalidates old results when effective inputs change, and draws the existing scientific charts. Battery settings are shared with the replay workspace. A preset schedule that fails the existing replay can still supply valid site inputs for a new optimization. `examples.dispatch_benchmarks` builds nine reproducible independent experiments.

| Path | Role |
| --- | --- |
| `bess/battery.py` | Fixed battery specification, one-step calculation and energy ledger |
| `bess/profiles.py` | Validates UTC timestamps, cadence, power units and aligned load/solar inputs |
| `bess/simulation.py` | Replays the schedule, balances the utility meter and returns interval and horizon ledgers |
| `bess/grid.py` | Validates utility limits and assigns imports, exports, curtailment and unresolved energy |
| `bess/metrics.py` | Reads the simulation ledger to calculate interval rates and horizon and UTC-day utilization and performance |
| `bess/synthetic.py` | Builds a deterministic 24-hour industrial load, solar and battery schedule |
| `bess/scenarios.py` | Builds eight synthetic four-hour cases and runs the same site and grid limits with and without a battery |
| `bess/experiment.py` | Constructs the applied experiment, converts initial SOC to stored energy and gates comparative changes |
| `bess/reporting.py` | Builds shared case summaries and standalone CSV and HTML reports |
| `bess/charts.py` | Presents backend interval-average AC power and time-stamped SOC as Plotly figures |
| `bess/degradation.py` | Reads the completed battery ledger and estimates calendar fade, incremental cycle fade and projected SOH |
| `bess/degradation_ui.py` | Configures the aging model and draws the degradation lab from backend results |
| `bess/version.py` | Defines the software version shown on screen and in reports |
| `app.py`, `assets/interface.css` | Edition-aware workstation, grouped navigation, shared inputs and visual theme |
| `bess/studio.py`, `bess/studio_ui.py` | Bound uploaded site data, save exact input configurations and compare deterministic replays with an identical no-battery case |
| `bess/__init__.py` | Public imports for the single-step model and site simulator |
| `examples/basic_cycle.py` | Runs charge, idle and discharge with synthetic inputs |
| `examples/synthetic_day.py` | Runs the battery and baseline cases and optionally exports the synthetic input CSV |
| `examples/battery_performance.py` | Prints a side-by-side metrics check using the same synthetic day at 60- and 15-minute resolution |
| `examples/industrial_scenarios.py` | Prints paired scenario results with utility flows, PV use, peak demand and unresolved energy |
| `examples/degradation_projection.py` | Prints a 30-day sensitivity calculation from the same synthetic day |
| `tests/test_battery.py` | Standard-library tests against hand-calculated values and failure cases |
| `tests/test_simulation.py` | Tests site conservation, input validation, operating bounds and reproducibility |
| `tests/test_metrics.py` | Checks the reported metrics against independently calculated energy ledgers and tests when efficiencies are unavailable |
| `tests/test_operating_constraints.py` | Verifies the grid limits, numerical ledgers, scenario comparisons and normalized rates |
| `tests/test_release.py`, `tests/test_app.py` | Check the experiment and export boundary, then exercise the actual interface using Streamlit AppTest |
| `tests/test_degradation.py` | Checks the mathematical terms, scope guards, and browser chart data through Streamlit AppTest |
| Root Markdown files | Project scope, engineering specification, research and verification records |

## How a step works

1. Create an immutable `BatterySpec` with the battery rating, operating limits and efficiencies. SOH scales the energy rating to the full-charge energy available for this run.
2. Pass the initial energy in kWh, signed grid power in kW and interval length in hours into `step`. It checks the inputs and the directional power limit.
3. The model multiplies power by time. Sign determines whether the AC meter records an import or an export. It applies the appropriate efficiency to convert that meter reading into a change in stored energy.
4. The model checks the resulting energy against the SOC operating window. It rejects infeasible requests and rounds to the boundary for floating-point differences within the documented tolerance.
5. The immutable `StepResult` gives the final energy, ending SOC, the two meter flows, conversion loss and an energy-balance residual. Carry final energy forward explicitly to simulate a sequence.

The model is deterministic and uses no files, network, or mutable global state. Keeping one transition independent of a time-series driver makes it easy to test and lets later dispatch or validation code replay a proposed power schedule through the same physics.

## How a site simulation works

1. `EnergyProfiles` copies the input sequences and checks that there is one finite AC power value per UTC timestamp. Every timestamp marks the beginning of an interval. The timestamps must follow the configured cadence exactly.
2. `simulate` walks through the intervals. With a battery, it calls `step` using that interval's power and the previous interval's stored energy. An invalid battery request raises an error that identifies the interval. Calling `simulate(profiles)` runs the no-battery case.
3. For each interval it converts load and solar power into energy. Battery charging adds site demand and discharging supplies the site. The grid settlement applies the interconnection limits to the remaining shortfall or surplus. Each interval keeps its own import and export so a sunny hour does not erase imports in a different hour.
4. `IntervalResult` records the utility flows and the associated battery result. The battery result's meter is at the battery's AC terminals. Utility grid flows appear separately at the site meter. `EnergyTotals` sums the interval flows and records net storage change. `SimulationResult.soc_history` gives the starting SOC and every interval-end SOC as timestamped fractions. The no-battery case has an empty SOC history.
5. `synthetic_day` builds the same artificial input each time. `write_synthetic_csv` in the example makes those inputs portable, with units, UTC timestamps and a source label. The calculation modules remain independent of CSV and external data.

## How grid constraints and scenarios work

1. `GridLimits` accepts separate import and export power limits in AC kW. An unspecified direction is unrestricted. `GridLimits.zero_export()` sets the export limit to zero, and an optional import cap can be supplied independently.
2. The grid settlement calculates one signed net energy request. It uses that sign to select one utility-meter direction and applies the cap after converting it to kWh. A remaining supply shortage goes to unmet charging first, then to unmet site load. In a surplus, it reduces available PV as far as needed and reports any energy that still has no permitted destination.
3. `SimulationResult.feasible` checks every interval, and `violations` gives timestamps and quantities for the unsatisfied intervals. A battery power or SOC limit still raises a timestamped error. A grid-infeasible replay keeps the requested power and SOC history for diagnosis. Its battery history is conditional and cannot be treated as an executable plan. If a charge was partly unsupplied, later requested battery flows may depend on that missing energy.
4. `industrial_scenarios` builds named inputs with fixed hourly power blocks, using four identical 15-minute values per hour at the finer cadence. `compare_scenario` runs only the battery configuration and schedule differently between the two cases. Load, solar and grid constraints stay identical. When the battery is unavailable, both cases use the no-battery path.
5. `analyze` keeps the existing AC rate fields and adds rates from the internal battery transfers. It suppresses round-trip efficiency for an infeasible replay. The example module prints the energy ledger, grid peak and number of flagged intervals for each paired scenario.

## How the Basic application works

1. `app.py` owns browser controls and the active experiment for a session. It turns percentage inputs into fractions and builds the same `BatterySpec` and `GridLimits` used by the examples. Invalid changes clear the active run, which removes its charts and downloads until the inputs are corrected.
2. `experiment.py` takes the selected profiles and preset schedule, calculates initial kWh from SOC and available capacity, and calls the scenario and metrics modules. The baseline uses the same profiles, cadence and meter caps with the battery disabled. Comparative deltas are calculated only when both cases pass the feasibility check.
3. `charts.py` plots the returned values. Energy divided by interval hours gives the average AC power shown on the chart. SOC uses the model's timestamped states and displayed percent conversion. Diagnostic intervals are shaded, and the app labels requested SOC in infeasible cases.
4. `reporting.py` shares summary quantities with the interface and joins the original per-interval inputs to the resulting ledger. CSV uses one named quantity per row. HTML uses escaped text, local CSS and native expandable tables. Both carry the version, applied inputs, assumptions and limitations without including a wall-clock export time, so repeated exports of the same experiment have identical contents.
5. Streamlit serves the interface on loopback and Plotly provides charts through local resources. The model, experiments and report generators also run with only the Python standard library.

## How degradation analysis works

1. `analyze_degradation` takes a completed `SimulationResult` and rejects results without a battery or with infeasible grid flows. It reads the SOC at interval boundaries and the exact battery-side charge and discharge quantities. It builds cumulative time, average SOC exposure, throughput and EFC without changing the replay.
2. `AgingModel` defines how to turn accumulated exposure into two fade fractions. `LinearAgingModel.validate_temperature` checks the assumed effective cell temperature. Its `capacity_fade` applies temperature and average SOC to the calendar term and discharged EFC to the separate incremental cycle term.
3. The engine subtracts both fade fractions from the initial SOH, converts them to a capacity loss in kWh and optionally applies a user-supplied cost per kWh. It checks the projection bounds before returning. For a repeated closed profile it scales the cumulative exposure by each repetition count and leaves the original SOC and throughput history untouched.
4. `render_degradation_lab` accepts percentages for the two fade coefficients and sends fractions to the backend. The four charts show projected SOH, calendar and cycle contributions during one pass, internal throughput, and the original SOC history. The published-model option displays the qualification blocker. The app provides results only for the hypothetical baseline.
5. The Day 05 CSV and HTML exports still describe the engineering replay. Degradation results are available through the lab, the example command and the Python result object.

## How the performance report works

1. `step` keeps the internal charge and discharge energies alongside AC meter values. `BatterySpec.soc_at_energy` converts stored energy to SOC using the available capacity, and `operating_window_kwh` gives the distance between the existing energy bounds. The simulator attaches the specification it used so reporting uses the same nominal rating, SOH and limits.
2. `bess.metrics.analyze` walks through the completed simulation and reports normalized rates for each battery interval. It reads energy values already calculated by the model. It then builds summaries for the full horizon and each UTC day, assigning any interval that straddles midnight in proportion to the time spent on each day.
3. The report sums how much energy crossed each battery boundary, how much was lost and how long the battery was active. It finds SOC extrema and peak utility demand, then tests whether storage was restored before calculating efficiency. The same entry point reports grid demand on the no-battery baseline, where battery metrics are absent.
4. `depth_of_discharge` converts an SOC fraction into the depleted fraction of available capacity. `nominal_energy_rates` checks the existing directional power limits, then returns the AC power magnitude per nominal kWh for the active direction.
5. The example repeats each hourly input through four 15-minute intervals and reruns the model. This provides a check that changing the reporting resolution under constant within-hour power preserves energy totals. The test module also builds small, independently calculated cases for open cycles, midnight boundaries and reduced SOH.

## Planned module boundaries

The Studio uses the original `EnergyProfiles`, `OperatingScenario` and `run_experiment` path. Save files contain the selected parameters and any uploaded site CSV. A SHA-256 of the serialized inputs identifies the run. Import validates the schema, data size, UTC spacing and signed commands, then recalculates both cases. Uploaded site data retain unverified provenance. Session state holds one active Studio result.

`technical.py` translates existing ledger rows and decision summaries into CSV, JSON and printable offline HTML. It sends only feasible ledgers to `settle` and deducts baseline settlement only when terminal storage matches. Machine-readable exports retain raw monetary values with an explicit currency. The HTML renderer formats Indian rupees and embeds its own styles and graphics. The browser handles PDF creation without an application-side PDF service.

Future research can add independently measured pack inputs and validate dynamic available capacity, with an explicit policy for stored energy when capacity changes.

## ZENNO 7.0 & 8.0 Platform Architecture Modules

| Path | Role |
|---|---|
| `zenno/nexus_agents.py` | 8-agent Nexus registry (`ZENNO Architect`, `Scientist`, `Optimizer`, `Predictor`, `Auditor`, `Researcher`, `Analyst`, `Report`), deterministic dependency-aware DAG orchestrator with independent ledger parity replay, 11-node `@xyflow/react` workflow validation/execution, constrained `nl_to_virtual_world`, and `run_copilot_assistant`. |
| `zenno/knowledge.py` | Offline SQLite FTS5 indexer across repository Markdown docs, `PARAMETER_GLOSSARY`, and `COMPONENT_REGISTRY` with prompt-injection pattern screening and output sanitization. |
| `zenno/llm_adapter.py` | Disabled-by-default localhost-only LLM connector (`http://127.0.0.1` / `localhost` / `::1` only; external URLs refused), bounded timeouts, zero automatic model downloads. |
| `zenno/enterprise.py` | Multi-site registry and normalized comparison engine, versioned asset registry (`version_num`), chronological recorded measurement replay, bounded Research Studio (`config_hash` deduplication, lag-1 autocorrelation `r1` check, `zenno.reproducibility_manifest/1.0`), server-side RBAC write guards, and immutable `enterprise_audit_events`. |
| `bess/validation_lab.py` | Generalized Slack/PV/PQ AC Newton-Raphson solver & independent `scipy.optimize.root(method="hybr")` cross-verification (`analytical_2bus`, `wscc_case9`, Baran-Wu `ieee_33bus`), sequential time-series AC power flow, staged HiGHS MILP + AC tightening (`solve_network_constrained_dispatch`), Scope 2 operational carbon estimator, and `Rint`/`1RC`/`2RC` Digital Twin comparator. |
| `zenno/db.py` & `zenno/auth.py` | Automatic pre-migration SQLite `.bak` snapshots (`backup_db_before_migration`), tables `agent_workflows`, `agent_runs`, `project_memory`, `llm_settings`, `sites`, `assets`, `research_experiments`, `enterprise_audit_events`, and `users.rbac_role` column with server-side RBAC checks. |

## ZENNOFAB 10.0.0 V10 Research Edition & Final Product Completeness Layers

| Path | Role |
|---|---|
| `bess/assurance.py` | Empirical feasibility Wilson CI (`wilson_ci`), Rockafellar-Uryasev `compute_cvar`, 4-state `classify_decision_assurance`, `evaluate_multimodel_disagreement`, controlled 4-arm data-quality experiment (`A/B/C/D`), and parameter sensitivity/resilience sweep. |
| `bess/solar_wind.py` | Solar PV DC-to-AC derated plane-of-array estimator and cubic-clamped wind power curve model. |
| `bess/benchmarks_v10.py` | Section 33 analytical fixtures A–I (`13/13` checks) and Section 34 clean-room numerical comparators (PyPSA-LP, PyBaMM-ODE, MATPOWER-NR, SAM Cashflow, QuESt Arbitrage). |
| `zenno/db_models.py` | Portable 27-entity SQLAlchemy declarative ORM with UUID primary keys, foreign keys, and `ZENNO_DATABASE_URL` PostgreSQL/SQLite backend resolution. |
| `zenno/completeness.py` | Pre-flight Model Applicability Checker, Mathematical Debugger (`inspect_calculation_trace`), 9-category Failure Intelligence Engine, primary DOI Evidence Library, Academy curriculum, live SBOM generator, and uninflated Readiness Matrix. |
| `frontend/src/components/MathFormula.tsx`, `ModelStudioPanel.tsx`, `DecisionAssurancePanel.tsx`, `CompletenessPanels.tsx`, `TesterFeedbackModal.tsx` | Offline KaTeX formula rendering, Decision Assurance & 4-Arm experiment lab, Applicability badges, Peer Review, Timeline/Restore + Math Debugger, Onboarding workflow, Readiness/SBOM panel, and secret-free Tester Feedback capture. |
