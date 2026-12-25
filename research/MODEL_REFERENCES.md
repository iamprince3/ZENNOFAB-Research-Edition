# ZENNOFAB Model Equations & Reference Traceability

Every numerical module preserves units from **Section 04** (`kW`, `kWh`, `V`, `A`, `Ohm`, `Ah`, `K`/`degC`, fractional `SOC`/`SOH` in `[0,1]`, `pu`, `INR`) and UTC internal timestamps.

| Engine Module | Governing Equation / Method | Citation | Status Tag | Verification Fixture |
|---|---|---|---|---|
| **Core AC Balance** (`bess/simulation.py`) | `Gimp_t + PVused_t + Wused_t + Pdis_t = Lserved_t + Pch_t + Gexp_t`, `Residual = SUM(abs(Res_t)*dt_t)` | Conservation law | `[Established mathematical method]` | Fixtures A, F |
| **Battery State & Loss** (`bess/battery.py`) | `E_{t+1} = E_t(1-sigma)^dt + eta_ch*Pch*dt - (Pdis*dt)/eta_dis`; `SOC = E/(E_rated*SOH)` | Energy balance | `[Established mathematical method]` | Fixtures B, C, D, I |
| **ECM Twin & EKF/UKF** (`bess/digital_twin.py`) | `V_t = OCV(SOC,T) - I*R0 - Vrc`; ZOH `a=exp(-dt/(R1*C1))`; Joseph `P = (I-KH)P(I-KH)^T + KRK^T` | R05 (PyBaMM Thevenin), Plett EKF | `[Established mathematical method]` | Unit analytical RC step + TRF param ID |
| **Degradation D1–D4** (`bess/degradation.py`, `bess/health.py`) | D1 throughput proxy; D2 Downing–Socie rainflow `D=sum(n_i/N_i)`; D3 Arrhenius `A*exp(-Ea/(RT))`; D4 cell-grouped ML (`Ridge/RF/GBR`) | R11 (Downing & Socie 1982), R12 (Schmalstieg 2014), R10 (UConn 2025) | D1–D3 `[Established mathematical method]` with uncalibrated defaults unless fitted; D4 `[Recorded-data result]` on UConn LFP | UConn holdout + analytical rainflow cycles |
| **Economic Dispatch & CVaR** (`bess/dispatch.py`, `bess/robust.py`, `bess/assurance.py`) | S2/S3 HiGHS MILP (`binary z_t` mutual exclusion); S4 finite-scenario Minimax; Mean–CVaR epigraph `z + sum(p_s*u_s)/(1-alpha)` | R07 (SciPy/HiGHS), R08 (Rockafellar & Uryasev 2000) | `[Established mathematical method]` | Fixtures E, H |
| **Decision Assurance** (`bess/assurance.py`) | Empirical feasibility `R_hat = k/n`; Wilson 95% CI `(p + z^2/2n +- z*sqrt(...))/(1 + z^2/n)`; Multi-model dispatch disagreement `sum(|P_A-P_B|dt)` | R13 (Wilson 1927), Section 18–20 | `[Established mathematical method]` (CI) / `[Proposed hypothesis]` (A/B/C/D benefit) | Fixture G + Controlled 4-arm Suite |
| **Power Network** (`bess/powerflow.py`) | `I_bus = Y_bus V`, `S = V conj(I)`, `Z_base = V_LL^2 / S_base` | R06 (MATPOWER 2011) | `[Established mathematical method]` | IEEE 9-Bus / 33-Bus + SciPy HYBR check |
| **Forecasting** (`bess/predictive.py`) | Chronological rolling-origin splits, Pinball quantile loss `rho_q(e) = e*(q - I(e<0))`, Conformal intervals | R09 (Hyndman 2021) | `[Established mathematical method]` | Leak-free causal walk-forward tests |
