# Scientific Limitations & Scope Boundaries

ZENNOFAB is strictly a computational research and engineering decision-support platform. Every workspace and exported report inherits these boundary disclosures:

1. **No Live Control or Hardware Certification:** Software never connects to physical inverters, BMS hardware, relays, or SCADA/ICS networks.
2. **Interval-Average AC Boundary:** Site simulations (`bess/simulation.py`) enforce constant interval-average AC power; sub-interval harmonics, protection coordination, fault currents, and electromechanical transients are out of scope.
3. **Uncalibrated Degradation & Electrothermal Defaults:** Linear wear (`D1`), rainflow Miner sum (`D2`), Arrhenius calendar fade (`D3`), and 1-parameter lumped thermal heating (`Cth * dT/dt`) use baseline defaults unless explicitly calibrated against dynamic test telemetry. They do **not** predict thermal runaway or certify OEM warranty life.
4. **Cell vs. Pack Separation:** ML capacity regression trained on lab cells (e.g., UConn LFP/Gr) applies to controlled next-checkup sequences for tested protocols and must not be extrapolated directly to multi-series/parallel field packs.
5. **Simulated Feasibility vs. Real-World Reliability:** Wilson confidence intervals on empirical scenario feasibility `R_hat(d)` measure model behavior across synthetic or historical sampled realizations — **never** field equipment safety or utility reliability certification.
6. **Minimax Scope & Perfect-Foresight Oracle:** Finite-scenario minimax (`S4`) protects only against the explicitly included scenario set; Perfect-Foresight Oracle (`S6`) uses hindsight unattainable in operation and serves solely as an ex-post regret baseline.
7. **Rolling-Horizon Multi-Month/Annual Optimality:** Annual (35,040-step) dispatch decompositions preserve continuous SOC across chunks without claiming global full-year monolithic MILP optimality.
8. **Partial Tariff Disclaimers:** Built-in MSEDCL HT I(A) rules cover energy, seasonal ToD, and wheeling from partial regulatory extracts; full commercial utility bills require complete user-confirmed contract schedules.
