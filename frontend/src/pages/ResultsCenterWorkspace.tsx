import React, { useEffect, useState } from "react";
import { AlertTriangle, BarChart3, CheckCircle2, Clock } from "lucide-react";
import { api } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { AuditEntry, TechnicalOutputPanel } from "../components/TechnicalOutputPanel";
import type { AnalysisSummary, NavSection, Project } from "../types/zenno";

interface ResultsProps {
  project: Project | null;
  analyses: AnalysisSummary[];
  onNavigate?: (section: NavSection) => void;
}

export const ResultsCenterWorkspace: React.FC<ResultsProps> = ({ project, analyses, onNavigate }) => {
  const [selectedId, setSelectedId] = useState(analyses[0]?.id || "");
  const [detail, setDetail] = useState<AnalysisSummary | null>(null);

  const effectiveId = analyses.some((a) => a.id === selectedId) ? selectedId : analyses[0]?.id || "";

  useEffect(() => {
    if (!project || !effectiveId) {
      setDetail(null);
      return;
    }
    const local = analyses.find((a) => a.id === effectiveId);
    if (local?.result) {
      setDetail(local);
      return;
    }
    api.getAnalysis(project.id, effectiveId).then((res) => setDetail(res.analysis)).catch(() => {});
  }, [project?.id, effectiveId, analyses.length]);

  if (!project) {
    return (
      <EmptyStateCard
        icon={BarChart3}
        title="No Project Selected"
        description="Select or create a project to inspect completed analysis ledgers, optimization results, and audit records."
        actionLabel="Go to Projects"
        onAction={() => onNavigate?.("projects")}
      />
    );
  }

  if (analyses.length === 0) {
    return (
      <EmptyStateCard
        icon={BarChart3}
        title={`No Completed Analyses in ${project.name}`}
        description="Run a site energy simulation or dispatch study to populate structured engineering explanations, conservation checks, and downloadable JSON trails."
        steps={["Import site telemetry in Data Center", "Run AC Simulation or Optimization", "Review structured results here"]}
        actionLabel="Open Simulation Lab"
        onAction={() => onNavigate?.("simulation")}
        secondaryLabel="Open Data Center"
        onSecondary={() => onNavigate?.("data")}
      />
    );
  }

  const exp = detail?.result?.explanation;
  const limitations: string[] = exp?.what_limitations_remain || detail?.result?.limitations || [];
  const auditEntries: AuditEntry[] = detail
    ? [
        {
          id: detail.id,
          timestamp: detail.created_at,
          actor: `ZENNO Engine (${detail.edition_used})`,
          action: detail.analysis_type,
          scope: detail.status,
          summary: `${detail.title} completed in ${detail.runtime_ms.toFixed(1)} ms (dataset: ${detail.dataset_id || "project-wide"}).`,
        },
      ]
    : [];

  const constraintAnswer =
    detail?.feasible === true
      ? "Yes — every operational power envelope, SOC bound, and utility interconnection limit held across all simulated intervals."
      : detail?.feasible === false
        ? "No — one or more site, storage, or grid constraints were violated or unmet; inspect diagnostics carefully before operational use."
        : "Informational — model evaluation completed without deterministic feasibility violations.";

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Intelligent Results Center</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Auditable engineering explanations, model provenance, constraint diagnostics, and structured JSON archives.
          </p>
        </div>
        <select
          aria-label="Select analysis run"
          value={effectiveId}
          onChange={(e) => setSelectedId(e.target.value)}
          className="rounded-xl border border-slate-300 dark:border-[#193B40] bg-white dark:bg-[#0C2428] px-3 py-2 text-xs"
        >
          {analyses.map((a) => (
            <option key={a.id} value={a.id}>
              {a.title} ({a.analysis_type} · {a.created_at.slice(0, 16).replace("T", " ")})
            </option>
          ))}
        </select>
      </div>

      {detail && (
        <div className="space-y-4">
          <div className="zenno-card p-5 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold">{detail.title}</h2>
              <div className="text-xs text-slate-500 dark:text-slate-400 mt-1 flex flex-wrap items-center gap-3">
                <span className="font-mono text-[11px] px-2 py-0.5 rounded bg-slate-100 dark:bg-[#081F23]">
                  {detail.analysis_type}
                </span>
                <span>Edition: {detail.edition_used}</span>
                <span className="inline-flex items-center gap-1 tabular-nums">
                  <Clock className="w-3 h-3" /> {detail.runtime_ms.toFixed(1)} ms
                </span>
              </div>
            </div>
            <span
              className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold ${
                detail.feasible
                  ? "bg-emerald-500/15 text-[#087F5B] dark:text-[#41E6AE]"
                  : detail.feasible === false
                    ? "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                    : "bg-slate-200 dark:bg-[#081F23] text-slate-700 dark:text-slate-300"
              }`}
            >
              {detail.feasible ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertTriangle className="w-3.5 h-3.5" />}
              {detail.feasible ? "COMPLETED · FEASIBLE" : detail.feasible === false ? `INFEASIBLE · ${detail.status}` : `COMPLETED · ${detail.status}`}
            </span>
          </div>

          <TechnicalOutputPanel
            title="Structured Engineering Briefing & Execution Archive"
            rawPayload={detail.result}
            limitations={limitations}
            auditTrail={auditEntries}
            downloadFilename={`zenno-${detail.analysis_type}-${detail.id}.json`}
            summaryContent={
              exp ? (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5 text-xs">
                  {[
                    ["1. What was calculated?", exp.what_was_calculated],
                    ["2. Which inputs were used?", exp.which_data_were_used],
                    ["3. Which engineering model was used?", exp.which_model_was_used],
                    ["4. What happened?", exp.what_happened],
                    ["5. Why did it happen?", exp.why_it_happened],
                    ["6. Were constraints satisfied?", constraintAnswer],
                    ["7. What does the result mean?", exp.what_does_it_mean],
                    ["8. What limitations remain?", limitations.join(" ") || "Inspect Limitations tab for detailed boundary scope."],
                  ].map(([q, ans]) => (
                    <div
                      key={q}
                      className="rounded-xl bg-slate-50/70 dark:bg-[#081F23] border border-slate-200/80 dark:border-[#193B40] p-4"
                    >
                      <div className="font-semibold text-[#087F5B] dark:text-[#41E6AE] mb-1">{q}</div>
                      <p className="text-slate-700 dark:text-slate-200 leading-relaxed">{ans}</p>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Analysis completed cleanly (`{detail.status}`). Inspect the <strong>Technical Output</strong> tab to review or download full computed payloads.
                </p>
              )
            }
          />
        </div>
      )}
    </div>
  );
};
