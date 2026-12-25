# Capacity forecasting, planning & Digital Twin model card

## ZENNO 4.0 Battery Digital Twin models · 5 December 2026

- **Electro-Thermal Digital Battery (`bess.digital_twin.simulate_ecm_thermal`)**: Supports `Rint`, `1RC`, and conditional `2RC` ECM topologies coupled to a single-node lumped thermal mass `(C_th, R_th)`. Verified analytically on RC exponential step response (`< 1e-12 V` discrepancy) and thermal energy balance (`< 1e-12 kJ` step residual). Assumes uniform lumped cell/string temperature (not spatial 3D gradients) and synthetic/user-supplied OCV curves.
- **Causal SOC Estimators (`compare_soc_estimators`)**: Benchmarks open-loop `Coulomb Counting`, `EKF` (Joseph PSD update), and `UKF` (sigma-point unscented transform) sequentially with zero future lookahead (`t <= t_k`). On seeded synthetic HPPC (`+23 pp` initial error + `1.5 A` sensor bias), `EKF` and `UKF` converge cleanly while retaining PSD-positive covariance matrices. Real-cell field accuracy remains dependent on measured telemetry quality and calibrated OCV/resistance curves.
- **Bounded ECM Identification (`identify_ecm_parameters`)**: Recovers `(R0, R1, C1)` on chronological training segments using `scipy.optimize.least_squares(x_scale="jac", method="trf")`, reporting generalization error strictly on untouched future holdout samples plus Jacobian condition number; rejects unidentifiable constant-current traces cleanly.
- **Degradation Stress Link (`run_twin_degradation_link`)**: Passes Digital Twin mean SOC, clamped effective temperature, and discharge Ah EFC into the existing hypothetical linear Q10+EFC aging proxy — explicitly distinct from validated UConn cell Ah capacity ML and pack field warranty curves.

## ZENNO 3.0 Energy Planning Intelligence models · 5 December 2026

- **Battery Sizing (`bess.planning.size_battery`)**: Deterministic analytical decomposition distinguishing usable SOC window energy, SOH-scaled available energy, and nominal nameplate energy alongside C-rate and duration floors, verified via `bess.dispatch` + `bess.simulation.simulate`. Assumes peak events can be shaved within grid import limits and that backup autonomy uses specified or mean critical load.
- **Solar + BESS Lifecycle Economics (`bess.planning.compare_configurations`, `evaluate_lifecycle`)**: Evaluates `Grid only`, `Solar only`, `Battery only`, and `Solar + Battery` under common profiles and utility limits in INR, separating annual energy scaling (`8760 / window_hours`) from monthly billing demand (`12` months/yr when sub-monthly) and guarding against wear/replacement CAPEX double-counting. Outputs (`NPV`, `IRR`, `Payback`, `LCOS`) depend directly on input CAPEX, discount rate, escalation, and representative duty assumptions.
- **Multi-Objective Capacity Pareto (`bess.planning.optimize_capacity_pareto`)**: Exhaustive bounded discrete grid search across verified AC ledgers minimizing annualized cost, grid imports, peak demand, and EFC — explicitly **not** a continuous global MINLP optimizer.

## Milestone 12 hybrid comparison

Residual Ridge learns the difference between measured next-checkup SOH and the empirical prediction. Its corrected value is bounded by zero and the smaller of current measured SOH and 1. In the same independent 11-cell and 454-pair evaluation, the empirical model scored 0.3592 pp MAE, direct Ridge 0.1231 pp, and hybrid residual Ridge 0.1238 pp. Direct Ridge also had lower validation MAE (0.1267 versus 0.1281 pp), so it remained selected. Permuting current SOH on validation increased hybrid MAE by 5.7540 pp. This measures model sensitivity and the inputs may co-vary.

The cell models cannot set energy-based pack SOH or a cycling wear rate for the site simulation. The INR sensitivity experiment changes named hypothetical pack coefficients, using identical site profiles and original energy and constraint calculations.

**Use** · Experimental next scheduled reference performance test. The UConn interval is roughly 3.5 days. Inputs require two completed measurements from the same cell. Prediction uses capacity-based SOH, distinct from the energy-based SOH of the site ledger.

**Validation** · Seed 11031 assigns whole cells within protocol to training, validation, calibration and test. Scaling and regression use training cells only. Validation cell MAE selects a model. Independent calibration uses one maximum absolute error per cell at nominal 90% confidence. Test reports cell-balanced MAE, RMSE and bias and empirical coverage. An out-of-range flag indicates a numeric feature outside the training range or an unseen protocol.

| Predictor | Test MAE (pp) | Test RMSE (pp) | Bias (pp) |
| --- | ---: | ---: | ---: |
| Persistence | 0.5988 | 0.8321 | +0.5966 |
| Existing empirical aging | 0.3592 | 0.6570 | +0.3020 |
| Ridge | 0.1231 | 0.2130 | +0.0060 |
| Random Forest | 0.1702 | 0.3165 | +0.0635 |
| Gradient Boosting | 0.1593 | 0.2511 | +0.0500 |

Ridge was selected on validation. The test contains 11 held-out cells and 454 forecast pairs. The independently calibrated radius was 1.2200 pp. Coverage was 453/454 rows and 10/11 full cell trajectories. Four test origins were outside empirical training ranges. Small stratified cell samples and protocol changes limit uncertainty claims.

The existing empirical baseline uses 25 °C, midpoint SOC and trailing Ah-normalized cycle exposure. These are proxies and assumptions, not site measurements or battery-side energy EFC. The fitted models depend on the observed cell type, protocol and diagnostic cadence. The laboratory shows the observed first 80% crossing, or right-censoring at the final diagnostic. A remaining-useful-life estimate and use in industrial dispatch require additional validation.

## ZENNO 5.0 Predictive & 6.0 Power Flow Extensions

- **Causal Forecasting (`bess.predictive`)**: Uses strictly causal lagging (`y_{t-1..t-k}`, Fourier time features) and Ridge linear / LightGBM-free tabular CPU models with split conformal prediction intervals (`alpha = 0.10`). Accuracy degrades outside trained seasons or under step-change tariff/load shifts.
- **Nodal AC/DC Power Flow (`bess.powerflow`)**: Assumes balanced three-phase represented as single-phase positive-sequence per-unit equivalent (`S_base = 1.0 MVA`), static ZIP/PQ loads, and one slack bus. Does not model three-phase unbalance, sub-cycle fault currents, harmonic distortion, or inverter droop dynamics.

## ZENNO 7.0 & 8.0 Agentic & Benchmark Models · 6 December 2026

- **Deterministic Engineering Agents & Copilot (`zenno.nexus_agents`)**: All planning, optimization, simulation parity checking, anomaly screening, and power flow calculations execute deterministically in `bess.*` / `zenno.*`; natural-language parsing uses strict intent/schema validation (`ENGINEERING_MODEL_REGISTRY`, `COMPONENT_REGISTRY`). Any optional Local LLM adapter (`zenno/llm_adapter.py`) is disabled by default, restricted to loopback hosts (`127.0.0.1` / `localhost` / `::1`), and never supplies unverified numerical claims or alters dispatch/physics ledgers.
- **Canonical Benchmark & Twin Comparison Models (`bess.validation_lab`)**:
  - **Analytical 2-Bus** (`analytical_2bus`), **WSCC 9-Bus** (`wscc_case9`), and **Baran & Wu IEEE 33-Bus** (`ieee_33bus`) radial distribution benchmarks achieve `max |ΔV| <= 2.25e-9 pu` agreement between internal AC polar Newton-Raphson and independent `scipy.optimize.root(method="hybr")` (`min V_pu` `0.99192`, `0.99563`, `0.91309`).
  - **Side-by-Side Digital Twin Model Comparator (`compare_digital_twin_models`)**: Evaluates `Rint` (`3.4958 V`, `25.736 °C`, `EKF RMSE 2.2025 pp`, `UKF RMSE 2.2326 pp`), `1RC` (`3.6282 V`, `26.044 °C`, `EKF RMSE 2.4697 pp`, `UKF RMSE 2.4977 pp`), and `2RC` (`3.6366 V`, `26.097 °C`, `EKF RMSE 3.239 pp`, `UKF RMSE 3.272 pp`) with `0.0 kJ` thermal balance residuals on an identical `300s` (`dt=5s`) synthetic pulsed profile (simulation-only; not hardware-synchronized).
