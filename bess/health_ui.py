"""Session-isolated experimental capacity research workspace."""
from hashlib import sha256
import json

import streamlit as st

from .charts import _figure
from .health import evaluate_health
from .health_data import UPLOAD_BYTES, UCONN_BYTES, parse_checkups, uconn_checkups
from .runtime import retrieve_uconn


def _read(payload):
    if payload.startswith(b"\x1f\x8b"):
        return uconn_checkups(payload)
    return parse_checkups(payload), {"source":"User CSV · provenance unverified", "sha256":sha256(payload).hexdigest()}


def _display(rows, report, provenance):
    st.caption(f"{provenance['source']} · {len(rows):,} reference measurements")
    st.subheader("Measured capacity")
    keys = sorted({r.cell for r in rows})
    cell = st.selectbox("Experimental cell",keys)
    points = [r for r in rows if r.cell==cell]
    figure = _figure("Measured capacity (Ah)")
    figure.update_xaxes(title_text="Elapsed time after first checkup (days)")
    figure.add_scatter(x=[p.elapsed_h/24 for p in points],y=[p.capacity_ah for p in points],
                       mode="lines+markers",line=dict(color="#128363"),name=cell)
    st.plotly_chart(figure)
    crossing = next((p for p in points if p.capacity_ah <= .8*points[0].capacity_ah),None)
    st.caption(f"First measured ≤80% reference capacity at checkup {crossing.ordinal}." if crossing
               else "80% crossing unobserved at the last checkup · right-censored.")
    st.subheader("Independent cell evaluation")
    st.dataframe([{"Model":name,**errors} for name,errors in report["test"].items()],hide_index=True)
    st.caption(f"{report['selected']} selected on validation cells. MAE, RMSE and bias use SOH percentage points.")
    candidates = report["test_predictions"]
    test_cell = st.selectbox("Independent test cell", sorted({r["cell"] for r in candidates}))
    test = [r for r in candidates if r["cell"]==test_cell]
    figure = _figure("Capacity-based SOH (%)")
    figure.update_xaxes(title_text="Target diagnostic index")
    for label,color,ys in (
        ("Measured","#34455c",[100*r["measured"] for r in test]),
        (report["selected"],"#128363",[100*r["predictions"][report["selected"]] for r in test]),
    ):
        figure.add_scatter(x=[r["target"] for r in test],y=ys,name=label,mode="lines+markers",
                           line=dict(color=color))
    if test[0]["low"] is not None:
        figure.add_scatter(x=[r["target"] for r in test],y=[100*r["low"] for r in test],
                           name="Calibrated lower band",mode="lines",line=dict(color="#a1c5b3"))
        figure.add_scatter(x=[r["target"] for r in test],y=[100*r["high"] for r in test],
                           name="Calibrated upper band",fill="tonexty",mode="lines",
                           line=dict(color="#a1c5b3"))
    st.plotly_chart(figure)
    with st.expander("Coverage, applicability and errors"):
        st.write(report["interval"])
        st.write(report["applicability"])
        st.dataframe([{"Checkup":r["target"],"Error (pp)":100*(r["predictions"][report["selected"]]-r["measured"]),
                       "Out of training range":r["ood"]} for r in test],hide_index=True)
    st.download_button("Download capacity benchmark", json.dumps(dict(provenance=provenance,**report),allow_nan=False),
                       "capacity-benchmark.json","application/json")


def render_health(config):
    st.title("AI/ML Intelligence")
    st.caption("Experimental laboratory capacity · Next checkup · Research use")
    st.write("Upload the checksum-verified UConn derivative or a normalized CSV. The model uses only "
             "earlier measurements from an unseen cell to predict its next checkup.")
    upload = st.file_uploader("Capacity dataset (.csv or pinned .gz)",type=["csv","gz"],
                              max_upload_size=8)
    from_file = st.button("Evaluate capacity forecast",type="primary")
    from_online = False
    if config.online_data:
        consent = st.checkbox("I consent to an HTTPS request for the pinned public UConn derivative.")
        from_online = st.button("Retrieve and evaluate",disabled=not consent)
    if from_file or from_online:
        st.session_state.pop("health_result",None)
        try:
            if from_file and upload is None:
                raise ValueError("Select a dataset to evaluate.")
            if from_file and upload.size>(UCONN_BYTES if upload.name.lower().endswith(".gz") else UPLOAD_BYTES):
                raise ValueError("Dataset exceeds the supported file size.")
            with st.spinner("Checking cell identities and evaluating models…"):
                payload = retrieve_uconn(config,consent=consent) if from_online else upload.getvalue()
                rows, provenance = _read(payload)
                report = evaluate_health(rows)
                st.session_state.health_result = (rows,report,provenance)
        except (ValueError,RuntimeError,ImportError,OSError) as exc:
            st.error(f"Evaluation unavailable. {exc}")
    if st.session_state.get("health_result"):
        st.caption("Results correspond to the last evaluated dataset.")
        _display(*st.session_state.health_result)
    else:
        st.info("No evaluated dataset in this session.")
    st.warning("Laboratory validation is specific to the tested cells and protocol. Capacity forecasts stay outside dispatch and RUL decisions.")
