import React, { useState } from "react";
import { AlertTriangle, CheckCircle2, FlaskConical, Loader2, ShieldCheck, TrendingUp } from "lucide-react";
import { api } from "../api/client";
import type { DatasetSummary, Project } from "../types/zenno";

interface DecisionAssurancePanelProps {
  project: Project | null;
  datasets: DatasetSummary[];
  capabilities: Set<string>;
  onAnalysisCreated: () => Promise<void>;
}

const BADGE_STYLE: Record<string, string> = {
  "Accept for computational review": "bg-emerald-50 text-[#0B6E52] border-emerald-200 dark:bg-emerald-950/60 dark:text-[#34D399]",
  Revise: "bg-amber-50 text-amber-800 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300",
  Reject: "bg-red-50 text-red-700 border-red-200 dark:bg-red-950/50 dark:text-red-300",
  "Insufficient evidence": "bg-slate-100 text-slate-700 border-slate-300 dark:bg-slate-800 dark:text-slate-300",
};

export const DecisionAssurancePanel: React.FC<DecisionAssurancePanelProps> = ({
  project,
  datasets,
  capabilities,
  onAnalysisCreated,
}) => {
  const siteDatasets = datasets.filter((d) => d.dataset_kind === "site_energy");
  const [dsId, setDsId] = useState(siteDatasets[0]?.id || "");
  const [scenarioCount, setScenarioCount] = useState(24);
  const [cvarAlpha, setCvarAlpha] = useState(0.8);
  const [disturbance, setDisturbance] = useState("missing_intervals");

  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [assuranceRes, setAssuranceRes] = useState<Record<string, any> | null>(null);
  const [expRes, setExpRes] = useState<Record<string, any> | null>(null);
  const [sensRes, setSensRes] = useState<Record<string, any> | null>(null);
  const [benchRes, setBenchRes] = useState<Record<string, any> | null>(null);

  const effectiveDsId = siteDatasets.some((d) => d.id === dsId) ? dsId : siteDatasets[0]?.id || "";
  const canExperiment = capabilities.has("experiment_management");

  const runAssurance = async () => {
    if (!project || !effectiveDsId) return;
    setBusy("assurance");
    setErr(null);
    try {
      const r = await api.runAssuranceEvaluate(project.id, {
        dataset_id: effectiveDsId,
        scenario_count: scenarioCount,
        cvar_alpha: cvarAlpha,
      });
      setAssuranceRes(r.analysis?.result || null);
      await onAnalysisCreated();
    } catch (e: any) {
      setErr(e.message || "Decision Assurance failed.");
    } finally {
      setBusy(null);
    }
  };

  const runExp = async () => {
    if (!project || !effectiveDsId) return;
    setBusy("experiment");
    setErr(null);
    try {
      const r = await api.runAssuranceExperiment(project.id, {
        dataset_id: effectiveDsId,
        disturbance,
        scenario_count: 12,
      });
      setExpRes(r.analysis?.result || null);
      await onAnalysisCreated();
    } catch (e: any) {
      setErr(e.message || "4-Arm experiment failed.");
    } finally {
      setBusy(null);
    }
  };

  const runSens = async () => {
    if (!project || !effectiveDsId) return;
    setBusy("sensitivity");
    setErr(null);
    try {
      const r = await api.runAssuranceSensitivity(project.id, { dataset_id: effectiveDsId });
      setSensRes(r.analysis?.result || null);
      await onAnalysisCreated();
    } catch (e: any) {
      setErr(e.message || "Sensitivity evaluation failed.");
    } finally {
      setBusy(null);
    }
  };

  const runBench = async () => {
    setBusy("bench");
    setErr(null);
    try {
      const r = await api.getV10Benchmarks();
      setBenchRes(r);
    } catch (e: any) {
      setErr(e.message || "Benchmark run failed.");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-4 text-xs">
      {err && (
        <div className="rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-red-800">{err}</div>
      )}

      {/* Controls */}
      <div className="zenno-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#0B6E52] dark:text-[#34D399]">
              <ShieldCheck className="w-3.5 h-3.5" />
              ZENNOFAB Decision Assurance &amp; Multi-Model Disagreement
            </div>
            <p className="text-[#556965] dark:text-[#8FA39E] mt-0.5">
              Computes Wilson 95% CI empirical feasibility, Rockafellar-Uryasev CVaR, paired oracle regret, multi-model divergence, and 4-Arm data quality checks.
            </p>
          </div>
          <button
            type="button"
            disabled={busy !== null}
            onClick={runBench}
            className="zenno-btn-secondary px-3 py-1.5 text-xs"
          >
            {busy === "bench" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5 text-[#0B6E52]" />}
            Run Analytical Fixtures &amp; Benchmarks
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
          <div>
            <label className="block text-[11px] text-[#556965] mb-1">Site Energy Dataset</label>
            <select
              value={effectiveDsId}
              onChange={(e) => setDsId(e.target.value)}
              className="zenno-input w-full px-2.5 py-2"
            >
              {siteDatasets.length === 0 && <option value="">No site_energy dataset</option>}
              {siteDatasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.row_count} rows)
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[11px] text-[#556965] mb-1">Monte Carlo Draws</label>
            <input
              type="number"
              min={10}
              max={200}
              value={scenarioCount}
              onChange={(e) => setScenarioCount(Number(e.target.value))}
              className="zenno-input w-full px-2.5 py-2"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[#556965] mb-1">CVaR Confidence (alpha)</label>
            <input
              type="number"
              step={0.05}
              min={0.5}
              max={0.95}
              value={cvarAlpha}
              onChange={(e) => setCvarAlpha(Number(e.target.value))}
              className="zenno-input w-full px-2.5 py-2"
            />
          </div>
          <div>
            <label className="block text-[11px] text-[#556965] mb-1">Controlled Disturbance (Arm A–D)</label>
            <select
              value={disturbance}
              onChange={(e) => setDisturbance(e.target.value)}
              className="zenno-input w-full px-2.5 py-2"
            >
              <option value="missing_intervals">Missing Intervals</option>
              <option value="measurement_bias">Measurement Bias</option>
              <option value="outliers">Extreme Load Outliers</option>
              <option value="duplicates">Duplicate Records</option>
              <option value="unit_mismatch">Unit Mismatch (W vs kW)</option>
              <option value="clean">Clean Baseline</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap gap-2.5">
          <button
            type="button"
            disabled={!effectiveDsId || busy !== null}
            onClick={runAssurance}
            className="zenno-btn-primary px-4 py-2 text-xs"
          >
            {busy === "assurance" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ShieldCheck className="w-3.5 h-3.5" />}
            Run Decision Assurance &amp; Multi-Model Audit
          </button>
          <button
            type="button"
            disabled={!effectiveDsId || busy !== null}
            onClick={runSens}
            className="zenno-btn-secondary px-3.5 py-2 text-xs"
          >
            {busy === "sensitivity" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <TrendingUp className="w-3.5 h-3.5" />}
            Sensitivity &amp; ENS Resilience
          </button>
          {canExperiment && (
            <button
              type="button"
              disabled={!effectiveDsId || busy !== null}
              onClick={runExp}
              className="zenno-btn-secondary px-3.5 py-2 text-xs"
            >
              {busy === "experiment" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FlaskConical className="w-3.5 h-3.5 text-[#0B6E52]" />}
              Run 4-Arm Research Experiment (ULTRA PRO MAX)
            </button>
          )}
        </div>
      </div>

      {/* Assurance & Disagreement Output */}
      {assuranceRes && (
        <div className="zenno-card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-display font-semibold">Decision Classification &amp; Uncertainty Audit</h3>
            <span
              className={`px-3 py-1 rounded-full border font-semibold ${
                BADGE_STYLE[assuranceRes.assurance?.classification] || BADGE_STYLE["Insufficient evidence"]
              }`}
            >
              {assuranceRes.assurance?.classification}
            </span>
          </div>
          <p className="text-[#556965] dark:text-[#8FA39E]">{assuranceRes.assurance?.reason}</p>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] border border-[#DCE3E0] dark:border-[#22343A] p-3">
              <div className="text-[#556965]">Empirical Feasibility</div>
              <div className="font-mono font-semibold text-sm mt-0.5">
                {assuranceRes.assurance?.empirical_feasibility != null
                  ? `${(assuranceRes.assurance.empirical_feasibility * 100).toFixed(1)}%`
                  : "—"}
              </div>
              <div className="text-[10px] text-[#556965]">
                95% Wilson CI [{(assuranceRes.assurance?.wilson_ci_95?.low * 100 || 0).toFixed(1)}%, {(assuranceRes.assurance?.wilson_ci_95?.high * 100 || 0).toFixed(1)}%]
              </div>
            </div>
            <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] border border-[#DCE3E0] dark:border-[#22343A] p-3">
              <div className="text-[#556965]">CVaR ({Math.round((assuranceRes.assurance?.risk_metrics?.confidence_level || 0.8) * 100)}%)</div>
              <div className="font-mono font-semibold text-sm mt-0.5">
                {assuranceRes.assurance?.risk_metrics?.cvar_alpha?.toFixed(2) ?? "—"} {assuranceRes.currency}
              </div>
              <div className="text-[10px] text-[#556965]">Mean {assuranceRes.assurance?.risk_metrics?.expected_cost?.toFixed(2) ?? "—"}</div>
            </div>
            <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] border border-[#DCE3E0] dark:border-[#22343A] p-3">
              <div className="text-[#556965]">Multi-Model Cost Spread</div>
              <div className="font-mono font-semibold text-sm mt-0.5">
                {assuranceRes.multimodel_disagreement?.model_cost_spread?.toFixed(2)} {assuranceRes.currency}
              </div>
              <div className="text-[10px] text-[#556965]">Std {assuranceRes.multimodel_disagreement?.model_cost_std?.toFixed(2)}</div>
            </div>
            <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] border border-[#DCE3E0] dark:border-[#22343A] p-3">
              <div className="text-[#556965]">Max Dispatch Disagreement</div>
              <div className="font-mono font-semibold text-sm mt-0.5">
                {assuranceRes.multimodel_disagreement?.max_dispatch_disagreement_kwh?.toFixed(2)} kWh
              </div>
              <div className="text-[10px] text-[#556965]">SOC diff {assuranceRes.multimodel_disagreement?.max_soc_disagreement_pct?.toFixed(2)}%</div>
            </div>
          </div>

          <div className="rounded-xl bg-amber-50/70 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/50 px-3 py-2 text-[11px] text-amber-800 dark:text-amber-300 flex items-center gap-2">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
            <span>{assuranceRes.assurance?.disclaimer}</span>
          </div>
        </div>
      )}

      {/* 4-Arm Research Experiment Output */}
      {expRes && (
        <div className="zenno-card p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-display font-semibold">
              Controlled 4-Arm Experiment Results ({expRes.injected_disturbance})
            </h3>
            <span className="font-mono text-[11px] text-[#556965]">
              Completeness: {(expRes.data_quality?.completeness * 100).toFixed(1)}% · Blocking: {String(expRes.data_quality?.blocking)}
            </span>
          </div>
          <p className="text-[#556965] dark:text-[#8FA39E]">{expRes.honest_interpretation}</p>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[#DCE3E0] dark:border-[#22343A] text-[11px] text-[#556965]">
                  <th className="py-1.5 pr-3">Method Arm</th>
                  <th className="py-1.5 pr-3">False Accept Rate</th>
                  <th className="py-1.5 pr-3">False Reject Rate</th>
                  <th className="py-1.5 pr-3">Coverage</th>
                  <th className="py-1.5 pr-3">Feasibility</th>
                  <th className="py-1.5 pr-3">Mean Regret</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(expRes.arms || {}).map(([arm, row]: [string, any]) => (
                  <tr key={arm} className="border-b border-[#DCE3E0]/50 dark:border-[#22343A]/50 font-mono text-[11px]">
                    <td className="py-2 pr-3 font-semibold text-[#0B6E52] dark:text-[#34D399]">{arm}</td>
                    <td className="py-2 pr-3">{row.false_acceptance_rate}</td>
                    <td className="py-2 pr-3">{row.false_rejection_rate}</td>
                    <td className="py-2 pr-3">{row.recommendation_coverage}</td>
                    <td className="py-2 pr-3">{row.feasibility_rate}</td>
                    <td className="py-2 pr-3">{row.mean_regret ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Sensitivity & ENS Output */}
      {sensRes && (
        <div className="zenno-card p-5 space-y-3">
          <h3 className="text-sm font-display font-semibold">Central-Difference Sensitivity &amp; Islanded ENS</h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            {(sensRes.sensitivities || []).map((s: any) => (
              <div key={s.parameter} className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] border border-[#DCE3E0] dark:border-[#22343A] p-3">
                <div className="font-mono font-semibold">{s.parameter}</div>
                <div className="text-[#556965] mt-0.5">df/dx = {s.central_diff_df_dx} · norm = {s.normalized_sensitivity ?? "—"}</div>
              </div>
            ))}
            <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] border border-[#DCE3E0] dark:border-[#22343A] p-3">
              <div className="font-semibold">Islanded Outage ENS</div>
              <div className="font-mono mt-0.5">{sensRes.resilience?.islanded_stress_ens_kwh} kWh ({sensRes.resilience?.islanded_loss_of_load_hours} h)</div>
            </div>
          </div>
        </div>
      )}

      {/* Analytical Fixtures & Independent Reference Benchmarks Output */}
      {benchRes && (
        <div className="zenno-card p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-display font-semibold">
              Section 33–34 Fixtures ({benchRes.analytical_fixtures?.passed_count}/{benchRes.analytical_fixtures?.total_count} PASS) &amp; Reference Comparators
            </h3>
            <span className="px-2.5 py-0.5 rounded-full bg-emerald-50 text-[#0B6E52] border border-emerald-200 font-semibold">
              {benchRes.independent_benchmarks?.all_passed ? "ALL BENCHMARKS PASS" : "CHECK BENCHMARKS"}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-[#DCE3E0] dark:border-[#22343A] text-[11px] text-[#556965]">
                  <th className="py-1.5 pr-3">Benchmark</th>
                  <th className="py-1.5 pr-3">Expected</th>
                  <th className="py-1.5 pr-3">Observed</th>
                  <th className="py-1.5 pr-3">Abs Error</th>
                  <th className="py-1.5 pr-3">Status</th>
                </tr>
              </thead>
              <tbody>
                {(benchRes.independent_benchmarks?.benchmarks || []).map((bm: any) => (
                  <tr key={bm.benchmark} className="border-b border-[#DCE3E0]/50 dark:border-[#22343A]/50 text-[11px]">
                    <td className="py-2 pr-3 font-medium">{bm.benchmark}</td>
                    <td className="py-2 pr-3 font-mono">{bm.expected}</td>
                    <td className="py-2 pr-3 font-mono">{bm.observed}</td>
                    <td className="py-2 pr-3 font-mono">{bm.abs_error}</td>
                    <td className="py-2 pr-3 font-mono font-semibold text-[#0B6E52]">{bm.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
