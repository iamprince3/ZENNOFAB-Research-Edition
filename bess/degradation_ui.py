"""Streamlit controls and views for the post-processed aging model."""

import streamlit as st

from .charts import aging_components_chart, aging_throughput_chart, soc_chart, soh_projection_chart
from .degradation import (
    BASELINE_NAME, PUBLISHED_OPTION, PUBLISHED_STATUS, LinearAgingModel, analyze_degradation,
)
from .simulation import SimulationResult
from .finance import money, synthetic_prices
from .battery import _require_finite


def render_degradation_lab(scheduled: SimulationResult) -> None:
    """Configure a sensitivity run and display only values returned by the engine."""
    st.title("Battery Degradation Laboratory")
    st.write("Estimate additional capacity fade from the scheduled battery ledger.")
    selection = st.selectbox("Aging model", (BASELINE_NAME, PUBLISHED_OPTION), key="aging_model")
    if selection == PUBLISHED_OPTION:
        st.warning(PUBLISHED_STATUS)
        st.markdown("[BLAST-Lite documentation](https://github.com/NatLabRockies/BLAST-Lite)")
        return

    defaults = LinearAgingModel()
    st.warning(defaults.provenance + " These are sensitivity estimates without pack lifetime validation.")
    st.caption("Model comparison requires another qualified aging model.")
    if scheduled.battery_spec is None or not scheduled.feasible:
        st.info("Select a feasible scenario with an enabled battery to analyze degradation.")
        return

    with st.form("degradation-settings"):
        left, right = st.columns(2)
        temperature = left.number_input("Effective cell temperature (°C)", value=25.0)
        repetitions = right.number_input("Profile repetitions", value=1, step=1,
                                         help="Repeated profiles must return to their starting stored energy.")
        calendar = left.number_input("Calendar loss at 25 °C and 50% SOC (% per year)",
                                     value=100 * defaults.calendar_loss_per_year, format="%.5f")
        cycle = right.number_input("Incremental cycling loss (% per EFC)",
                                   value=100 * defaults.cycle_loss_per_efc, format="%.6f")
        q10 = left.number_input("Calendar temperature multiplier per +10 °C", value=defaults.calendar_q10)
        slope = right.number_input("Calendar SOC weighting slope", value=defaults.calendar_soc_slope)
        cost_enabled = left.checkbox("Estimate degradation cost", value=False)
        price = right.number_input("Assumed capacity replacement cost (INR/kWh)",value=synthetic_prices("INR").replacement)
        submitted = st.form_submit_button("Estimate degradation", type="primary")
    if not submitted:
        return

    try:
        model = LinearAgingModel(calendar / 100, cycle / 100, q10, slope)
        report = analyze_degradation(
            scheduled, model, temperature_c=temperature, profile_repetitions=repetitions,
        )
        _require_finite("Replacement price",price)
        if price<0:
            raise ValueError("Replacement price must be nonnegative.")
    except ValueError as error:
        st.error(str(error))
        return

    final = report.projection[-1]
    st.subheader(f"Projection over {final.elapsed_hours / 24:.4g} days")
    st.caption(f"Effective cell temperature {report.temperature_c:g} °C · "
               f"Starting energy-based SOH {report.initial_soh:.2%}")
    left, middle, right = st.columns(3)
    left.metric("Projected SOH", f"{final.projected_soh:.5%}")
    middle.metric("Estimated capacity loss", f"{final.capacity_loss_kwh:.6g} kWh")
    right.metric("Equivalent full cycles", f"{final.equivalent_full_cycles:.6g}")
    st.dataframe([
        {"Quantity": "Calendar loss", "Value": f"{100 * final.calendar_loss_fraction:.6g} pp"},
        {"Quantity": "Incremental cycle loss", "Value": f"{100 * final.cycle_loss_fraction:.6g} pp"},
        {"Quantity": "Battery-side throughput", "Value": f"{final.battery_throughput_kwh:.6g} kWh"},
        {"Quantity": "Degradation cost proxy",
         "Value": money(final.capacity_loss_kwh*price if cost_enabled else None,compact=True,places=4)},
    ], hide_index=True, width="stretch")
    for warning in report.warnings:
        st.caption(warning)

    st.subheader("SOH projection")
    st.caption("The first pass shows interval estimates. Further points mark completed profile repetitions.")
    st.plotly_chart(soh_projection_chart(report), width="stretch", config={"displaylogo": False})
    st.subheader("Calendar and cycle contributions across one profile")
    st.plotly_chart(aging_components_chart(report), width="stretch", config={"displaylogo": False})
    st.subheader("Battery-side throughput and replayed SOC")
    st.plotly_chart(aging_throughput_chart(report), width="stretch", config={"displaylogo": False})
    st.plotly_chart(soc_chart(scheduled), width="stretch", config={"displaylogo": False})
    with st.expander("Interval history"):
        st.dataframe([{
            "UTC": sample.timestamp.isoformat(),
            "SOC (%)": 100 * sample.soc,
            "Battery-side throughput (kWh)": sample.cumulative.battery_throughput_kwh,
            "Cumulative EFC": sample.cumulative.equivalent_full_cycles,
        } for sample in report.history], hide_index=True, width="stretch")
