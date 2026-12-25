# Five-minute judge demonstration

Start the local workstation before the session. Have the verified UConn dataset available offline if time permits an experimental upload. The main demo uses synthetic data and can run without it.

| Time | Action | Explain |
| --- | --- | --- |
| 0:00–0:40 | Open Judge Mode. Switch from Basic to Pro Max, then show Version History. | The edition controls expose different features in one build. The tagged source trees reproduce the original releases. |
| 0:40–1:40 | Apply the Pro Max demo. In Experiment Studio, run the reduced-SOH preset and open Simulate, Compare and Validate. | Battery power is signed at the AC meter. Compare two ledgers with identical site limits. The residual checks energy accounting, while feasibility checks whether the demand and schedule could be served. |
| 1:40–2:25 | Save the Studio configuration. Change initial SOC and run again, then replay the saved configuration under Configure. | The original identifier and results return when the saved inputs are replayed. Download the CSV, JSON or standalone HTML. |
| 2:25–3:45 | Open Robust Optimization Laboratory and run a quick preview, or replay a saved joint INR configuration. Select the combined disturbance and inspect the diagnostic events. | Compare empirical feasibility across every draw and costs on common priced draws. The 100-draw joint study served 98/100 adaptive and 99/100 robust. Both failed the combined case. The partial tariff benchmark did not pass the 90% feasibility screen. |
| 3:45–5:00 | Show the measured LFP result and the separate hybrid comparison, then open the technical report. | Ridge predicted next-checkup capacity at 0.1231 pp MAE on 11 independent test cells from the declared cohort. Pack-level lifetime and a complete utility bill need separate validation. |

The robust preview defaults to a smaller count. Use the [scientific audit](SCIENTIFIC_AUDIT.md) and its reproduction command for quantitative claims. For the quick preview choose **Normal**, a 75 kW import cap and zero export. The synthetic INR tariff is ₹7/₹12 per kWh import, ₹2 per kWh export, ₹35/kW per study window and ₹18,000/kWh for hypothetical replacement.

**Technical contribution**

One deterministic AC energy ledger supports the fixed, adaptive and robust policy checks. Costs and feasible schedules are reported with their denominators, and the measured capacity work includes whole-cell test separation and declared applicability limits.

More material is available in the [competition package](competition/README.md).
