# ZENNOFAB Literature Review (V10 Research Edition)

Every implemented equation and statistical method in ZENNOFAB distinguishes evidence tiers strictly:
**`[Established mathematical method]`**, **`[Published experimental finding]`**, **`[Proposed hypothesis]`**, **`[Synthetic simulation result]`**, **`[Recorded-data result]`**, or **`[Independently reproduced result]`**.

Note on review depth: For paywalled articles where only publisher metadata/abstracts were inspected in-session, scope is marked `Abstract / Metadata verified` rather than claiming full-text inspection.

## 1. Authoritative Research & Standards Register

| Ref ID | Title / Standard | Authors / Organization | Year | Venue / DOI / URL | Inspection Depth | Method Role in ZENNOFAB |
|---|---|---|---:|---|---|---|
| R01 | AI-Augmented Physics-Aware Energy Management & Degradation-Conscious Industrial Systems | IIT Bombay (Research Topic) | — | https://www.che.iitb.ac.in/project-topics/ai-augmented-physics-aware-energy-management-degradation-conscious-industrial | Web page summary | Conceptual inspiration only (research proposal, not completed experimental proof). |
| R02 | Digital Twin Framework for Degradation-Aware Modelling of Series-Parallel Lithium-Ion Systems | IIT Bombay (Research Topic) | — | https://www.che.iitb.ac.in/project-topics/digital-twin-framework-degradation-aware-modelling-series-parallel-lithium-ion | Web page summary | Conceptual inspiration only (pack/cell abstraction separation). |
| R03 | Sandia QuESt (Energy Storage Analytics) | Sandia National Laboratories | — | https://www.sandia.gov/ess/tools-resources/quest | Official summary | Reference comparator architecture (`quESt` BESS valuation workflows). |
| R04 | PyPSA Storage Optimization Documentation | PyPSA Maintainers | — | https://docs.pypsa.org/latest/user-guide/optimization/storage/ | Official docs | Independent storage energy-balance LP reference formulation. |
| R05 | PyBaMM Thevenin Equivalent Circuit Model | Sulzer et al. / PyBaMM Team | — | https://docs.pybamm.org/en/latest/source/api/models/equivalent_circuit/thevenin.html | Official docs | Level-3 ECM equations (`V_t = OCV - I*R0 - V_rc`, zero-order-hold RC decay). |
| R06 | MATPOWER: Steady-State Operations, Planning, and Analysis Tools (`IEEE Trans. Power Syst.`, 26(1):12–19) | R. D. Zimmerman, C. E. Murillo-Sánchez, R. J. Thomas | 2011 | DOI `10.1109/TPWRS.2010.2051168` / https://matpower.app/manual/matpower/NetworkEquations.html | Official docs + DOI metadata | `[Established mathematical method]` Balanced AC nodal power-flow (`Y_bus`, Newton-Raphson). |
| R07 | SciPy Mixed Integer Linear Programming (`scipy.optimize.milp` / HiGHS) | SciPy Developers / Huangfu & Hall | — | https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.milp.html | Library source & docs | `[Established mathematical method]` Deterministic MILP solver backend (S2, S3, S4, CVaR). |
| R08 | Optimization of Conditional Value-at-Risk (`The Journal of Risk`, 2(3):21–41) | R. T. Rockafellar, S. Uryasev | 2000 | DOI `10.21314/JOR.2000.038` | Abstract / bibliographic metadata | `[Established mathematical method]` LP epigraph reformulation for Mean–CVaR (Section 17). |
| R09 | Forecasting: Principles and Practice (3rd ed.) | R. J. Hyndman, G. Athanasopoulos | 2021 | https://otexts.com/fpp3/ | Textbook reference | `[Established mathematical method]` Rolling-origin causal validation, quantile loss, MAE/RMSE. |
| R10 | Rapid estimation of lithium-ion battery capacity and resistances from short duration current pulses (`J. Power Sources`, 628, 235813) | B. Nowacki, J. Ramamurthy, A. Thelen, C. Tischer, C. L. Pint, C. Hu | 2025 | DOI `10.1016/j.jpowsour.2024.235813` / https://digitalcommons.lib.uconn.edu/reil_datasets/1/ | Dataset + DOI metadata | `[Published experimental finding]` UConn-ISU-ILCC LFP/Gr cell aging dataset (64 cells, cell-level only). |
| R11 | Simple rainflow counting algorithms (`Int. J. Fatigue`, 4(1):31–40) | S. D. Downing, D. F. Socie | 1982 | `Int. J. Fatigue` 1982 (ASTM E1049 basis) | Abstract / bibliographic summary | `[Established mathematical method]` Cycle-depth counting for Model D2 degradation. |
| R12 | A holistic aging model for Li(NiMnCo)O2 based 18650 lithium-ion batteries (`J. Power Sources`, 257:325–334) | J. Schmalstieg, S. Käbitz, M. Ecker, D. U. Sauer | 2014 | DOI `10.1016/j.jpowsour.2014.02.012` | Abstract / DOI metadata | `[Published experimental finding]` Basis for additive calendar Arrhenius + cycling loss form (requires chemistry calibration). |
| R13 | Probable Inference, the Law of Succession, and Statistical Inference (`JASA`, 22(158):209–212) | E. B. Wilson | 1927 | DOI `10.1080/01621459.1927.10502953` | Bibliographic metadata | `[Established mathematical method]` Wilson binomial confidence intervals on scenario feasibility `R_hat(d)`. |
| R14 | MSEDCL MERC Case 75 of 2025 Tariff Orders | Maharashtra State Electricity Distribution Co. Ltd. | 2025–2026 | https://www.mahadiscom.in/en/consumer/tariff-details/ | Partial PDF review (Table 8, Annexure II) | Partial HT I(A) ToD & wheeling structure; demand/taxes/export adjustments explicitly disclosed as partial. |
| R15 | OWASP Multi-Tenant & File Upload Security Cheat Sheets | OWASP Foundation | Current | https://cheatsheetseries.owasp.org/ | Technical guidance | Tenant scoping (`user_id`/`org_id`), UUID keys, macro rejection, path traversal prevention. |

## 2. Core Research Hypothesis Under Test

> **Hypothesis (Section 03 & Section 20):** Data-quality-aware, multi-model uncertainty assessment can improve identification of unreliable BESS decisions compared with conventional single-model decision evaluation.

ZENNOFAB tests this hypothesis empirically through a 4-arm controlled experiment (**Arms A, B, C, D** across 9 explicit data-quality disturbance classes in `bess/assurance.py`), reporting paired regret, false acceptance rate, false rejection rate, Wilson confidence bounds, and explicitly documenting conditions where Arm D does **not** improve over baselines.
