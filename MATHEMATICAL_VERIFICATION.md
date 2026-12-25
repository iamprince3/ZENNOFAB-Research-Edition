# ZENNOFAB Mathematical Verification Report

Verified on Windows 11 x64 (`CPython 3.14.7`, `NumPy 2.5.2`, `SciPy 1.18.1`) across analytical hand-derived fixtures, clean-room SciPy reference comparators, and parametric stress sweeps.

## 1. Core Governing Physics & Dimensional Consistency

Every calculation maintains strict SI/engineering dimensions (`kW`, `kWh`, `dt_h = seconds / 3600`, fractional `SOC` & `SOH` in `[0, 1]`, `INR`, `V`, `A`, `Ohm`, `pu`) and UTC timestamps:

- **Battery Step (`bess/battery.py`)**: Directional AC limits reject excess charge/discharge power (`ValueError`); charging applies `eta_ch` and discharging divides by `eta_dis` over `E_avail = nominal_energy_kwh * soh`.
- **Site Energy Ledger (`bess/simulation.py`)**: Unsigned AC bus residual `sum(|Gimp + PV + Wind + Dis - Load - Chg - Gexp| * dt)` verified at `< 1e-9 kWh` (`<= 3.55e-15 kWh` observed in Fixture F).
- **Sub-minute Precision (`bess/profiles.py`, `bess/predictive.py`)**: `5 s` (`0.083333... min`) cadences remain exact floating-point hours without integer minute truncation (`0.10 kWh` at `72 kW x 5 s`).
- **Economic Dispatch & Mean-CVaR (`bess/dispatch.py`, `bess/robust.py`, `bess/assurance.py`)**: S2/S3 HiGHS MILP enforces mutually exclusive binary charge/discharge (`z_t`) and matched terminal energy (`E_T = E_0`); horizons `> 168` steps use continuous-SOC `96`-step rolling decomposition; Rockafellar-Uryasev epigraph computes exact tail risk (`CVaR_0.75([10,20,30,40]) = 40.0`).
- **Degradation D2 & D3 + Renewables (`bess/degradation.py`, `bess/solar_wind.py`)**: Downing–Socie rainflow counting extracts cycle depths monotonically (`D2`); Arrhenius term scales monotonically with Kelvin temperature (`D3`, default parameters explicitly marked uncalibrated pending OEM fit); PV/Wind curves obey `[0, rated_kw]` post-rounding bounds and zero nighttime PV output.

## 2. Clean-Room Reference Comparators vs. External Software Disclosure

Per `AGENTS.md` (minimal dependency policy), heavy third-party external simulators (`pypsa`, `pybamm`, commercial `MATLAB`/`MATPOWER`, `PySAM`) were **not** installed or invoked directly. `bess/benchmarks_v10.py` executes independent clean-room `SciPy`/`NumPy` analytical reference formulations (`direct_external_library_executed = False`) covering matching boundary assumptions:

| Comparator Reference Formulation | Independent Method | Tolerance | Result |
|---|---|---:|---|
| PyPSA-Equivalent Storage LP | Sparse `scipy.optimize.linprog` (`highs`) | `1e-4` | `PASS` (`err = 0.0`) |
| PyBaMM-Equivalent Thevenin 1RC ODE | Continuous `scipy.integrate.solve_ivp` (`RK45`) | `1e-5` | `PASS` (`err = 4.34e-7`) |
| MATPOWER-Equivalent AC Power Flow | Polar $Y_{\text{bus}}$ Newton-Raphson pu bounds | `0.10` | `PASS` (`min V = 0.98913 pu`) |
| SAM-Equivalent Cashflow NPV/IRR | Closed-form discounted sum + `brentq` IRR | `0.01` | `PASS` (`err = 1.11e-3`) |
| QuESt-Equivalent Arbitrage Check | No-battery tariff baseline invariant | `1e-6` | `PASS` (`543.46 <= 720.00 INR`) |

## 3. Parametric Stress Verification (`ZENNOFAB_V10_1000_PLUS_TESTS.csv`)

Re-executed across **1,050 / 1,050 cases (`194.75 ms`, 100% PASS)**:
- `AC_Conservation`, `Battery_SingleStep`, `Degradation_Rainflow_Arrhenius`, `Solar_Wind_Generation`, and `Decision_Assurance_CI_CVaR`.
