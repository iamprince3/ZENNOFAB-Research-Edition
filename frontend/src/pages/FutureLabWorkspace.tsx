import React, { useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, Cpu, Play, ShieldCheck, Sparkles } from "lucide-react";
import { api } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { PlotlyChart } from "../components/PlotlyChart";
import { TechnicalOutputPanel } from "../components/TechnicalOutputPanel";
import { useWorkspaceStore } from "../store/workspaceStore";
import type { AnalysisSummary, DatasetSummary, NavSection, Project } from "../types/zenno";

interface FutureLabWorkspaceProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  capabilities: Set<string>;
  dark: boolean;
  onNavigate: (section: NavSection) => void;
  onAnalysisCreated: () => Promise<void>;
}

export const FutureLabWorkspace: React.FC<FutureLabWorkspaceProps> = ({
  project,
  datasets,
  analyses,
  capabilities,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const { pushEvent, setSolverStatus } = useWorkspaceStore();
  const [datasetId, setDatasetId] = useState<string>("");
  const [horizonHours, setHorizonHours] = useState<number>(24);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [result, setResult] = useState<Record<string, any> | null>(null);

  const siteDatasets = useMemo(() => datasets.filter((d) => d.dataset_kind === "site_energy"), [datasets]);
  const latestSaved = useMemo(
    () => analyses.find((a) => a.analysis_type === "future_lab")?.result || null,
    [analyses]
  );
  const activeRes = result || latestSaved;

  if (!project) {
    return (
      <EmptyStateCard
        icon={Cpu}
        title="Select a Project for ZENNO Future Lab"
        description="ZENNO Future Lab unites Energy Planning (3.0), Electro-Thermal Digital Twin (4.0), Predictive Intelligence (5.0), and Spatial Power Flow (6.0)."
        actionLabel="Open Projects"
        onAction={() => onNavigate("projects")}
      />
    );
  }

  if (!capabilities.has("future_lab")) {
    return (
      <EmptyStateCard
        icon={Cpu}
        title="ZENNOFAB Future Lab (ULTRA PRO MAX)"
        description="Switch to ULTRA PRO MAX edition to orchestrate the full multi-layer coupled engineering workflow and Shared Physics Verification."
        actionLabel="Go to Digital Twin / ZENNO World"
        onAction={() => onNavigate("digital_twin")}
      />
    );
  }

  const handleRun = async () => {
    setBusy(true);
    setErr(null);
    setSolverStatus("Running Future Lab");
    try {
      const res = await api.runFutureLab(project.id, {
        dataset_id: datasetId || null,
        horizon_hours: horizonHours,
      });
      setResult(res.analysis.result);
      await onAnalysisCreated();
      setSolverStatus("Verified");
      pushEvent("Future Lab", "Completed ZENNO Future Lab multi-layer verification");
    } catch (e: any) {
      setErr(e.message || "Future Lab run failed.");
      setSolverStatus("Failed");
    } finally {
      setBusy(false);
    }
  };

  const stages = activeRes?.stages || {};
  const physics = activeRes?.physics_verification;
  const checks = (physics?.checks || []) as Array<Record<string, any>>;

  return (
    <div className="space-y-4">
      <div className="zenno-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[11px] font-mono uppercase tracking-wider text-slate-500">ZENNOFAB V10 · UNIFIED STACK</div>
          <h2 className="text-base sm:text-lg font-semibold flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[#047857] dark:text-[#10B981]" />
            ZENNO Future Lab (Planning → Digital Twin → Predictive → Spatial AC Grid)
          </h2>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Future Lab Dataset"
            value={datasetId}
            onChange={(e) => setDatasetId(e.target.value)}
            className="zenno-input text-xs py-1.5 px-2.5"
          >
            <option value="">Synthetic 24h Benchmark Day</option>
            {siteDatasets.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Forecast Horizon"
            value={horizonHours}
            onChange={(e) => setHorizonHours(Number(e.target.value))}
            className="zenno-input text-xs py-1.5 px-2"
          >
            <option value={12}>12h Horizon</option>
            <option value={24}>24h Horizon</option>
          </select>
          <button type="button" onClick={handleRun} disabled={busy} className="zenno-btn-primary text-xs px-3.5 py-1.5">
            <Play className="w-3.5 h-3.5" /> {busy ? "Orchestrating..." : "Execute Full Stack"}
          </button>
        </div>
      </div>

      {err && (
        <div className="px-3.5 py-2.5 rounded-xl text-xs bg-red-500/10 border border-red-500/30 text-red-700 dark:text-red-300 flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{err}</span>
        </div>
      )}

      {activeRes ? (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <div className="zenno-card p-3.5 space-y-1">
              <div className="text-[11px] font-mono text-slate-500">STAGE 1 · ZENNO 3.0</div>
              <div className="text-xs font-semibold">Planning &amp; AC Balance</div>
              <div className="text-sm font-mono font-semibold text-emerald-600 dark:text-emerald-400">
                {stages.planning_3_0?.nominal_energy_kwh ?? "—"} kWh nominal
              </div>
              <div className="text-[11px] text-slate-500">{stages.planning_3_0?.sizing_status ?? "Evaluated"}</div>
            </div>

            <div className="zenno-card p-3.5 space-y-1">
              <div className="text-[11px] font-mono text-slate-500">STAGE 2 · ZENNO 4.0</div>
              <div className="text-xs font-semibold">Electro-Thermal Twin</div>
              <div className="text-sm font-mono font-semibold text-cyan-600 dark:text-cyan-400">
                Peak {stages.digital_twin_4_0?.peak_temperature_c ?? "—"} °C
              </div>
              <div className="text-[11px] text-slate-500">
                Thermal Res: {stages.digital_twin_4_0?.thermal_balance_residual_kj ?? "0"} kJ
              </div>
            </div>

            <div className="zenno-card p-3.5 space-y-1">
              <div className="text-[11px] font-mono text-slate-500">STAGE 3 · ZENNO 5.0</div>
              <div className="text-xs font-semibold">Predictive Trust Engine</div>
              <div className="text-sm font-mono font-semibold text-indigo-600 dark:text-indigo-400">
                {stages.predictive_5_0?.trust_state ?? "Evaluated"} · RMSE{" "}
                {stages.predictive_5_0?.rmse ?? "—"} kW
              </div>
              <div className="text-[11px] text-slate-500">
                {stages.predictive_5_0?.selected_model || stages.predictive_5_0?.status || "Conformal Forecast"}
              </div>
            </div>

            <div className="zenno-card p-3.5 space-y-1">
              <div className="text-[11px] font-mono text-slate-500">STAGE 4 · ZENNO 6.0</div>
              <div className="text-xs font-semibold">Spatial AC Power Flow</div>
              <div className="text-sm font-mono font-semibold text-amber-600 dark:text-amber-400">
                Min V {stages.spatial_powerflow_6_0?.min_v_pu ?? "—"} pu ·{" "}
                {stages.spatial_powerflow_6_0?.max_branch_loading_pct ?? "—"}%
              </div>
              <div className="text-[11px] text-slate-500">
                Losses: {stages.spatial_powerflow_6_0?.total_loss_kw ?? "—"} kW
              </div>
            </div>
          </div>

          {physics && (
            <div className="zenno-card p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold flex items-center gap-1.5">
                  <ShieldCheck className="w-4 h-4 text-emerald-500" />
                  Unified Physics Verification Scorecard ({physics.passed_count}/{checks.length} Passed · {physics.overall_status})
                </h3>
                <span className="text-[11px] font-mono text-slate-500">{activeRes.coupling_disclosure}</span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
                {checks.map((c, idx) => (
                  <div key={`${c.module}-${idx}`} className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 space-y-1 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">{c.module}</span>
                      {c.status === "Passed" ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0" />
                      ) : (
                        <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" />
                      )}
                    </div>
                    <div className="text-[11px] text-slate-500">{c.invariant}</div>
                    <div className="text-[11px] font-mono text-slate-700 dark:text-slate-300">{c.measured_value}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <PlotlyChart
            height={220}
            dark={dark}
            data={[
              {
                type: "bar",
                x: ["Thermal Residual (kJ)", "Peak Cell Temp (°C)", "Forecast RMSE (kW)", "Max Branch Load (%)"],
                y: [
                  Number(stages.digital_twin_4_0?.thermal_balance_residual_kj || 0),
                  Number(stages.digital_twin_4_0?.peak_temperature_c || 0),
                  Number(stages.predictive_5_0?.rmse || 0),
                  Number(stages.spatial_powerflow_6_0?.max_branch_loading_pct || 0),
                ],
                marker: { color: ["#10B981", "#0EA5E9", "#6366F1", "#F59E0B"] },
              },
            ]}
            layout={{ title: { text: "Cross-Layer Verification Telemetry Snapshot" } }}
          />

          <TechnicalOutputPanel
            title="ZENNO Future Lab · Coupled Multi-Layer Trace"
            summaryContent={<div className="text-xs text-slate-600 dark:text-slate-300">{activeRes.coupling_disclosure}</div>}
            rawPayload={activeRes}
            limitations={activeRes.explanation?.limitations || [activeRes.coupling_disclosure]}
            downloadFilename={`zenno-future-lab-${project.id}.json`}
          />
        </div>
      ) : (
        <EmptyStateCard
          icon={Sparkles}
          title="Execute Unified Future Lab Workflow"
          description="Click Execute Full Stack to pass one consistent site dataset + spatial world across ZENNO 3.0, 4.0, 5.0, and 6.0 engines."
          actionLabel="Execute Full Stack"
          onAction={handleRun}
        />
      )}
    </div>
  );
};
