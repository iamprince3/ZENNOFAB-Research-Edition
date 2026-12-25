# Battery dispatch under operating and tariff uncertainty

**BESS Decision Reliability Engine**

Prince Kumar · V5.0 Ultra Pro Max · 4 December 2026

## Abstract

This software-first research prototype asks whether a battery dispatch schedule stays feasible when factory load, solar output, battery wear assumptions and import prices change. It compares deterministic rules, electricity-cost optimization, wear-aware optimization, causal rolling dispatch and a fixed robust schedule on the same AC energy ledger. In 100 held-out synthetic INR draws with joint operating and tariff risk, the adaptive and robust strategies were feasible in 98 and 99 draws. Among the 98 common priced draws, robust dispatch averaged ₹26.72 lower cost, but its worst 20% average paired difference was ₹182.86 higher. Both policies failed the combined stress. The separate measured-cell study selected Ridge for next-checkup capacity with 0.1231 percentage point MAE across 11 held-out LFP cells.

## System architecture

```mermaid
flowchart LR
    UI[Streamlit workstation] --> IN[Presets, site CSV, saved configuration]
    IN --> INPUT[Validated UTC profiles, battery and grid limits]
    INPUT --> POLICY[Prescribed, economic, adaptive and robust schedules]
    INPUT --> LEDGER[AC energy ledger and no-battery reference]
    POLICY --> LEDGER
    LEDGER --> COMP[Feasibility, settlement and hypothetical wear]
    COMP --> EXPORT[CSV, JSON and standalone HTML]
    CELL[Measured laboratory checkups] --> VALIDATE[Whole-cell splits and next-checkup evaluation]
    VALIDATE --> ML[Ridge and bounded hybrid research]
    ML --> EXPORT
```

The site ledger models interval-average power. A positive battery command discharges to the site. A negative command charges the battery. The AC meter sees energy before the charging loss and after the discharging loss. Grid imports, exports, solar curtailment and unmet energy are recorded independently. An infeasible diagnostic replay can still have a tiny energy residual. A balanced ledger and a feasible schedule answer different questions.

## Methodology

```mermaid
flowchart TD
    SET[Declare tariff, forecast, limits and terminal energy] --> DESIGN[Design schedules on issued information]
    DESIGN --> PILOT[Nominate a robust variant on separate pilot draws]
    DESIGN --> CAUSAL[Adaptive dispatch revises after completed intervals]
    PILOT --> HOLDOUT[Evaluate shared held-out draws]
    CAUSAL --> HOLDOUT
    HOLDOUT --> FAILURE[Audit feasibility and named disturbances]
    HOLDOUT --> MONEY[Compare costs on common feasible priced draws]
    FAILURE --> REPORT[Publish assumptions, counts and failures]
    MONEY --> REPORT
```

The battery's available capacity is nominal energy multiplied by SOH. SOC is stored energy divided by available capacity. Storage gains AC charging energy multiplied by charge efficiency. It loses AC discharge energy divided by discharge efficiency. The conventional terminal condition returns storage to its target so a strategy cannot create apparent savings by emptying the battery. Calendar and cycle aging are hypothetical post-processing in the site study.

The synthetic INR tariff uses ₹7/₹12 per kWh off-peak/peak, ₹2 per exported kWh and ₹35/kW for peak import in one study window. Modeled capacity replacement uses ₹18,000/kWh when selected by the dispatch analysis. The partial MSEDCL comparator uses the documented HT I(A) import components and assumptions. Monthly demand and other actual billing items require utility and meter records. [Tariff derivation](../EQUATIONS.md) · [MERC order](https://merc.gov.in/wp-content/uploads/2026/03/MSEDCL-Order_75-of-2025_25032026.pdf)

## Verification and findings

| Evidence | Result | Scope |
| --- | --- | --- |
| Independent quarter-hour fixture | ₹197.06 settlement, 0.28 kWh conversion loss, residual 1.11 × 10⁻¹⁶ kWh | Equation and numerical verification |
| Joint synthetic INR uncertainty | Feasible 98/100 adaptive and 99/100 robust. Robust − adaptive mean −₹26.72 on 98 pairs | Four-hour synthetic window |
| Partial MSEDCL comparator | 61/100 adaptive and 84/100 robust; no candidate passed the default 90% screen | Partial regulated components, fixed rates |
| Measured UConn LFP | Ridge MAE 0.1231 pp; empirical 0.3592 pp; hybrid 0.1238 pp | 11 held-out cells and 454 next-checkup forecasts |
| Independent TUM calendar series | Unfitted hypothesis MAE 0.7774 pp; persistence MAE 1.5868 pp | 17 readings for one storage condition |

Whole-cell separation prevents observations from a test cell appearing in training. Two completed diagnostic readings, past throughput and time support next-checkup forecasts. Calibration cells are separate from the model's validation and test cells. The TUM result is a different empirical comparison on a condition-level series. The UConn–MathWorks campaign requires a separate transfer protocol because its reference cadence and operating conditions differ. [Dataset card](../DATASET_CARD.md) · [Model card](../MODEL_CARD.md)

## Reproduce and extend

Run `python -m unittest discover -s tests -v` for the verification suite and `python -m examples.joint_risk --output joint-risk.json` for the exact seeded configuration family. Follow the [scientific audit](../SCIENTIFIC_AUDIT.md) for the independent hand fixtures and the checksum-verified TUM comparison. The application can export the Studio inputs, interval data and financial report or replay a saved robust experiment JSON.

The strongest next steps are a laboratory transfer benchmark with matched capacity measurements, independent pack telemetry and utility settlement evidence. SAM and BLAST-Lite results are unavailable for this verification. Field reliability, pack remaining life, full monthly billing, and closed-loop industrial safety are open questions.
