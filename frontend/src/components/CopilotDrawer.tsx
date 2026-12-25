import React, { useState } from "react";
import { Bot, CheckCircle2, Compass, Loader2, Send, Sparkles, X } from "lucide-react";
import { api } from "../api/client";
import { useWorkspaceStore } from "../store/workspaceStore";
import type { NavSection, Project } from "../types/zenno";

interface CopilotDrawerProps {
  activeProject: Project | null;
  capabilities: Set<string>;
  onNavigate: (section: NavSection) => void;
}

const QUICK_PROMPTS = [
  "Create a simulated factory with solar PV, battery storage, EV charging station and grid connection",
  "How does AC Newton-Raphson differ from DC approx power flow?",
  "What inputs and constraints apply to Solar + BESS lifecycle optimization?",
];

export const CopilotDrawer: React.FC<CopilotDrawerProps> = ({ activeProject, capabilities, onNavigate }) => {
  const { copilotOpen, setCopilotOpen, pushEvent } = useWorkspaceStore();
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [response, setResponse] = useState<Record<string, any> | null>(null);
  const [appliedWorldMsg, setAppliedWorldMsg] = useState<string | null>(null);

  if (!copilotOpen) return null;

  const ask = async (queryText?: string) => {
    const q = (queryText ?? input).trim();
    if (!q) return;
    setBusy(true);
    setErr(null);
    setAppliedWorldMsg(null);
    try {
      const res = await api.copilotAsk(activeProject?.id || null, q);
      setResponse(res);
      pushEvent("ZENNO Copilot", `Answered deterministic query (${res.evidence_state})`);
    } catch (e: any) {
      setErr(e.message || "Copilot request failed.");
    } finally {
      setBusy(false);
    }
  };

  const applyProposedWorld = async () => {
    if (!activeProject || !response?.world_proposal?.world_proposal) return;
    setBusy(true);
    setErr(null);
    try {
      const wp = response.world_proposal.world_proposal;
      await api.nexusApplyNlWorld(activeProject.id, { ...wp, user_approved: true });
      setAppliedWorldMsg(`Saved approved world '${wp.name}' to ZENNO World.`);
      pushEvent("ZENNOFAB Copilot", `Applied NL world '${wp.name}'`);
      onNavigate("digital_twin");
    } catch (e: any) {
      setErr(e.message || "Could not save world proposal (PRO+ required).");
    } finally {
      setBusy(false);
    }
  };

  return (
    <aside
      aria-label="ZENNO Engineering Copilot"
      className="fixed right-3 top-16 bottom-12 z-40 w-[340px] sm:w-[390px] max-w-[calc(100vw-24px)] zenno-card shadow-2xl flex flex-col overflow-hidden"
    >
      <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between bg-[#081F23] text-white">
        <div className="flex items-center gap-2">
          <Bot className="w-4 h-4 text-[#41E6AE]" />
          <div>
            <div className="text-xs font-semibold">ZENNO Engineering Copilot</div>
            <div className="text-[10px] text-slate-300 font-mono">Deterministic Offline Assistance</div>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setCopilotOpen(false)}
          aria-label="Close Copilot"
          className="p-1 rounded-lg hover:bg-white/10"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <div className="p-3.5 overflow-y-auto flex-1 space-y-3 text-xs">
        <div className="text-[11px] text-slate-500">
          Grounded strictly in active SQLite project state and local repository documentation. Zero fabricated answers or autonomous hardware actions.
        </div>

        <div className="space-y-1.5">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">Suggested Prompts</div>
          {QUICK_PROMPTS.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => {
                setInput(p);
                ask(p);
              }}
              className="w-full text-left p-2 rounded-lg border border-slate-200 dark:border-slate-800 hover:border-emerald-500/40 text-[11px] transition"
            >
              {p}
            </button>
          ))}
        </div>

        {err && <div className="p-2.5 rounded-lg bg-red-500/10 border border-red-500/30 text-red-600 dark:text-red-300">{err}</div>}
        {appliedWorldMsg && (
          <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-emerald-700 dark:text-emerald-300 flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
            <span>{appliedWorldMsg}</span>
          </div>
        )}

        {response && (
          <div className="space-y-2.5 pt-2 border-t border-slate-200 dark:border-slate-800">
            <div className="flex items-center justify-between">
              <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-700 dark:text-emerald-300">
                {response.evidence_state}
              </span>
              <span className="text-[10px] font-mono text-slate-400">{response.mode}</span>
            </div>

            <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 leading-relaxed whitespace-pre-wrap">
              {response.reply}
            </div>

            {response.citations?.length > 0 && (
              <div>
                <div className="text-[10px] font-semibold text-slate-400 uppercase mb-1">Retrieved Local Sources</div>
                <ul className="space-y-1 text-[11px] font-mono text-slate-600 dark:text-slate-300">
                  {response.citations.map((c: string) => (
                    <li key={c}>• {c}</li>
                  ))}
                </ul>
              </div>
            )}

            {response.world_proposal && (
              <div className="p-2.5 rounded-xl border border-cyan-500/30 bg-cyan-500/5 space-y-2">
                <div className="font-semibold text-[11px] flex items-center gap-1.5">
                  <Compass className="w-3.5 h-3.5 text-cyan-500" />
                  Editable Virtual World Proposal ({response.world_proposal.component_inventory?.length || 0} components)
                </div>
                {response.world_proposal.assumptions?.length > 0 && (
                  <div className="text-[10px] text-slate-500">
                    Assumptions: {response.world_proposal.assumptions.join(" ")}
                  </div>
                )}
                {capabilities.has("nl_to_world") ? (
                  <button type="button" onClick={applyProposedWorld} disabled={busy} className="zenno-btn-primary text-[11px] px-2.5 py-1.5 w-full">
                    Approve &amp; Open in ZENNO World
                  </button>
                ) : (
                  <div className="text-[10px] text-amber-600">Switch to ULTRA PRO or ULTRA PRO MAX to apply NL proposals directly.</div>
                )}
              </div>
            )}

            {capabilities.has("agent_limited") && (
              <button
                type="button"
                onClick={() => {
                  setCopilotOpen(false);
                  onNavigate("copilot");
                }}
                className="zenno-btn-secondary text-[11px] px-2.5 py-1.5 w-full"
              >
                <Sparkles className="w-3.5 h-3.5 text-emerald-500" /> Open Copilot &amp; Workflow Studio
              </button>
            )}
          </div>
        )}
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask();
        }}
        className="p-3 border-t border-slate-200 dark:border-slate-800 flex gap-2"
      >
        <input
          aria-label="Copilot engineering query"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask ZENNO or design a system..."
          className="zenno-input text-xs px-2.5 py-1.5 flex-1"
        />
        <button type="submit" disabled={busy || !input.trim()} className="zenno-btn-primary px-3 py-1.5 text-xs">
          {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
        </button>
      </form>
    </aside>
  );
};
