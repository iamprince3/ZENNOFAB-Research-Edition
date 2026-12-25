import React, { useCallback, useEffect, useState } from "react";
import { Activity, AlertTriangle, CheckCircle2, Cpu, FlaskConical, Play, ShieldCheck, Zap } from "lucide-react";
import { api } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { PlotlyChart } from "../components/PlotlyChart";
import { TechnicalOutputPanel } from "../components/TechnicalOutputPanel";
import type { AnalysisSummary, DatasetSummary, NavSection, Project } from "../types/zenno";

interface ResearchBenchmarksWorkspaceProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  capabilities: Set<string>;
  dark: boolean;
  onNavigate: (section: NavSection) => void;
  onAnalysisCreated: () => Promise<void>;
}

type ResearchTab = "studio" | "power_benchmarks" | "network_studies" | "battery_public";

export const ResearchBenchmarksWorkspace: React.FC<ResearchBenchmarksWorkspaceProps> = ({
  project,
  datasets,
  capabilities,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const [tab, setTab] = useState<ResearchTab>("studio");
  const [busy, setBusy] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ kind: "ok" | "err" | "warn"; text: string } | null>(null);

  // Research Studio
  const [expTitle, setExpTitle] = useState("Battery Capacity & SOH Trade-off Study");
  const [expQuestion, setExpQuestion] = useState("How does nominal kWh and starting SOH affect daily MILP dispatch cost?");
  const [expStrategy, setExpStrategy] = useState("grid_search");
  const [expBudget, setExpBudget] = useState(6);
  const [expSeed, setExpSeed] = useState(810);
  const [expApproved, setExpApproved] = useState(true);
  const [experiments, setExperiments] = useState<any[]>([]);
  const [activeExp, setActiveExp] = useState<Record<string, any> | null>(null);

  // Benchmark Lab
  const [benchRes, setBenchRes] = useState<Record<string, any> | null>(null);

  // Sequential Network & Network-Constrained
  const siteDatasets = datasets.filter((d) => d.dataset_kind === "site_energy");
  const [netDatasetId, setNetDatasetId] = useState<string>(siteDatasets[0]?.id || "");
  const [allowSyntheticNet, setAllowSyntheticNet] = useState(false);
  const [tsNetRes, setTsNetRes] = useState<Record<string, any> | null>(null);
  const [ncRes, setNcRes] = useState<Record<string, any> | null>(null);

  // Public Data & Digital Twin Comparison
  const [pubAudit, setPubAudit] = useState<Record<string, any> | null>(null);

  const canBench = capabilities.has("benchmark_lab");
  const canTsNet = capabilities.has("timeseries_powerflow");
  const canNetConstrained = capabilities.has("network_constrained_dispatch");

  const loadExperiments = useCallback(async () => {
    if (!project || !capabilities.has("experiment_management")) return;
    try {
      const res = await api.listResearchExperiments(project.id);
      setExperiments(res.experiments || []);
      if (!activeExp && res.experiments?.length > 0) setActiveExp(res.experiments[0]);
    } catch {
      // handled gracefully
    }
  }, [project, capabilities, activeExp]);

  useEffect(() => {
    loadExperiments();
  }, [loadExperiments]);

  const handleRunExperiment = async () => {
    if (!project) return;
    setBusy("exp");
    setBanner(null);
    try {
      const siteDs = datasets.find((d) => d.dataset_kind === "site_energy");
      const res = await api.runResearchExperiment(project.id, {
        title: expTitle,
        question: expQuestion,
        strategy_type: expStrategy,
        dataset_id: siteDs?.id || null,
        seed: expSeed,
        budget_limit: expBudget,
        approved_by_user: expApproved,
      });
      setActiveExp(res.experiment);
      await loadExperiments();
      setBanner({
        kind: "ok",
        text: `Experiment '${res.experiment.title}' ${res.experiment.deduplicated ? "(cache deduplicated)" : "executed"} · Seed ${expSeed}`,
      });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Experiment failed." });
    } finally {
      setBusy(null);
    }
  };

  const handleRunBenchmarks = async () => {
    if (!project || !canBench) return;
    setBusy("bench");
    setBanner(null);
    try {
      const res = await api.benchmarkPowerSystems(project.id);
      setBenchRes(res);
      setBanner({ kind: "ok", text: `Canonical Benchmarks: ${res.suite_status}` });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Benchmark run failed." });
    } finally {
      setBusy(null);
    }
  };

  const handleRunTsNet = async () => {
    if (!project || !canTsNet) return;
    setBusy("tsnet");
    setBanner(null);
    try {
      const dsId = siteDatasets.some((d) => d.id === netDatasetId) ? netDatasetId : siteDatasets[0]?.id;
      const res = await api.runTimeSeriesNetwork(project.id, {
        dataset_id: dsId || undefined,
        allow_synthetic_benchmark: allowSyntheticNet,
      });
      setTsNetRes(res.analysis.result);
      await onAnalysisCreated();
      setBanner({
        kind: res.analysis.result.feasible ? "ok" : "warn",
        text: `Sequential AC Power Flow: ${res.analysis.result.converged_steps}/${res.analysis.result.steps} steps converged.`,
      });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Time-series network run failed." });
    } finally {
      setBusy(null);
    }
  };

  const handleRunNc = async () => {
    if (!project || !canNetConstrained) return;
    setBusy("nc");
    setBanner(null);
    try {
      const dsId = siteDatasets.some((d) => d.id === netDatasetId) ? netDatasetId : siteDatasets[0]?.id;
      const res = await api.runNetworkConstrainedDispatch(project.id, {
        dataset_id: dsId || undefined,
        allow_synthetic_benchmark: allowSyntheticNet,
      });
      setNcRes(res.analysis.result);
      await onAnalysisCreated();
      setBanner({ kind: "ok", text: `Network-Constrained Dispatch: ${res.analysis.result.status}` });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Network-constrained dispatch failed." });
    } finally {
      setBusy(null);
    }
  };

  const handleLoadPublicAudit = async () => {
    setBusy("pub");
    try {
      setPubAudit(await api.researchPublicDataAudit());
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Audit failed." });
    } finally {
      setBusy(null);
    }
  };

  if (!project) {
    return (
      <EmptyStateCard
        icon={FlaskConical}
        title="Select a Project for Research & Benchmarks"
        description="Run bounded parameter sweeps with Reproducibility Manifests, verify AC solvers on IEEE/WSCC/33-bus feeders, and test sequential AC dispatch."
        actionLabel="Go to Projects"
        onAction={() => onNavigate("projects")}
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="zenno-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[11px] font-mono uppercase tracking-wider text-slate-500">ZENNOFAB V10 · SCIENTIFIC RESEARCH &amp; BENCHMARK LAB</div>
          <h2 className="text-base sm:text-lg font-semibold flex items-center gap-2">
            <FlaskConical className="w-4 h-4 text-[#047857] dark:text-[#10B981]" />
            Research Studio &amp; Independent Power System Benchmark Lab
          </h2>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "studio" as const, label: "Research Studio", icon: FlaskConical },
            { id: "power_benchmarks" as const, label: "IEEE / 33-Bus Benchmarks", icon: ShieldCheck },
            { id: "network_studies" as const, label: "Time-Series & Net-Constrained", icon: Zap },
            { id: "battery_public" as const, label: "Twin & Public Data Audit", icon: Cpu },
          ].map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 cursor-pointer ${
                  tab === t.id ? "bg-[#047857] text-white dark:bg-[#10B981] dark:text-[#071418]" : "hover:bg-slate-100 dark:hover:bg-slate-800/70 text-slate-600 dark:text-slate-300"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      {banner && (
        <div
          role="status"
          className={`px-3.5 py-2.5 rounded-xl text-xs flex items-center gap-2 border ${
            banner.kind === "err" ? "bg-red-500/10 border-red-500/30 text-red-700 dark:text-red-300" : "bg-emerald-500/10 border-emerald-500/30 text-emerald-700 dark:text-emerald-300"
          }`}
        >
          {banner.kind === "ok" ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertTriangle className="w-4 h-4 shrink-0" />}
          <span>{banner.text}</span>
        </div>
      )}

      {tab === "studio" && (
        <div className="space-y-4">
          <div className="zenno-card p-4 space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2 text-xs">
              <input value={expTitle} onChange={(e) => setExpTitle(e.target.value)} className="zenno-input px-2.5 py-1.5" placeholder="Experiment Title" />
              <select value={expStrategy} onChange={(e) => setExpStrategy(e.target.value)} className="zenno-input px-2 py-1.5">
                <option value="grid_search">Grid Search</option>
                <option value="random_search">Random Search</option>
                <option value="sensitivity">Sensitivity Sweep</option>
                <option value="monte_carlo">Monte Carlo</option>
              </select>
              <input type="number" min={2} max={48} value={expBudget} onChange={(e) => setExpBudget(Number(e.target.value))} className="zenno-input px-2 py-1.5" aria-label="Budget Limit" />
              <input type="number" min={0} value={expSeed} onChange={(e) => setExpSeed(Number(e.target.value))} className="zenno-input px-2 py-1.5" aria-label="Seed" />
            </div>
            <input value={expQuestion} onChange={(e) => setExpQuestion(e.target.value)} className="zenno-input text-xs px-2.5 py-1.5 w-full" />
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <label className="flex items-center gap-1.5">
                <input type="checkbox" checked={expApproved} onChange={(e) => setExpApproved(e.target.checked)} />
                <span>Approve bounded batch execution (&gt;12 trials requires explicit consent)</span>
              </label>
              <button type="button" onClick={handleRunExperiment} disabled={busy !== null} className="zenno-btn-primary px-3.5 py-1.5">
                <Play className="w-3.5 h-3.5" /> Execute Experiment
              </button>
            </div>
          </div>

          {activeExp && (
            <div className="zenno-card p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <strong>{activeExp.title} ({activeExp.summary?.trials_executed} trials · {activeExp.summary?.feasible_trials} feasible)</strong>
                <span className="font-mono text-slate-500">Git {activeExp.manifest?.git_commit} · Seed {activeExp.seed}</span>
              </div>
              <div className="text-[11px] font-mono text-amber-700 dark:text-amber-300 bg-amber-500/10 p-2 rounded-lg">
                {activeExp.summary?.statistical_note}
              </div>
              <PlotlyChart
                height={210}
                dark={dark}
                data={[
                  {
                    type: "bar",
                    name: "Operating Bill (INR)",
                    x: (activeExp.summary?.trials || []).map((t: any) => `${t.battery_kwh}kWh/${t.soh}`),
                    y: (activeExp.summary?.trials || []).map((t: any) => t.operating_bill_inr || 0),
                    marker: { color: "#10B981" },
                  },
                ]}
                layout={{ title: { text: "Bounded Experiment Operating Bill Across Configurations" } }}
              />
            </div>
          )}
        </div>
      )}

      {tab === "power_benchmarks" && (
        <div className="zenno-card p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-xs font-semibold">Canonical AC Benchmarks vs Independent SciPy Root Cross-Check</h3>
              <p className="text-[11px] text-slate-500">Tests ZENNO polar Newton-Raphson directly against `scipy.optimize.root(method=&apos;hybr&apos;)` and published reference voltages.</p>
            </div>
            <button type="button" onClick={handleRunBenchmarks} disabled={!canBench || busy !== null} className="zenno-btn-primary text-xs px-3.5 py-1.5">
              <ShieldCheck className="w-3.5 h-3.5" /> Run Benchmark Suite
            </button>
          </div>
          {benchRes && (
            <div className="space-y-3">
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left border-b border-slate-200 dark:border-slate-800 text-slate-500">
                      <th className="py-1.5 pr-3">Benchmark Case</th>
                      <th className="py-1.5 pr-3">Buses</th>
                      <th className="py-1.5 pr-3">NR Max Mismatch (pu)</th>
                      <th className="py-1.5 pr-3">Diff vs SciPy (pu)</th>
                      <th className="py-1.5 pr-3">Min V (pu)</th>
                      <th className="py-1.5 pr-3">Published Ref Min V</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(benchRes.cases || []).map((c: any) => (
                      <tr key={c.benchmark_id} className="border-b border-slate-100 dark:border-slate-900 font-mono text-[11px]">
                        <td className="py-1.5 pr-3 font-sans font-medium">{c.name}</td>
                        <td className="py-1.5 pr-3">{c.bus_count}</td>
                        <td className="py-1.5 pr-3">{c.nr_max_mismatch_pu}</td>
                        <td className="py-1.5 pr-3 text-emerald-600 dark:text-emerald-400">{c.max_vm_diff_vs_scipy_pu}</td>
                        <td className="py-1.5 pr-3">{c.min_v_pu}</td>
                        <td className="py-1.5 pr-3">{c.published_min_v_pu}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="text-[11px] text-slate-500">{benchRes.scope_disclosure}</div>
            </div>
          )}
        </div>
      )}

      {tab === "network_studies" && (
        <div className="space-y-4">
          <div className="zenno-card p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold">Study Dataset:</span>
              <select
                aria-label="Network Study Dataset"
                value={siteDatasets.some((d) => d.id === netDatasetId) ? netDatasetId : siteDatasets[0]?.id || ""}
                onChange={(e) => setNetDatasetId(e.target.value)}
                className="zenno-input px-2.5 py-1"
              >
                <option value="">— No dataset selected —</option>
                {siteDatasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} ({d.row_count}r)
                  </option>
                ))}
              </select>
            </div>
            <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 dark:text-slate-300">
              <input
                type="checkbox"
                checked={allowSyntheticNet}
                onChange={(e) => setAllowSyntheticNet(e.target.checked)}
              />
              Explicitly allow labeled 24h synthetic benchmark (if no dataset selected)
            </label>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="zenno-card p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-xs font-semibold">Sequential Time-Series AC Network Flow</h4>
              <button type="button" onClick={handleRunTsNet} disabled={!canTsNet || busy !== null} className="zenno-btn-primary text-xs px-3 py-1.5">
                Run Sequential AC
              </button>
            </div>
            {tsNetRes && (
              <>
                <div className="text-xs font-mono">
                  Converged: {tsNetRes.converged_steps}/{tsNetRes.steps} · Min V {tsNetRes.worst_min_v_pu} pu · Peak Load {tsNetRes.peak_loading_pct}%
                </div>
                <PlotlyChart
                  height={210}
                  dark={dark}
                  data={[
                    {
                      type: "scatter",
                      mode: "lines+markers",
                      name: "Min Bus V (pu)",
                      x: (tsNetRes.timeseries || []).map((s: any) => s.step),
                      y: (tsNetRes.timeseries || []).map((s: any) => s.min_v_pu),
                      line: { color: "#10B981" },
                    },
                  ]}
                  layout={{ title: { text: "Sequential Voltage Envelope (pu)" } }}
                />
              </>
            )}
          </div>

          <div className="zenno-card p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h4 className="text-xs font-semibold">Network-Constrained Energy Dispatch</h4>
              <button type="button" onClick={handleRunNc} disabled={!canNetConstrained || busy !== null} className="zenno-btn-secondary text-xs px-3 py-1.5">
                Run MILP + AC Loop
              </button>
            </div>
            {ncRes && (
              <div className="space-y-2 text-xs">
                <div className="font-mono font-semibold text-emerald-600 dark:text-emerald-400">{ncRes.status}</div>
                <div className="text-[11px] text-slate-500">{ncRes.approximation_note}</div>
                {(ncRes.iterations || []).map((it: any) => (
                  <div key={it.iter} className="p-2 rounded bg-slate-50 dark:bg-slate-900/60 font-mono text-[11px] flex justify-between">
                    <span>Iter {it.iter} (Cap {it.import_cap_kw} kW)</span>
                    <span>AC OK: {String(it.ac_verified)} · Min V {it.worst_min_v_pu} pu</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
        </div>
      )}

      {tab === "battery_public" && (
        <div className="zenno-card p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold">Digital Twin Multi-Model Comparison &amp; Empirical Provenance Audit</h3>
            <button type="button" onClick={handleLoadPublicAudit} disabled={busy !== null} className="zenno-btn-secondary text-xs px-3 py-1.5">
              <Activity className="w-3.5 h-3.5" /> Run Comparison Audit
            </button>
          </div>
          {pubAudit && (
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 space-y-1">
                  <div className="font-semibold">UConn LFP Empirical Holdout</div>
                  <div className="font-mono text-[11px]">{pubAudit.uconn_empirical_lfp?.verified_holdout_metric}</div>
                  <div className="text-[11px] text-slate-500">{pubAudit.uconn_empirical_lfp?.boundary}</div>
                </div>
                <div className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 space-y-1">
                  <div className="font-semibold">OPSD Public Grid Data Provenance</div>
                  <div className="font-mono text-[11px]">{pubAudit.opsd_public_grid_data?.license}</div>
                  <div className="text-[11px] text-slate-500">{pubAudit.opsd_public_grid_data?.geography_warning}</div>
                </div>
              </div>
              <div className="grid grid-cols-3 gap-2">
                {(pubAudit.digital_twin_comparison?.models || []).map((m: any) => (
                  <div key={m.model_order} className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-900/60 font-mono text-[11px]">
                    <div className="font-bold">{m.model_order} ECM</div>
                    <div>V_end: {m.final_voltage_v} V · Peak: {m.peak_temp_c} °C</div>
                    <div>EKF RMSE: {m.ekf_rmse_pp} pp · UKF: {m.ukf_rmse_pp} pp</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      <TechnicalOutputPanel
        title="ZENNOFAB V10 Reproducibility & Scientific Evidence"
        summaryContent={<div className="text-xs text-slate-600 dark:text-slate-300">All benchmark and research manifests record dataset SHA-256, seed, Git commit, and runtime bounds.</div>}
        rawPayload={{ activeExp, benchRes, tsNetRes, ncRes, pubAudit }}
        limitations={["Sequential power flow omits transient EMT stability; canonical benchmarks verify solver accuracy independently."]}
        downloadFilename={`zenno-research-${project.id}.json`}
      />
    </div>
  );
};
