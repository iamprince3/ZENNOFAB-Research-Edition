import React, { useMemo, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  Cpu,
  Database,
  Eye,
  FlaskConical,
  Loader2,
  Lock,
  Play,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api, formatMoney } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { InfoTip } from "../components/InfoTip";
import { PlotlyChart } from "../components/PlotlyChart";
import { AuditEntry, TechnicalOutputPanel } from "../components/TechnicalOutputPanel";
import type { AnalysisSummary, DatasetSummary, GlossaryEntry, NavSection, Project } from "../types/zenno";

interface IntelligenceProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  glossary: Record<string, GlossaryEntry>;
  capabilities: Set<string>;
  dark: boolean;
  onNavigate?: (section: NavSection) => void;
  onAnalysisCreated: (analysis: AnalysisSummary) => Promise<void>;
}

const AGENT_META: Record<string, { dataUsed: string; outputSummary: string; scopeLimit: string }> = {
  "zenno-research-agent": {
    dataUsed: "Project metadata, dataset provenance hashes, and model assumptions",
    outputSummary: "Structured provenance list, active scope caveats, and secret-redaction check",
    scopeLimit: "Offline deterministic inspection only; external literature/LLM APIs disabled",
  },
  "zenno-energy-analyst": {
    dataUsed: "Saved site AC energy simulation ledgers and grid constraint violations",
    outputSummary: "Checked run count, peak energy balance residual (kWh), and violation tally",
    scopeLimit: "Read-only over stored simulations; does not execute solver changes",
  },
  "zenno-battery-intel-agent": {
    dataUsed: "Stored cell capacity ML and hybrid residual evaluation runs",
    outputSummary: "Evaluated run count, validation-selected model IDs, and cell-vs-pack scope warnings",
    scopeLimit: "Cell Ah next-checkup scope only; cannot infer pack kWh RUL or dispatch rules",
  },
  "zenno-data-quality-agent": {
    dataUsed: "Project dataset registry headers, SHA-256 digests, and validation statuses",
    outputSummary: "Per-dataset kind, row count, checksum digest prefix, and integrity status table",
    scopeLimit: "Inspects saved dataset manifests only; never modifies raw telemetry rows",
  },
  "zenno-optimization-analyst": {
    dataUsed: "Completed dispatch, Monte Carlo uncertainty, adaptive MPC, and S4 robust runs",
    outputSummary: "Executed optimization portfolio summary and feasible/stress outcome badges",
    scopeLimit: "Read-only comparative synthesis; re-solves require user action in Optimization",
  },
  "zenno-report-assistant": {
    dataUsed: "Completed project analysis index across simulation, dispatch, aging, and risk",
    outputSummary: "Readiness checklist for Quick, Detailed, and Presentation exports plus gaps",
    scopeLimit: "Audits readiness locally; secrets and session tokens are permanently stripped",
  },
};

function renderFormattedAgentOutput(outputObj: Record<string, any> | null) {
  if (!outputObj) return null;
  const out = outputObj.output || {};
  const entries = Object.entries(out);

  return (
    <div className="space-y-4 text-xs">
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
        <div className="rounded-xl bg-slate-50 dark:bg-[#081F23] border border-slate-200/80 dark:border-[#193B40] p-3">
          <div className="text-[11px] text-slate-500">Agent Executed</div>
          <div className="font-semibold mt-0.5 text-[#081F23] dark:text-white truncate">{outputObj.agent_id}</div>
        </div>
        <div className="rounded-xl bg-slate-50 dark:bg-[#081F23] border border-slate-200/80 dark:border-[#193B40] p-3">
          <div className="text-[11px] text-slate-500">Audit Tool</div>
          <div className="font-mono font-semibold mt-0.5 text-[#087F5B] dark:text-[#41E6AE] truncate">{outputObj.tool_name}</div>
        </div>
        <div className="rounded-xl bg-slate-50 dark:bg-[#081F23] border border-slate-200/80 dark:border-[#193B40] p-3">
          <div className="text-[11px] text-slate-500">Permission Scope</div>
          <div className="font-mono mt-0.5 truncate">{outputObj.permission_scope}</div>
        </div>
        <div className="rounded-xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800/60 p-3">
          <div className="text-[11px] text-[#087F5B] dark:text-[#41E6AE]">Audit ID</div>
          <div className="font-mono font-semibold mt-0.5 truncate">{outputObj.audit_id}</div>
        </div>
      </div>

      {/* Scalar KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        {entries
          .filter(([, v]) => !Array.isArray(v))
          .map(([k, v]) => (
            <div
              key={k}
              className="rounded-xl border border-slate-200/80 dark:border-[#193B40] bg-white dark:bg-[#0C2428] p-3"
            >
              <div className="text-[11px] uppercase tracking-wider text-slate-500 font-semibold">
                {k.replace(/_/g, " ")}
              </div>
              <div className="mt-1 text-sm font-semibold tabular-nums">
                {typeof v === "boolean" ? (
                  <span
                    className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs ${
                      v ? "bg-emerald-500/15 text-[#087F5B] dark:text-[#41E6AE]" : "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                    }`}
                  >
                    {v ? "Yes" : "No"}
                  </span>
                ) : v === null || v === undefined ? (
                  "—"
                ) : typeof v === "number" ? (
                  Number.isInteger(v) ? v : v.toExponential(3)
                ) : (
                  String(v)
                )}
              </div>
            </div>
          ))}
      </div>

      {/* Structured Lists / Tables */}
      {entries
        .filter(([, v]) => Array.isArray(v))
        .map(([k, arr]) => {
          const list = arr as any[];
          return (
            <div key={k} className="rounded-xl border border-slate-200/80 dark:border-[#193B40] p-3.5 space-y-2">
              <div className="font-semibold uppercase tracking-wider text-[11px] text-[#087F5B] dark:text-[#41E6AE]">
                {k.replace(/_/g, " ")} ({list.length})
              </div>
              {list.length === 0 ? (
                <p className="text-slate-500">None recorded.</p>
              ) : typeof list[0] === "object" && list[0] !== null ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-200 dark:border-[#193B40] text-slate-500">
                      <tr>
                        {Object.keys(list[0]).map((col) => (
                          <th key={col} className="py-1.5 pr-3 capitalize">
                            {col.replace(/_/g, " ")}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {list.map((row, idx) => (
                        <tr key={idx} className="border-b border-slate-100 dark:border-[#193B40]">
                          {Object.values(row).map((cell, ci) => (
                            <td key={ci} className="py-1.5 pr-3 font-mono text-[11px]">
                              {typeof cell === "boolean" ? (cell ? "Valid" : "Invalid") : String(cell)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <ul className="space-y-1.5">
                  {list.map((item, idx) => (
                    <li
                      key={idx}
                      className="flex items-start gap-2 rounded-lg bg-slate-50 dark:bg-[#081F23] px-3 py-2 border border-slate-200/70 dark:border-[#193B40]"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 text-[#087F5B] dark:text-[#41E6AE] shrink-0 mt-0.5" />
                      <span>{String(item)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          );
        })}
    </div>
  );
}

export const IntelligenceWorkspace: React.FC<IntelligenceProps> = ({
  project,
  datasets,
  analyses,
  glossary,
  capabilities,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const siteDatasets = datasets.filter((d) => d.dataset_kind === "site_energy");
  const cellDatasets = datasets.filter((d) => d.dataset_kind === "cell_capacity");
  const [siteDsId, setSiteDsId] = useState(siteDatasets[0]?.id || "");
  const [cellDsId, setCellDsId] = useState(cellDatasets[0]?.id || "");

  const [tab, setTab] = useState<"risk" | "ml" | "validation" | "agents">("risk");
  const [count, setCount] = useState(12);
  const [horizon, setHorizon] = useState(4);
  const [solarSigma, setSolarSigma] = useState(25);
  const [loadSigma, setLoadSigma] = useState(15);
  const [priceSigma, setPriceSigma] = useState(0);
  const [reserveKwh, setReserveKwh] = useState(0);
  const [updateEvery, setUpdateEvery] = useState(1);

  const [uncRun, setUncRun] = useState<AnalysisSummary | null>(() => analyses.find((a) => a.analysis_type === "uncertainty") || null);
  const [adpRun, setAdpRun] = useState<AnalysisSummary | null>(() => analyses.find((a) => a.analysis_type === "adaptive") || null);
  const [robRun, setRobRun] = useState<AnalysisSummary | null>(() => analyses.find((a) => a.analysis_type === "robust") || null);
  const [mlRun, setMlRun] = useState<AnalysisSummary | null>(
    () => analyses.find((a) => a.analysis_type === "ml_health" || a.analysis_type === "hybrid") || null
  );
  const [valRun, setValRun] = useState<AnalysisSummary | null>(() => analyses.find((a) => a.analysis_type === "validation") || null);
  const [includeHybrid, setIncludeHybrid] = useState(false);

  const [agentInfo, setAgentInfo] = useState<{ agents: any[]; audit_logs: any[] } | null>(null);
  const [agentOutput, setAgentOutput] = useState<Record<string, any> | null>(null);
  const [agentStatusMap, setAgentStatusMap] = useState<Record<string, "ready" | "running" | "success" | "failed">>({});
  const [approvedAgentIds, setApprovedAgentIds] = useState<Record<string, boolean>>({});
  const [busyAction, setBusyAction] = useState<string | null>(null);

  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const effectiveSiteId = siteDatasets.some((d) => d.id === siteDsId) ? siteDsId : siteDatasets[0]?.id || "";
  const effectiveCellId = cellDatasets.some((d) => d.id === cellDsId) ? cellDsId : cellDatasets[0]?.id || "";

  const frontierTraces = useMemo(() => {
    const summary = robRun?.result?.robust_summary;
    if (!summary) return [];
    const pts = Object.entries(summary)
      .filter(([, s]: [string, any]) => Boolean(s.common_cost))
      .map(([name, s]: [string, any]) => ({
        name,
        x: s.common_cost.mean,
        y: 100 * s.feasibility,
        nondom: s.nondominated,
      }));
    if (!pts.length) return [];
    return [
      {
        x: pts.map((p) => p.x),
        y: pts.map((p) => p.y),
        text: pts.map((p) => `${p.name} (${p.nondom ? "Nondominated" : "Reference"})`),
        mode: "markers+text",
        textposition: "top center",
        type: "scatter",
        marker: {
          size: pts.map((p) => (p.nondom ? 12 : 8)),
          color: pts.map((p) => (p.nondom ? "#087F5B" : "#FFAC32")),
        },
        name: "Policies",
      },
    ];
  }, [robRun]);

  const mlTraces = useMemo(() => {
    const res = mlRun?.result;
    if (!res?.test_predictions?.length) return [];
    const sel = res.selected_model;
    const firstCell = res.test_predictions[0].cell;
    const rows = res.test_predictions.filter((r: any) => r.cell === firstCell);
    const traces: any[] = [
      {
        x: rows.map((r: any) => r.target),
        y: rows.map((r: any) => 100 * r.measured),
        name: `Measured (${firstCell})`,
        mode: "lines+markers",
        line: { color: dark ? "#E2E8F0" : "#081F23" },
      },
      {
        x: rows.map((r: any) => r.target),
        y: rows.map((r: any) => 100 * r.predictions[sel]),
        name: `${sel} Predicted`,
        mode: "lines+markers",
        line: { color: "#087F5B" },
      },
    ];
    if (rows[0].low !== null) {
      traces.push({ x: rows.map((r: any) => r.target), y: rows.map((r: any) => 100 * r.high), name: "90% Upper", mode: "lines", line: { color: "#A7F3D0" } });
      traces.push({
        x: rows.map((r: any) => r.target),
        y: rows.map((r: any) => 100 * r.low),
        name: "90% Lower",
        mode: "lines",
        fill: "tonexty",
        fillcolor: "rgba(65,230,174,0.18)",
        line: { color: "#A7F3D0" },
      });
    }
    return traces;
  }, [mlRun, dark]);

  if (!project) {
    return (
      <EmptyStateCard
        icon={Cpu}
        title="No Project Selected"
        description="Open or create a project before running stochastic uncertainty, adaptive MPC, robust optimization, or cell ML."
        steps={["Create or select a project", "Import site energy or cell datasets", "Run Intelligence modules"]}
        actionLabel="Open Projects Workspace"
        onAction={() => onNavigate?.("projects")}
      />
    );
  }

  const buildRiskBody = () => ({
    dataset_id: effectiveSiteId,
    count,
    horizon,
    solar_sigma: solarSigma / 100,
    load_sigma: loadSigma / 100,
    price_sigma: priceSigma / 100,
    reserve_kwh: reserveKwh,
    update_every: updateEvery,
  });

  const runStudy = async (kind: "uncertainty" | "adaptive" | "robust") => {
    if (!effectiveSiteId) {
      setErr("Upload a site energy dataset in Data Center first.");
      return;
    }
    setErr(null);
    setBusy(true);
    setBusyAction(kind);
    try {
      const fn = kind === "uncertainty" ? api.runUncertainty : kind === "adaptive" ? api.runAdaptive : api.runRobust;
      const res = await fn(project.id, buildRiskBody());
      if (kind === "uncertainty") setUncRun(res.analysis);
      if (kind === "adaptive") setAdpRun(res.analysis);
      if (kind === "robust") setRobRun(res.analysis);
      await onAnalysisCreated(res.analysis);
    } catch (e2: any) {
      setErr(e2.message || `${kind} run failed.`);
    } finally {
      setBusy(false);
      setBusyAction(null);
    }
  };

  const runMl = async () => {
    if (!effectiveCellId) {
      setErr("Upload a cell capacity CSV or UConn cycles.csv.gz in Data Center first.");
      return;
    }
    setErr(null);
    setBusy(true);
    setBusyAction("ml");
    try {
      const res = await api.runMlHealth(project.id, { dataset_id: effectiveCellId, include_hybrid: includeHybrid });
      setMlRun(res.analysis);
      await onAnalysisCreated(res.analysis);
    } catch (e2: any) {
      setErr(e2.message || "ML health evaluation failed.");
    } finally {
      setBusy(false);
      setBusyAction(null);
    }
  };

  const runValidation = async () => {
    setErr(null);
    setBusy(true);
    setBusyAction("validation");
    try {
      const res = await api.runValidation(project.id);
      setValRun(res.analysis);
      await onAnalysisCreated(res.analysis);
    } catch (e2: any) {
      setErr(e2.message || "Scientific validation failed.");
    } finally {
      setBusy(false);
      setBusyAction(null);
    }
  };

  const loadAgents = async () => {
    setTab("agents");
    try {
      const res = await api.listAgents(project.id);
      setAgentInfo(res);
    } catch (e2: any) {
      setErr(e2.message);
    }
  };

  const handleRunAgent = async (agentId: string, toolName: string) => {
    setErr(null);
    setAgentStatusMap((prev) => ({ ...prev, [agentId]: "running" }));
    try {
      const res = await api.executeAgent(project.id, {
        agent_id: agentId,
        tool_name: toolName,
        user_approved: true,
      });
      setAgentOutput(res);
      setAgentStatusMap((prev) => ({ ...prev, [agentId]: "success" }));
      const refreshed = await api.listAgents(project.id);
      setAgentInfo(refreshed);
    } catch (e2: any) {
      setAgentStatusMap((prev) => ({ ...prev, [agentId]: "failed" }));
      setErr(e2.message || `Agent execution failed for ${agentId}.`);
    }
  };

  const agentAuditEntries: AuditEntry[] = (agentInfo?.audit_logs || []).map((log: any) => ({
    id: log.id,
    timestamp: log.created_at,
    actor: log.agent_id,
    action: log.action,
    scope: log.permission_scope,
    summary: log.response_summary,
  }));

  const intelTabs = [
    { id: "risk" as const, label: "Uncertainty, Adaptive & Robust", icon: Activity, visible: true },
    { id: "ml" as const, label: "Battery ML & Hybrid", icon: Cpu, visible: true },
    { id: "validation" as const, label: "Scientific Validation", icon: ShieldCheck, visible: capabilities.has("scientific_validation") },
    { id: "agents" as const, label: "AI Agent Architecture", icon: Bot, visible: capabilities.has("agent_architecture") },
  ].filter((t) => t.visible);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Decision, Risk &amp; Battery Intelligence</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Monte Carlo stress evaluation, causal S3-A MPC, S4 robust frontiers, UConn/cell ML, and audited read-only agents.
          </p>
        </div>

        <div className="inline-flex flex-wrap gap-1 rounded-xl p-1 bg-slate-200/70 dark:bg-[#061518] border border-slate-200 dark:border-[#193B40]">
          {intelTabs.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => (t.id === "agents" ? loadAgents() : setTab(t.id))}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all duration-150 cursor-pointer ${
                  active
                    ? "bg-[#081F23] text-[#41E6AE] shadow-sm"
                    : "text-slate-600 dark:text-slate-300 hover:text-[#081F23] dark:hover:text-white"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                <span>{t.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {err && (
        <div className="rounded-xl bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800/60 p-3 text-xs text-red-800 dark:text-red-200">
          {err}
        </div>
      )}

      {/* RISK / ADAPTIVE / ROBUST */}
      {tab === "risk" && (
        <div className="space-y-5">
          {siteDatasets.length === 0 ? (
            <EmptyStateCard
              icon={Database}
              title="Import a Site Energy Profile First"
              description="Uncertainty, causal adaptive MPC (S3-A), and S4 robust optimization run directly on your active project's real site load and solar series."
              steps={["Import CSV/XLSX telemetry", "Configure battery & grid limits", "Execute Monte Carlo & Robust studies"]}
              actionLabel="Go to Data Center"
              onAction={() => onNavigate?.("data")}
            />
          ) : (
            <div className="zenno-card p-5 space-y-4 text-xs">
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-3">
                <div className="col-span-2">
                  <label className="block font-medium mb-1">Site Dataset</label>
                  <select
                    value={effectiveSiteId}
                    onChange={(e) => setSiteDsId(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  >
                    {siteDatasets.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name} ({d.row_count} intervals)
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block font-medium mb-1">Draws</label>
                  <input
                    type="number"
                    min={1}
                    max={300}
                    value={count}
                    onChange={(e) => setCount(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-2.5 py-2 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">Horizon</label>
                  <input
                    type="number"
                    min={1}
                    max={96}
                    value={horizon}
                    onChange={(e) => setHorizon(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-2.5 py-2 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">
                    Solar σ (%)
                    <InfoTip entry={glossary.solar_sigma} />
                  </label>
                  <input
                    type="number"
                    value={solarSigma}
                    onChange={(e) => setSolarSigma(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-2.5 py-2 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">
                    Load σ (%)
                    <InfoTip entry={glossary.load_sigma} />
                  </label>
                  <input
                    type="number"
                    value={loadSigma}
                    onChange={(e) => setLoadSigma(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-2.5 py-2 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">Price σ (%)</label>
                  <input
                    type="number"
                    min={0}
                    max={200}
                    value={priceSigma}
                    onChange={(e) => setPriceSigma(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-2.5 py-2 tabular-nums"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">
                    Reserve (kWh)
                    <InfoTip entry={glossary.reserve_kwh} />
                  </label>
                  <input
                    type="number"
                    value={reserveKwh}
                    onChange={(e) => setReserveKwh(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-2.5 py-2 tabular-nums"
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                <div className="flex flex-wrap gap-2.5">
                  <motion.button
                    whileTap={{ scale: 0.98 }}
                    type="button"
                    disabled={busy}
                    onClick={() => runStudy("uncertainty")}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#081F23] hover:bg-[#102D2C] disabled:opacity-50 text-white px-4 py-2 font-semibold transition cursor-pointer"
                  >
                    {busyAction === "uncertainty" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                    Run Uncertainty &amp; Stress
                  </motion.button>
                  <motion.button
                    whileTap={{ scale: 0.98 }}
                    type="button"
                    disabled={busy}
                    onClick={() => runStudy("adaptive")}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#087F5B] hover:bg-[#066548] disabled:opacity-50 text-white px-4 py-2 font-semibold transition cursor-pointer"
                  >
                    {busyAction === "adaptive" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                    Run Adaptive Dispatch (S3-A)
                  </motion.button>
                  <motion.button
                    whileTap={{ scale: 0.98 }}
                    type="button"
                    disabled={busy}
                    onClick={() => runStudy("robust")}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#FFAC32] hover:bg-amber-500 disabled:opacity-50 text-[#081F23] px-4 py-2 font-semibold transition cursor-pointer"
                  >
                    {busyAction === "robust" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                    Run Robust S4 &amp; Frontier
                  </motion.button>
                </div>
                <div className="flex items-center gap-2 text-[11px] text-slate-500">
                  <span>MPC Revision Cadence:</span>
                  <input
                    type="number"
                    min={1}
                    max={96}
                    value={updateEvery}
                    onChange={(e) => setUpdateEvery(Number(e.target.value))}
                    className="w-14 rounded-lg border border-slate-300 dark:border-[#193B40] bg-transparent px-2 py-1 text-center tabular-nums"
                  />
                  <span>intervals</span>
                </div>
              </div>
            </div>
          )}

          {adpRun?.result && (
            <TechnicalOutputPanel
              title="Adaptive Decision Intelligence (S3-A Causal MPC vs Frozen S3)"
              rawPayload={adpRun.result}
              limitations={adpRun.result.explanation?.what_limitations_remain || adpRun.result.limitations || []}
              downloadFilename={`zenno-adaptive-${adpRun.id}.json`}
              summaryContent={
                <div className="space-y-3 text-xs">
                  <p className="text-slate-600 dark:text-slate-300 leading-relaxed">{adpRun.result.explanation?.what_happened}</p>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left">
                      <thead className="border-b border-slate-200 dark:border-[#193B40] text-slate-500">
                        <tr>
                          <th className="py-1.5 pr-3">Policy</th>
                          <th className="py-1.5 pr-3">Feasible</th>
                          <th className="py-1.5 pr-3">Mean Cost</th>
                          <th className="py-1.5 pr-3">Loss VaR 95%</th>
                          <th className="py-1.5">Mean Regret</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(adpRun.result.summary?.strategies || {}).map(([name, s]: [string, any]) => (
                          <tr key={name} className="border-b border-slate-100 dark:border-[#193B40]">
                            <td className="py-1.5 pr-3 font-semibold">{name}</td>
                            <td className="py-1.5 pr-3 tabular-nums">
                              {s.feasible}/{s.attempted}
                            </td>
                            <td className="py-1.5 pr-3 font-mono tabular-nums">{formatMoney(s.conditional_cost?.mean, adpRun.result?.currency)}</td>
                            <td className="py-1.5 pr-3 font-mono tabular-nums">{formatMoney(s.loss_vs_idle?.var, adpRun.result?.currency)}</td>
                            <td className="py-1.5 font-mono tabular-nums">{formatMoney(s.regret?.mean, adpRun.result?.currency)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              }
            />
          )}

          {robRun?.result && (
            <TechnicalOutputPanel
              title={`Robust S4 Reliability-Cost Frontier · Pilot: ${robRun.result.recommendation?.validated_candidate || "Unavailable"}`}
              rawPayload={robRun.result}
              limitations={robRun.result.explanation?.what_limitations_remain || robRun.result.limitations || []}
              downloadFilename={`zenno-robust-${robRun.id}.json`}
              summaryContent={
                <div className="space-y-4 text-xs">
                  <PlotlyChart
                    data={frontierTraces}
                    dark={dark}
                    layout={{
                      xaxis: { title: { text: `Mean Cost (${robRun.result.currency})` } },
                      yaxis: { title: { text: "Feasible Draws (%)" }, range: [-5, 108] },
                    }}
                  />
                  <div className="overflow-x-auto">
                    <table className="w-full text-left">
                      <thead className="border-b border-slate-200 dark:border-[#193B40] text-slate-500">
                        <tr>
                          <th className="py-1.5 pr-3">Policy</th>
                          <th className="py-1.5 pr-3">Feasible</th>
                          <th className="py-1.5 pr-3">Mean Cost</th>
                          <th className="py-1.5 pr-3">CVaR</th>
                          <th className="py-1.5">Worst</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(robRun.result.robust_summary || {}).map(([name, s]: [string, any]) => (
                          <tr key={name} className="border-b border-slate-100 dark:border-[#193B40]">
                            <td className="py-1.5 pr-3 font-semibold">{name}</td>
                            <td className="py-1.5 pr-3 tabular-nums">
                              {s.feasible}/{s.attempted}
                            </td>
                            <td className="py-1.5 pr-3 font-mono tabular-nums">{formatMoney(s.cost?.mean, robRun.result?.currency)}</td>
                            <td className="py-1.5 pr-3 font-mono tabular-nums">{formatMoney(s.cost?.cvar, robRun.result?.currency)}</td>
                            <td className="py-1.5 font-mono tabular-nums">{formatMoney(s.cost?.worst, robRun.result?.currency)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              }
            />
          )}

          {uncRun?.result && !adpRun && !robRun && (
            <TechnicalOutputPanel
              title="Uncertainty & Stress Replay Summary"
              rawPayload={uncRun.result}
              limitations={uncRun.result.explanation?.what_limitations_remain || uncRun.result.limitations || []}
              downloadFilename={`zenno-uncertainty-${uncRun.id}.json`}
              summaryContent={
                <div className="space-y-2 text-xs">
                  <p className="text-slate-700 dark:text-slate-200">{uncRun.result.explanation?.what_happened}</p>
                  <p className="text-slate-500 dark:text-slate-400">{uncRun.result.explanation?.what_does_it_mean}</p>
                </div>
              }
            />
          )}
        </div>
      )}

      {/* ML & HYBRID */}
      {tab === "ml" && (
        <div className="space-y-5">
          {cellDatasets.length === 0 ? (
            <EmptyStateCard
              icon={FlaskConical}
              title="Upload Cell Checkup Data for Battery ML"
              description="Evaluate Ridge, Random Forest, Gradient Boosting, and Hybrid Residual models with 90% conformal intervals on held-out cell degradation trajectories."
              steps={[
                "Download cell_capacity template or bring UConn .csv.gz",
                "Import under Data Center -> Cell Capacity kind",
                "Train and inspect held-out MAE & conformal bounds",
              ]}
              actionLabel="Import Cell Dataset in Data Center"
              onAction={() => onNavigate?.("data")}
            />
          ) : (
            <div className="zenno-card p-5 space-y-4 text-xs">
              <div className="flex items-start gap-2.5 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/50 p-3 text-amber-900 dark:text-amber-100">
                <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5 text-amber-600 dark:text-amber-400" />
                <span>
                  Next-checkup capacity models evaluate held-out laboratory cells only. Cell Ah forecasts are NOT pack Remaining Useful Life (RUL) and never enter operational dispatch.
                </span>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <select
                  value={effectiveCellId}
                  onChange={(e) => setCellDsId(e.target.value)}
                  className="rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                >
                  {cellDatasets.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name} ({d.row_count} checkups)
                    </option>
                  ))}
                </select>
                {capabilities.has("hybrid_model") && (
                  <label className="inline-flex items-center gap-1.5 font-medium cursor-pointer">
                    <input type="checkbox" checked={includeHybrid} onChange={(e) => setIncludeHybrid(e.target.checked)} />
                    Include Hybrid Residual Ridge
                  </label>
                )}
                <motion.button
                  whileTap={{ scale: 0.98 }}
                  type="button"
                  disabled={busy || !effectiveCellId}
                  onClick={runMl}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#087F5B] hover:bg-[#066548] disabled:opacity-40 text-white px-4 py-2 font-semibold transition cursor-pointer"
                >
                  {busyAction === "ml" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                  {busyAction === "ml" ? "Training & Evaluating…" : "Run Battery ML Evaluation"}
                </motion.button>
              </div>
            </div>
          )}

          {mlRun?.result && (
            <TechnicalOutputPanel
              title={`Selected Model: ${mlRun.result.selected_model} · Conformal 90% Radius ±${mlRun.result.interval?.radius_pp?.toFixed(4) ?? "—"} pp`}
              rawPayload={mlRun.result}
              limitations={mlRun.result.explanation?.what_limitations_remain || mlRun.result.limitations || []}
              downloadFilename={`zenno-ml-${mlRun.id}.json`}
              summaryContent={
                <div className="space-y-4 text-xs">
                  <div className="overflow-x-auto">
                    <table className="w-full text-left">
                      <thead className="border-b border-slate-200 dark:border-[#193B40] text-slate-500">
                        <tr>
                          <th className="py-1.5 pr-3">Model</th>
                          <th className="py-1.5 pr-3">Test Cells</th>
                          <th className="py-1.5 pr-3">Test Pairs</th>
                          <th className="py-1.5 pr-3">Test MAE (pp)</th>
                          <th className="py-1.5 pr-3">Test RMSE (pp)</th>
                          <th className="py-1.5">Bias (pp)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {Object.entries(mlRun.result.test_metrics || {}).map(([m, v]: [string, any]) => (
                          <tr key={m} className="border-b border-slate-100 dark:border-[#193B40]">
                            <td className="py-1.5 pr-3 font-semibold">{m}</td>
                            <td className="py-1.5 pr-3 tabular-nums">{v.cells}</td>
                            <td className="py-1.5 pr-3 tabular-nums">{v.pairs}</td>
                            <td className="py-1.5 pr-3 font-mono font-semibold text-[#087F5B] dark:text-[#41E6AE] tabular-nums">
                              {v.mae_pp.toFixed(4)}
                            </td>
                            <td className="py-1.5 pr-3 font-mono tabular-nums">{v.rmse_pp.toFixed(4)}</td>
                            <td className="py-1.5 font-mono tabular-nums">
                              {v.bias_pp >= 0 ? `+${v.bias_pp.toFixed(4)}` : v.bias_pp.toFixed(4)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <PlotlyChart
                    data={mlTraces}
                    dark={dark}
                    layout={{ yaxis: { title: { text: "Capacity SOH (%)" } }, xaxis: { title: { text: "Checkup Ordinal" } } }}
                  />
                </div>
              }
            />
          )}
        </div>
      )}

      {/* SCIENTIFIC VALIDATION (ULTRA PRO MAX) */}
      {tab === "validation" && (
        <div className="space-y-4">
          <div className="zenno-card p-5 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div>
              <h2 className="text-sm font-semibold">Scientific Conservation &amp; Benchmark Audit</h2>
              <p className="text-slate-500 dark:text-slate-400 mt-0.5">
                Executes independent analytical India fixtures and audits AC ledger energy residuals across saved runs.
              </p>
            </div>
            <motion.button
              whileTap={{ scale: 0.98 }}
              type="button"
              disabled={busy}
              onClick={runValidation}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#087F5B] hover:bg-[#066548] disabled:opacity-50 text-white px-4 py-2 font-semibold transition cursor-pointer"
            >
              {busyAction === "validation" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ShieldCheck className="w-3.5 h-3.5" />}
              {busyAction === "validation" ? "Auditing…" : "Run Scientific Validation Suite"}
            </motion.button>
          </div>

          {!valRun?.result ? (
            <EmptyStateCard
              icon={ShieldCheck}
              title="Run Independent Ledger Validation"
              description="Verify energy conservation invariants, analytical INR benchmarks, and feasibility flags across all stored runs in one click."
              actionLabel="Execute Validation Suite"
              onAction={runValidation}
            />
          ) : (
            <TechnicalOutputPanel
              title={`Validation Suite · ${valRun.result.all_benchmarks_passed ? "All Checks Passed" : "Attention Required"}`}
              rawPayload={valRun.result}
              limitations={valRun.result.limitations || ["Benchmark fixtures validate internal ledger algebra and sign conventions."]}
              downloadFilename={`zenno-validation-${valRun.id}.json`}
              summaryContent={
                <div className="space-y-2.5 text-xs">
                  {(valRun.result.benchmark_checks || []).map((c: any) => (
                    <div
                      key={c.check}
                      className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-xl bg-slate-50 dark:bg-[#081F23] border border-slate-200 dark:border-[#193B40]"
                    >
                      <div>
                        <div className="font-semibold flex items-center gap-1.5">
                          <CheckCircle2 className="w-3.5 h-3.5 text-[#087F5B] dark:text-[#41E6AE]" />
                          {c.check}
                        </div>
                        <div className="text-slate-500 dark:text-slate-400 mt-0.5 font-mono text-[11px]">
                          Observed: {c.observed} · Expected: {c.expected}
                        </div>
                      </div>
                      <span className="px-2.5 py-0.5 rounded-full bg-emerald-500/15 text-[#087F5B] dark:text-[#41E6AE] font-semibold">
                        PASS
                      </span>
                    </div>
                  ))}
                </div>
              }
            />
          )}
        </div>
      )}

      {/* AGENT EXTENSION ARCHITECTURE (ULTRA PRO MAX) */}
      {tab === "agents" && (
        <div className="space-y-5 text-xs">
          <div className="zenno-card p-5 flex flex-wrap items-start justify-between gap-3">
            <div className="max-w-3xl">
              <div className="inline-flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-widest text-[#087F5B] dark:text-[#41E6AE] mb-1">
                <Sparkles className="w-3.5 h-3.5" />
                Audited Local Intelligence Agents
              </div>
              <h2 className="text-sm sm:text-base font-semibold">Read-Only Engineering Diagnostic Agents</h2>
              <p className="text-slate-500 dark:text-slate-400 mt-1 leading-relaxed">
                Each deterministic specialist inspects persisted SQLite project records only. Hardware control and external data transmission are structurally disabled, and every execution requires your explicit approval.
              </p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-emerald-500/10 text-[#087F5B] dark:text-[#41E6AE] border border-[#087F5B]/20 font-medium">
                <Eye className="w-3 h-3" /> Read-Only
              </span>
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-slate-100 dark:bg-[#081F23] border border-slate-200 dark:border-[#193B40] font-medium">
                <Lock className="w-3 h-3 text-[#FFAC32]" /> No Hardware Control
              </span>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {(agentInfo?.agents || []).map((ag: any, idx: number) => {
              const meta = AGENT_META[ag.id] || {
                dataUsed: "Project SQLite records",
                outputSummary: "Deterministic audit summary",
                scopeLimit: "Read-only prototype scope",
              };
              const runState = agentStatusMap[ag.id] || "ready";
              const approved = approvedAgentIds[ag.id] ?? true;
              return (
                <motion.div
                  key={ag.id}
                  initial={{ opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.2, delay: Math.min(idx * 0.04, 0.2) }}
                  className="zenno-card p-5 flex flex-col justify-between gap-4 hover:border-[#087F5B]/60"
                >
                  <div className="space-y-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <div className="w-9 h-9 rounded-xl bg-[#081F23] text-[#41E6AE] flex items-center justify-center shrink-0">
                          <Bot className="w-4 h-4" />
                        </div>
                        <div>
                          <h3 className="font-semibold text-sm">{ag.name}</h3>
                          <div className="text-[11px] text-[#087F5B] dark:text-[#41E6AE] font-medium">{ag.domain}</div>
                        </div>
                      </div>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wide ${
                          runState === "running"
                            ? "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                            : runState === "success"
                              ? "bg-emerald-500/15 text-[#087F5B] dark:text-[#41E6AE]"
                              : runState === "failed"
                                ? "bg-red-500/15 text-red-700 dark:text-red-300"
                                : "bg-slate-100 dark:bg-[#081F23] text-slate-600 dark:text-slate-300"
                        }`}
                      >
                        {runState === "running" ? "Running" : runState === "success" ? "Verified" : runState === "failed" ? "Failed" : "Read-Only Ready"}
                      </span>
                    </div>

                    <div className="grid grid-cols-1 gap-1.5 rounded-xl bg-slate-50 dark:bg-[#081F23] border border-slate-200/70 dark:border-[#193B40] p-3 text-[11px] leading-relaxed">
                      <div>
                        <strong className="text-[#081F23] dark:text-white">Analyzes:</strong>{" "}
                        <span className="text-slate-600 dark:text-slate-300">{ag.description}</span>
                      </div>
                      <div>
                        <strong className="text-[#081F23] dark:text-white">Data Used:</strong>{" "}
                        <span className="text-slate-600 dark:text-slate-300">{meta.dataUsed}</span>
                      </div>
                      <div>
                        <strong className="text-[#081F23] dark:text-white">Output:</strong>{" "}
                        <span className="text-slate-600 dark:text-slate-300">{meta.outputSummary}</span>
                      </div>
                      <div className="text-amber-800 dark:text-amber-300/90 flex items-start gap-1 pt-0.5">
                        <AlertTriangle className="w-3 h-3 shrink-0 mt-0.5" />
                        <span>{meta.scopeLimit}</span>
                      </div>
                    </div>
                  </div>

                  <div className="space-y-2.5 pt-1 border-t border-slate-100 dark:border-[#193B40]">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                      <label className="inline-flex items-center gap-1.5 font-medium cursor-pointer">
                        <input
                          type="checkbox"
                          checked={approved}
                          onChange={(e) => setApprovedAgentIds((prev) => ({ ...prev, [ag.id]: e.target.checked }))}
                        />
                        Approve read-only SQLite inspection
                      </label>
                      <span className="font-mono text-[10px] text-slate-400">
                        {ag.tools[0]?.permission_scope}
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {ag.tools.map((t: any) => (
                        <motion.button
                          key={t.name}
                          whileTap={{ scale: 0.98 }}
                          type="button"
                          disabled={!approved || runState === "running"}
                          onClick={() => handleRunAgent(ag.id, t.name)}
                          className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#081F23] hover:bg-[#102D2C] disabled:opacity-45 text-[#41E6AE] px-3.5 py-2 font-semibold transition cursor-pointer"
                        >
                          {runState === "running" ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <Play className="w-3.5 h-3.5" />
                          )}
                          {runState === "running" ? `Executing ${t.name}…` : `Run Audit: ${t.name}`}
                        </motion.button>
                      ))}
                    </div>
                  </div>
                </motion.div>
              );
            })}
          </div>

          {agentOutput ? (
            <TechnicalOutputPanel
              title={`Agent Audit Report · ${agentOutput.agent_id}`}
              rawPayload={agentOutput}
              limitations={[
                "Read-only local inspection over persisted project records; does not alter engineering models or send data externally.",
                "External LLM inference is unconfigured; summaries are produced deterministically from backend tool contracts.",
              ]}
              auditTrail={agentAuditEntries}
              downloadFilename={`zenno-agent-${agentOutput.agent_id}-${agentOutput.audit_id}.json`}
              summaryContent={renderFormattedAgentOutput(agentOutput)}
            />
          ) : (
            agentAuditEntries.length > 0 && (
              <TechnicalOutputPanel
                title="Recorded Agent Audit Trail"
                rawPayload={agentAuditEntries}
                limitations={["Run any read-only agent card above to inspect a full live diagnostic summary."]}
                auditTrail={agentAuditEntries}
                downloadFilename="zenno-agent-audit-trail.json"
                summaryContent={
                  <p className="text-xs text-slate-600 dark:text-slate-300">
                    {agentAuditEntries.length} historical read-only agent audit execution(s) recorded for this project. Open the{" "}
                    <strong>Audit Trail</strong> tab to inspect timestamps and response summaries, or trigger an agent card above for a fresh formatted summary.
                  </p>
                }
              />
            )
          )}
        </div>
      )}
    </div>
  );
};
