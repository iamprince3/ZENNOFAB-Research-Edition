import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Background, Controls, ReactFlow, type Connection, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import {
  AlertTriangle,
  BookOpen,
  Bot,
  CheckCircle2,
  Copy,
  Cpu,
  GitBranch,
  Play,
  Plus,
  Save,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  XCircle,
} from "lucide-react";
import { api } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { TechnicalOutputPanel } from "../components/TechnicalOutputPanel";
import { useWorkspaceStore } from "../store/workspaceStore";
import type { NavSection, Project } from "../types/zenno";

interface NexusAgentsWorkspaceProps {
  project: Project | null;
  capabilities: Set<string>;
  dark: boolean;
  onNavigate: (section: NavSection) => void;
  onProjectRefresh: () => Promise<void>;
}

type NexusTab = "orchestrator" | "workflow" | "nl_world" | "knowledge_memory";

export const NexusAgentsWorkspace: React.FC<NexusAgentsWorkspaceProps> = ({
  project,
  capabilities,
  dark,
  onNavigate,
  onProjectRefresh,
}) => {
  const { pushEvent, setSolverStatus } = useWorkspaceStore();
  const [tab, setTab] = useState<NexusTab>("orchestrator");
  const [overview, setOverview] = useState<Record<string, any> | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ kind: "ok" | "err" | "warn"; text: string } | null>(null);

  // Orchestrator states
  const [objective, setObjective] = useState(
    "Create a virtual industrial energy system containing solar generation, battery storage and industrial demand. Compare compatible modeled configurations and minimize lifecycle cost subject to defined reliability assumptions."
  );
  const [allowSynthetic, setAllowSynthetic] = useState(true);
  const [saveReport, setSaveReport] = useState(false);
  const [activeRun, setActiveRun] = useState<Record<string, any> | null>(null);

  // Visual Workflow Builder states
  const [wfName, setWfName] = useState("Standard Audited Energy DAG");
  const [wfNodes, setWfNodes] = useState<Array<{ id: string; type: string; label: string }>>([]);
  const [wfEdges, setWfEdges] = useState<Array<{ id: string; from: string; to: string }>>([]);
  const [wfResult, setWfResult] = useState<Record<string, any> | null>(null);
  const [newNodeType, setNewNodeType] = useState("forecasting");

  // NL-to-World states
  const [nlPrompt, setNlPrompt] = useState(
    "Create a simulated factory with 150 kW solar PV, 200 kWh battery storage, EV charging station and utility grid connection."
  );
  const [nlProposal, setNlProposal] = useState<Record<string, any> | null>(null);

  // Knowledge + Memory + Optional LLM states
  const [kbQuery, setKbQuery] = useState("Newton-Raphson");
  const [kbResult, setKbResult] = useState<Record<string, any> | null>(null);
  const [memories, setMemories] = useState<any[]>([]);
  const [memTitle, setMemTitle] = useState("");
  const [memKind, setMemKind] = useState("assumption");
  const [llmSettings, setLlmSettings] = useState<Record<string, any> | null>(null);
  const [llmProbe, setLlmProbe] = useState<Record<string, any> | null>(null);

  const canLimited = capabilities.has("agent_limited");
  const canWorkflow = capabilities.has("workflow_builder");
  const canNlWorld = capabilities.has("nl_to_world");
  const canMemory = capabilities.has("project_memory");

  const loadOverview = useCallback(async () => {
    if (!project || !canLimited) return;
    try {
      const ov = await api.nexusOverview(project.id);
      setOverview(ov);
      if (wfNodes.length === 0 && ov.default_workflow) {
        setWfName(ov.default_workflow.name);
        setWfNodes(ov.default_workflow.nodes || []);
        setWfEdges(ov.default_workflow.edges || []);
      }
      if (!activeRun && ov.runs?.length > 0 && ov.runs[0].result) {
        setActiveRun(ov.runs[0].result);
      }
      if (canMemory) {
        const memRes = await api.nexusListMemory(project.id);
        setMemories(memRes.memories || []);
      }
      const llmRes = await api.getLlmSettings();
      setLlmSettings(llmRes.settings || null);
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Failed to load Nexus Agents overview." });
    }
  }, [project, canLimited, canMemory, wfNodes.length, activeRun]);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const handleOrchestrate = async (approved: boolean) => {
    if (!project) return;
    setBusy("orch");
    setBanner(null);
    setSolverStatus(approved ? "Executing Multi-Agent Pipeline" : "Planning DAG");
    try {
      const res = await api.nexusOrchestrate(project.id, {
        objective,
        approved_by_user: approved,
        allow_synthetic_if_missing: allowSynthetic,
        save_report: saveReport && approved,
      });
      setActiveRun(res);
      await loadOverview();
      if (approved) await onProjectRefresh();
      setSolverStatus(res.evidence_state || "Done");
      setBanner({
        kind: res.status === "completed" ? "ok" : res.status === "awaiting_approval" ? "warn" : "err",
        text: `Orchestrator: ${res.status} · Evidence Classification: ${res.evidence_state}`,
      });
      pushEvent("Nexus Orchestrator", `${res.status} (${res.evidence_state})`);
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Orchestration error." });
      setSolverStatus("Error");
    } finally {
      setBusy(null);
    }
  };

  const handleSaveWorkflow = async () => {
    if (!project || !canWorkflow) return;
    setBusy("wf_save");
    setBanner(null);
    try {
      await api.nexusSaveWorkflow(project.id, { name: wfName, description: "Visual Workflow Builder DAG", nodes: wfNodes, edges: wfEdges });
      await loadOverview();
      setBanner({ kind: "ok", text: `Saved workflow DAG '${wfName}'.` });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Invalid workflow graph." });
    } finally {
      setBusy(null);
    }
  };

  const handleExecuteWorkflow = async () => {
    if (!project || !canWorkflow) return;
    setBusy("wf_run");
    setBanner(null);
    try {
      const res = await api.nexusExecuteWorkflow(project.id, {
        nodes: wfNodes,
        edges: wfEdges,
        approved_by_user: true,
        allow_synthetic: allowSynthetic,
      });
      setWfResult(res);
      setBanner({ kind: res.status === "completed" ? "ok" : "err", text: `Workflow finished: ${res.status} (${res.evidence_state})` });
      pushEvent("Workflow Builder", `Executed DAG (${res.evidence_state})`);
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Workflow execution failed." });
    } finally {
      setBusy(null);
    }
  };

  const handleNlGenerate = async () => {
    if (!project || !canNlWorld) return;
    setBusy("nl");
    setBanner(null);
    try {
      const res = await api.nexusNlToWorld(project.id, nlPrompt);
      setNlProposal(res);
      setBanner({ kind: "ok", text: `Generated editable proposal (${res.component_inventory?.length || 0} components). Preview and Approve to apply.` });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "NL-to-World rejected description." });
    } finally {
      setBusy(null);
    }
  };

  const handleNlApproveApply = async () => {
    if (!project || !nlProposal?.world_proposal) return;
    setBusy("nl_apply");
    try {
      const wp = nlProposal.world_proposal;
      await api.nexusApplyNlWorld(project.id, { ...wp, user_approved: true });
      setBanner({ kind: "ok", text: `Applied '${wp.name}' to Spatial World.` });
      await onProjectRefresh();
      onNavigate("digital_twin");
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Apply failed." });
    } finally {
      setBusy(null);
    }
  };

  const handleKbSearch = async () => {
    setBusy("kb");
    try {
      const res = await api.searchKnowledge(kbQuery, 6);
      setKbResult(res);
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Knowledge search error." });
    } finally {
      setBusy(null);
    }
  };

  const handleAddMemory = async () => {
    if (!project || !memTitle.trim() || !canMemory) return;
    try {
      await api.nexusAddMemory(project.id, { memory_kind: memKind, title: memTitle.trim(), content: { note: memTitle.trim() }, is_fact: memKind !== "interpretation" });
      setMemTitle("");
      const m = await api.nexusListMemory(project.id);
      setMemories(m.memories || []);
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Failed saving memory." });
    }
  };

  const flowNodes: Node[] = useMemo(
    () =>
      wfNodes.map((n, i) => ({
        id: n.id,
        position: { x: 40 + (i % 3) * 230, y: 40 + Math.floor(i / 3) * 110 },
        data: { label: `${n.label} (${n.type})` },
        style: {
          background: dark ? "#182329" : "#FFFFFF",
          color: dark ? "#E8EDF0" : "#151D24",
          border: `1px solid ${dark ? "#304047" : "#DCE2E7"}`,
          borderRadius: "10px",
          fontSize: "11px",
          padding: "8px 12px",
        },
      })),
    [wfNodes, dark]
  );

  const flowEdges: Edge[] = useMemo(
    () =>
      wfEdges.map((e) => ({
        id: e.id,
        source: e.from,
        target: e.to,
        animated: Boolean(wfResult),
        style: { stroke: "#10B981", strokeWidth: 2 },
      })),
    [wfEdges, wfResult]
  );

  if (!project) {
    return (
      <EmptyStateCard
        icon={Bot}
        title="Select a Project for ZENNO Nexus Agents"
        description="Multi-agent engineering orchestration, workflow builder, and project memory require an active isolated project."
        actionLabel="Go to Projects"
        onAction={() => onNavigate("projects")}
      />
    );
  }

  if (!canLimited) {
    return (
      <EmptyStateCard
        icon={Bot}
        title="Nexus Agent Center Requires PRO+"
        description="Upgrade to PRO, ULTRA PRO, or ULTRA PRO MAX to orchestrate engineering workflows and verified multi-agent execution."
        actionLabel="Open Copilot Drawer"
        onAction={() => useWorkspaceStore.getState().setCopilotOpen(true)}
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="zenno-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[11px] font-mono uppercase tracking-wider text-slate-500">ZENNOFAB · AGENTIC ENGINEERING INTELLIGENCE</div>
          <h2 className="text-base sm:text-lg font-semibold flex items-center gap-2">
            <Bot className="w-4 h-4 text-[#047857] dark:text-[#10B981]" />
            ZENNO Nexus Agent Command Center &amp; Workflow Studio
          </h2>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "orchestrator" as const, label: "Agent Command Center", icon: Cpu },
            { id: "workflow" as const, label: "Workflow Builder", icon: GitBranch },
            { id: "nl_world" as const, label: "NL → Virtual World", icon: Sparkles },
            { id: "knowledge_memory" as const, label: "Knowledge, Memory & Local LLM", icon: BookOpen },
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
            banner.kind === "err"
              ? "bg-red-500/10 border-red-500/30 text-red-700 dark:text-red-300"
              : banner.kind === "warn"
              ? "bg-amber-500/10 border-amber-500/30 text-amber-700 dark:text-amber-300"
              : "bg-emerald-500/10 border-emerald-500/30 text-emerald-700 dark:text-emerald-300"
          }`}
        >
          {banner.kind === "ok" ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertTriangle className="w-4 h-4 shrink-0" />}
          <span>{banner.text}</span>
        </div>
      )}

      {tab === "orchestrator" && (
        <div className="space-y-4">
          <div className="zenno-card p-4 space-y-3">
            <div className="text-xs font-semibold">Engineering Objective</div>
            <textarea
              aria-label="Engineering Objective"
              rows={2}
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
              className="zenno-input w-full text-xs p-2.5"
            />
            <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
              <div className="flex flex-wrap items-center gap-4">
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={allowSynthetic} onChange={(e) => setAllowSynthetic(e.target.checked)} />
                  <span>Allow labeled synthetic benchmark if project has no uploaded dataset</span>
                </label>
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={saveReport} onChange={(e) => setSaveReport(e.target.checked)} />
                  <span>Save Audited Report Snapshot</span>
                </label>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => handleOrchestrate(false)} disabled={busy !== null} className="zenno-btn-secondary text-xs px-3 py-1.5">
                  Preview Workflow &amp; Assumptions
                </button>
                <button type="button" onClick={() => handleOrchestrate(true)} disabled={busy !== null} className="zenno-btn-primary text-xs px-3.5 py-1.5">
                  <Play className="w-3.5 h-3.5" /> {busy === "orch" ? "Orchestrating..." : "Approve & Execute Agents"}
                </button>
              </div>
            </div>
          </div>

          {activeRun && (
            <div className="zenno-card p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="w-4 h-4 text-emerald-500" />
                  <h3 className="text-xs font-semibold">Execution &amp; Evidence Verification</h3>
                </div>
                <div className="flex items-center gap-2">
                  <span className="px-2.5 py-0.5 rounded-full text-[11px] font-mono bg-emerald-500/15 text-emerald-700 dark:text-emerald-300">
                    {activeRun.evidence_state}
                  </span>
                  <span className="text-[11px] font-mono text-slate-500">{activeRun.runtime_ms} ms</span>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
                {(activeRun.steps || []).map((s: any, idx: number) => (
                  <div key={`${s.agent}-${idx}`} className="p-2.5 rounded-xl border border-slate-200 dark:border-slate-800 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-semibold">{s.agent}</span>
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800">{s.status}</span>
                    </div>
                    <div className="text-[11px] text-slate-500">{s.detail}</div>
                  </div>
                ))}
              </div>

              {activeRun.explanation && (
                <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 text-xs space-y-1.5">
                  <div><strong>Calculated:</strong> {activeRun.explanation.what_calculated}</div>
                  <div><strong>Model Selection:</strong> {activeRun.explanation.why_model_selected}</div>
                  <div><strong>Passed Constraints:</strong> {(activeRun.explanation.constraints_passed || []).join(" | ") || "Pending approval"}</div>
                  {activeRun.explanation.constraints_failed?.length > 0 && (
                    <div className="text-red-600 dark:text-red-400"><strong>Failed/Warnings:</strong> {activeRun.explanation.constraints_failed.join(" | ")}</div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* 8 Registered Agents Registry */}
          <div className="zenno-card p-4 space-y-3">
            <h3 className="text-xs font-semibold">8 Specialized Engineering Agents (Software-Only Read/Verify Contracts)</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-2.5">
              {(overview?.agents || []).map((a: any) => (
                <div key={a.id} className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 text-xs space-y-1">
                  <div className="text-[10px] font-mono text-emerald-600 dark:text-emerald-400">{a.code}</div>
                  <div className="font-semibold">{a.name}</div>
                  <div className="text-[11px] text-slate-500">{a.role}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === "workflow" && (
        <div className="space-y-4">
          <div className="zenno-card p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <input value={wfName} onChange={(e) => setWfName(e.target.value)} className="zenno-input text-xs px-2.5 py-1.5 w-64" aria-label="Workflow Name" />
                <select value={newNodeType} onChange={(e) => setNewNodeType(e.target.value)} className="zenno-input text-xs px-2 py-1.5">
                  {Object.entries(overview?.workflow_node_specs || {}).map(([k, spec]: [string, any]) => (
                    <option key={k} value={k}>
                      {spec.label}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => {
                    const spec = overview?.workflow_node_specs?.[newNodeType];
                    setWfNodes((prev) => [...prev, { id: `n${Date.now().toString(36).slice(-4)}`, type: newNodeType, label: spec?.label || newNodeType }]);
                  }}
                  className="zenno-btn-secondary text-xs px-2.5 py-1.5"
                >
                  <Plus className="w-3.5 h-3.5" /> Add Node
                </button>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={handleSaveWorkflow} disabled={!canWorkflow || busy !== null} className="zenno-btn-secondary text-xs px-2.5 py-1.5">
                  <Save className="w-3.5 h-3.5" /> Save DAG
                </button>
                <button type="button" onClick={handleExecuteWorkflow} disabled={!canWorkflow || busy !== null} className="zenno-btn-primary text-xs px-3 py-1.5">
                  <Play className="w-3.5 h-3.5" /> Execute Workflow
                </button>
              </div>
            </div>

            <div className="h-[360px] rounded-xl overflow-hidden border border-slate-200 dark:border-slate-800">
              <ReactFlow
                nodes={flowNodes}
                edges={flowEdges}
                onConnect={(c: Connection) => {
                  if (c.source && c.target) {
                    setWfEdges((prev) => [...prev, { id: `we-${Date.now().toString(36).slice(-4)}`, from: c.source!, to: c.target! }]);
                  }
                }}
                fitView
              >
                <Background gap={18} size={1} />
                <Controls />
              </ReactFlow>
            </div>

            {wfResult && (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
                {(wfResult.step_logs || []).map((st: any) => (
                  <div key={st.node_id} className="p-2.5 rounded-lg border border-slate-200 dark:border-slate-800">
                    <div className="font-mono font-semibold">{st.type} · {st.status}</div>
                    <div className="text-[11px] text-slate-500">{st.detail}</div>
                  </div>
                ))}
              </div>
            )}

            {(overview?.workflows || []).length > 0 && (
              <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-200 dark:border-slate-800 text-xs">
                {(overview?.workflows || []).map((w: any) => (
                  <div key={w.id} className="px-2.5 py-1 rounded-lg border border-slate-200 dark:border-slate-800 flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setWfName(w.name);
                        setWfNodes(w.nodes);
                        setWfEdges(w.edges);
                      }}
                      className="font-medium hover:underline"
                    >
                      {w.name}
                    </button>
                    <button
                      type="button"
                      title="Clone Workflow"
                      onClick={async () => {
                        await api.nexusCloneWorkflow(project.id, w.id);
                        await loadOverview();
                      }}
                    >
                      <Copy className="w-3 h-3 text-slate-400" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "nl_world" && (
        <div className="zenno-card p-4 space-y-3">
          <div className="text-xs font-semibold">Constrained Natural Language → Editable Spatial World Proposal</div>
          <p className="text-[11px] text-slate-500">
            Translates component requests strictly against registered ZENNO spatial components (`COMPONENT_REGISTRY`). Unsupported or unsafe requests are rejected cleanly.
          </p>
          <textarea
            aria-label="Virtual World Description"
            rows={2}
            value={nlPrompt}
            onChange={(e) => setNlPrompt(e.target.value)}
            className="zenno-input w-full text-xs p-2.5"
          />
          <div className="flex gap-2">
            <button type="button" onClick={handleNlGenerate} disabled={!canNlWorld || busy !== null} className="zenno-btn-secondary text-xs px-3 py-1.5">
              Preview Component Proposal
            </button>
            {nlProposal && (
              <button type="button" onClick={handleNlApproveApply} disabled={!canNlWorld || busy !== null} className="zenno-btn-primary text-xs px-3.5 py-1.5">
                Approve &amp; Open in ZENNO World
              </button>
            )}
          </div>
          {nlProposal && (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 pt-2">
              {(nlProposal.component_inventory || []).map((c: any) => (
                <div key={c.id} className="p-2.5 rounded-xl border border-slate-200 dark:border-slate-800 text-xs">
                  <div className="font-semibold">{c.name}</div>
                  <div className="font-mono text-[10px] text-emerald-600 dark:text-emerald-400">{c.type}</div>
                  <div className="font-mono text-[10px] text-slate-500 mt-1">{JSON.stringify(c.params)}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === "knowledge_memory" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {/* Local FTS5 Knowledge Base */}
          <div className="zenno-card p-4 space-y-3">
            <h3 className="text-xs font-semibold flex items-center gap-1.5">
              <BookOpen className="w-4 h-4 text-emerald-500" />
              Local Indexed Knowledge Base (SQLite FTS5)
            </h3>
            <div className="flex gap-2">
              <input value={kbQuery} onChange={(e) => setKbQuery(e.target.value)} className="zenno-input text-xs px-2.5 py-1.5 flex-1" placeholder="Search equations, glossary, models..." />
              <button type="button" onClick={handleKbSearch} className="zenno-btn-primary text-xs px-3 py-1.5">
                <Search className="w-3.5 h-3.5" /> Search
              </button>
            </div>
            {kbResult && (
              <div className="space-y-2 max-h-64 overflow-y-auto text-xs">
                {(kbResult.results || []).map((r: any, idx: number) => (
                  <div key={idx} className="p-2.5 rounded-lg border border-slate-200 dark:border-slate-800 space-y-1">
                    <div className="font-mono text-[10px] text-emerald-600 dark:text-emerald-400">{r.source_file} :: {r.section_title}</div>
                    <div className="text-[11px] text-slate-600 dark:text-slate-300">{r.snippet}</div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Isolated Project Intelligence Memory & Optional LLM */}
          <div className="space-y-4">
            <div className="zenno-card p-4 space-y-3">
              <h3 className="text-xs font-semibold">Project Intelligence Memory (Isolated to {project.name})</h3>
              <div className="flex gap-2">
                <select value={memKind} onChange={(e) => setMemKind(e.target.value)} className="zenno-input text-xs px-2 py-1.5">
                  <option value="objective">Objective</option>
                  <option value="assumption">Assumption</option>
                  <option value="decision">Decision</option>
                  <option value="fact">Verified Fact</option>
                </select>
                <input value={memTitle} onChange={(e) => setMemTitle(e.target.value)} className="zenno-input text-xs px-2.5 py-1.5 flex-1" placeholder="Record project decision or assumption..." />
                <button type="button" onClick={handleAddMemory} disabled={!canMemory} className="zenno-btn-secondary text-xs px-2.5 py-1.5">Save</button>
              </div>
              <div className="space-y-1.5 max-h-36 overflow-y-auto text-xs">
                {memories.map((m) => (
                  <div key={m.id} className="p-2 rounded-lg border border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
                    <div>
                      <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 mr-2">{m.memory_kind}</span>
                      <span>{m.title}</span>
                    </div>
                    <button
                      type="button"
                      onClick={async () => {
                        await api.nexusDeleteMemory(project.id, m.id);
                        setMemories((prev) => prev.filter((x) => x.id !== m.id));
                      }}
                    >
                      <Trash2 className="w-3.5 h-3.5 text-slate-400 hover:text-red-500" />
                    </button>
                  </div>
                ))}
              </div>
            </div>

            <div className="zenno-card p-4 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold">Optional Local LLM Adapter</span>
                <span className="font-mono text-[10px] text-slate-500">{llmSettings?.connection_status || "Disabled"}</span>
              </div>
              <div className="flex flex-wrap gap-2 items-center">
                <select
                  value={llmSettings?.provider || "disabled"}
                  onChange={async (e) => {
                    const p = e.target.value;
                    const res = await api.patchLlmSettings({ enabled: p !== "disabled", provider: p });
                    setLlmSettings(res.settings);
                  }}
                  className="zenno-input text-xs px-2 py-1"
                >
                  <option value="disabled">Disabled (Deterministic Offline)</option>
                  <option value="ollama">Ollama (localhost:11434)</option>
                  <option value="openai_local">Local OpenAI-Compatible</option>
                </select>
                <button
                  type="button"
                  onClick={async () => setLlmProbe(await api.probeLlm())}
                  className="zenno-btn-secondary text-xs px-2.5 py-1"
                >
                  Probe Local Model
                </button>
              </div>
              {llmProbe && (
                <div className="text-[11px] font-mono text-slate-500 flex items-center gap-1.5">
                  {llmProbe.available ? <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" /> : <XCircle className="w-3.5 h-3.5 text-amber-500" />}
                  <span>{llmProbe.reason || "Connected"}</span>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      <TechnicalOutputPanel
        title="ZENNOFAB · Agent & Audit Trail"
        summaryContent={<div className="text-xs text-slate-600 dark:text-slate-300">Audit entries recorded in SQLite: {(overview?.audit_logs || []).length}</div>}
        rawPayload={{ activeRun, wfResult, auditLogs: overview?.audit_logs || [] }}
        limitations={["Agents run strictly offline deterministic solvers unless Local LLM is explicitly enabled and running on localhost. Zero physical equipment control."]}
        downloadFilename={`zenno-nexus-${project.id}.json`}
      />
    </div>
  );
};
