import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BrainCircuit,
  CheckCircle2,
  GitCompare,
  Layers,
  Lock,
  Play,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { api } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { InfoTip } from "../components/InfoTip";
import { PlotlyChart } from "../components/PlotlyChart";
import { TechnicalOutputPanel } from "../components/TechnicalOutputPanel";
import { useWorkspaceStore } from "../store/workspaceStore";
import type { AnalysisSummary, DatasetSummary, EditionId, GlossaryEntry, NavSection, Project } from "../types/zenno";

interface PredictiveWorkspaceProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  glossary: Record<string, GlossaryEntry>;
  edition: EditionId;
  capabilities: Set<string>;
  dark: boolean;
  onNavigate: (nav: NavSection) => void;
  onAnalysisCreated: () => Promise<void>;
}

type PredTab = "forecast" | "anomaly" | "counterfactual" | "decision";

export const PredictiveWorkspace: React.FC<PredictiveWorkspaceProps> = ({
  project,
  datasets,
  glossary,
  edition,
  capabilities,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const { pushEvent, setSolverStatus } = useWorkspaceStore();
  const canForecast = capabilities.has("predictive_forecasting");
  const canCounterfactual = capabilities.has("predictive_counterfactual");
  const canPromote = capabilities.has("predictive_model_promotion");

  const [tab, setTab] = useState<PredTab>(canForecast ? "forecast" : "counterfactual");
  const siteDatasets = datasets.filter((d) => d.dataset_kind === "site_energy");
  const vitDatasets = datasets.filter((d) => d.dataset_kind === "battery_telemetry_vit");

  const [datasetId, setDatasetId] = useState<string>("");
  const [vitDatasetId, setVitDatasetId] = useState<string>("");
  const [target, setTarget] = useState<string>("load_kw");
  const [horizonHours, setHorizonHours] = useState<number>(24);
  const [injectAnomaly, setInjectAnomaly] = useState<boolean>(true);

  const [forecastRes, setForecastRes] = useState<any>(null);
  const [anomalyRes, setAnomalyRes] = useState<any>(null);
  const [counterfactualRes, setCounterfactualRes] = useState<any>(null);
  const [decisionRes, setDecisionRes] = useState<any>(null);
  const [models, setModels] = useState<any[]>([]);
  const [confirmPromote, setConfirmPromote] = useState<boolean>(false);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (siteDatasets.length > 0 && !siteDatasets.some((d) => d.id === datasetId)) {
      setDatasetId(siteDatasets[0].id);
    }
  }, [siteDatasets, datasetId]);

  useEffect(() => {
    if (vitDatasets.length > 0 && !vitDatasets.some((d) => d.id === vitDatasetId)) {
      setVitDatasetId(vitDatasets[0].id);
    }
  }, [vitDatasets, vitDatasetId]);

  const loadModels = async () => {
    if (!project || !capabilities.has("predictive_retraining")) return;
    try {
      const res = await api.listForecastModels(project.id);
      setModels(res.models || []);
    } catch {
      // Ignore if unauthorized in edition
    }
  };

  useEffect(() => {
    void loadModels();
  }, [project?.id, edition]);

  if (!project) {
    return (
      <EmptyStateCard
        icon={BrainCircuit}
        title="Select a Project for Predictive Intelligence"
        description="Choose or create a project before running rolling-origin forecasting, AI Trust diagnostics, anomaly detection, or prediction-to-decision replay."
        actionLabel="Go to Projects"
        onAction={() => onNavigate("projects")}
      />
    );
  }

  const runAction = async (label: string, fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    setSolverStatus(`Running ${label}...`);
    try {
      await fn();
      pushEvent("Predictive Lab", `${label} completed cleanly.`, "info");
      setSolverStatus("Ready (Local CPU)");
      await onAnalysisCreated();
    } catch (e: any) {
      const msg = e?.message || "Predictive workflow failed.";
      setError(msg);
      pushEvent("Predictive Lab", `${label} error: ${msg}`, "error");
      setSolverStatus("Error — check diagnostics");
    } finally {
      setBusy(false);
    }
  };

  const handleForecast = () =>
    runAction("Energy Future Simulator", async () => {
      const res = await api.runPredictiveForecast(project.id, {
        dataset_id: datasetId,
        target,
        horizon_hours: horizonHours,
        bootstrap_paths: 12,
      });
      setForecastRes(res.analysis.result);
    });

  const handleAnomaly = () =>
    runAction("Battery Anomaly Scan", async () => {
      const res = await api.runPredictiveAnomaly(project.id, {
        dataset_id: vitDatasetId || null,
        inject_synthetic_anomaly: injectAnomaly,
      });
      setAnomalyRes(res.analysis.result);
    });

  const handleCounterfactual = () =>
    runAction("Counterfactual What-If", async () => {
      const res = await api.runPredictiveCounterfactual(project.id, {
        dataset_id: datasetId,
      });
      setCounterfactualRes(res.analysis.result);
    });

  const handleDecision = () =>
    runAction("Prediction-to-Decision Replay", async () => {
      const res = await api.runPredictiveDecision(project.id, {
        dataset_id: datasetId,
      });
      setDecisionRes(res.analysis.result);
    });

  const handleRetrain = () =>
    runAction("Forecast Model Retrain Candidate", async () => {
      await api.retrainForecastModel(project.id, {
        dataset_id: datasetId,
        target,
        horizon_hours: horizonHours,
      });
      await loadModels();
    });

  const handlePromote = (modelId: string) =>
    runAction("Promote Forecast Model", async () => {
      await api.promoteForecastModel(project.id, modelId, confirmPromote);
      setConfirmPromote(false);
      await loadModels();
    });

  const trustBadgeStyle = (state: string) => {
    if (state === "Supported") return "bg-emerald-500/15 text-[#047857] dark:text-[#10B981] border-[#10B981]/40";
    if (state === "Limited evidence") return "bg-cyan-500/15 text-cyan-700 dark:text-cyan-300 border-cyan-500/35";
    if (state === "High uncertainty") return "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/40";
    return "bg-red-500/15 text-red-700 dark:text-red-300 border-red-500/40";
  };

  return (
    <div className="space-y-5">
      <div className="zenno-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <BrainCircuit className="w-5 h-5 text-[#047857] dark:text-[#10B981]" />
              <h1 className="text-xl font-display font-bold text-[#151D24] dark:text-[#E8EDF0]">
                Predictive Intelligence &amp; AI Trust Studio
              </h1>
            </div>
            <p className="mt-1 text-xs text-[#64748B] dark:text-slate-400">
              Causal rolling-origin forecasting, conformal intervals, AI Trust auditing, battery anomalies, counterfactual scenarios &amp; closed-loop decision impact.
            </p>
          </div>

          <div className="flex items-center gap-2">
            <label htmlFor="pred-dataset-select" className="text-xs text-[#64748B]">Site Dataset:</label>
            <select
              id="pred-dataset-select"
              value={datasetId}
              onChange={(e) => setDatasetId(e.target.value)}
              className="rounded-lg border border-[#DCE2E7] dark:border-[#304047] bg-white dark:bg-[#10171C] px-3 py-1.5 text-xs text-[#151D24] dark:text-[#E8EDF0]"
            >
              {siteDatasets.length === 0 ? (
                <option value="">No site_energy dataset loaded</option>
              ) : (
                siteDatasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} ({d.row_count} pts)
                  </option>
                ))
              )}
            </select>
          </div>
        </div>

        {/* Workspace Sub-tabs */}
        <div className="mt-4 flex flex-wrap gap-2">
          {[
            { id: "forecast" as const, label: "Energy Future Simulator (ULTRA+)", locked: !canForecast, icon: Activity },
            { id: "anomaly" as const, label: "Battery Anomaly & Drift (ULTRA+)", locked: !canForecast, icon: AlertTriangle },
            { id: "counterfactual" as const, label: "Counterfactual Studio (PRO+)", locked: !canCounterfactual, icon: GitCompare },
            { id: "decision" as const, label: "Prediction-to-Decision & Governance (ULTRA+)", locked: !canForecast, icon: Layers },
          ].map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                disabled={item.locked}
                onClick={() => setTab(item.id)}
                className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold transition cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed ${
                  active
                    ? "bg-[#047857] text-white shadow-sm"
                    : "bg-[#F5F6F8] dark:bg-[#10171C] text-[#151D24] dark:text-[#E8EDF0] border border-[#DCE2E7] dark:border-[#304047]"
                }`}
              >
                {item.locked ? <Lock className="w-3.5 h-3.5" /> : <Icon className="w-3.5 h-3.5" />}
                {item.label}
              </button>
            );
          })}
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-red-300 bg-red-50 dark:bg-red-950/35 dark:border-red-800 px-4 py-3 text-xs text-red-700 dark:text-red-300">
          {error}
        </div>
      )}

      {siteDatasets.length === 0 && (tab === "forecast" || tab === "counterfactual" || tab === "decision") && (
        <EmptyStateCard
          icon={BrainCircuit}
          title="Import a Site Energy Dataset First"
          description="Predictive forecasting, counterfactual simulations, and prediction-to-decision replay require an imported CSV/XLSX profile or explicit synthetic benchmark in Data Center."
          actionLabel="Open Data Center"
          onAction={() => onNavigate("data")}
        />
      )}

      {/* TAB 1: Energy Future Simulator & Forecasting Model Lab */}
      {tab === "forecast" && canForecast && siteDatasets.length > 0 && (
        <div className="space-y-4">
          <div className="zenno-card p-4 flex flex-wrap items-end gap-4">
            <div>
              <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Target Variable</label>
              <select
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                className="rounded-lg border border-[#DCE2E7] dark:border-[#304047] bg-white dark:bg-[#10171C] px-3 py-2 text-xs"
              >
                <option value="load_kw">Electricity Demand (load_kw)</option>
                <option value="solar_kw">Solar PV Generation (solar_kw)</option>
                <option value="net_load_kw">Site Net Load (net_load_kw)</option>
                <option value="peak_demand_kw">Peak Demand Window (peak_demand_kw)</option>
              </select>
            </div>

            <div>
              <label className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#64748B] mb-1">
                Forecast Horizon <InfoTip entry={glossary.forecast_horizon_h} />
              </label>
              <select
                value={horizonHours}
                onChange={(e) => setHorizonHours(Number(e.target.value))}
                className="rounded-lg border border-[#DCE2E7] dark:border-[#304047] bg-white dark:bg-[#10171C] px-3 py-2 text-xs"
              >
                <option value={1}>1 Hour Ahead</option>
                <option value={6}>6 Hours Ahead</option>
                <option value={24}>24 Hours Ahead</option>
                <option value={48}>48 Hours Ahead</option>
                <option value={168}>168 Hours (requires &gt;= 72h history)</option>
              </select>
            </div>

            <button
              type="button"
              disabled={busy || !datasetId}
              onClick={handleForecast}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#047857] hover:bg-[#065f46] text-white text-xs font-semibold transition cursor-pointer disabled:opacity-50"
            >
              <Play className="w-3.5 h-3.5" /> Run Forecast Lab
            </button>
          </div>

          {forecastRes && (
            <>
              <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
                <div className="zenno-card p-4">
                  <div className="text-[11px] text-[#64748B]">Best Supported Model</div>
                  <div className="mt-1 font-display font-bold text-base text-[#151D24] dark:text-[#E8EDF0]">
                    {forecastRes.selected_model_name}
                  </div>
                  <div className="mt-1 text-[11px] text-[#047857] dark:text-[#10B981]">
                    Holdout RMSE {forecastRes.selected_rmse} · MAE {forecastRes.selected_mae}
                  </div>
                </div>

                <div className="zenno-card p-4">
                  <div className="flex items-center gap-1 text-[11px] text-[#64748B]">
                    Conformal 90% PI <InfoTip entry={glossary.conformal_pi_90} />
                  </div>
                  <div className="mt-1 font-mono font-bold text-base text-[#151D24] dark:text-[#E8EDF0]">
                    ±{(forecastRes.pi_mean_width_90 / 2).toFixed(2)} avg
                  </div>
                  <div className="mt-1 text-[11px] text-[#64748B]">Empirical calibration band (not safety bound)</div>
                </div>

                <div className="zenno-card p-4 md:col-span-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1 text-[11px] text-[#64748B]">
                      AI Trust Engine <InfoTip entry={glossary.ai_trust_state} />
                    </span>
                    <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${trustBadgeStyle(forecastRes.trust.trust_state)}`}>
                      {forecastRes.trust.trust_state}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[11px] text-[#151D24] dark:text-slate-300 leading-relaxed">
                    {forecastRes.trust.reasons[0]} Shift z={forecastRes.trust.distribution_shift_z} · Extrapolation ratio {forecastRes.trust.extrapolation_ratio}
                  </p>
                </div>
              </div>

              <div className="zenno-card p-4">
                <PlotlyChart
                  dark={dark}
                  height={330}
                  data={[
                    {
                      type: "scatter",
                      mode: "lines",
                      name: "Observed History",
                      x: forecastRes.history_timestamps.map((_: any, i: number) => `t-${forecastRes.history_values.length - i}`),
                      y: forecastRes.history_values,
                      line: { color: dark ? "#E8EDF0" : "#151D24", width: 2 },
                    },
                    {
                      type: "scatter",
                      mode: "lines",
                      name: "Point Forecast",
                      x: forecastRes.future_labels,
                      y: forecastRes.point_forecast,
                      line: { color: "#10B981", width: 2.5 },
                    },
                    {
                      type: "scatter",
                      mode: "lines",
                      name: "Conformal 90% Upper",
                      x: forecastRes.future_labels,
                      y: forecastRes.pi_90_upper,
                      line: { color: "#06B6D4", width: 1, dash: "dot" },
                    },
                    {
                      type: "scatter",
                      mode: "lines",
                      name: "Conformal 90% Lower",
                      x: forecastRes.future_labels,
                      y: forecastRes.pi_90_lower,
                      fill: "tonexty",
                      fillcolor: "rgba(6, 182, 212, 0.14)",
                      line: { color: "#06B6D4", width: 1, dash: "dot" },
                    },
                  ]}
                  layout={{
                    title: { text: `Future Simulator (${forecastRes.target}) · ${forecastRes.selected_model_name} + 90% Conformal Envelope` },
                    xaxis: { title: "Chronological Step" },
                    yaxis: { title: forecastRes.target },
                  }}
                />
              </div>

              <div className="zenno-card p-4 overflow-x-auto">
                <div className="text-xs font-display font-semibold mb-2">Chronological Rolling-Origin Benchmark Table</div>
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[#DCE2E7] dark:border-[#304047] text-left text-[#64748B]">
                      <th className="py-2 pr-3">Model</th>
                      <th className="py-2 pr-3">RMSE</th>
                      <th className="py-2 pr-3">MAE</th>
                      <th className="py-2 pr-3">Bias</th>
                      <th className="py-2 pr-3">PI 90% Cov</th>
                      <th className="py-2 pr-3">Runtime</th>
                    </tr>
                  </thead>
                  <tbody>
                    {forecastRes.models.map((m: any) => (
                      <tr key={m.model_key} className="border-b border-[#DCE2E7]/60 dark:border-[#304047]/60 font-mono">
                        <td className="py-2 pr-3 font-sans font-semibold">
                          {m.model_name}{" "}
                          {m.model_key === forecastRes.selected_model_key && (
                            <span className="ml-1 text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/15 text-[#047857] dark:text-[#10B981]">
                              BEST
                            </span>
                          )}
                        </td>
                        <td className="py-2 pr-3">{m.rmse}</td>
                        <td className="py-2 pr-3">{m.mae}</td>
                        <td className="py-2 pr-3">{m.bias}</td>
                        <td className="py-2 pr-3">{(m.pi_90_coverage * 100).toFixed(1)}%</td>
                        <td className="py-2 pr-3">{m.runtime_ms} ms</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <TechnicalOutputPanel
                title="Forecasting Lab & Trust Diagnostics"
                summaryContent={<div className="text-xs">{forecastRes.baseline_comparison_note}</div>}
                rawPayload={forecastRes}
                limitations={[forecastRes.uncertainty_disclaimer, ...(forecastRes.trust?.reasons || [])]}
                downloadFilename="zenno-forecast-lab.json"
              />
            </>
          )}
        </div>
      )}

      {/* TAB 2: Predictive Battery Anomaly & Drift */}
      {tab === "anomaly" && canForecast && (
        <div className="space-y-4">
          <div className="zenno-card p-4 flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap items-center gap-4">
              <div>
                <label className="block text-[11px] font-semibold text-[#64748B] mb-1">Telemetry Source</label>
                <select
                  value={vitDatasetId}
                  onChange={(e) => setVitDatasetId(e.target.value)}
                  className="rounded-lg border border-[#DCE2E7] dark:border-[#304047] bg-white dark:bg-[#10171C] px-3 py-2 text-xs"
                >
                  <option value="">Built-in HPPC Synthetic Benchmark</option>
                  {vitDatasets.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name} ({d.provenance})
                    </option>
                  ))}
                </select>
              </div>
              {!vitDatasetId && (
                <label className="inline-flex items-center gap-2 text-xs cursor-pointer pt-4">
                  <input
                    type="checkbox"
                    checked={injectAnomaly}
                    onChange={(e) => setInjectAnomaly(e.target.checked)}
                    className="rounded"
                  />
                  Inject Labeled Synthetic Voltage/Thermal Spike Demo
                </label>
              )}
            </div>

            <button
              type="button"
              disabled={busy}
              onClick={handleAnomaly}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#047857] hover:bg-[#065f46] text-white text-xs font-semibold transition cursor-pointer disabled:opacity-50"
            >
              <AlertTriangle className="w-3.5 h-3.5" /> Run Battery Anomaly Screen
            </button>
          </div>

          {anomalyRes && (
            <>
              <div className="rounded-xl border border-amber-300 bg-amber-50 dark:bg-amber-950/30 dark:border-amber-800 px-4 py-2.5 text-xs text-amber-800 dark:text-amber-300">
                {anomalyRes.diagnostic_disclaimer} · Provenance: <strong>{anomalyRes.provenance}</strong>
              </div>
              <div className="zenno-card p-4">
                <PlotlyChart
                  dark={dark}
                  height={300}
                  data={[
                    {
                      type: "scatter",
                      mode: "lines",
                      name: "Voltage Residual (mV)",
                      x: anomalyRes.series.time_s,
                      y: anomalyRes.series.voltage_residual_mv,
                      line: { color: "#06B6D4", width: 2 },
                    },
                    {
                      type: "scatter",
                      mode: "lines",
                      name: "Thermal CUSUM (degC)",
                      x: anomalyRes.series.time_s,
                      y: anomalyRes.series.thermal_cusum_c,
                      yaxis: "y2",
                      line: { color: "#F59E0B", width: 2 },
                    },
                  ]}
                  layout={{
                    title: { text: `ECM Voltage Residual & Thermal Change-Point Screening (${anomalyRes.summary.total_flagged_steps} flagged steps)` },
                    xaxis: { title: "Time (s)" },
                    yaxis: { title: "V Residual (mV)" },
                    yaxis2: { title: "Thermal CUSUM (degC)", overlaying: "y", side: "right" },
                  }}
                />
              </div>
              <TechnicalOutputPanel
                title="Battery Anomaly & Quality Report"
                summaryContent={<div className="text-xs">{anomalyRes.explanation?.what_happened}</div>}
                rawPayload={anomalyRes}
                limitations={[anomalyRes.diagnostic_disclaimer]}
                downloadFilename="zenno-battery-anomaly.json"
              />
            </>
          )}
        </div>
      )}

      {/* TAB 3: Counterfactual Energy Engine */}
      {tab === "counterfactual" && canCounterfactual && siteDatasets.length > 0 && (
        <div className="space-y-4">
          <div className="zenno-card p-4 flex items-center justify-between gap-4">
            <div className="text-xs text-[#64748B] dark:text-slate-300">
              Evaluates 6 standardized hardware/solar/demand/reserve perturbations over identical operating horizons via AC simulation &amp; HiGHS dispatch.
            </div>
            <button
              type="button"
              disabled={busy || !datasetId}
              onClick={handleCounterfactual}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#047857] hover:bg-[#065f46] text-white text-xs font-semibold transition cursor-pointer shrink-0 disabled:opacity-50"
            >
              <GitCompare className="w-3.5 h-3.5" /> Run Counterfactual Studio
            </button>
          </div>

          {counterfactualRes && (
            <>
              <div className="zenno-card p-4 overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[#DCE2E7] dark:border-[#304047] text-left text-[#64748B]">
                      <th className="py-2 pr-3">Scenario</th>
                      <th className="py-2 pr-3">Status</th>
                      <th className="py-2 pr-3">Operating Cost</th>
                      <th className="py-2 pr-3">Peak Demand</th>
                      <th className="py-2 pr-3">RE Utilization</th>
                      <th className="py-2 pr-3">EFC</th>
                    </tr>
                  </thead>
                  <tbody>
                    {counterfactualRes.scenarios.map((s: any) => (
                      <tr key={s.scenario} className="border-b border-[#DCE2E7]/60 dark:border-[#304047]/60 font-mono">
                        <td className="py-2 pr-3 font-sans font-semibold">{s.scenario}</td>
                        <td className="py-2 pr-3">{s.status}</td>
                        <td className="py-2 pr-3">{s.operating_cost !== null ? s.operating_cost.toLocaleString() : "—"}</td>
                        <td className="py-2 pr-3">{s.peak_demand_kw !== null ? `${s.peak_demand_kw} kW` : "—"}</td>
                        <td className="py-2 pr-3">{s.renewable_utilization_pct !== null ? `${s.renewable_utilization_pct}%` : "—"}</td>
                        <td className="py-2 pr-3">{s.efc ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <TechnicalOutputPanel
                title="Counterfactual Scenarios"
                summaryContent={<div className="text-xs">{counterfactualRes.counterfactual_boundary}</div>}
                rawPayload={counterfactualRes}
                limitations={[counterfactualRes.counterfactual_boundary]}
                downloadFilename="zenno-counterfactuals.json"
              />
            </>
          )}
        </div>
      )}

      {/* TAB 4: Prediction-to-Decision & Model Versioning */}
      {tab === "decision" && canForecast && siteDatasets.length > 0 && (
        <div className="space-y-4">
          <div className="zenno-card p-4 flex flex-wrap items-center justify-between gap-4">
            <div className="text-xs text-[#64748B] dark:text-slate-300 max-w-2xl">
              Tests whether lower statistical forecast RMSE actually improves realized HiGHS economic dispatch cost and exposes Accuracy-Decision Paradoxes cleanly.
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={busy || !datasetId}
                onClick={handleDecision}
                className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#047857] hover:bg-[#065f46] text-white text-xs font-semibold transition cursor-pointer disabled:opacity-50"
              >
                <Layers className="w-3.5 h-3.5" /> Run Decision Impact Replay
              </button>
              <button
                type="button"
                disabled={busy || !datasetId}
                onClick={handleRetrain}
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-[#DCE2E7] dark:border-[#304047] text-xs font-semibold hover:bg-[#F5F6F8] dark:hover:bg-[#10171C] transition cursor-pointer disabled:opacity-50"
              >
                <RefreshCw className="w-3.5 h-3.5" /> Train Candidate Version
              </button>
            </div>
          </div>

          {decisionRes && (
            <>
              <div className="rounded-xl border border-[#06B6D4]/40 bg-cyan-50/70 dark:bg-cyan-950/30 px-4 py-3 text-xs text-[#151D24] dark:text-cyan-200 flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-[#06B6D4] shrink-0" />
                <span>{decisionRes.paradox_note}</span>
              </div>

              <div className="zenno-card p-4">
                <PlotlyChart
                  dark={dark}
                  height={300}
                  data={[
                    {
                      type: "bar",
                      name: "Realized Operating Cost",
                      x: decisionRes.strategies.map((s: any) => s.label),
                      y: decisionRes.strategies.map((s: any) => s.realized_operating_cost),
                      marker: { color: "#10B981" },
                    },
                    {
                      type: "scatter",
                      mode: "lines+markers",
                      name: "Forecast RMSE (kW)",
                      yaxis: "y2",
                      x: decisionRes.strategies.map((s: any) => s.label),
                      y: decisionRes.strategies.map((s: any) => s.forecast_rmse_kw),
                      line: { color: "#F59E0B", width: 2.5 },
                    },
                  ]}
                  layout={{
                    title: { text: "Prediction-to-Decision Evaluation: Forecast RMSE vs Realized Operating Cost" },
                    yaxis: { title: "Realized Cost (INR/USD)" },
                    yaxis2: { title: "Forecast RMSE (kW)", overlaying: "y", side: "right" },
                  }}
                />
              </div>
            </>
          )}

          {/* Self-Correcting Forecast Model Registry */}
          <div className="zenno-card p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs font-display font-semibold">Versioned Forecast Model Registry</div>
              {canPromote && (
                <label className="inline-flex items-center gap-2 text-xs text-[#64748B] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={confirmPromote}
                    onChange={(e) => setConfirmPromote(e.target.checked)}
                    className="rounded"
                  />
                  Confirm promotion of superior candidate (ULTRA PRO MAX)
                </label>
              )}
            </div>
            {models.length === 0 ? (
              <div className="text-xs text-[#64748B]">No candidate models trained yet. Click &quot;Train Candidate Version&quot; above.</div>
            ) : (
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-[#DCE2E7] dark:border-[#304047] text-left text-[#64748B]">
                    <th className="py-2 pr-3">Version</th>
                    <th className="py-2 pr-3">Target / Model</th>
                    <th className="py-2 pr-3">RMSE</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {models.map((m: any) => (
                    <tr key={m.id} className="border-b border-[#DCE2E7]/60 dark:border-[#304047]/60 font-mono">
                      <td className="py-2 pr-3">{m.version_tag}</td>
                      <td className="py-2 pr-3 font-sans">{m.target} · {m.model_name}</td>
                      <td className="py-2 pr-3">{m.metrics?.rmse}</td>
                      <td className="py-2 pr-3">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] ${m.status === "promoted" ? "bg-emerald-500/15 text-[#047857]" : "bg-slate-200/70 dark:bg-slate-700"}`}>
                          {m.status}
                        </span>
                      </td>
                      <td className="py-2 pr-3">
                        {m.status !== "promoted" && canPromote ? (
                          <button
                            type="button"
                            disabled={!confirmPromote || busy}
                            onClick={() => handlePromote(m.id)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#047857] text-white text-[11px] font-sans font-semibold disabled:opacity-40 cursor-pointer"
                          >
                            <CheckCircle2 className="w-3 h-3" /> Promote
                          </button>
                        ) : (
                          <span className="text-[11px] text-[#64748B] font-sans">{m.status === "promoted" ? "Active validated" : "Requires confirmation"}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
