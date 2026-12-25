# ZENNOFAB Comparison with Open-Source & Reference Engineering Tools

This comparison avoids unsupported commercial superiority claims and documents strictly where ZENNOFAB complements existing domain-specific research tools.

| Tool / Platform | Primary Domain Strength | Key Difference vs. ZENNOFAB V10 Research Edition | Integration / Benchmark Role |
|---|---|---|---|
| **PyPSA** (`docs.pypsa.org`) | Large-scale multi-node macro grid expansion & operational LP/MILP optimization | Focuses on optimal system expansion cleanly rather than site-level data-quality disturbance audits (`A/B/C/D`), Wilson assurance gating, or cell ECM telemetry. | Reference storage LP comparator in `bess/benchmarks_v10.py`. |
| **PyBaMM** (`docs.pybamm.org`) | Detailed continuum DFN / SPMe / ECM electrochemistry & PDE thermal solvers | Deep cell physics simulator without site-level electricity tariff settlement, multi-model dispatch disagreement, or decision regret tracking. | Reference Thevenin Level-3 ECM equations for ZOH comparison. |
| **MATPOWER** (`10.1109/TPWRS.2010.2051168`) | Canonical steady-state AC/DC power flow & OPF solver benchmark | Authoritative grid benchmark; does not ingest commercial plant tariffs, missing-data policies, or BESS rainflow degradation. | Reference benchmark topology & solver verification target. |
| **Sandia QuESt** (`sandia.gov`) | Public-sector battery valuation & behind-the-meter/front-of-meter Python modules | Pioneer BESS analytics tool; ZENNOFAB adds strict terminal-SOC matching, immutable run snapshots, and explicit Decision Assurance classification thresholds. | Conceptual benchmark for ESS valuation metrics. |
| **NREL SAM** | Technoeconomic PV+BESS cashflow (NPV, IRR, LCOS, LCOE) modeling | Strong financial modeler; ZENNOFAB explicitly decouples uncalibrated wear proxies from financial double-counting and exposes solver status + constraint residuals per interval. | Cashflow & NPV/IRR/LCOS analytical comparator. |
