# Presentation findings and poster copy

## Presentation outline

| Slide | Main point | Evidence to show |
| --- | --- | --- |
| 1 · Engineering question | Can an industrial battery plan serve the site when forecasts miss? | Load, PV, battery, grid limit and service shortfall |
| 2 · Meter before money | A positive command discharges. Losses and curtailment appear in the ledger. | Independent 15-minute fixture and 1.11 × 10⁻¹⁶ kWh residual |
| 3 · Decisions under uncertainty | Compare adaptive and fixed robust schedules on matching draws. | 98 vs 99 feasible of 100 in the joint synthetic INR study |
| 4 · Cost and downside | A lower paired mean can coexist with a higher cost in the upper tail. | Mean −₹26.72, paired upper-tail mean +₹182.86, and combined-stress failure |
| 5 · Laboratory evidence | Forecast the next cell capacity measurement with whole-cell separation. | Ridge 0.1231 pp MAE, empirical 0.3592 pp, hybrid 0.1238 pp |
| 6 · Limits and next steps | Qualify a second measured cohort and a real metered site before product claims. | Partial MSEDCL 61/84 of 100 under the two strategies, below 90% |

## Poster text

**Title**

Battery energy storage dispatch under uncertainty

**Question**

How do site limits, weather and load forecast errors, battery wear and tariff assumptions change which battery schedule can serve an industrial site?

**Method**

Use one AC meter ledger to replay prescribed, electricity-cost, degradation-aware, adaptive and robust schedules. Price feasible cases and compare their costs on the same scenarios. Test laboratory capacity forecasts on entirely held-out LFP cells.

**Main result**

Adaptive and robust dispatch served 98 and 99 of 100 joint synthetic INR draws. The robust schedule reduced paired average cost by ₹26.72 and raised the average cost difference in the upper 20% tail by ₹182.86. Both failed the combined disturbance. The measured-cell Ridge model achieved 0.1231 pp MAE on 11 held-out cells.

**Suggested figures and captions**

1. **AC power replay.** Solar and grid supply the load and requested charge. The battery request is signed at the AC terminals. Amber marks a violated interval.
2. **Cost versus feasibility.** Feasibility uses every attempted draw. The cost comparison uses common priced draws.
3. **Predicted versus measured capacity.** Each point is a next-checkup forecast for a held-out cell. The diagonal denotes exact agreement.

**Footer**

Prince Kumar · BESS Decision Reliability Engine · V5.0 research prototype. Site and tariff-risk results are synthetic. The MSEDCL comparison represents partial settlement. Cell-level findings apply to the tested laboratory protocols.
