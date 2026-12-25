import React, { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "framer-motion";
import { Activity, AlertTriangle, CheckCircle2, Database, History, Loader2, Play, RotateCcw, ShieldCheck, XCircle, Zap } from "lucide-react";
import { api, formatMoney } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { EnergySystemDiagram } from "../components/EnergySystemDiagram";
import { InfoTip } from "../components/InfoTip";
import { PlotlyChart } from "../components/PlotlyChart";
import type { AnalysisSummary, DatasetSummary, GlossaryEntry, NavSection, Project, ResultLifecycleState } from "../types/zenno";

interface SimulationProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  glossary: Record<string, GlossaryEntry>;
  dark: boolean;
  onNavigate?: (section: NavSection) => void;
  onAnalysisCreated: (analysis: AnalysisSummary) => Promise<void>;
}

const VERIFICATION_STATUS_STYLE: Record<string, string> = {
  PASS: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
  FAIL: "bg-red-500/15 text-red-700 dark:text-red-300 border-red-500/30",
  WARNING: "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30",
  "NOT APPLICABLE": "bg-slate-500/10 text-slate-500 border-slate-400/30",
  "NOT EVALUATED": "bg-slate-500/10 text-slate-500 border-slate-400/30",
};

export const SimulationWorkspace: React.FC<SimulationProps> = ({
  project,
  datasets,
  analyses,
  glossary,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const siteDatasets = useMemo(() => datasets.filter((d) => d.dataset_kind === "site_energy"), [datasets]);
  const [selectedDsId, setSelectedDsId] = useState<string>(siteDatasets[0]?.id || "");
  const [activeSim, setActiveSim] = useState<AnalysisSummary | null>(
    () => analyses.find((a) => a.analysis_type === "simulation") || null
  );
  const [runSignature, setRunSignature] = useState<string | null>(null);
  const [lifecycle, setLifecycle] = useState<ResultLifecycleState>(() => {
    const initial = analyses.find((a) => a.analysis_type === "simulation");
    if (!initial) return "EMPTY";
    return initial.result?.feasible === false ? "INFEASIBLE" : "COMPLETED";
  });
  const [stepPower, setStepPower] = useState(-10);
  const [stepMinutes, setStepMinutes] = useState(60);
  const [stepResult, setStepResult] = useState<Record<string, any> | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [reproduceBanner, setReproduceBanner] = useState<string | null>(null);
  const [snapshotViewingId, setSnapshotViewingId] = useState<string | null>(null);

  const requestSeqRef = useRef(0);
  const abortRef = useRef<AbortController | null>(null);

  const effectiveDsId = siteDatasets.some((d) => d.id === selectedDsId) ? selectedDsId : siteDatasets[0]?.id || "";
  const selectedDataset = useMemo(
    () => siteDatasets.find((d) => d.id === effectiveDsId) || null,
    [siteDatasets, effectiveDsId]
  );
  const batteryConfigured = Boolean(
    project?.battery_config && project.battery_config.enabled && Number(project.battery_config.nominal_energy_kwh) > 0
  );

  // Material signature binds active output strictly to exact project battery/tariff + dataset sha/version (Defect U01 fix)
  const materialSignature = useMemo(() => {
    if (!project || !selectedDataset) return "none";
    return JSON.stringify({
      project_id: project.id,
      battery: project.battery_config,
      tariff: project.tariff_config,
      dataset_id: selectedDataset.id,
      sha256: selectedDataset.sha256 || "",
      version_num: selectedDataset.version_num || 1,
    });
  }, [project, selectedDataset]);

  useEffect(() => {
    const simAnalyses = analyses.filter((a) => a.analysis_type === "simulation");
    if (!activeSim && simAnalyses.length > 0 && runSignature === null) {
      const latest = simAnalyses[0];
      setActiveSim(latest);
      if (latest.dataset_id) setSelectedDsId(latest.dataset_id);
      setLifecycle(latest.feasible === false ? "INFEASIBLE" : "COMPLETED");
    }
  }, [analyses, activeSim, runSignature]);

  // Hydrate persisted simulation payload on reload when getProject returned summary metadata
  useEffect(() => {
    if (!project || !activeSim?.id || activeSim.result || lifecycle === "STALE") return;
    let alive = true;
    api
      .getAnalysis(project.id, activeSim.id)
      .then((res) => {
        if (!alive || !res.analysis) return;
        setActiveSim(res.analysis);
        setLifecycle(res.analysis.result?.feasible === false ? "INFEASIBLE" : "COMPLETED");
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [project?.id, activeSim?.id, activeSim?.result, lifecycle]);

  // Immediately clear/mark STALE if material inputs change away from the executed result
  useEffect(() => {
    if (busy || snapshotViewingId) return;
    if (!activeSim) {
      setLifecycle(effectiveDsId ? "READY" : "EMPTY");
      return;
    }
    const matchesDataset = !effectiveDsId || activeSim.dataset_id === effectiveDsId;
    const matchesRunSig = !runSignature || runSignature === materialSignature;
    if (!matchesDataset || !matchesRunSig) {
      setLifecycle("STALE");
    } else if (lifecycle === "STALE") {
      setLifecycle(activeSim.result?.feasible === false ? "INFEASIBLE" : "COMPLETED");
    }
  }, [materialSignature, activeSim, effectiveDsId, runSignature, busy]);

  const simData = lifecycle === "STALE" || lifecycle === "RUNNING" || lifecycle === "CANCELLED" || lifecycle === "FAILED" ? null : activeSim?.result;
  const activeDatasetForResult = useMemo(
    () => datasets.find((d) => d.id === activeSim?.dataset_id) || selectedDataset,
    [datasets, activeSim, selectedDataset]
  );

  const powerTraces = useMemo(() => {
    const flows = simData?.flows || [];
    if (!flows.length) return [];
    const x = flows.map((f: any) => f.start_utc);
    return [
      { x, y: flows.map((f: any) => f.load_requested_kw), name: "Load (kW)", type: "scatter", mode: "lines", line: { shape: "hv", color: "#081F23", width: 2.5 } },
      { x, y: flows.map((f: any) => f.solar_to_bus_kw), name: "Used Solar (kW)", type: "scatter", mode: "lines", line: { shape: "hv", color: "#087F5B", width: 2.5 } },
      { x, y: flows.map((f: any) => f.grid_import_kw), name: "Grid Import (kW)", type: "scatter", mode: "lines", line: { shape: "hv", color: "#2563EB", width: 2 } },
      { x, y: flows.map((f: any) => -f.grid_export_kw), name: "Grid Export (−kW)", type: "scatter", mode: "lines", line: { shape: "hv", color: "#7C3AED", width: 2 } },
      { x, y: flows.map((f: any) => f.battery_request_kw), name: "Battery AC (±kW)", type: "scatter", mode: "lines", line: { shape: "hv", color: "#FFAC32", width: 2.2 } },
    ];
  }, [simData]);

  const socTrace = useMemo(() => {
    const hist = simData?.soc_history || [];
    if (!hist.length) return [];
    return [
      {
        x: hist.map((p: any) => p.timestamp),
        y: hist.map((p: any) => p.soc_pct),
        name: "Battery SOC (%)",
        type: "scatter",
        mode: "lines+markers",
        line: { color: "#087F5B", width: 3 },
        marker: { size: 5 },
        fill: "tozeroy",
        fillcolor: "rgba(65, 230, 174, 0.14)",
      },
    ];
  }, [simData]);

  if (!project) {
    return (
      <EmptyStateCard
        icon={Activity}
        title="No Active Project Selected"
        description="Select or create a project to simulate AC power flows, storage State of Charge (SOC), and site utilization metrics."
        actionLabel="Open Projects Workspace"
        onAction={() => onNavigate?.("projects")}
      />
    );
  }

  const handleCancelSimulation = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    requestSeqRef.current += 1;
    setBusy(false);
    setLifecycle("CANCELLED");
    setErr("Simulation request cancelled by user.");
  };

  const handleRunSimulation = async () => {
    if (!effectiveDsId) {
      setErr("Import or enter a site energy dataset in Data Center first.");
      return;
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    const seq = ++requestSeqRef.current;
    const targetSig = materialSignature;

    setErr(null);
    setReproduceBanner(null);
    setSnapshotViewingId(null);
    setActiveSim(null);
    setLifecycle("RUNNING");
    setBusy(true);
    try {
      const res = await api.runSimulation(project.id, { dataset_id: effectiveDsId }, controller.signal);
      if (seq !== requestSeqRef.current) return;
      setActiveSim(res.analysis);
      setRunSignature(targetSig);
      setLifecycle(res.analysis?.result?.feasible === false ? "INFEASIBLE" : "COMPLETED");
      await onAnalysisCreated(res.analysis);
    } catch (e2: any) {
      if (seq !== requestSeqRef.current || e2?.name === "AbortError") {
        setLifecycle("CANCELLED");
        return;
      }
      setLifecycle("FAILED");
      setActiveSim(null);
      setErr(e2.message || "Simulation failed.");
    } finally {
      if (seq === requestSeqRef.current) {
        abortRef.current = null;
        setBusy(false);
      }
    }
  };

  const handleReproduce = async (analysisId: string) => {
    if (!project) return;
    setErr(null);
    setReproduceBanner(null);
    setBusy(true);
    try {
      const res = await api.reproduceAnalysis(project.id, analysisId);
      const orig = analyses.find((a) => a.id === analysisId);
      const restored: AnalysisSummary = {
        ...(orig || {
          id: analysisId,
          project_id: project.id,
          analysis_type: "simulation",
          title: "Reproduced Snapshot",
          edition_used: project.edition,
          dataset_id: effectiveDsId || null,
          config: {},
          status: "completed",
          feasible: res.reproduced_result?.feasible ?? true,
          runtime_ms: 0,
          created_at: new Date().toISOString(),
        }),
        result: res.reproduced_result || orig?.result,
      };
      setSnapshotViewingId(analysisId);
      setActiveSim(restored);
      if (restored.dataset_id) setSelectedDsId(restored.dataset_id);
      setRunSignature(null);
      setLifecycle(restored.result?.feasible === false ? "INFEASIBLE" : "COMPLETED");
      setReproduceBanner(
        `Historical snapshot ${analysisId.slice(0, 8)} reproduced (${res.reproducible ? "exact frozen spec match" : "differs"} · Spec ${String(res.canonical_spec_hash || "").slice(0, 10)}).`
      );
    } catch (e2: any) {
      setErr(e2.message || "Could not reproduce historical run.");
    } finally {
      setBusy(false);
    }
  };

  const handleBatteryStep = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setBusy(true);
    try {
      const res = await api.batteryStep(project.id, { power_kw: stepPower, duration_minutes: stepMinutes });
      setStepResult(res.step);
    } catch (e2: any) {
      setErr(e2.message || "Battery step rejected.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Workflow Header */}
      <div className="zenno-card p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Storage &amp; Site Energy Simulation</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Step 1: Select Site Dataset → Step 2: Replay Balanced AC Ledger → Step 3: Inspect Flow &amp; SOC
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="Select site dataset"
            value={effectiveDsId}
            onChange={(e) => {
              const nextId = e.target.value;
              setSelectedDsId(nextId);
              setErr(null);
              setReproduceBanner(null);
              setSnapshotViewingId(null);
              if (activeSim && activeSim.dataset_id !== nextId) {
                setLifecycle("STALE");
              }
            }}
            className="rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2 text-xs"
          >
            {siteDatasets.length === 0 ? (
              <option value="">No site energy dataset available</option>
            ) : (
              siteDatasets.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name} ({d.row_count} rows · {d.interval_minutes} min)
                </option>
              ))
            )}
          </select>
          <span
            data-testid="sim-lifecycle-badge"
            className="text-[11px] font-mono px-2.5 py-1 rounded-full border border-slate-300 dark:border-[#193B40] text-slate-600 dark:text-slate-300"
          >
            Status: {!batteryConfigured && (lifecycle === "READY" || lifecycle === "EMPTY") ? "CONFIG REQUIRED (BASELINE ONLY)" : lifecycle}
          </span>
          {busy ? (
            <button
              type="button"
              onClick={handleCancelSimulation}
              className="inline-flex items-center gap-1.5 rounded-xl bg-red-600 hover:bg-red-700 text-white px-3.5 py-2 text-xs font-semibold transition cursor-pointer"
            >
              <XCircle className="w-3.5 h-3.5" /> Cancel Run
            </button>
          ) : (
            <motion.button
              whileTap={{ scale: 0.98 }}
              type="button"
              disabled={!effectiveDsId}
              onClick={handleRunSimulation}
              className="inline-flex items-center gap-2 rounded-xl bg-[#087F5B] hover:bg-[#066548] disabled:opacity-40 text-white px-4 py-2 text-xs font-semibold transition cursor-pointer"
            >
              <Play className="w-3.5 h-3.5" />
              {batteryConfigured ? "Run Battery Simulation" : "Run Battery-Free Baseline"}
            </motion.button>
          )}
        </div>
      </div>

      {!batteryConfigured && (
        <div
          data-testid="sim-config-required-banner"
          className="rounded-xl bg-amber-50/90 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-700/60 p-3.5 text-xs text-amber-900 dark:text-amber-100 flex flex-wrap items-center justify-between gap-2"
        >
          <div>
            <strong>Battery Configuration Required:</strong> Missing enabled nameplate capacity (`nominal_energy_kwh &gt; 0`), charge/discharge power, or SOH bounds. You may still execute an explicit battery-free utility baseline or configure battery specs first.
          </div>
          {onNavigate && (
            <button
              type="button"
              onClick={() => onNavigate("data")}
              className="rounded-lg bg-[#081F23] text-white px-3 py-1.5 font-semibold cursor-pointer"
            >
              Configure Battery
            </button>
          )}
        </div>
      )}

      {err && (
        <div className="rounded-xl bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800/60 p-3 text-xs text-red-800 dark:text-red-200">
          {err}
        </div>
      )}

      {reproduceBanner && (
        <div className="rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800/60 p-3 text-xs text-emerald-800 dark:text-emerald-200">
          {reproduceBanner}
        </div>
      )}

      {lifecycle === "STALE" && activeSim && (
        <div
          data-testid="sim-stale-banner"
          className="rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-700/60 p-3.5 text-xs text-amber-900 dark:text-amber-100 flex flex-wrap items-center justify-between gap-2"
        >
          <div>
            <strong>Inputs changed since last simulation.</strong> Active configuration or selected dataset ({selectedDataset?.name || effectiveDsId}) no longer matches the previous run ({activeDatasetForResult?.name || activeSim.dataset_id}). Previous charts have been cleared to prevent stale-result misinterpretation.
          </div>
          <button
            type="button"
            onClick={handleRunSimulation}
            className="rounded-lg bg-[#087F5B] text-white px-3 py-1.5 font-semibold cursor-pointer"
          >
            Re-run on Active Dataset
          </button>
        </div>
      )}

      {siteDatasets.length === 0 && !simData ? (
        <EmptyStateCard
          icon={Database}
          title="Import Site Energy Data to Begin Simulation"
          description="Your project currently has no site energy profiles. Import CSV/Excel telemetry, convert a measurement record, or load a labeled synthetic benchmark in Data Center."
          steps={["Import CSV/XLSX/Manual rows", "Verify Battery & Grid limits", "Replay Balanced AC Simulation"]}
          actionLabel="Go to Data Center"
          onAction={() => onNavigate?.("data")}
        />
      ) : (
        <EnergySystemDiagram flows={simData?.flows || []} dataSource={simData?.data_source} dark={dark} />
      )}

      {/* Simulation Results & Charts */}
      {simData && (
        <motion.div
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.22 }}
          className="space-y-6"
        >
          {/* Smart Result Context Header */}
          <div className="zenno-card p-4 grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-3 text-xs">
            <div>
              <div className="text-[11px] text-slate-500">Dataset</div>
              <div className="font-semibold truncate">{activeDatasetForResult?.name || simData.dataset_id || "—"}</div>
              <div className="text-[10px] font-mono text-slate-400">v{activeSim?.dataset_version || activeDatasetForResult?.version_num || 1} · {activeDatasetForResult?.worksheet || "csv"}</div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Source File</div>
              <div className="font-mono text-[11px] truncate">{activeDatasetForResult?.filename || "—"}</div>
              <div className="text-[10px] font-mono text-slate-400">SHA {String(activeSim?.dataset_sha256 || activeDatasetForResult?.sha256 || "").slice(0, 10)}</div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Study Coverage</div>
              {(() => {
                const proc = simData.coverage?.processed_records ?? (simData.flows || []).length;
                const src = simData.coverage?.source_records ?? activeDatasetForResult?.row_count ?? proc;
                const pct = src > 0 ? ((proc / src) * 100).toFixed(1) : "100";
                return (
                  <>
                    <div className="font-mono font-semibold">{proc} / {src} rows</div>
                    <div className="text-[10px] text-slate-400">{pct}% · {activeDatasetForResult?.interval_minutes ?? "—"} min</div>
                  </>
                );
              })()}
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Study Window</div>
              <div className="font-mono text-[11px]">{String(activeDatasetForResult?.start_utc || "—").slice(0, 10)}</div>
              <div className="font-mono text-[11px]">{String(activeDatasetForResult?.end_utc || "—").slice(0, 10)}</div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Model &amp; Verification</div>
              <div className="font-semibold">AC Ledger ({activeSim?.verification?.overall_status || (simData.feasible ? "PASS" : "FAIL")})</div>
              <div className="text-[10px] font-mono text-slate-400">Spec {String(activeSim?.canonical_spec_hash || "").slice(0, 10)}</div>
            </div>
            <div>
              <div className="text-[11px] text-slate-500">Software Version</div>
              <div className="font-mono font-semibold">{activeSim?.software_version || "10.0.0"}</div>
              <div className="text-[10px] font-mono text-slate-400">Run {String(activeSim?.created_at || "").slice(0, 19)}Z</div>
            </div>
          </div>

          <div
            className={`rounded-2xl p-4 border text-xs flex items-start gap-2.5 ${
              simData.feasible
                ? "bg-emerald-50/70 dark:bg-emerald-950/35 border-emerald-200 dark:border-emerald-800/60 text-emerald-900 dark:text-emerald-100"
                : "bg-amber-50 dark:bg-amber-950/35 border-amber-200 dark:border-amber-800/60 text-amber-900 dark:text-amber-100"
            }`}
          >
            {simData.feasible ? (
              <CheckCircle2 className="w-4 h-4 text-[#087F5B] dark:text-[#41E6AE] shrink-0 mt-0.5" />
            ) : (
              <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
            )}
            <div>
              <div className="font-semibold">{simData.explanation?.what_happened}</div>
              <div className="mt-0.5 opacity-90">{simData.explanation?.what_does_it_mean}</div>
            </div>
          </div>

          {activeSim?.verification?.checks && (
            <div className="zenno-card p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-semibold">
                  <ShieldCheck className="w-4 h-4 text-[#087F5B]" />
                  <span>9-Check Scientific Verification Ledger</span>
                </div>
                <span className="text-[11px] font-mono text-slate-500">
                  Overall: {activeSim.verification.overall_status}
                </span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-[11px]">
                {Object.entries(activeSim.verification.checks).map(([checkKey, chk]: [string, any]) => (
                  <div key={checkKey} className={`p-2 rounded-lg border ${VERIFICATION_STATUS_STYLE[chk?.status] || ""}`}>
                    <div className="flex items-center justify-between font-semibold">
                      <span className="capitalize">{checkKey.replace(/_/g, " ")}</span>
                      <span className="font-mono">{chk?.status}</span>
                    </div>
                    <div className="mt-0.5 opacity-85 line-clamp-2">{chk?.detail}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-4">
              <h3 className="text-sm font-semibold mb-2">AC Power Ledger (kW)</h3>
              <PlotlyChart data={powerTraces} dark={dark} layout={{ yaxis: { title: { text: "Power (kW)" } } }} />
            </div>
            <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-4">
              <h3 className="text-sm font-semibold mb-2">Battery State of Charge (%)</h3>
              {socTrace.length > 0 ? (
                <PlotlyChart
                  data={socTrace}
                  dark={dark}
                  layout={{ yaxis: { title: { text: "SOC (%)" }, range: [0, 100] } }}
                />
              ) : (
                <div className="h-64 flex items-center justify-center text-xs text-slate-500">
                  Battery disabled in current project configuration.
                </div>
              )}
            </div>
          </div>

          {/* Comparative Ledger Totals */}
          <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <h3 className="text-sm font-semibold">Paired Engineering Totals (Scheduled vs No-Battery Baseline)</h3>
              {simData.settlement_diff !== null && (
                <span className="text-xs font-semibold text-[#087F5B]">
                  Study-Window Bill Delta: {formatMoney(simData.settlement_diff, simData.currency)}
                </span>
              )}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="border-b border-slate-200 dark:border-[#193B40] text-slate-500">
                  <tr>
                    <th className="py-2 pr-4">Quantity</th>
                    <th className="py-2 pr-4">No-Battery Baseline</th>
                    <th className="py-2 pr-4">Scheduled Case</th>
                    <th className="py-2">Unit</th>
                  </tr>
                </thead>
                <tbody>
                  {(simData.scheduled_summary || []).map((q: any) => {
                    const baseMatch = (simData.baseline_summary || []).find((b: any) => b.key === q.key);
                    const fmtVal = (v: any) =>
                      v === null || v === undefined
                        ? "Unavailable"
                        : typeof v === "number"
                          ? q.key === "balance_residual"
                            ? v.toExponential(3)
                            : q.unit === "fraction"
                              ? `${(v * 100).toFixed(2)}%`
                              : v.toFixed(4).replace(/\.?0+$/, "")
                          : String(v);
                    return (
                      <tr key={q.key} className="border-b border-slate-100 dark:border-[#193B40]">
                        <td className="py-1.5 pr-4 font-medium">{q.label}</td>
                        <td className="py-1.5 pr-4 font-mono">{baseMatch ? fmtVal(baseMatch.value) : "—"}</td>
                        <td className="py-1.5 pr-4 font-mono font-semibold">{fmtVal(q.value)}</td>
                        <td className="py-1.5 text-slate-500">{q.unit}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </motion.div>
      )}

      {/* Single-Step Battery Laboratory */}
      <form
        onSubmit={handleBatteryStep}
        className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-3"
      >
        <div className="flex items-center gap-2 text-sm font-semibold">
          <Zap className="w-4 h-4 text-[#FFAC32]" />
          Single-Step AC Battery Laboratory
        </div>
        <p className="text-xs text-slate-500">
          Advance one interval from the project's configured battery parameters and starting SOC (negative power charges, positive discharges).
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs items-end">
          <div>
            <label className="block font-medium mb-1">
              Battery AC Power (kW)
              <InfoTip entry={glossary.max_charge_kw} />
            </label>
            <input
              type="number"
              step="any"
              value={stepPower}
              onChange={(e) => setStepPower(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-medium mb-1">Step Duration (minutes)</label>
            <input
              type="number"
              step="any"
              value={stepMinutes}
              onChange={(e) => setStepMinutes(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="rounded-xl bg-[#081F23] hover:bg-[#102D2C] text-white py-2.5 px-4 font-semibold"
          >
            Evaluate Single Step
          </button>
        </div>

        {stepResult && (
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 pt-2 text-xs">
            <div className="rounded-lg bg-slate-50 dark:bg-[#081F23] p-2.5">
              <div className="text-slate-500">Ending SOC</div>
              <div className="font-semibold text-[#087F5B]">{(stepResult.ending_soc_fraction * 100).toFixed(2)}%</div>
            </div>
            <div className="rounded-lg bg-slate-50 dark:bg-[#081F23] p-2.5">
              <div className="text-slate-500">Final Stored</div>
              <div className="font-semibold">{stepResult.final_energy_kwh.toFixed(3)} kWh</div>
            </div>
            <div className="rounded-lg bg-slate-50 dark:bg-[#081F23] p-2.5">
              <div className="text-slate-500">AC Import / Export</div>
              <div className="font-semibold">
                {stepResult.ac_import_kwh.toFixed(2)} / {stepResult.ac_export_kwh.toFixed(2)} kWh
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 dark:bg-[#081F23] p-2.5">
              <div className="text-slate-500">Conversion Loss</div>
              <div className="font-semibold">{stepResult.conversion_loss_kwh.toFixed(3)} kWh</div>
            </div>
            <div className="rounded-lg bg-slate-50 dark:bg-[#081F23] p-2.5">
              <div className="text-slate-500">Residual</div>
              <div className="font-mono font-semibold">{stepResult.balance_residual_kwh.toExponential(2)}</div>
            </div>
          </div>
        )}
      </form>

      {/* Historical Simulation Snapshots & Reproduce Exact Run (Defect R01) */}
      {analyses.filter((a) => a.analysis_type === "simulation").length > 0 && (
        <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <History className="w-4 h-4 text-[#087F5B]" />
            Simulation History &amp; Reproducibility Snapshots
          </div>
          <p className="text-xs text-slate-500">
            Reproducing a saved run restores its frozen battery, tariff, and dataset snapshot — later edits to project settings will not silently alter archived outcomes.
          </p>
          <div className="space-y-2 text-xs">
            {analyses
              .filter((a) => a.analysis_type === "simulation")
              .slice(0, 6)
              .map((a) => (
                <div
                  key={a.id}
                  className="flex flex-wrap items-center justify-between gap-2 p-2.5 rounded-xl bg-slate-50 dark:bg-[#081F23] border border-slate-200/70 dark:border-[#193B40]"
                >
                  <div className="space-y-0.5">
                    <div className="font-medium">
                      {a.title || "Simulation"} ·{" "}
                      <span className="font-mono text-[11px] text-slate-500">{a.id.slice(0, 8)}</span>
                    </div>
                    <div className="text-[11px] font-mono text-slate-500">
                      {a.created_at} · Spec {String(a.canonical_spec_hash || "").slice(0, 10) || "legacy"} ·{" "}
                      {a.verification?.overall_status || (a.result?.feasible ? "PASS" : "INFEASIBLE")}
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleReproduce(a.id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 dark:border-[#193B40] px-3 py-1.5 font-semibold hover:bg-slate-100 dark:hover:bg-[#102D2C] cursor-pointer"
                  >
                    <RotateCcw className="w-3.5 h-3.5" /> Reproduce Exact Run
                  </button>
                </div>
              ))}
          </div>
        </div>
      )}
    </div>
  );
};
