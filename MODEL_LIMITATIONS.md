# ZENNOFAB Model Limitations & Honest Scope Boundaries

`research/SCIENTIFIC_LIMITATIONS.md` and every `ModelAssumptionsBar` in the UI disclose the following hard engineering boundaries:

1. **No Live Hardware or SCADA Control**: ZENNOFAB never communicates with field inverters, BMS CAN/Modbus registers, relays, or ICS endpoints.
2. **Interval-Average AC Boundary**: Core site simulations treat AC real power as constant across each interval; sub-cycle switching transients, harmonic distortion, short-circuit fault currents, and relay coordination are out of scope.
3. **Uncalibrated Degradation Defaults**: Rainflow (`D2`) and Arrhenius (`D3`) fade equations are mathematically verified for monotonicity and cycle extraction, but default coefficients are uncalibrated hypotheses until fitted on battery-specific lab/field aging trajectories. Neither estimates thermal runaway risk nor OEM warranty coverage.
4. **Lab Cell vs. Commercial Pack Boundary**: Cell capacity ML (`bess/health.py`) was evaluated only on UConn-ISU-ILCC LFP/Gr lab checkup pulses and does **not** directly predict field multi-string pack degradation or cell-to-cell balancing losses.
5. **Simulated Wilson CI vs. Field Reliability**: Empirical Wilson score bounds and CVaR assess sensitivity across simulated or replayed scenario distributions — never statistical certification of field availability.
6. **Rolling-Horizon Decomposition (>168 steps)**: Full-year (`35,040`-interval) optimizations divide work into overlapping/chained `96`-step MILP horizons to bound CPU runtime, trading strict global full-year optimality for tractability while preserving continuous SOC and energy balance.
7. **Single-Phase Balanced AC Power Flow**: Newton-Raphson (`bess/powerflow.py`) models positive-sequence balanced nodal networks; three-phase unbalanced feeders and electromechanical dynamics are unsupported.
8. **Partial Utility Tariff Coverage**: Included MSEDCL HT I(A) definitions reflect partial tariff schedule extracts (ToD & wheeling); production utility billing must supply full customer contract schedules.
9. **Local Offline Profile vs. Hosted Authentication**: Single-user loopback SQLite mode marks authentication as unverified local identity; SMTP passwordless verification remains cleanly disabled (`503`) unless operator credentials are configured.
