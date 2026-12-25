import React, { useState } from "react";
import { BookOpen, CheckCircle2, GraduationCap, ShieldAlert, Sliders } from "lucide-react";
import { useWorkspaceStore } from "../store/workspaceStore";
import { MathFormula } from "./MathFormula";

interface ModelCatalogEntry {
  id: string;
  title: string;
  version: string;
  purpose: string;
  guidedSummary: string;
  equationsLatex: string[];
  variables: Array<{ symbol: string; unit: string; meaning: string }>;
  assumptions: string[];
  limitations: string[];
  reference: string;
}

const MODEL_CATALOG: ModelCatalogEntry[] = [
  {
    id: "ac_balance",
    title: "AC Site Conservation & Energy Ledger",
    version: "bess.simulation v5.0.1 / V10",
    purpose: "Verify zero-tolerance AC power conservation across solar, wind, battery, load, and grid feeder boundaries.",
    guidedSummary:
      "Every interval converts average AC power (kW) into energy (kWh = kW * dt_hours). Any imbalance prevents verified status.",
    equationsLatex: [
      String.raw`G_{\text{imp},t} + \text{PV}_{\text{used},t} + W_{\text{used},t} + P_{\text{dis},t} = L_{\text{served},t} + P_{\text{ch},t} + G_{\text{exp},t}`,
      String.raw`R_{\text{abs}} = \sum_t \left|\text{Supply}_t - \text{Demand}_t\right| \cdot \Delta t_t, \quad \Delta t_t = \frac{\Delta \tau_{\text{sec}}}{3600}`,
    ],
    variables: [
      { symbol: "G_imp, G_exp", unit: "kW", meaning: "Nonnegative grid import and export AC power" },
      { symbol: "P_ch, P_dis", unit: "kW", meaning: "AC-side battery charging and discharging magnitudes" },
      { symbol: "dt", unit: "h", meaning: "Interval duration preserving sub-minute cadence (5s = 5/3600 h)" },
    ],
    assumptions: ["Constant interval-average AC power", "Non-simultaneous battery charge/discharge by default"],
    limitations: ["Does not resolve sub-interval electromagnetic transients or switching harmonics."],
    reference: "Conservation boundary (EQUATIONS.md & Section 05)",
  },
  {
    id: "battery_state",
    title: "Battery State, SOH Denominator & Loss Model",
    version: "bess.battery + degradation D2/D3",
    purpose: "Track stored internal energy, SOH-adjusted SOC limits, conversion losses, rainflow cycle damage, and Arrhenius calendar aging.",
    guidedSummary:
      "Charging energy enters storage reduced by charge efficiency; discharging withdraws internal energy divided by discharge efficiency.",
    equationsLatex: [
      String.raw`E_{t+1} = E_t(1-\sigma)^{\Delta t_t} + \eta_{\text{ch}} P_{\text{ch},t} \Delta t_t - \frac{P_{\text{dis},t} \Delta t_t}{\eta_{\text{dis}}}`,
      String.raw`\text{SOC}_t = \frac{E_t}{E_{\text{rated}} \cdot \text{SOH}_t}, \quad D_{\text{cycle}} = \sum_i \frac{n_i}{N_i}, \quad L_{\text{cal}} = A e^{-E_a/(R T_K)} t^b`,
    ],
    variables: [
      { symbol: "E_t", unit: "kWh", meaning: "Internal stored energy bounded by [SOC_min, SOC_max] * E_cap" },
      { symbol: "SOH_t", unit: "fraction (0–1)", meaning: "Available capacity relative to beginning-of-life E_rated" },
      { symbol: "D_cycle, L_cal", unit: "fraction", meaning: "Downing-Socie rainflow Miner sum & Arrhenius calendar fade" },
    ],
    assumptions: ["Additive calendar + cycling assumption unless calibrated", "Uniform effective cell temperature"],
    limitations: ["Literature defaults are uncalibrated proxies and do not predict thermal runaway or warranty claims."],
    reference: "Downing & Socie (1982); Schmalstieg et al. (2014, DOI 10.1016/j.jpowsour.2014.02.012)",
  },
  {
    id: "dispatch_cvar",
    title: "MILP Dispatch Optimization & Mean–CVaR Risk",
    version: "HiGHS MILP + Rockafellar-Uryasev",
    purpose: "Minimize electricity import costs, demand charges, degradation wear, and worst-tail scenario losses under matched terminal SOC.",
    guidedSummary:
      "Balances time-of-use tariff arbitrage against wear cost while ensuring battery energy finishes equal to its starting state (E_final = E_initial).",
    equationsLatex: [
      String.raw`\min J = \sum_t \left(c^{\text{imp}}_t G_{\text{imp},t} - c^{\text{exp}}_t G_{\text{exp},t}\right)\Delta t_t + C_{\text{demand}} + C_{\text{wear}}`,
      String.raw`\text{CVaR}_{\alpha} = \min_z \left[ z + \frac{1}{1-\alpha}\sum_{s} p_s \max(C_s - z, 0) \right]`,
    ],
    variables: [
      { symbol: "c^imp, c^exp", unit: "INR/kWh", meaning: "Interval electricity import tariff and export credit" },
      { symbol: "alpha", unit: "fraction (0–1)", meaning: "CVaR tail confidence level (Rockafellar & Uryasev, 2000)" },
      { symbol: "u_s >= C_s - z", unit: "INR", meaning: "Epigraph exceedance variable in linear CVaR formulation" },
    ],
    assumptions: ["Matched start/terminal energy prevents artificial end-of-horizon dumping", "Horizons >168 steps use disclosed 96-step rolling chunks"],
    limitations: ["Perfect-foresight S6 Oracle uses future observations unavailable to real operators."],
    reference: "Rockafellar & Uryasev (2000, DOI 10.21314/JOR.2000.038); SciPy/HiGHS MILP",
  },
  {
    id: "decision_assurance",
    title: "Decision Assurance, Wilson CI & Disagreement",
    version: "bess.assurance v10.0.0",
    purpose: "Determine whether computational evidence supports adopting an optimization policy under forecast, asset, and data-quality uncertainty.",
    guidedSummary:
      "Never relies on a single point optimization; combines empirical scenario feasibility, statistical intervals, regret vs oracle, and multi-model spread.",
    equationsLatex: [
      String.raw`\hat{R}(d) = \frac{1}{n}\sum_{s=1}^n \mathbb{I}_{\text{feasible}}(d,s), \quad \text{CI}_{95\%} = \frac{\hat{p} + \frac{z^2}{2n} \pm z\sqrt{\frac{\hat{p}(1-\hat{p})}{n} + \frac{z^2}{4n^2}}}{1 + \frac{z^2}{n}}`,
      String.raw`\Delta_{\text{dispatch}}(A,B) = \sum_t \left| P_{A,t} - P_{B,t} \right| \Delta t_t`,
    ],
    variables: [
      { symbol: "R_hat(d)", unit: "fraction (0–1)", meaning: "Empirical scenario feasibility across evaluated realizations" },
      { symbol: "Regret(d,s)", unit: "INR", meaning: "Operating cost excess over comparable oracle benchmark (feasible pairs)" },
      { symbol: "Delta_dispatch", unit: "kWh", meaning: "L1 dispatch trajectory disagreement between distinct optimization models" },
    ],
    assumptions: ["Bernoulli Wilson CI assumes independent draws", "Failed hard constraints force classification to Reject / Revise"],
    limitations: ["Simulated feasibility is NOT certified field reliability or equipment safety certification."],
    reference: "Wilson (1927, DOI 10.1080/01621459.1927.10502953); ZENNOFAB V10 Research Spec",
  },
  {
    id: "powerflow_twin",
    title: "AC Nodal Power Flow & 1RC Digital Twin",
    version: "bess.powerflow + bess.digital_twin",
    purpose: "Couple feeder impedances (z_pct, tap_pu) into AC Newton-Raphson bus voltage checks alongside ZOH 1RC / Kalman battery state tracking.",
    guidedSummary:
      "Separates steady-state AC nodal voltage constraints from cell-level equivalent circuit dynamics and causal Kalman SOC filtering.",
    equationsLatex: [
      String.raw`P_i = \sum_j |V_i||V_j|\left(G_{ij}\cos(\theta_i-\theta_j) + B_{ij}\sin(\theta_i-\theta_j)\right)`,
      String.raw`V_{\text{term}} = \text{OCV}(\text{SOC}, T) - I R_0 - V_{\text{rc}}, \quad P_{\text{post}} = (I - KH)P_{\text{prior}}(I - KH)^T + K R K^T`,
    ],
    variables: [
      { symbol: "V_i, theta_i", unit: "pu, rad", meaning: "Bus voltage magnitude and phase angle solved on Y_bus" },
      { symbol: "R0, R1, C1", unit: "Ohm, F", meaning: "Ohmic & RC polarization parameters for piecewise constant current ZOH" },
      { symbol: "P_post", unit: "cov", meaning: "Joseph-stabilized positive semi-definite EKF state covariance update" },
    ],
    assumptions: ["Balanced single-phase per-unit network model", "Lumped 1-node C_th thermal capacitance"],
    limitations: ["Does not simulate unbalanced faults, harmonics, or thermal runaway propagation."],
    reference: "Zimmerman et al. MATPOWER (2011, DOI 10.1109/TPWRS.2010.2051168); PyBaMM Thevenin",
  },
];

export const ModelStudioPanel: React.FC = () => {
  const { mode, setMode } = useWorkspaceStore();
  const [selectedId, setSelectedId] = useState<string>(MODEL_CATALOG[0].id);
  const active = MODEL_CATALOG.find((m) => m.id === selectedId) || MODEL_CATALOG[0];

  return (
    <div className="zenno-card p-5 space-y-5 text-xs">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#0B6E52] dark:text-[#34D399]">
            <BookOpen className="w-3.5 h-3.5" />
            ZENNOFAB Mathematical Model Studio
          </div>
          <h2 className="text-base font-display font-semibold mt-0.5">{active.title}</h2>
          <p className="text-[#556965] dark:text-[#8FA39E] mt-0.5">{active.purpose}</p>
        </div>

        <div className="inline-flex rounded-xl bg-[#EEF2F1] dark:bg-[#19272C] p-1 border border-[#DCE3E0] dark:border-[#22343A]">
          <button
            type="button"
            onClick={() => setMode("guided")}
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold cursor-pointer ${
              mode === "guided" ? "bg-[#0B6E52] text-white" : "text-[#556965]"
            }`}
          >
            <GraduationCap className="w-3.5 h-3.5" /> Guided View
          </button>
          <button
            type="button"
            onClick={() => setMode("expert")}
            className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold cursor-pointer ${
              mode === "expert" ? "bg-[#0D1B1A] dark:bg-[#10B981] text-white dark:text-[#0B1214]" : "text-[#556965]"
            }`}
          >
            <Sliders className="w-3.5 h-3.5" /> Expert Equations (KaTeX)
          </button>
        </div>
      </div>

      {/* Model Selector Tabs */}
      <div className="flex flex-wrap gap-1.5">
        {MODEL_CATALOG.map((m) => (
          <button
            key={m.id}
            type="button"
            onClick={() => setSelectedId(m.id)}
            className={`px-3 py-1.5 rounded-xl border font-medium transition cursor-pointer ${
              m.id === active.id
                ? "border-[#0B6E52] bg-emerald-50 dark:bg-emerald-950/50 text-[#0B6E52] dark:text-[#34D399] font-semibold"
                : "border-[#DCE3E0] dark:border-[#22343A] hover:border-[#0B6E52]"
            }`}
          >
            {m.title}
          </button>
        ))}
      </div>

      {/* Guided Overview */}
      <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] border border-[#DCE3E0] dark:border-[#22343A] p-4 space-y-2">
        <div className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0]">Physical Interpretation</div>
        <p className="text-[#556965] dark:text-[#8FA39E] leading-relaxed">{active.guidedSummary}</p>
        <div className="text-[11px] font-mono text-[#0B6E52] dark:text-[#34D399]">
          Version: {active.version} · Source: {active.reference}
        </div>
      </div>

      {/* KaTeX Equations (always cleanly available in Expert or visible block) */}
      <div className="space-y-2.5">
        <div className="text-[11px] font-semibold uppercase tracking-wider text-[#556965]">
          {mode === "expert" ? "Governing Mathematical Formulation (KaTeX)" : "Mathematical Summary"}
        </div>
        <div className="space-y-2">
          {active.equationsLatex.map((tex, idx) => (
            <div
              key={idx}
              className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-white dark:bg-[#0B1214] px-4 py-3"
            >
              <MathFormula latex={tex} displayMode />
            </div>
          ))}
        </div>
      </div>

      {/* Variables, Units, Assumptions & Limitations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] p-3.5 space-y-2">
          <div className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0]">Variables &amp; Canonical Units</div>
          <div className="space-y-1.5">
            {active.variables.map((v) => (
              <div key={v.symbol} className="flex items-start justify-between gap-2 border-b border-[#DCE3E0]/50 dark:border-[#22343A]/50 pb-1 last:border-b-0">
                <span className="font-mono font-semibold text-[#0B6E52] dark:text-[#34D399]">{v.symbol}</span>
                <span className="text-[#556965] dark:text-[#8FA39E] flex-1 px-2">{v.meaning}</span>
                <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[#EEF2F1] dark:bg-[#19272C]">{v.unit}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] p-3.5 space-y-2.5">
          <div>
            <div className="font-semibold text-[#0B6E52] dark:text-[#34D399] flex items-center gap-1 mb-1">
              <CheckCircle2 className="w-3.5 h-3.5" /> Modeling Assumptions
            </div>
            <ul className="list-disc pl-4 space-y-1 text-[#556965] dark:text-[#8FA39E]">
              {active.assumptions.map((a, i) => (
                <li key={i}>{a}</li>
              ))}
            </ul>
          </div>
          <div>
            <div className="font-semibold text-amber-700 dark:text-amber-300 flex items-center gap-1 mb-1">
              <ShieldAlert className="w-3.5 h-3.5" /> Validated Boundaries
            </div>
            <ul className="list-disc pl-4 space-y-1 text-[#556965] dark:text-[#8FA39E]">
              {active.limitations.map((l, i) => (
                <li key={i}>{l}</li>
              ))}
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
};
