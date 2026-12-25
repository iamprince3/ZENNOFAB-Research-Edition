# ZENNOFAB Mathematical Models & Governing Equations

All physical modules obey `EQUATIONS.md` conventions: UTC internal timestamps, signed battery AC power (`+kW` discharge to AC bus, `-kW` charge from AC bus), `SOH = E_avail / E_nominal` (`[0,1]`), and `SOC = E_stored / E_avail` (`[0,1]`).

## 1. Energy Integration & AC Site Conservation (`bess/simulation.py`, `bess/battery.py`)
- Interval energy: $\Delta E = P \cdot \Delta t_h$, where $\Delta t_h = \Delta t_{\text{sec}} / 3600$ (preserving sub-minute resolutions e.g. $5\text{ s}$).
- Battery storage update:
  $$E_{t+1} = E_t (1 - \sigma)^{\Delta t_h} + \eta_{\text{ch}} P_{\text{ch},t} \Delta t_h - \frac{P_{\text{dis},t} \Delta t_h}{\eta_{\text{dis}}}$$
- Available capacity and SOC:
  $$E_{\text{avail}} = E_{\text{nominal}} \cdot \text{SOH}, \qquad \text{SOC}_t = \frac{E_t}{E_{\text{avail}}}$$
- AC bus power conservation (unsigned residual metric preventing canceling sign errors):
  $$\text{Residual}_t = (G_{\text{imp},t} + PV_{\text{used},t} + W_{\text{used},t} + P_{\text{dis},t}) - (L_{\text{served},t} + P_{\text{ch},t} + G_{\text{exp},t}), \quad \sum_t |\text{Residual}_t|\Delta t_h = 0$$

## 2. HiGHS MILP Dispatch, Rolling Horizon & Mean-CVaR (`bess/dispatch.py`, `bess/robust.py`, `bess/assurance.py`)
- Objective (S2/S3): minimize energy import cost less export credit, monthly/horizon peak demand charge, and linear throughput wear proxy with mutual-exclusion binary $z_t \in \{0,1\}$ enforcing $P_{\text{ch},t}$ and $P_{\text{dis},t}$ cannot coexist in interval $t$.
- Matched boundary parity: $E_T = E_0$ enforced unless explicitly waived for terminal valuation.
- Horizons exceeding `168` intervals use continuous-SOC `96`-step rolling-horizon chunking (explicitly disclosed vs global year MILP).
- Conditional Value-at-Risk (Rockafellar & Uryasev 2000):
  $$\text{CVaR}_{\alpha}(X) = \min_{\zeta \in \mathbb{R}} \left\{ \zeta + \frac{1}{1-\alpha} \sum_{s=1}^{S} p_s [X_s - \zeta]_+ \right\}$$

## 3. Degradation Models D1–D4 (`bess/degradation.py`, `bess/health.py`)
- **D1 Linear Proxy**: Throughput-proportional economic wear cost (`replacement_cost / (2 * rated_kwh * nominal_cycles)`).
- **D2 Rainflow Cycle Aging**: Downing & Socie (1982) cycle extraction on `SOC_t` half-cycles/full-cycles with Miner cumulative damage $\sum n_i / N(\text{DoD}_i)$.
- **D3 Arrhenius Calendar + Cycling**: Exponential Kelvin rate factor $k_T \exp\!\left(-\frac{E_a}{R}\left(\frac{1}{T_K} - \frac{1}{T_{\text{ref}}}\right)\right)$ additive to cycle fade; baseline coefficients require empirical OEM fitting for warranty claims.
- **D4 Cell Capacity Checkup ML**: Chronological cell-grouped `Ridge` / `RF` / `GBR` regression restricted strictly to controlled cell checkup sequences (`bess/health.py`).

## 4. Decision Assurance & Wilson Confidence Bounds (`bess/assurance.py`)
- Empirical scenario feasibility $\hat{p} = k / n$ with Wilson (1927) $95\%$ score interval ($z = 1.96$):
  $$\frac{\hat{p} + \frac{z^2}{2n} \pm z\sqrt{\frac{\hat{p}(1-\hat{p})}{n} + \frac{z^2}{4n^2}}}{1 + \frac{z^2}{n}}$$
- Multi-model disagreement compares trajectories across model variants via cumulative dispatch divergence $\sum_t |P_{A,t} - P_{B,t}|\Delta t_h$ and cost spread.

## 5. Electro-Thermal Twin & AC Power Flow (`bess/digital_twin.py`, `bess/powerflow.py`, `bess/solar_wind.py`)
- Level-3 1RC/2RC Thevenin ECM: $V_t = \text{OCV}(\text{SOC}_t, T_t) - I_t R_0 - V_{\text{rc},t}$ with zero-order-hold RC relaxation and Joseph-form covariance EKF / sigma-point UKF.
- Balanced AC Power Flow: Nodal $Y_{\text{bus}}$ polar Newton-Raphson solving $| \Delta P, \Delta Q | < 10^{-8}\text{ pu}$, cross-checked against `scipy.optimize.root(method="hybr")`.
- Solar PV & Wind (`bess/solar_wind.py`): Derated DC-to-AC PV curve with zero nighttime output and cubic-clamped wind power curve strictly bounded in $[0, P_{\text{rated}}]$.
