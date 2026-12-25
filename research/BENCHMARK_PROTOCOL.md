# Independent Benchmark & Verification Protocol

## 1. Analytical Test Fixtures (Section 33)

Every release must pass exact hand-derived numerical checks before integration testing:
- **Fixture A:** Power `100 kW` x `15 min` = `25.0 kWh`
- **Fixture B:** Charging `E0 = 50 kWh`, `P_ch = 20 kW`, `1 h`, `eta_ch = 0.95`, `sigma = 0` -> `E1 = 69.0 kWh`, `loss = 1.0 kWh`
- **Fixture C:** Discharging `E0 = 69 kWh`, `P_dis = 18 kW`, `1 h`, `eta_dis = 0.90`, `sigma = 0` -> `E1 = 49.0 kWh`, `loss = 2.0 kWh`
- **Fixture D:** `E_rated = 100 kWh`, `SOH = 0.60`, `E = 30 kWh` -> `E_avail = 60.0 kWh`, `SOC = 0.50`
- **Fixture E:** Tariff integration `100 kW` import x `15 min` @ `INR 8/kWh` = `INR 200.0`
- **Fixture F:** AC balance `PV=40 + Imp=60 + Dis=10 - Load=100 - Exp=10 - Chg=0` -> residual `0.0 kW`
- **Fixture G:** Scenario feasibility `84 / 100` feasible equally weighted scenarios -> empirical feasibility `84.0%` + Wilson 95% CI
- **Fixture H:** CVaR over equal costs `[10, 20, 30, 40]` at `alpha = 0.75` -> `mean = 25.0`, `CVaR_0.75 = 40.0`
- **Fixture I:** Sub-minute cadence `72 kW` x `5 s` -> `0.10 kWh`
- **Fixture J:** Multi-project / multi-site isolation with unrelated dataset insertion leaves prior bindings and saved run digests invariant.

## 2. Independent Numerical Reference Comparators (Section 34)

Because standalone heavy dependencies (`pypsa`, `pybamm`, commercial MATLAB/MATPOWER, desktop SAM) are excluded unless explicitly approved (`AGENTS.md`), ZENNOFAB implements independent clean-room reference comparators (`bess/benchmarks_v10.py`):
1. **PyPSA-Equivalent Storage LP Reference**: Independent dual-variable sparse LP built directly via `scipy.optimize.linprog` (`highs`) verifying `zenno/bess` dispatch total cost and SOC series within `1e-6`.
2. **PyBaMM-Equivalent Thevenin ODE Reference**: Independent `scipy.integrate.solve_ivp` continuous-time RK45 ODE integration vs discrete ZOH `bess/digital_twin.py` terminal voltage within `1e-5 V`.
3. **MATPOWER-Equivalent AC Power Flow Reference**: Independent `scipy.optimize.root(method="hybr")` polar mismatch solver on `Y_bus` vs `bess/powerflow.py` Newton-Raphson bus voltages within `1e-6 pu`.
4. **SAM-Equivalent Cashflow Reference**: Closed-form NPV, Brent IRR root-finder, and LCOS ratio verification vs `bess/planning.py`.
5. **QuESt-Equivalent Fixed-Horizon Valuation Comparator**: Independent tariff revenue/peak reduction balance verifier.

Every benchmark logs: `reference_software`, `matching_assumptions`, `model_differences`, `expected`, `observed`, `abs_error`, `rel_error`, `tolerance`, and `status`.
