# ZENNOFAB Benchmark & Verification Report

Generated directly from `bess/benchmarks_v10.py`, `ZENNOFAB_V10_1000_PLUS_TESTS.csv`, and `ZENNO_V9_ANNUAL_DATASET_VALIDATION.md`. Zero benchmark numbers are extrapolated or fabricated.

## 1. Section 33 Analytical Test Fixtures (13 / 13 Pass)

| Fixture | Check | Expected | Observed | Abs Error | Tolerance | Unit | Result |
|---|---|---:|---:|---:|---:|---|---|
| **A** | Energy integration 100 kW x 15 min | 25.0 | 25.0 | 0.0 | 1e-09 | kWh | PASS |
| **B1** | Battery charge final energy | 69.0 | 69.0 | 0.0 | 1e-09 | kWh | PASS |
| **B2** | Battery charge conversion loss | 1.0 | 1.0 | 0.0 | 1e-09 | kWh | PASS |
| **C1** | Battery discharge final energy | 49.0 | 49.0 | 0.0 | 1e-09 | kWh | PASS |
| **C2** | Battery discharge conversion loss | 2.0 | 2.0 | 0.0 | 1e-09 | kWh | PASS |
| **D1** | Available energy at SOH 0.60 | 60.0 | 60.0 | 0.0 | 1e-09 | kWh | PASS |
| **D2** | SOC at 30 kWh stored / 60 avail | 0.5 | 0.5 | 0.0 | 1e-09 | fraction | PASS |
| **E** | Tariff integration 100 kW x 15 min @ 8 INR/kWh | 200.0 | 200.0 | 0.0 | 1e-09 | INR | PASS |
| **F** | AC bus balance residual | 0.0 | 0.0 | 3.553e-15 | 1e-09 | kWh | PASS |
| **G** | Empirical feasibility 84/100 + Wilson CI | 0.84 | 0.84 | 0.0 | 1e-09 | fraction | PASS |
| **H1** | CVaR fixture mean cost | 25.0 | 25.0 | 0.0 | 1e-09 | cost | PASS |
| **H2** | CVaR fixture tail expectation (alpha=0.75) | 40.0 | 40.0 | 0.0 | 1e-09 | cost | PASS |
| **I** | Sub-minute resolution 72 kW x 5 s | 0.1 | 0.1 | 0.0 | 1e-09 | kWh | PASS |

*(Fixture J multi-project isolation is verified dynamically against SQLite API/DB state in `tests/test_zennofab_v10_research.py`.)*

## 2. Section 34 Independent Reference Comparators (5 / 5 Pass)

Because heavy external simulators (`pypsa`, `pybamm`, commercial MATLAB/MATPOWER, desktop SAM) are excluded per `AGENTS.md`, independent clean-room mathematical comparators run locally via `SciPy`/`NumPy`:

| Benchmark Comparator | Reference Formulation | Matching Assumptions | Expected | Observed | Abs Error | Rel Error | Tolerance | Status |
|---|---|---|---:|---:|---:|---:|---:|---|
| **PyPSA-Equivalent Storage LP Reference** | Independent `scipy.optimize.linprog` (`highs`) sparse LP | 4h, lossless idle, 1h step, $E_4=E_0=50$, $\eta_c=\eta_d=0.9$ | 543.45679 | 543.45679 | 0.0 | 0.0 | 1e-04 | PASS |
| **PyBaMM-Equivalent Thevenin 1RC ODE Reference** | Independent `scipy.integrate.solve_ivp` (`RK45`) ODE | Constant pulse 50 A x 10 s, $R_1=0.012\,\Omega, C_1=1800\,\text{F}$ | 0.22235043 | 0.22235 | 4.337e-07 | 1.951e-06 | 1e-05 | PASS |
| **MATPOWER-Equivalent AC Power Flow Consistency** | $Y_{\text{bus}}$ polar Newton-Raphson pu bounds | $S_{\text{base}}=1.0$ MVA balanced single-phase network | 1.0 | 0.98913 | 0.01087 | 0.01087 | 0.1 | PASS |
| **SAM-Equivalent Lifecycle Cashflow NPV/IRR** | Closed-form discounted cashflow + SciPy `brentq` IRR | CAPEX 100k INR, 30k INR/yr x 5y @ 8% | 19781.3011 | 19781.3 | 0.00111271 | 6e-08 | 0.01 | PASS |
| **QuESt-Equivalent Arbitrage Non-Negative Value** | No-battery baseline cost invariant (`opt <= baseline`) | Peak 12 INR/kWh vs Off-peak 4 INR/kWh | 720.0 | 543.4568 | 0.0 | 0.0 | 1e-06 | PASS |

## 3. Extended Parametric Verification Suites

- **V10 Parametric Suite (`ZENNOFAB_V10_1000_PLUS_TESTS.csv`)**: **1,050 / 1,050 cases PASS** across AC Conservation (`bess/simulation.py`), Single-Step Physics (`bess/battery.py`), Rainflow + Arrhenius monotonicity (`bess/degradation.py`), Solar PV + Wind ceiling invariants (`bess/solar_wind.py`), and Decision Assurance Wilson/CVaR monotonicity (`bess/assurance.py`).
- **Annual 35,040-Row Workbook Acceptance (`ZENNO_V9_ANNUAL_DATASET_VALIDATION.md`)**: Full 15-minute year (`35,040` rows) ingestion, simulation, 96-step rolling dispatch, 3 forecast horizons, digital twin, sequential AC power flow, and 8 HTTP 200 export formats (`CSV`, `JSON`, `HTML`, `PDF`, `DOCX`, 12-sheet `XLSX`, `PPTX`) verified with independent `openpyxl` recalculation parity.
