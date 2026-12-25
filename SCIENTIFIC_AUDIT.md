# Independent sprint verification

## ZENNO 8.0 Canonical Power-System & Digital Twin Audit · 6 December 2026

Independent cross-solver verification (`bess/validation_lab.py`, `tests/test_zenno_enterprise_and_benchmarks.py`) cross-checked ZENNO's generalized Slack/PV/PQ polar Newton-Raphson power-flow solver against an independent `scipy.optimize.root(method="hybr")` formulation across three benchmark cases:

| Canonical Benchmark Case | Buses | AC NR Converged | MaxNR Residual (pu) | Max `|ΔV|` vs SciPy `hybr` (pu) | Converged Min Bus V (pu) |
|---|---:|---|---:|---:|---:|
| `analytical_2bus` | 2 | Yes | `4.97e-15` | `7.77e-16` | `0.99192` |
| `wscc_case9` | 9 | Yes | `1.68e-14` | `2.28e-13` | `0.99563` |
| `ieee_33bus` (Baran & Wu) | 33 | Yes | `7.47e-10` | `2.25e-09` | `0.91309` |

Side-by-side Digital Twin comparison (`compare_digital_twin_models`, identical `300s` synthetic pulsed profile, `dt=5s`, simulation-only disclaimer): `Rint` (`3.4958 V`, `25.736 °C`, `EKF RMSE 2.2025 pp`, `UKF RMSE 2.2326 pp`), `1RC` (`3.6282 V`, `26.044 °C`, `EKF RMSE 2.4697 pp`, `UKF RMSE 2.4977 pp`), `2RC` (`3.6366 V`, `26.097 °C`, `EKF RMSE 3.239 pp`, `UKF RMSE 3.272 pp`), all with `0.0 kJ` thermal balance residuals. Independent NEXUS `Auditor` parity checks (`tests/test_zenno_nexus_agents.py`) also confirm `0.0 kWh` ledger discrepancy against direct `bess.simulation.simulate` execution and catch tampered residuals (`> 1e-4 kWh`).

## Milestone 14 joint operating and tariff risk

Three fixed configurations used 100 draws with seed 14915, a distinct 40-draw selection pilot, and three deterministic physical disturbances outside the count. The synthetic INR pair holds the operating draws fixed and changes import-price uncertainty from 0% to 25% proportional shock standard deviation. Load, solar and price shocks use separate innovations and temporal autocorrelation of 0.65. The partial MSEDCL comparator holds regulated components fixed. The distributions are hypothetical.

| Study | Adaptive feasible | Robust feasible | Priced pairs | Robust minus adaptive mean | 80% tail mean of paired difference | Screened |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Operating risk only | 98 | 99 | 98 | −₹28.15 | +₹178.34 | Mean cost |
| Joint operating and synthetic price risk | 98 | 99 | 98 | −₹26.72 | +₹182.86 | Mean cost |
| Partial MSEDCL fixed schedule | 61 | 84 | 59 | +₹58.81 | +₹170.93 | None |

Both policies failed the combined stress in all three configurations. Adaptive served the load surge; robust failed it. Robust served the partial MSEDCL solar outage while adaptive failed, and both failed the synthetic solar outage. Neither met 90% under the partial tariff. The three named stresses use baseline rates, with price variation in the stochastic draws. Run `python -m examples.joint_risk --output joint-risk.json` to reproduce the evidence.

## Milestone 13 audit

Audit date 4 December 2026. Claim scope is the offline V4.0 research platform and published laboratory conditions.

## Release checkpoints

| Tagged source snapshot | Commit | Tests independently rerun | Result |
| --- | --- | ---: | --- |
| V1.0 Basic | `e37c3f5` | 70 | Passed |
| V2.0 Advanced | `9593d82` | 92 | Passed |
| V3.0 Ultra Advanced | `d59d6c5` | 111 | Passed |
| V4.0 Pro Max | `6a1d7b4` | 130 | Passed |
| Milestone 13 audit | Current checkpoint | 134 | Passed |

Each tagged tree was extracted separately and tested with its own code and fixtures. Existing release tags remain at their original commits.

## Equation, numerical and experimental evidence

- **Equation checks.** Battery AC power is positive on discharge. Charge efficiency multiplies input energy and discharge efficiency divides removal from storage. The ledger stores kWh and prices meter kWh. The reserve is above the physical energy floor. SOH means either available energy divided by nominal energy in the site model, or reference discharge Ah divided by the first measured reference Ah in cell research. These quantities support different applications.
- **Numerical checks.** The independent 15-minute fixture closes at 4 kWh, loses 0.28 kWh in conversion, exports 0.50 kWh, curtails 1.00 kWh and charges ₹197.06. Its energy residual is 1.11 × 10⁻¹⁶ kWh. The independent split-rate MSEDCL example charges ₹90.39. S3-A carries the past peak and receives only completed observations. S4 is one fixed battery schedule for all design cases. Pricing comparisons apply a common feasible denominator. Infeasible operation has diagnostic flows and no cost-based success classification.
- **Experimental UConn checks.** Capacity ML and the residual comparison use 11 held-out cells and 454 chronological forecasts. Train, validation and calibration use other cells. The direct Ridge test MAE is 0.1231 pp and hybrid is 0.1238 pp. Model choice was determined from validation results. Cell results were kept separate from pack dispatch and simulated financial benefit.
- **Independent TUM comparison.** The checksum-verified calendar sheet reports 17 conditions. For the named 25 °C, 50% storage SOC series, compare predictions anchored at the first reading at all 17 subsequent points within one year. The existing 2%/year empirical hypothesis was used unfitted. At 8,300.1 hours the series reported 97.2944% retention and the hypothesis predicted 98.1050%. Its MAE was 0.7774 pp versus 1.5868 pp for anchored persistence. This verifies the comparison on one published condition and reveals overprediction of final retention. No independent-cell uncertainty can be inferred from this condition-level series. [TUM calendar data](https://data.mendeley.com/datasets/kxh42bfgtj/1)
- **External scope.** The downloaded CityU and TUM dynamic-cycle artifacts do not match the UConn input contract and were not scored as model-transfer tests. PySAM and BLAST-Lite were absent from the verified Windows environment. No SAM numerical benchmark was executed.

## Final held-out INR experiment

Six fixed configurations used a shared seed schedule of 100 held-out draws and three separate disturbances per configuration. The optional S4 selection used its distinct pilot; no design parameters were refitted to these final evaluation outcomes. Reference conditions use a 75 kW import cap, zero export, a matched terminal target and four hourly intervals.

| Study | S3-A feasible | S4 feasible | Priced pairs | S4 minus S3-A mean |
| --- | ---: | ---: | ---: | ---: |
| Synthetic INR reference | 100 | 100 | 100 | −₹51.53 |
| Partial MSEDCL | 65 | 82 | 60 | +₹58.39 |
| Forecast bias | 92 | 97 | 92 | −₹95.15 |
| High hypothetical cycle wear | 99 | 99 | 99 | +₹7.12 |
| Reduced SOH to 60% | 99 | 99 | 99 | +₹25.21 |
| Zero forecast error | 100 | 100 | 100 | ₹0.00 within tolerance |

For synthetic INR, S1, S2, S3, S3-A, S4 and hindsight means were respectively ₹4,039.91, ₹3,228.06, ₹3,228.06, ₹3,247.88, ₹3,196.35 and ₹2,989.74 over each strategy's own feasible sample. Installed idle and no battery served 61 draws each, with ₹3,778.28 conditional mean decision cost. S4-minus-adaptive 80% VaR and CVaR were +₹65.45 and +₹143.44. The synthetic reference nominated a mean-cost candidate. The MSEDCL reference returned no candidate at its default requirements.

The synthetic USD studies remain reproducible under the original scripts and tags. No exchange rates entered the INR experiment. Neither S4 nor adaptive served the synthetic INR solar outage or combined stress. Adaptive served the demand surge that S4 missed. Under partial MSEDCL, S4 served the solar outage while adaptive still failed it. In the combined stress the hindsight optimizer was infeasible in both tariff configurations.

Run `python -m examples.scientific_audit --calendar PATH_TO_VERIFIED_TUM_WORKBOOK --output audit.json --reference inr-reference.json`. Omitting the workbook runs the engineering checks and INR experiments without the TUM comparison. See [dataset card](DATASET_CARD.md) and [limitations](KNOWN_LIMITATIONS.md).
