"""Render additional formats from the active decision-lab JSON record."""

import json
import streamlit as st

from .technical import decision_csv, decision_html


def decision_reports(title, filename, payload):
    with st.expander("Technical report formats"):
        record = json.loads(payload)
        st.download_button("Download strategy metrics CSV", decision_csv(record), filename + ".csv", "text/csv")
        st.download_button("Download standalone HTML", decision_html(title, record), filename + ".html", "text/html")
        st.caption("For PDF, open the downloaded HTML and choose Print → Save as PDF in your browser.")
