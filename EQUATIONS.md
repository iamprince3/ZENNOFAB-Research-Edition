# Equations and engineering conventions

## ZENNO 8.0 Independent Power System Benchmarks, Network Dispatch & Scope 2 Carbon (`bess.validation_lab`)

- **Generalized Slack / PV / PQ AC Polar Newton-Raphson & Independent SciPy Cross-Check (`solve_canonical_benchmark_ac`)**:
  - Nodal power injections at bus `i`: `P_i = Σ_j |V_i||V_j|(G_ij cos θ_ij + B_ij sin θ_ij)` and `Q_i = Σ_j |V_i||V_j|(G_ij sin θ_ij − B_ij cos θ_ij)`, including shunt conductances/susceptances and off-nominal transformer tap/phase-shift ratios (`tap * exp(1j * shift_rad)`).
  - Unknown vector `[δ_non_slack ; |V|_PQ]` updates via damped Newton-Raphson until `max(|ΔP|, |ΔQ|) < 1e-9 pu`, and is verified independently against `scipy.optimize.root(method="hybr")`.
- **Sequential Multi-Step AC Network Analysis (`run_timeseries_network_analysis`)**:
  - Scales base nodal loads across horizon intervals `t = 0..T-1`, solves converged AC polar Newton-Raphson per interval, tracks min/max bus voltages (`pu`), total active losses (`kW`), and thermal branch utilization (`S_ij / S_rate × 100%`).
- **Staged Network-Constrained Energy Dispatch (`solve_network_constrained_dispatch`)**:
  - Solves HiGHS economic MILP dispatch (`S3`), replays battery + site flows through hourly AC Newton-Raphson feasibility checks, and iteratively tightens grid import/export limits if branch thermal (`> 100%`) or voltage (`< 0.95` or `> 1.05 pu`) violations occur; explicitly disclosed as a staged feasibility loop rather than a single global MINLP AC-OPF.
- **Operational Scope 2 Carbon Proxy (`estimate_operational_carbon`)**:
  - `CO2e_kg = E_grid_import_kWh × EF_kg_co2e_per_kWh` (default proxy `0.716 kg CO2e/kWh`, CEA reference proxy, with `±20%` sensitivity range); strictly excludes cradle-to-grave battery manufacturing and carries an explicit non-certification notice.
- **Serial Load Autocorrelation Disclosure (`zenno.enterprise.run_research_experiment`)**:
  - Computes sample lag-1 Pearson autocorrelation `r1 = corr(L_{0..T-2}, L_{1..T-1})` across chronological site load series to suppress naive i.i.d. statistical significance claims on correlated profiles.

## ZENNO 4.0 Battery Digital Twin (ECM, lumped thermal & causal SOC)

- **Electrical Equivalent Circuit (`bess.digital_twin.step_ecm_thermal`)**:
  - Consistent DC terminal current sign (`I_dc > 0` discharges, `I_dc < 0` charges), separate from AC PCS inverter efficiency (`η_c`, `η_d`) in `bess.battery`.
  - Effective capacity `Q_eff = Q_nom × SOH`; coulombic step `SOC_{k+1} = clamp(SOC_k − I_eff·Δt / (3600·Q_eff), 0, 1)` where `I_eff = I_dc` (discharge) or `η_coul · I_dc` (charge).
  - Exact ZOH RC polarization states: `v_rc,j[k+1] = a_j·v_rc,j[k] + R_j·(1 − a_j)·I_dc` with `a_j = exp(−Δt / (R_j·C_j))` (`Rint` sets `R1=R2=0`; `1RC` uses `(R1, C1)`; `2RC` adds `(R2, C2)`).
  - Temperature-adjusted series resistance `R_0(T) = R_0,ref · exp(−α_T · (T − T_ref))` (`T` clamped safely in `[−20, 75] °C`).
  - Terminal voltage: `V_term = N_series · (OCV(SOC) − I_dc·R_0(T) − v_rc1 − v_rc2)` where `OCV(SOC)` (`LFP` or `NMC` smooth monotonic curve, or custom monotonic table) satisfies `dOCV/dSOC > 0`.
- **Lumped Electro-Thermal Node**:
  - Irreversible Joule heating: `Q_irrev = N_series · (I_dc²·R_0(T) + Σ (v_rc,mid,j² / R_j))`. Reversible entropic heat (`−I·T_K·dU/dT`) is disabled by default unless calibrated coefficient is provided.
  - Exact first-order thermal ODE update: `T_{k+1} = T_amb + (T_k − T_amb)·exp(−Δt/(R_th·C_th)) + R_th·Q_gen·(1 − exp(−Δt/(R_th·C_th)))`. Exact step energy residual equals `Q_gen·Δt − C_th·(T_{k+1} − T_k) − Q_rejected`.
- **Strictly Causal SOC Observers (`compare_soc_estimators`)**:
  - Step `k` assimilates ONLY `(I_k, V_k, T_k)`. `EKF` uses Joseph-form covariance update `(I − KH)P(I − KH)^T + KRK^T`; `UKF` uses scaled sigma points (`2n+1`) with Cholesky propagation; both enforce symmetric positive-definite eigenvalue clamping (`>= 1e-12`).
- **Bounded Parameter Identification (`identify_ecm_parameters`)**:
  - Minimizes terminal voltage residuals via bounded Trust-Region Reflective (`scipy.optimize.least_squares`) over `[R_0, R_1, τ_1]` (`C_1 = τ_1 / R_1`) on chronological `[0 : split]` telemetry driven by measured `(I_k, T_k)` and evaluates generalization strictly on untouched `[split : N]` holdout samples.

## ZENNO 3.0 Energy Planning Intelligence (sizing, lifecycle DCF & Pareto)

- **Three-Tier Capacity Decomposition (`bess.planning.size_battery`)**:
  - Usable energy target (kWh): `E_usable_req = max(E_peak_shave, E_backup, E_solar_capture) + E_reserve`, where peak-shaving internal requirement sums `max(0, net_load_t − P_target) × dt / η_d`, backup autonomy requires `P_critical × H_backup / η_d`, and surplus solar capture requires `Σ max(0, PV_t − load_t) × dt × capture_frac × η_c`.
  - Available capacity at active SOH: `E_avail = E_usable_req / (SOC_max − SOC_min)`.
  - Nominal nameplate capacity (`SOH = 1.0`): `E_nom = max(E_avail / SOH, P_c / (C_c · SOH), P_d / (C_d · SOH), P_max · H_min / ((SOC_max − SOC_min) · SOH))`.
  - Every recommended size passes independent verification through `bess.dispatch.dispatch` + `bess.simulation.simulate` under configured `GridLimits`.
- **Annualization & Anti-Double-Counting Lifecycle Economics (`bess.planning.evaluate_lifecycle`)**:
  - Annualized energy expenditure = `(import_cost − export_credit) × (8760 / window_hours)`; annualized peak demand = `peak_kw × demand_rate × 12` when `window_hours < 720` (12 monthly billing peaks/year), avoiding spurious 2,190× multiplication on short diagnostic clips. Optional `require_min_window_hours` strictly rejects short windows.
  - Year-0 `CF_0 = −CAPEX` (`CAPEX = CAPEX_batt + CAPEX_pcs + CAPEX_solar + CAPEX_bos`); Year `t` cash flow `CF_t = Net_Savings_t − OM_t − Replacement_t + Residual_t`. Discrete `replacement_year` CAPEX and continuous modeled wear cost are strictly mutually exclusive (`anti-double-counting`).
  - `NPV = Σ CF_t / (1 + r)^t`. `IRR` is reported only when discounted cash flows exhibit a unique root via Brent bisection (`brentq`) across `[-90%, +500%]`; zero-crossings of 0 or ≥ 2 report unavailable/non-unique status cleanly. `LCOS = Discounted_Storage_Cost / Discounted_Discharged_AC_kWh` (withheld if discharged kWh = 0). `CRF = r(1 + r)^N / ((1 + r)^N − 1)`.
- **Multi-Objective Capacity Pareto (`bess.planning.optimize_capacity_pareto`)**:
  - Exhaustive discrete evaluation across bounded combinations of `(E_nom, P_max, solar_scale)` via AC-verified dispatch, computing nondominated Pareto points over `[Annualized_Total_System_Cost, Grid_Import_kWh, Peak_Import_kW, EFC]`.

## Studio settlement and held-out risk

For each feasible Studio ledger, study-window settlement is import energy multiplied by interval price and summed over the run, minus export energy multiplied by its credit, plus peak import power multiplied by the window demand rate. The Studio reports a scheduled-minus-baseline financial difference only when both ledgers are feasible and scheduled ending storage matches starting storage within `1e-7` kWh. Its illustrative demand charge applies once per window. Aging expense and capital recovery are outside this Studio settlement.

The joint synthetic risk study samples load, solar and tariff with separate innovations. For each normalized shock series, the next shock is the old shock times 0.65 plus an independent standard-normal draw times `sqrt(1 - 0.65²)`. Import rates multiply their base by `max(0, 1 + σ × shock)` and are floored at the export credit. In the joint custom-INR study `σ = 0.25`. Fixed regulated import rates use `σ = 0`. Reported feasibility divides feasible outcomes by all attempted draws. The mean and upper-tail cost differences use only shared, feasible priced draws.

## Capacity forecasting and evidence boundary

Observed capacity-based SOH at diagnostic t equals discharge Ah divided by that cell's first valid reference discharge Ah. The prediction target is the next scheduled capacity checkup. Predictors use completed diagnostics only, including current SOH, the preceding measured difference and trailing time and Ah throughput. The empirical forecast subtracts estimated calendar and cycle fade using trailing exposure as a future proxy. Hybrid residual Ridge adds a regression trained on the measured minus empirical difference and clips the result to [0, min(1,current SOH)]. Experimental predictions do not enter the AC energy transition.

INR studies use hypothetical off-peak ₹7/kWh, peak ₹12/kWh, export ₹2/kWh, ₹35/kW once per study window, and replacement ₹18,000 per nominal kWh. These are independently specified amounts. The MSEDCL option continues to use scoped partial import settlement and a stated power factor.

## Milestone 10 finite-scenario robust dispatch

At each interval t, choose one pair of nonnegative AC charge and discharge powers (cₜ,dₜ) for every design realization s. A binary direction variable forces at most one direction. Energy evolves as Eₜ₊₁ = Eₜ + Δt(η_c cₜ − dₜ/η_d). E₀ and E_T are matched to the same starting inventory. Both endpoints and every intermediate state respect the physical floor plus reserve R. The upper SOC bound is unchanged. The c and d limits subtract their corresponding headroom settings from the equipment ratings.

For realization s, net import request is Nₛₜ = Lₛₜ − PVₛₜ + cₜ − dₜ. If the utility cap is finite, impose Nₛₜ ≤ G_import − H_import. When the export cap is finite, impose Nₛₜ ≥ −(G_export + PVₛₜ), reflecting the amount of optional solar curtailment available. A single meter settlement imports max(Nₛₜ,0), exports available surplus up to the export cap, and curtails only the remaining solar energy. The bill variable is bounded below by the maximum of the import price line, export price line and finite export-credit floor in the earlier dispatch equations. Peak billed import uses Pₛ ≥ max(0,Nₛₜ) for all intervals.

Let Cₛ be settled bill plus incremental wear (calendar exposure above idle at the same realized temperature and aging coefficients, plus discharge wear). The calendar contribution is linear in the trapezoidal interval-average stored energy above the starting inventory. The cycle term is linear in discharged internal kWh. S4 minimizes an epigraph z with z ≥ Cₛ for every design point. That is a finite-set minimax objective. The single schedule provides full non-anticipativity by construction. Grid settlement and financial values are consequences of the realization.

Mean cost uses equal point weights 1/n. Mean–CVaR minimizes (1−λ) mean(Cₛ) + λ CVaR_α(Cₛ). In the MILP the upper-tail term is η + sum(uₛ)/(n(1−α)) with uₛ ≥ Cₛ−η and uₛ ≥0. Positive cost is expenditure. The empirical VaR is the ranked quantile and CVaR is the average of the worst tail with a fractional boundary observation when necessary. Tail cost uses the user's selected α. A paired cost change is candidate minus reference, so positive means added expense.

Numerical certification checks HiGHS optimal status, signed-power reconciliation within 1e−7 kW, independent design replay, terminal energy and balance residual within 1e−7 kWh, and objective agreement within 1e−6 currency units absolute or 1e−9 relative. A failed check withholds the candidate. The optional headroom constraints are distinct from the scenario objective. Their effect on held-out feasibility is measured at original physical limits. Minimum observed grid margin is also reported on priced cases.

## Milestone 09 receding horizon

At start time t, the optimizer sees the issued forecast, verified energy E_t, and previous realized import peak P_past. It can see interval j's meter values only when j has ended, including the immediately preceding interval when its end equals t. The current interval's realized conditions are first used to settle the current command. When a revision is due, for each load, solar or price series use the most recent completed interval with a positive issued value. Multiply the remaining issued values by (measured value ÷ issued value) at that interval. Keep the issued series if no such interval exists. Clip price at the applicable export credit. Forecast cell temperature and wear parameters remain the issued assumptions. Hindsight alone uses realized values of these parameters during optimization.

Optimize the same S3 objective and constraints over t through T. Set the peak variable lower bound to P_past, so a peak already incurred cannot be avoided. The demand term is paid once during full replay. Fix energy at the actual start E_t and at E_target only at the final boundary T. Check backward reachability using the efficiency-adjusted energy transfer and grid-limited feasible power bounds. Execute the first action d_t − c_t and check the AC ledger. A terminal miss is actual ending energy minus target energy. Requested SOC can be conditional when charging is insufficient. That state cannot initialize a subsequent adaptive solve.

For two feasible, priced schedules on the same draw, improvement = frozen S3 operating cost − adaptive S3 operating cost. Loss = −improvement. Regret = policy operating cost − feasible hindsight S3 operating cost under the same physical constraints and final state. Unit and confidence conventions follow Milestone 08. Report the unconditional mean only if every outcome is priced. Otherwise report conditional means with sample counts and paired differences separately. Recovery rate = number of frozen failures that adaptive serves ÷ all frozen failures. A separate count reports frozen-feasible cases lost by adaptive. A zero denominator is unavailable. Expected unserved load requires usable full-window ledgers for every case. For truncated or conditional trajectories, keep the observed diagnostic amount and coverage without extrapolating.

## Milestone 08 forecast and risk equations

For fractional error level σ, signed bias b and correlation ρ, draw z₀ from a standard normal distribution and update zₜ₊₁ = ρzₜ + √(1−ρ²)εₜ with independent standard-normal εₜ. Realized power is forecast power × max(0, 1 + b + σzₜ). Positive bias means the realized level tends to exceed the forecast. Zero forecast solar stays zero under this proportional model. Each draw gives independent load and solar shock paths. Calendar and cycle coefficients receive separate clipped multiplicative Gaussian deviations per window. Temperature receives a clipped additive deviation in [10,40] °C. Optional custom import-price errors use the same serial model with an export-credit floor. Forecast error is realized minus forecast. MAE averages its absolute value and RMSE is the square root of its mean square.

Let B be the settled utility cost, C the calendar wear cost of the schedule and Y its incremental cycle wear cost. C_idle uses the starting SOC throughout with the same realized aging assumptions. The dispatch decision cost is B + Y + C − C_idle. The installed-total cost is B + C + Y. No battery incurs B only. Subtracting the same C_idle from every candidate leaves the S3 minimizer unchanged. With fixed battery parameters and an exact energy target, supply shortfalls can make terminal SOC merely conditional on the requested flow. The unsupplied energy is reported separately.

Loss is dispatch decision cost minus the installed-idle utility cost, with positive loss meaning the decision cost more. Regret is decision cost minus the hindsight S3 decision cost using the same realization, limits and terminal state. Mean, median, population SD, p05, p95 and worst cost use feasible priced cases only. Benefit frequency and loss tails use feasible priced dispatch/idle pairs. Regret uses feasible priced dispatch/oracle pairs. VaR at confidence α is the empirical quantile with rank ceil(αn) in increasing order. CVaR uses the mean of the upper (1−α)n observations, weighting the boundary observation fractionally. A negative tail loss means modeled savings even within that sampled tail. All fit and risk metrics exclude deterministic stresses.

MSEDCL partial import charge equals imported kWh ÷ assumed power factor × [8.44 × (1 + seasonal ToD adjustment) + 0.81] INR. kVAh approximates apparent energy; a monthly kVA demand charge refers to apparent power instead. Accumulate the applicable rate proportionally for intervals crossing local tariff boundaries at constant power. The model never converts INR to USD.

## Day 07 dispatch and settlement

Each interval lasts h hours. L and S are available site load and solar in kW. The solver chooses nonnegative AC charging power c, discharging power d, end energy E in kWh and a binary charge-mode indicator z. The replay receives signed power d − c. The following constraints apply at each interval.

- 0 ≤ c ≤ z × charge rating and 0 ≤ d ≤ (1 − z) × discharge rating. Only one direction can operate.
- E = E_previous + h(η_charge c − d/η_discharge). Both endpoints obey the existing SOH-scaled energy window. The initial state is supplied and the last E equals the terminal SOC times available capacity.
- Requested net import N = L − S + c − d. Impose N ≤ import cap and N ≥ −export cap − S when those caps exist. The latter permits curtailing at most the available PV. The existing meter imports max(N,0), exports min(max(−N,0), export cap), and curtails the remaining surplus. A single signed N prevents simultaneous meter directions.
- For import price a ≥ export credit b ≥ 0, energy expenditure in USD is h × max(aN, bN, −b × export cap). Omit the last term for unrestricted export. This piecewise formula prices imports, credits allowed exports and assigns zero extra credit to curtailed PV. A solver variable bounded below by those lines gives the exact expenditure when minimized.
- Peak P ≥ 0 and P ≥ N in every interval. Total bill B = sum of interval expenditure + rP, with r in USD/kW **once for the modeled billing window**. Reported peak is always measured from the replay, including when r = 0.
- S2 minimizes B. S3 minimizes B + W. W = replacement USD per nominal kWh × nominal kWh × (calendar fade + incremental cycle fade). The Day 06 model uses discharged internal energy for EFC and trapezoidal endpoint SOC for calendar exposure. At fixed 25 °C both terms are linear in E and d. The solver omits constant terms during minimization and restores them before comparing its objective against the replay.
- S1 tracks L − S, bounded by available charge/discharge power, grid caps and the energy needed to finish at the target. Working backward from the terminal state gives the reachable energy interval for each step. This rule can increase peak demand when it has to replenish energy late.

Gross savings = feasible no-battery bill − strategy bill. Net operating benefit = gross savings − W. W already prices capacity loss, including calendar aging while idle. Capital investment, actual replacement payments, finance, taxes and other O&M costs are outside the calculation. Savings require equal starting and ending battery energy. The solver-to-replay power and terminal energy tolerances are 1e−7 kW and kWh respectively. Objective agreement uses 1e−6 USD absolute or 1e−9 relative tolerance. The energy simulator retains its original tighter physical checks.

## Model boundary and symbols

The AC meter is the electrical boundary. Stored energy represents an internal battery energy inventory. Charge and discharge efficiencies lump directional conversion losses between those two points.

| Symbol | Meaning | Units and domain |
| --- | --- | --- |
| `P` | Constant AC meter power during a step | kW. Positive exports, negative imports, zero idles |
| `dt` | Interval duration | Hours, strictly positive. Divide minutes by 60 or seconds by 3,600 |
| `E_nom` | Reference full-charge energy capacity at SOH of 1 | kWh, strictly positive |
| `h` | Energy-based SOH supplied by the caller | Fraction in (0, 1] |
| `E_avail` | Full-charge energy capacity at the configured SOH | kWh |
| `E_start`, `E_end` | Internal energy at the interval boundaries | kWh |
| `s_min`, `s_max` | Allowed SOC bounds | Fractions with 0 ≤ s_min < s_max ≤ 1 |
| `eta_c`, `eta_d` | Charge and discharge efficiencies | Fractions in (0, 1] |
| `P_c,max`, `P_d,max` | Charge and discharge AC power limits | kW, strictly positive magnitudes |

## Available capacity and SOC

```text
E_avail = h × E_nom
SOC(E)  = E / E_avail
E_min   = s_min × E_avail
E_max   = s_max × E_avail
```

SOH is retained full-charge **energy** capacity divided by its reference value. SOC tells you how full the battery is relative to that available capacity. A fresh 100 kWh battery at 40 kWh is 40% full. At 80% SOH, the same stored 40 kWh is 50% of the 80 kWh available. With limits of 10% and 90%, the permitted stored energy is 8–72 kWh and the operating window is 64 kWh wide. Comparing energy-based SOH across measurements requires a consistent test protocol. Ampere-hours measure charge and require voltage information to infer energy.

## Energy transfer and losses

```text
E_import = max(−P, 0) × dt
E_export = max( P, 0) × dt
E_added  = eta_c × E_import
E_drawn  = E_export / eta_d
E_end    = E_start + E_added − E_drawn
E_loss   = (E_import − E_added) + (E_drawn − E_export)
```

Multiplying kW by hours yields kWh. A 20 kWh AC import at 90% efficiency stores 18 kWh and loses 2 kWh. To deliver 14.4 kWh to the AC meter at 80% discharge efficiency, the battery gives up 18 kWh, of which 3.6 kWh is lost. Dividing by efficiency answers how much internal energy is required for the requested export.

```text
E_start + E_import = E_end + E_export + E_loss
residual = E_import − E_export − E_loss − (E_end − E_start)
round-trip efficiency = E_export,total / E_import,total = eta_c × eta_d
```

The residual should be zero to floating-point accuracy. The round-trip formula applies when imported energy is positive, the battery ends at its starting energy, and the efficiencies are fixed with no other losses. In this example the product is 72%, and 20 − 14.4 = 5.6 kWh is the total conversion loss.

## Bounds and assumptions

- Require `−P_c,max ≤ P ≤ P_d,max` and both stored energy endpoints within `[E_min, E_max]`. A terminal endpoint can be snapped to the nearest boundary when the excess is at most four floating-point spacings at `E_avail` (`4 * math.ulp(E_avail)`). Any resulting accounting discrepancy is visible in the residual. Larger violations and out-of-window initial conditions are rejected.
- Use one signed power per step, with one direction and constant power. The resulting stored energy is monotonic within each step, so checking the endpoints covers this model’s in-step SOC window.
- Keep SOH, the efficiencies and the power ratings fixed during a run. Aging, self-discharge, auxiliary loads, thermal effects, voltage and current constraints, and efficiency variation with operating point are outside the Day 01 model. An idle interval therefore leaves energy unchanged.
- Use the default efficiencies of 1.0 and full SOC window as mathematical idealizations. The example uses illustrative parameters. Applying the model to an asset requires measured parameters and validation against the same meter boundary.

## Day 02 site time series

Each interval starts at its timestamp and ends at the next interval boundary. A run uses one configurable, positive interval duration. All timestamps are timezone-aware UTC and contiguous. Load, solar and the battery schedule are interval-average AC power in kW and are treated as constant within the interval. Load and solar are nonnegative magnitudes. Battery power preserves the Day 01 sign convention. Its positive direction supplies the site from the battery's AC terminals.

```text
E_load = P_load × dt
E_solar = P_solar × dt
E_utility_net_import = E_load − E_solar + E_battery_AC_charge − E_battery_AC_discharge
E_utility_import = max(E_utility_net_import, 0)
E_utility_export = max(−E_utility_net_import, 0)
```

The battery's AC charge and discharge energies are the Day 01 step's meter flows. Utility and battery meters are different points in the AC system. A discharge can serve the load while the utility still supplies the remainder. Charging can use local solar, utility energy, or both. The no-battery baseline sets both battery flows, battery loss and storage change to zero.

```text
E_solar + E_utility_import
    = E_load + E_utility_export + E_battery_loss + (E_end − E_start)
```

This conservation check applies to one interval and to the horizon. For the horizon, sum each interval's consumption, generation, import, export and conversion loss separately. Use final minus initial stored energy for the horizon storage term. The reported residual is the left side minus the right side. It can differ from zero at floating-point precision.

These equations describe the unrestricted configuration, which remains the default. The constrained equations below add interconnection limits and curtailment. A battery schedule is prescribed and receives the same power, efficiency and SOC checks as Day 01.

## Worked synthetic example

The input uses 24 one-hour intervals on 4 December 2026 UTC, an artificial industrial load and a simple artificial solar profile. The illustrative 100 kWh battery has 80% SOH, so its available capacity is 80 kWh. It starts at 40 kWh, or 50% SOC.

| Interval start (UTC) | Load | Solar | Battery AC request | Utility flow with battery | End stored energy |
| --- | ---: | ---: | ---: | ---: | ---: |
| 12:00 | 70 kW | 80 kW | −10 kW | 0 kWh | 49 kWh |
| 18:00 | 50 kW | 0 kW | +7.2 kW | 42.8 kWh import | 40 kWh |

At noon, 10 kWh of excess solar charges the battery. At 90% charge efficiency, 9 kWh enter storage and 1 kWh is lost. At 18:00, the battery draws 9 kWh from storage and delivers 7.2 kWh at 80% discharge efficiency. That leaves 42.8 kWh for the utility to supply and accounts for another 1.8 kWh of loss. Baseline utility flows in those two intervals are 10 kWh of export and 50 kWh of import, respectively.

Over the day, the site consumes 1,320 kWh and generates 480 kWh. With the schedule it imports 892.8 kWh and exports 50 kWh, so `480 + 892.8 = 1320 + 50 + 2.8` kWh. It ends at its starting SOC. These are simulated values from generated inputs. The example contains no measured load, solar, battery or meter values.

## Day 03 utilization and performance

| Quantity | Definition | Units |
| --- | --- | --- |
| Operating energy window | `E_max − E_min` at the specified SOH | kWh |
| Depth of discharge (DoD) at time t | `1 − SOC(t)`, measured down from full available capacity | Fraction |
| Maximum DoD | `1 − min(SOC)`, including the reporting window's initial and final states | Fraction |
| SOC swing | `max(SOC) − min(SOC)`. It measures the span used during the window. | Fraction or percentage-point difference |
| Nominal charge and discharge rates | `max(−P_battery_AC, 0) / E_nom` and `max(P_battery_AC, 0) / E_nom` | h⁻¹ |
| AC-side throughput | Sum of battery AC-terminal charge and discharge energy magnitudes | kWh |
| Battery-side throughput | Sum of internal charge energy `E_added` and internal discharge energy `E_drawn` | kWh |
| Equivalent full cycles (EFC) | Cumulative battery-side discharge energy `sum(E_drawn) / E_nom` | Dimensionless count |
| Utilization | Hours scheduled at nonzero battery power divided by covered hours | Fraction |
| Grid peak demand | Largest interval-average utility import `E_utility_import / dt` | kW |
| Conversion loss | Sum of the modeled charge and discharge losses | kWh |

SOC and DoD use the SOH-adjusted capacity. Rates and EFC use the original nominal energy rating, even when SOH falls. True cell C-rate uses cell current in amperes divided by cell charge capacity in ampere-hours. The reported AC kW/kWh rates give a system-level measure without a cell current or voltage model. Throughput adds both directions. EFC uses only the discharged direction and is a utilization total. It makes no prediction about future SOH or life.

The AC-side throughput uses the battery's AC terminals, which are separate from the site's utility meter. Internal transfers use the charge and discharge values already calculated by the battery step. A state snapped to an SOC bound retains its original transfer ledger, and the small numerical discrepancy remains visible in the balance residual. The two supplied power profiles and the battery schedule still use average power held constant per interval.

Reporting covers the whole simulation and each UTC calendar day with data. A day's utilization divides by simulated hours in that day, including idle hours, so partial days can be compared with the denominator visible. If a simulation interval crosses midnight, split its energy and active time in proportion to the duration on each side. Stored energy at midnight is interpolated between the interval endpoints. The grid peak is an interval average, so shorter unmodeled spikes are outside its resolution.

### Round-trip efficiency eligibility

Compute `AC discharge energy / AC charge energy` for a reporting window that returns to its starting stored energy with matched internal charge and discharge. Both AC directions must be positive and AC discharge must be no greater than AC charge. Set `resolution = 16 × ulp(E_avail)`. Each internal direction must exceed that resolution. Both the absolute change in stored energy and the absolute difference between cumulative internal charge and discharge must be at most the smaller of `resolution` and `10⁻⁹ × min(internal charge, internal discharge)`. The test rejects net inventory changes and transfers too small for a meaningful closed cycle.

Unmatched and idle windows return `None`. A cycle can cover only part of the SOC range and still qualify if the inventory is matched. A cycle that closes across midnight can qualify for the horizon even if either day is unmatched. The model does not infer subcycles or credit energy left in storage to exports. Numerical regression tests use an absolute tolerance of `1e-12` for the hand-worked fixtures.

### Worked metrics

For the synthetic 100 kWh system above, SOH of 80% gives 80 kWh of available capacity and a 64 kWh operating window. The midday charge and evening discharge give the following calculations.

| Metric | Hand calculation |
| --- | --- |
| AC throughput | `10 + 7.2 = 17.2 kWh` |
| Battery-side throughput | `9 + 9 = 18.0 kWh` |
| EFC | `9 / 100 = 0.09` |
| Round-trip efficiency | `7.2 / 10 = 72%` with matching 40 kWh endpoints |
| Maximum DoD and SOC swing | `1 − 40/80 = 50%` and `(49 − 40)/80 = 11.25` percentage points |
| Utilization | `2 / 24 = 8.33%` for two active hours |
| Peak AC energy rates | `10 / 100 = 0.100 h⁻¹` charging and `7.2 / 100 = 0.072 h⁻¹` discharging |
| Grid peak and loss | `60 kW` in the morning before solar, and `1.0 + 1.8 = 2.8 kWh` of battery loss |

For an open-cycle check, charge at 20 kW for 15 minutes, then discharge at 8 kW for 15 minutes. At the same efficiencies, AC flows are 5 kWh in and 2 kWh out, with 4.5 kWh added and 2.5 kWh drawn internally. Stored energy increases by 2 kWh, conversion loss is 1 kWh, and efficiency is unavailable for the window. EFC is `2.5/100 = 0.025`.

## Day 04 constrained utility exchange

Let `N = E_load − E_solar + E_battery_AC_charge − E_battery_AC_discharge` be the site's net energy request with all PV available. Set the import and export energy caps to their respective power limits multiplied by `dt`. An unspecified direction has no cap. A zero-export connection has an export cap of exactly zero.

| Condition | Utility flows and unresolved energy |
| --- | --- |
| `N ≥ 0` | Import the smaller of `N` and the import energy cap. Export is zero. Assign any shortfall to unserved scheduled charging up to the requested AC charging energy, then to unserved site load. |
| `N < 0` | Export the smaller of `−N` and the export energy cap. Import is zero. Curtail PV up to the lesser of the remaining surplus and available solar generation. Any residual surplus is unallocated. |

Unallocated surplus means the prescribed battery discharge cannot be placed after curtailing the available PV. The battery command is kept as given. The simulator reports unresolved load, charging and surplus separately, even if the diagnostic ledger balances. An import or surplus gap within both four floating-point spacings of its required energy and `10⁻¹²` of that energy is treated as numerical roundoff and remains visible in the residual. Grid energy itself is capped exactly in the computed interval ledger.

```text
E_solar_used = E_solar − E_curtailed
E_load_served = E_load − E_unserved_load
E_solar_used + E_utility_import
  = E_load_served + E_utility_export + E_battery_loss + (E_end − E_start)
    − E_unserved_charge + E_unallocated_surplus
```

The residual is the left side minus the right side, for each interval and the horizon. Battery loss and storage change use the scheduled battery powers. When the site is infeasible, those values are conditional and the two schedule-gap terms account for the missing source or destination. A zero residual verifies bookkeeping and a separate feasibility check verifies whether the schedule can operate. Any grid-infeasible replay suppresses round-trip efficiency. Physically invalid battery power or SOC still stops the simulation with a timestamped error.

Renewable utilization is `E_solar_used / E_solar` over the horizon, with no value when available solar is zero. It measures the fraction of potential solar generation admitted at the site, including exported energy. It does not track the fraction of load served by solar or the origin of energy later discharged by the battery.

### AC-side and battery-side rates

The two boundaries use the same nominal capacity denominator and report inverse hours. The AC charge and discharge rates are `max(−P_battery_AC, 0) / E_nom` and `max(P_battery_AC, 0) / E_nom`. The battery-side rates are `(E_added / dt) / E_nom` and `(E_drawn / dt) / E_nom`. The internal charging rate is lower than the corresponding AC rate when charging incurs loss. The internal discharge rate is higher than the corresponding AC rate when discharging incurs loss. These are energy-based power rates. Calculating cell C-rate requires current and charge capacity in ampere-hours.

### Worked constrained scenarios

- **Excess solar, one hour.** With 110 kW of available PV, 40 kW of load, 20 kW of scheduled AC charging, and a 20 kW export cap, the site has 50 kWh of net surplus. It exports 20 kWh and curtails 30 kWh. The battery stores 18 kWh and loses 2 kWh. The ledger closes as `110 = 40 + 20 + 30 + 18 + 2`. At 15 minutes, the corresponding export and curtailment are 5 and 7.5 kWh.
- **Limited import.** For 15 minutes with 80 kW of demand, 10 kW of solar and a 60 kW import cap, the no-battery case serves `2.5 + 15 = 17.5 kWh` of the 20 kWh demand. Unserved load is 2.5 kWh. In the scheduled case, 14.4 kW of AC discharge reduces utility demand to 55.6 kW and the load is fully served.
- **Infeasible discharge.** With 110 kW of available PV, 40 kW of load, 50 kW of battery discharge and zero export over one hour, curtailing all 110 kWh of PV leaves 10 kWh of battery output without a destination. The requested 50 kWh of AC output draws `50 / 0.8 = 62.5 kWh` from storage, with 12.5 kWh loss. The replay flags infeasibility and exposes the 10 kWh surplus explicitly.
- **Reduced SOH.** A 100 kWh rating and 60% SOH give 60 kWh available. From 30 kWh, a 20 kW AC charge over one hour adds 18 kWh. A later 14.4 kW AC discharge draws 18 kWh and returns to the start. SOC ranges from 50% to 80%, maximum DoD is 50%, and SOC swing is 30 percentage points. AC rates are 0.200 and 0.144 h⁻¹, while both battery-side rates are 0.180 h⁻¹.

The examples are synthetic. Limits apply to interval-average AC power and are constant throughout each run. The model assumes PV can be reduced continuously between zero and available output and represents battery unavailability for the whole scenario. It does not model subinterval excursions, ramp limits, tariffs, reactive power, or islanding and protection behavior.

## Day 06 degradation post-processing

The aging engine reads a feasible battery replay. It does not feed capacity fade back into that replay. Battery conversion loss in kWh is energy dissipated in operation. Capacity loss in kWh describes a reduction in the battery's estimated full-charge energy rating. Capacity loss never appears as an extra sink in the energy balance.

| Quantity | Equation | Units |
| --- | --- | --- |
| Elapsed exposure `H` | `sum(dt_h)` | Hours |
| SOC exposure `S` | `sum(dt_h × (SOC_start + SOC_end) / 2)` | SOC-fraction hours |
| Internal throughput | `sum(E_added) + sum(E_drawn)` | kWh |
| Equivalent full cycles `N` | `sum(E_drawn) / E_nom` | Count |
| Calendar temperature factor `f_T` | `Q10^((T_C − 25) / 10)` | Dimensionless |
| Weighted exposure `Y` | `((1 − a/2) × H + a × S) / 8760` | Years, using a 365-day year |
| Calendar fade `L_cal` | `k_cal × Y × f_T` | Fraction of nominal capacity |
| Incremental cycle fade `L_cyc` | `k_cyc × N` | Fraction of nominal capacity |
| Estimated incremental capacity loss | `E_nom × (L_cal + L_cyc)` | kWh of capacity |
| Projected energy-based SOH | `SOH_initial − L_cal − L_cyc` | Fraction of nominal capacity |
| Optional degradation cost proxy | `capacity loss × assumed replacement cost per nominal kWh` | USD |

The model averages each interval's starting and ending SOC because constant battery power and fixed efficiency give a linear stored-energy trajectory within that interval. At 50% SOC, the weight is one. The slope `a` changes that weight by `a × (SOC − 0.5)`. `Q10` changes the calendar rate for a 10 °C increase from the 25 °C reference. The effective cell temperature is an input held constant for the entire calculation. Temperature, SOC, depth of discharge and current have no separate effects on the cycle coefficient in this baseline.

Calendar aging applies to all elapsed time, including hours when the battery cycles. The cycle coefficient represents only additional wear above that calendar background. Use a calendar-adjusted cycle coefficient if fitting future data. A gross fade-per-cycle estimate that already includes calendar loss would double-count aging. The engine uses internal discharge once for EFC. The charge term is included only in throughput and matching checks.

The defaults are hypothetical. `k_cal = 0.02/year` at the reference conditions, `k_cyc = 0.00004/EFC`, `Q10 = 2` and `a = 1`. An assumed dollar value per kWh gives a proportional wear cost. It is not a cash flow, a replacement event, or a commercial quote.

### Analysis bounds

- The hypothetical baseline accepts effective cell temperatures of 10–40 °C, `Q10` of 1–4, and slopes of 0–2. These are software guardrails and do not imply experimental validation across the range.
- The engine accepts 1–365 profile repetitions and at most 365 days of total exposure. It rejects estimates above 10 percentage points of added fade or estimates that consume all initial SOH.
- Each repeated profile must return to its starting energy with internal charge and discharge matched. The allowable mismatch is the smaller of 16 floating-point spacings at available capacity and `10⁻⁹ × min(internal charge, internal discharge)`. An idle profile can repeat with both transfers zero. A feasible one-way or inventory-changing profile can still be analyzed once.
- The repeated profile uses the same temperature and operating exposure at each repetition. It does not predict how a progressively faded pack would operate, estimate a remaining service life, or provide a confidence interval.

### Worked example

Take the synthetic 24-hour day at 25 °C and repeat its exposure 30 times. The original battery has 100 kWh nominal and starts at 80% SOH. It adds and draws 9 kWh internally per day. The endpoints of the replayed SOC intervals give 12.675 SOC-fraction hours per day, so weighted calendar exposure is `24.675 / 8760` years per day. For 30 repetitions, throughput is `30 × (9 + 9) = 540 kWh` and EFC is `30 × 9/100 = 2.7`. The defaults give 0.169007 percentage points of calendar fade and 0.010800 points of cycle fade. Estimated capacity loss is 0.179807 kWh and projected SOH is 79.820193%. Using the illustrative input of USD 200/kWh gives a USD 35.96 cost proxy. The original replay still reports 2.8 kWh of conversion loss and a site residual of about `−4.53e-14` kWh.

## ZENNO 5.0 Causal Predictive & Anomaly Conventions

- **Strictly Causal Sliding Features**: For any target step $t$, lagged inputs (`y_{t-1}`, `y_{t-2}`, trailing 4-step mean, sinusoidal hour-of-day encodings `sin(2\pi h/24)`, `cos(2\pi h/24)`) use only indices $\tau \le t - 1$. Zero future test values enter training or scaling.
- **Split Conformal Prediction Interval**: On chronological holdout calibration residuals $r_i = |y_i - \hat{y}_i|$, half-width $q_{1-\alpha}$ at level $\alpha = 0.10$ is the finite-sample quantile `(ceil((n+1)*(1-\alpha))/n)` (minimum `std_resid`), yielding `[hat_y - q, hat_y + q]`. Non-negative physical quantities (`load_kw`, `solar_kw`) clip the lower band at `0.0`.
- **Deterministic Trust Tier Engine**: Evaluates chronological holdout `RMSE`, empirical conformal interval coverage, data provenance (`measured` vs `synthetic`), and OOD z-score distance rather than fabricating uncalibrated heuristic confidence percentages.

## ZENNO 6.0 Spatial Power Flow, Smart Grid & Shared Physics Conventions

- **Balanced Single-Phase Per-Unit Bus-Branch Network**: System base $S_{\text{base}} = 1.0\text{ MVA}$ (configurable) with one slack reference bus (`V_slack = 1.0 + j0.0 pu`, $\theta_{\text{slack}} = 0^\circ$). Outaged (`in_service = False`) lines are excluded from `Y_bus` before topological reachability checks.
- **Full AC Polar Newton-Raphson**: Solves nonlinear nodal mismatch $\Delta P_i = P_i^{\text{spec}} - \sum_k |V_i||V_k|(G_{ik}\cos\theta_{ik} + B_{ik}\sin\theta_{ik})$ and $\Delta Q_i = Q_i^{\text{spec}} - \sum_k |V_i||V_k|(G_{ik}\sin\theta_{ik} - B_{ik}\cos\theta_{ik})$ iteratively to $\|\Delta P, \Delta Q\|_\infty < 10^{-8}\text{ pu}$ (max 40 iterations). Reactive branch flows, losses $I^2 R$, and voltage drops are computed explicitly.
- **Linearized DC Approx vs AC**: Sets $|V_i| \equiv 1.0\text{ pu}$, drops shunt conductance and line resistance $R_{ij}$ in angle solution $P = B'\theta$, yielding zero-loss linearized active power flows. ZENNO reports the explicit max voltage deviation and active loss delta omitted relative to AC Newton-Raphson.
- **DC OPF (`scipy.optimize.linprog` HiGHS)**: Minimizes generation + grid import cost subject to nodal power conservation $\mathbf{B}'\boldsymbol{\theta} - \mathbf{P}_{\text{gen}} + \mathbf{P}_{\text{load}} = \mathbf{0}$, generator/grid bounds, and branch thermal limits $|P_{ij}| \le S_{\text{rate},ij}$.
- **Spatial Virtual Weather Coupling**: Effective solar factor $f_{\text{PV}} = \text{clip}\big((G/1000)(1 - 0.65 \cdot C/100)(1 - 0.004 \cdot \max(0, T_a - 25)), 0, 1.15\big)$; cubic wind curve between cut-in $3\text{ m/s}$ and rated $12\text{ m/s}$.
- **3D Geometry Invariance Rule**: Visual 3D node scaling (`scale`) adjusts rendered viewport dimensions only and NEVER mutates engineering ratings (`rated_kw`, `nominal_kwh`, `rating_kva`). Decorative assets (`road`, `green_space`, `building_decor`) carry `electrical = False` and are rejected by topological connection validators.
