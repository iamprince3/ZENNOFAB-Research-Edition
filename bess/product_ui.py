"""Product navigation and evidence shared by all capability profiles."""
from pathlib import Path
import subprocess

import streamlit as st

from .capabilities import DEMOS, EDITIONS, MODES, RELEASES, V5, pages, status
from .runtime import MAX_DECISIONS
from .version import VERSION


def revision(ref):
    try:
        result = subprocess.run(["git", "rev-parse", "--verify", "--short", f"{ref}^{{commit}}"],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=2, check=True)
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def release_commit(config):
    """Require the local tag or an explicit operator declaration on a packaged release."""
    return revision("refs/tags/v5.0.0") or (config.build_commit if config.release_tag == "v5.0.0" else None)


def version_matrix(v5_commit):
    rows = []
    for label, release in RELEASES.items():
        commit = v5_commit if label == V5 else release.commit
        rows.append({"Edition":EDITIONS[label],"Profile":label,"Status":status(label,v5_commit),
                     "Release tag":release.tag if commit else None,"Release date":release.date if commit else None,
                     "Commit":commit,"Passing tests":release.tests if commit else None,"Features":release.features,
                     "Limitations":release.limitations,"Demo":DEMOS[label]})
    return rows


def render_versions(profile,v5_commit):
    st.title("Version History")
    st.write(f"Current build **{VERSION}** · Selected profile **{profile}** · {status(profile,v5_commit)}")
    st.caption("Capability profiles change the available workspaces in this build. Historical executables come from Git tags.")
    st.dataframe(version_matrix(v5_commit),hide_index=True)
    st.code("git worktree add --detach ../bess-v3-original v3.0.0\n"
            "# In that worktree, use its README and pinned dependency list.",language="powershell")


def render_settings(config, profile, v5_commit):
    st.title("Settings")
    st.write({"Build":VERSION,"Runtime mode":config.mode,
              "Selected profile":profile,"Profile status":status(profile,v5_commit),
              "Revision":config.build_commit or revision("HEAD") or "Unavailable",
              "Online data retrieval":config.online_data,"Maximum interactive draw-intervals":MAX_DECISIONS})
    with st.expander("Release revisions and test counts"):
        st.dataframe(version_matrix(v5_commit), hide_index=True)
    st.caption("INR is the default. USD reproduces explicitly selected historical assumptions. The app performs no FX conversion.")
    st.caption("Dataset uploads are processed in memory for the current browser session.")
    if st.button("Clear this session's research data"):
        for key in ("health_result","hybrid_result","wear_result","dispatch_result","risk_report","adaptive_report","robust_report",
                    "studio_run"):
            st.session_state.pop(key,None)
        st.success("Research results cleared for this session.")


def render_challenge(profile, v5_commit):
    st.title("Competition Challenge")
    st.caption(f"{profile} · {status(profile,v5_commit)}")
    available = pages(profile)
    st.write(f"Use **Apply profile demo** for the {DEMOS[profile]} scenario. "
             "All demonstrations use synthetic site profiles.")
    routes = (
        ("Experiment Studio","Configure a repeatable replay and inspect its AC ledger."),
        ("Industrial Scenario Laboratory","Start with the physical battery and site ledger."),
        ("Economic Optimization Laboratory","Choose INR prices and compare the scheduled no-battery baseline."),
        ("Adaptive Decision Laboratory","Introduce a load surge and inspect what the optimizer knew."),
        ("Robust Optimization Laboratory","Compare the same disturbance, reserve, feasible costs and tail risk."),
        ("AI/ML Intelligence","Upload the verified laboratory dataset and inspect held-out cell predictions."),
        ("Report Export","Download evidence and reproduce the run."),
    )
    for name, explanation in routes:
        if name in available:
            st.button(name,key=f"guide-{name}",on_click=lambda route=name: st.session_state.update(workspace=route))
            st.caption(explanation)


def mode_summary(mode):
    return {
        MODES[0]:"Research · inspect equations, dataset provenance and independent validation.",
        MODES[1]:"Industry · compare INR operating expense, wear and feasibility.",
        MODES[2]:"Judge · follow the Competition Challenge and export reproducible evidence.",
    }[mode]
