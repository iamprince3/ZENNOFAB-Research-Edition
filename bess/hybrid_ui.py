"""Side-by-side laboratory residuals and separately labelled engineering sensitivities."""
import json
import streamlit as st

from .finance import money, synthetic_prices
from .forecast import Uncertainty
from .health_ui import _display
from .hybrid import compare_wear_assumptions, evaluate_hybrid
from .reliability import AdaptiveSettings
from .risk_experiment import CUSTOM,RiskExperiment
from .robust import RobustSettings
from .robust_experiment import Selection
from .runtime import bound_study
from .experiment import scenario_template


def render_hybrid(inputs):
    st.title("Hybrid Model Laboratory")
    st.caption("Measured cell research and separate hypothetical pack sensitivities")
    st.warning("An experimental correction is bounded by the current capacity and never changes the AC-meter ledger.")
    health = st.session_state.get("health_result")
    if not health:
        st.info("Evaluate a capacity dataset in AI/ML Intelligence to unlock the hybrid comparison.")
    elif st.button("Compare physics, ML and hybrid"):
        try:
            with st.spinner("Fitting training-cell residuals and explaining validation results…"):
                rows, _, provenance = health
                st.session_state.hybrid_result = (provenance["sha256"],evaluate_hybrid(rows))
        except (ValueError,RuntimeError,ImportError) as exc:
            st.error(f"Hybrid evaluation unavailable. {exc}")
    if health and st.session_state.get("hybrid_result"):
        rows, _, provenance = health
        digest, report = st.session_state.hybrid_result
        if digest==provenance["sha256"]:
            _display(rows,report,provenance)
            st.subheader("Validation feature importance and local sensitivity")
            st.bar_chart(report["explanation"]["validation_mae_increase_pp"],horizontal=True)
            st.write(report["explanation"]["local_sensitivity"])
            st.caption("These perturbations describe model response. Correlated inputs and unrealistic combinations can affect the estimates.")
    if inputs.battery is None:
        return
    st.subheader("INR wear sensitivity")
    st.write("Compare two explicit pack wear hypotheses on identical conditions. The cell models are withheld from both runs.")
    draws = st.number_input("Wear sensitivity draws", 1, 100, 8)
    intervals = len(scenario_template(inputs.scenario,inputs.interval_minutes).profiles.timestamps)
    horizon = st.number_input("Wear sensitivity horizon",1,intervals,min(4,intervals))
    signature = (inputs,draws,horizon)
    if st.button("Run pack wear sensitivity"):
        st.session_state.pop("wear_result",None)
        try:
            uncertainty = Uncertainty(count=draws,horizon=horizon)
            bound_study(uncertainty,multiplier=2)
            tariff = synthetic_prices("INR")
            config = RiskExperiment(inputs.scenario,inputs.interval_minutes,inputs.battery,inputs.grid_limits,
                inputs.initial_soc,uncertainty,CUSTOM[1],off_peak=tariff.off_peak,peak=tariff.peak,
                export=tariff.export,demand=tariff.demand,replacement=tariff.replacement)
            with st.spinner("Replaying coupled aging and dispatch sensitivities…"):
                st.session_state.wear_result = (signature,compare_wear_assumptions(
                    config,RobustSettings(),Selection(),AdaptiveSettings(cost_overrun=300)))
        except (ValueError,OverflowError) as exc:
            st.error(str(exc))
    saved = st.session_state.get("wear_result")
    if saved and saved[0]==signature:
        result = saved[1]
        st.dataframe([{"Policy":k,"Common priced draws":v["pairs"],
            "Higher-wear cost difference":money(v["cost_difference"],compact=True),
            "Wear difference":money(v["wear_difference"],compact=True)} for k,v in result["changes"].items()],
            hide_index=True)
        for label, report in result["studies"].items():
            st.caption(f"{label} · screened candidate {report['recommendation']['validated_candidate'] or 'Unavailable'}")
        st.download_button("Download pack wear sensitivity",json.dumps(result,allow_nan=False),
                           "pack-wear-sensitivity.json","application/json")
