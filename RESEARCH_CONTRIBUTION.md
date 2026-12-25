# Can a battery decision recover when the forecast is wrong?

## Milestone 10 competition extension

**Does preparing for plausible conditions before operating help more than reacting after they arrive?** Deterministic dispatch optimizes the issued forecast. Adaptive dispatch re-solves as observations arrive. S4 uses the same battery power plan for several declared scenarios and minimizes its worst cost. Mean–CVaR instead trades average cost against the costliest tail with the same engineering constraints.

A judge can change the assumed uncertainty or reserve and compare solutions under the exact same 100 disturbances. In the synthetic USD case S4 remained feasible in 100/100 and saved $0.91 per common draw versus adaptation, yet failed a deterministic load surge that adaptation served. In the partial Maharashtra case S4 improved feasibility from 65/100 to 82/100 while adding INR 58.39 on common priced draws. A stricter grid-headroom request was infeasible. This makes the choice about where and at what cost the model provides protection. The finite set and empirical test frequencies define the evidence and do not establish site safety or field performance.

**V3.0 Ultra Advanced · BESS Decision Reliability Engine · Prince Kumar**

Development date 4 December 2026

## Research question

An optimized battery schedule can save money on paper and still fail when a load surge or loss of solar power pushes the site past its grid connection limit. The experiment asks which failures can be recovered using only information that arrives in time, and what recovery costs.

## Method

Freeze three initial plans for the same synthetic site, battery, grid caps and terminal energy target. Give the adaptive policy the same first degradation-aware command. After an interval ends, the controller can read the meter and revise its remaining forecast. It plans again with the current stored energy and the highest import demand already recorded. It applies one command and verifies the result against the AC energy ledger. The installed-idle and no-battery comparisons distinguish wear that comes from operating the battery from calendar wear that happens while the battery sits unused.

The hindsight optimizer gets the full realized window. It estimates the lowest operating cost achievable under the model and helps identify physically infeasible scenarios. It has more information than any operating policy. Recovery is measured on all initial S3 failures. Savings compare only feasible cost pairs.

## Evidence

Across 100 reference USD draws, both frozen and adaptive degradation-aware plans served every case. Adaptation raised paired mean cost by $0.46. In the load-surge stress it served 5 kWh of load the frozen schedule could not supply. Neither policy could execute through the abrupt solar-outage case. Hindsight could serve that case, while even hindsight failed under the combined stress.

Under the partial FY 2026–27 MSEDCL HT I(A) tariff, adapting recovered 16 of 50 frozen failures and caused one new failure among the frozen-feasible cases. The adaptive cost was INR 1.90 higher on average across 49 common feasible pairs. This is a direct example of a feasibility gain alongside a financial trade-off.

## Demonstrate it

Run `python -m streamlit run app.py`, open **Adaptive Decision Laboratory**, and recreate Normal with a 75 kW import limit and zero export. Select **Stress · load surge** to inspect the original command, revised forecast and state history. Select **Stress · combined** to show which constraints still make operation infeasible. The downloadable report records the configuration, seed, decisions and failure evidence.

The comparisons isolate effects under synthetic profiles, assumed error distributions, fixed battery capacity and uncalibrated wear coefficients. Measured forecast skill, complete tariff settlement and field performance require separate evidence.
