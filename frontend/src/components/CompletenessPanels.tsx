import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  Bug,
  CheckCircle2,
  ExternalLink,
  GraduationCap,
  History,
  MessageSquare,
  PackageCheck,
  RotateCcw,
  Search,
  ShieldCheck,
} from "lucide-react";
import { api } from "../api/client";
import type { AnalysisSummary, DatasetSummary, NavSection, Project } from "../types/zenno";

/* ---------- Section 03: Pre-Flight Model Applicability Badge ---------- */
export const ApplicabilityBadge: React.FC<{
  project: Project | null;
  datasets: DatasetSummary[];
  modelId: string;
}> = ({ project, datasets, modelId }) => {
  const [result, setResult] = useState<Record<string, any> | null>(null);

  useEffect(() => {
    if (!project) {
      setResult(null);
      return;
    }
    let alive = true;
    api
      .checkApplicability(project.id, modelId, datasets[0]?.id)
      .then((res) => {
        if (alive) setResult(res);
      })
      .catch(() => {
        if (alive) setResult(null);
      });
    return () => {
      alive = false;
    };
  }, [project?.id, datasets.length, modelId]);

  if (!result) return null;
  const status = String(result.status || "Applicable");
  const isBlocked = status === "Not applicable" || status === "Insufficient information";
  const isWarn = status === "Applicable with limitations";

  return (
    <div
      data-testid="applicability-badge"
      className={`rounded-xl border px-3.5 py-2.5 text-xs flex flex-wrap items-center justify-between gap-2 ${
        isBlocked
          ? "bg-red-50/70 dark:bg-red-950/30 border-red-200 dark:border-red-900/50 text-red-800 dark:text-red-300"
          : isWarn
            ? "bg-amber-50/70 dark:bg-amber-950/30 border-amber-200 dark:border-amber-900/50 text-amber-800 dark:text-amber-300"
            : "bg-emerald-50/70 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-900/50 text-[#0B6E52] dark:text-[#34D399]"
      }`}
    >
      <div className="flex items-center gap-2 min-w-0">
        {isBlocked || isWarn ? <AlertTriangle className="w-4 h-4 shrink-0" /> : <ShieldCheck className="w-4 h-4 shrink-0" />}
        <span className="font-semibold uppercase text-[10px] tracking-wider">Pre-Flight Applicability ({status})</span>
        <span className="text-[11px] truncate">{result.recommendation}</span>
      </div>
      <span className="text-[10px] font-mono opacity-80">
        {(result.checks || []).filter((c: any) => c.state === "PASS").length}/{(result.checks || []).length} checks ok
      </span>
    </div>
  );
};

/* ---------- Sections 04, 05, 10: Evidence Library, Academy & Peer Review ---------- */
export const EvidenceAndAcademyPanel: React.FC<{
  project: Project | null;
  analyses: AnalysisSummary[];
  onNavigate: (section: NavSection) => void;
}> = ({ project, analyses, onNavigate }) => {
  const [query, setQuery] = useState("");
  const [refs, setRefs] = useState<any[]>([]);
  const [lessons, setLessons] = useState<any[]>([]);
  const [reviews, setReviews] = useState<any[]>([]);
  const [reviewComment, setReviewComment] = useState("");
  const [reviewStatus, setReviewStatus] = useState("reviewed");
  const [selectedAnalysisId, setSelectedAnalysisId] = useState("");
  const [savingReview, setSavingReview] = useState(false);

  useEffect(() => {
    api
      .getEvidenceLibrary(query)
      .then((res) => setRefs(res.references || []))
      .catch(() => {});
  }, [query]);

  useEffect(() => {
    api
      .getAcademyLessons()
      .then((res) => setLessons(res.lessons || []))
      .catch(() => {});
  }, []);

  const refreshReviews = () => {
    if (!project) return;
    api
      .listPeerReviews(project.id)
      .then((res) => setReviews(res.reviews || []))
      .catch(() => {});
  };

  useEffect(() => {
    refreshReviews();
  }, [project?.id]);

  const handleSubmitReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!project || !reviewComment.trim()) return;
    setSavingReview(true);
    try {
      await api.createPeerReview(project.id, {
        analysis_id: selectedAnalysisId || null,
        status: reviewStatus,
        comment: reviewComment.trim(),
      });
      setReviewComment("");
      refreshReviews();
    } finally {
      setSavingReview(false);
    }
  };

  return (
    <div className="space-y-5 text-xs" data-testid="evidence-academy-panel">
      {/* Section 04: Searchable Evidence Library */}
      <section className="zenno-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#0B6E52] dark:text-[#34D399]">
              <BookOpen className="w-3.5 h-3.5" />
              Section 04 · Primary Peer-Reviewed Evidence Library
            </div>
            <h2 className="text-sm font-semibold mt-0.5">Searchable Literature &amp; DOI Traceability ({refs.length})</h2>
          </div>
          <div className="relative w-full sm:w-64">
            <Search className="w-3.5 h-3.5 text-[#556965] absolute left-2.5 top-2" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter author, DOI, Rainflow, CVaR..."
              className="w-full rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] pl-8 pr-3 py-1.5 text-xs"
            />
          </div>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {refs.map((r) => {
            const href = String(r.doi_or_url || "");
            const shortRef = href.replace("https://doi.org/", "");
            return (
              <div key={r.id} className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] p-3 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-bold text-[#0B6E52] dark:text-[#34D399]">{r.id} · {r.authors} ({r.year})</span>
                  <a
                    href={href}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-[10px] font-mono text-[#0B6E52] dark:text-[#34D399] hover:underline"
                  >
                    {shortRef} <ExternalLink className="w-3 h-3" />
                  </a>
                </div>
                <div className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0]">{r.title}</div>
                <div className="text-[11px] text-[#556965] dark:text-[#8FA39E]">
                  {r.venue} · Scope: <span className="font-medium">{r.module}</span> ({r.claim_type})
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Section 10: ZENNOFAB Academy */}
      <section className="zenno-card p-5 space-y-3">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#0B6E52] dark:text-[#34D399]">
          <GraduationCap className="w-3.5 h-3.5" />
          Section 10 · ZENNOFAB Academy (BESS Modeling Curriculum)
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {lessons.map((lesson) => (
            <div key={lesson.id} className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] p-3 flex flex-col justify-between gap-2">
              <div>
                <div className="text-[10px] font-mono uppercase text-[#0B6E52] dark:text-[#34D399]">{lesson.id} · {lesson.module}</div>
                <div className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0] mt-0.5">{lesson.title}</div>
                <p className="text-[11px] text-[#556965] dark:text-[#8FA39E] mt-1">{lesson.summary}</p>
              </div>
              <button
                type="button"
                onClick={() => onNavigate((lesson.module as NavSection) || "simulation")}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#0B6E52] dark:text-[#34D399] hover:underline cursor-pointer"
              >
                Open {lesson.module} workspace <ArrowRight className="w-3 h-3" />
              </button>
            </div>
          ))}
        </div>
      </section>

      {/* Section 05: Scientific Peer Review Workspace */}
      <section className="zenno-card p-5 space-y-3">
        <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#0B6E52] dark:text-[#34D399]">
          <MessageSquare className="w-3.5 h-3.5" />
          Section 05 · Scientific Peer Review &amp; Verification Annotations
        </div>
        {!project ? (
          <p className="text-[#556965]">Select an active project to inspect or post peer review notes.</p>
        ) : (
          <>
            <form onSubmit={handleSubmitReview} className="grid grid-cols-1 sm:grid-cols-12 gap-2.5">
              <select
                value={selectedAnalysisId}
                onChange={(e) => setSelectedAnalysisId(e.target.value)}
                className="sm:col-span-3 rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] px-2.5 py-1.5"
              >
                <option value="">Project-wide review</option>
                {analyses.map((a) => (
                  <option key={a.id} value={a.id}>{a.title} ({a.analysis_type})</option>
                ))}
              </select>
              <select
                value={reviewStatus}
                onChange={(e) => setReviewStatus(e.target.value)}
                className="sm:col-span-2 rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] px-2.5 py-1.5"
              >
                <option value="reviewed">Reviewed</option>
                <option value="verified">Verified</option>
                <option value="disputed">Disputed</option>
              </select>
              <input
                value={reviewComment}
                onChange={(e) => setReviewComment(e.target.value)}
                placeholder="Document numerical observation, unit check, or boundary discrepancy..."
                className="sm:col-span-5 rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] px-2.5 py-1.5"
              />
              <button type="submit" disabled={savingReview} className="sm:col-span-2 zenno-btn-primary px-3 py-1.5">
                {savingReview ? "Saving..." : "Log Review"}
              </button>
            </form>
            <div className="space-y-2">
              {reviews.length === 0 ? (
                <div className="text-[11px] text-[#556965]">No peer reviews logged for {project.name} yet.</div>
              ) : (
                reviews.map((rv) => (
                  <div key={rv.id} className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] p-3 flex flex-wrap justify-between gap-2">
                    <div>
                      <span className="font-semibold">{rv.reviewer_name || rv.reviewer_role || "Reviewer"}</span>
                      <span className="mx-1.5 text-[#556965]">·</span>
                      <span className="font-mono text-[10px] uppercase px-1.5 py-0.5 rounded bg-emerald-500/10 text-[#0B6E52] dark:text-[#34D399]">{rv.status}</span>
                      <p className="mt-1 text-[#0D1B1A] dark:text-[#ECF2F0]">{rv.comment}</p>
                    </div>
                    <span className="text-[10px] font-mono text-[#556965]">{rv.created_at}</span>
                  </div>
                ))
              )}
            </div>
          </>
        )}
      </section>
    </div>
  );
};

/* ---------- Sections 02, 06, 08: Timeline, Restore, Math Debugger & Failure Diagnosis ---------- */
export const TimelineAndDebuggerPanel: React.FC<{
  project: Project | null;
  analyses: AnalysisSummary[];
  onRefreshProject: (id: string) => Promise<void>;
}> = ({ project, analyses, onRefreshProject }) => {
  const [timeline, setTimeline] = useState<any[]>([]);
  const [jobs, setJobs] = useState<any[]>([]);
  const [debugTrace, setDebugTrace] = useState<Record<string, any> | null>(null);
  const [failureDiag, setFailureDiag] = useState<Record<string, any> | null>(null);
  const [restoreMsg, setRestoreMsg] = useState<string | null>(null);

  const loadTimelineAndJobs = (pid: string) => {
    api
      .getProjectTimeline(pid)
      .then((res) => setTimeline(res.timeline || []))
      .catch(() => setTimeline([]));
    api
      .listJobs(pid)
      .then((res) => setJobs(res.jobs || []))
      .catch(() => setJobs([]));
  };

  useEffect(() => {
    if (!project) {
      setTimeline([]);
      setJobs([]);
      setDebugTrace(null);
      return;
    }
    loadTimelineAndJobs(project.id);
  }, [project?.id, analyses.length]);

  const handleInspect = async (analysisId: string) => {
    if (!project) return;
    setFailureDiag(null);
    const trace = await api.debugAnalysis(project.id, analysisId);
    setDebugTrace(trace);
    const failed = (trace.verification_checks || []).filter((c: any) => !c.passed);
    if (failed.length > 0 || !trace.feasible) {
      const diag = await api.diagnoseFailure({
        error_text: failed.map((c: any) => `${c.name}: ${c.details}`).join("; ") || "Run infeasible",
        verification: { checks: trace.verification_checks },
      });
      setFailureDiag(diag);
    }
  };

  const handleRestore = async (snapshotId: string) => {
    if (!project) return;
    const res = await api.restoreSnapshot(project.id, snapshotId);
    setRestoreMsg(`Restored immutable config from ${snapshotId}. (${res.immutable_note || ""})`);
    await onRefreshProject(project.id);
  };

  if (!project) {
    return <div className="zenno-card p-6 text-xs text-[#556965]">Select a project to inspect run timeline and mathematical equation traces.</div>;
  }

  return (
    <div className="space-y-5 text-xs" data-testid="timeline-debugger-panel">
      {restoreMsg && (
        <div className="rounded-xl border border-emerald-200 dark:border-emerald-800/50 bg-emerald-50/70 dark:bg-emerald-950/30 p-3 flex items-center gap-2 text-[#0B6E52] dark:text-[#34D399]">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{restoreMsg}</span>
        </div>
      )}

      {/* Computational Job Manager (No Fabricated Progress %) */}
      <section className="zenno-card p-5 space-y-3" data-testid="job-manager-panel">
        <div className="flex items-center justify-between">
          <div>
            <div className="text-[11px] font-semibold uppercase tracking-wider text-[#0B6E52] dark:text-[#34D399]">
              Computational Job Manager
            </div>
            <h2 className="text-sm font-semibold mt-0.5">Recorded Execution Ledger &amp; Resource Metrics ({jobs.length})</h2>
          </div>
        </div>
        {jobs.length === 0 ? (
          <p className="text-[#556965]">No computation jobs recorded yet in {project.name}.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[11px]">
              <thead>
                <tr className="border-b border-[#DCE3E0] dark:border-[#22343A] text-[#556965]">
                  <th className="py-1.5 pr-3">Job</th>
                  <th className="py-1.5 pr-3">Engine</th>
                  <th className="py-1.5 pr-3">Status</th>
                  <th className="py-1.5 pr-3">Records</th>
                  <th className="py-1.5 pr-3">Runtime</th>
                  <th className="py-1.5 pr-3">Actions</th>
                </tr>
              </thead>
              <tbody>
                {jobs.slice(0, 15).map((j) => (
                  <tr key={j.id} className="border-b border-[#DCE3E0]/50 dark:border-[#22343A]/50">
                    <td className="py-2 pr-3 font-mono">{j.id}</td>
                    <td className="py-2 pr-3 font-medium">{j.job_type}</td>
                    <td className="py-2 pr-3">
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-emerald-500/12 text-[#0B6E52] dark:text-[#34D399]">
                        {j.status}
                      </span>
                    </td>
                    <td className="py-2 pr-3 font-mono">{j.records_processed} / {j.records_total}</td>
                    <td className="py-2 pr-3 font-mono">{Number(j.elapsed_ms || 0).toFixed(1)} ms</td>
                    <td className="py-2 pr-3 flex items-center gap-1.5">
                      {j.result_analysis_id && (
                        <button
                          type="button"
                          onClick={() => handleInspect(j.result_analysis_id)}
                          className="zenno-btn-secondary px-2 py-0.5 text-[10px]"
                        >
                          Inspect
                        </button>
                      )}
                      {j.status === "RUNNING" || j.status === "QUEUED" ? (
                        <button
                          type="button"
                          onClick={async () => {
                            await api.cancelJob(project.id, j.id);
                            loadTimelineAndJobs(project.id);
                          }}
                          className="px-2 py-0.5 rounded border border-red-300 text-red-600 text-[10px]"
                        >
                          Cancel
                        </button>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Section 08: Experiment Timeline & Snapshot Restore */}
      <section className="zenno-card p-5 space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#0B6E52] dark:text-[#34D399]">
              <History className="w-3.5 h-3.5" />
              Section 08 · Immutable Snapshot Timeline
            </div>
            <h2 className="text-sm font-semibold mt-0.5">Recorded Analyses &amp; State Replay ({timeline.length})</h2>
          </div>
        </div>

        {timeline.length === 0 ? (
          <p className="text-[#556965]">No snapshot runs recorded yet in {project.name}. Run any simulation, optimization, or assurance evaluation first.</p>
        ) : (
          <div className="space-y-2">
            {timeline.map((item) => (
              <div key={item.snapshot_id} className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] p-3 flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0]">
                    {item.title} <span className="font-mono text-[10px] text-[#556965]">({item.analysis_type})</span>
                  </div>
                  <div className="text-[11px] font-mono text-[#556965] mt-0.5">
                    hash: {String(item.canonical_spec_hash || "").slice(0, 12)} · {item.status} · {item.created_at}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleInspect(item.analysis_id)}
                    className="zenno-btn-secondary px-2.5 py-1 text-[11px]"
                  >
                    <Bug className="w-3.5 h-3.5" /> Debug Trace
                  </button>
                  <button
                    type="button"
                    onClick={() => handleRestore(item.snapshot_id)}
                    className="zenno-btn-secondary px-2.5 py-1 text-[11px]"
                  >
                    <RotateCcw className="w-3.5 h-3.5" /> Restore Config
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Section 02: Mathematical Debugger */}
      {debugTrace && (
        <section className="zenno-card p-5 space-y-3" data-testid="math-debugger-output">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#0B6E52] dark:text-[#34D399]">
              <Bug className="w-3.5 h-3.5" />
              Section 02 · Mathematical Debugger ({debugTrace.analysis_id})
            </div>
            <span className="font-mono text-[10px] text-[#556965]">
              residual: {debugTrace.conservation_residual_kwh ?? "N/A"} kWh · violations: {debugTrace.violation_count}
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] p-3 space-y-1.5">
              <div className="font-semibold">Dimensional Consistency &amp; Provenance</div>
              <div className="text-[11px] text-[#556965] dark:text-[#8FA39E]">{String(debugTrace.dimensional_units || "")}</div>
              <div className="text-[11px] font-mono">
                Dataset ID: {debugTrace.boundary_conditions?.dataset_id || "none"} (v{debugTrace.boundary_conditions?.dataset_version || 1})
              </div>
              <div className="text-[11px] font-mono truncate">
                Spec SHA: {String(debugTrace.canonical_spec_hash || "N/A")}
              </div>
            </div>
            <div className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] p-3 space-y-1.5">
              <div className="font-semibold">Verification &amp; Solver Trace</div>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(debugTrace.verification_checks || {}).slice(0, 8).map(([k, v]: [string, any]) => (
                  <span key={k} className="px-2 py-0.5 rounded bg-white dark:bg-[#131E22] border border-[#DCE3E0] dark:border-[#22343A] text-[10px] font-mono">
                    {k}: {String(v?.status || v)}
                  </span>
                ))}
              </div>
            </div>
          </div>

          <details className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] p-3">
            <summary className="cursor-pointer font-semibold text-[11px]">Raw Equation &amp; Solver Snapshot (Expert Inspection)</summary>
            <pre className="mt-2 text-[11px] font-mono text-[#556965] dark:text-[#8FA39E] whitespace-pre-wrap overflow-x-auto">
              {JSON.stringify({ solver: debugTrace.solver_trace, boundary: debugTrace.boundary_conditions }, null, 2)}
            </pre>
          </details>

          {/* Section 06: Failure Diagnosis if triggered */}
          {failureDiag && (
            <div className="rounded-xl border border-amber-200 dark:border-amber-800/50 bg-amber-50/70 dark:bg-amber-950/30 p-3.5 space-y-1">
              <div className="font-semibold text-amber-800 dark:text-amber-300">
                Section 06 Failure Intelligence · {failureDiag.category}: {failureDiag.what_failed}
              </div>
              <p className="text-[11px] text-[#556965] dark:text-[#8FA39E]">{failureDiag.why_it_failed}</p>
              <p className="text-[11px] font-medium">Action: {failureDiag.corrective_action}</p>
            </div>
          )}
        </section>
      )}
    </div>
  );
};

/* ---------- Sections 18 & 20: Honest Readiness Dashboard (zero fake %) + SBOM ---------- */
export const ReadinessAndSbomPanel: React.FC = () => {
  const [readiness, setReadiness] = useState<Record<string, any> | null>(null);
  const [sbom, setSbom] = useState<Record<string, any> | null>(null);

  useEffect(() => {
    api.getV10Readiness().then(setReadiness).catch(() => {});
    api.getV10Sbom().then(setSbom).catch(() => {});
  }, []);

  return (
    <div className="space-y-5 text-xs" data-testid="readiness-sbom-panel">
      {readiness && (
        <section className="zenno-card p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-sm font-semibold">
              <ShieldCheck className="w-4 h-4 text-[#0B6E52] dark:text-[#34D399]" />
              Section 20 · Engineering Readiness Matrix (No Artificial %)
            </div>
            <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-[#EEF2F1] dark:bg-[#19272C] text-[#556965]">
              SQLite {readiness.resources?.sqlite_size_mb} MB · max sync {readiness.resources?.max_sync_dispatch_steps} steps
            </span>
          </div>
          <p className="text-[11px] text-[#556965] dark:text-[#8FA39E]">{readiness.note}</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {(readiness.dimensions || []).map((d: any) => (
              <div key={d.domain || d.dimension} className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] p-3">
                <div className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0]">{d.domain || d.dimension}</div>
                <div className="text-[10px] font-mono uppercase text-[#0B6E52] dark:text-[#34D399] mt-0.5">{d.status}</div>
                <div className="text-[11px] text-[#556965] dark:text-[#8FA39E] mt-1">{d.evidence}</div>
              </div>
            ))}
          </div>
        </section>
      )}

      {sbom && (
        <section className="zenno-card p-5 space-y-3">
          <div className="flex items-center gap-1.5 text-sm font-semibold">
            <PackageCheck className="w-4 h-4 text-[#0B6E52] dark:text-[#34D399]" />
            Section 18 · Software Bill of Materials &amp; Licenses (Python {sbom.python_version})
          </div>
          <p className="text-[11px] text-[#556965] dark:text-[#8FA39E]">{sbom.brand_note}</p>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
            <div className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] p-3">
              <div className="font-semibold mb-1.5">Python Runtime Dependencies ({(sbom.python_dependencies || []).length})</div>
              <div className="max-h-40 overflow-y-auto space-y-1 font-mono text-[11px]">
                {(sbom.python_dependencies || []).map((dep: any) => (
                  <div key={dep.name} className="flex justify-between gap-2">
                    <span>{dep.name}=={dep.version}</span>
                    <span className="text-[#556965]">{dep.license}</span>
                  </div>
                ))}
              </div>
            </div>
            <div className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] p-3">
              <div className="font-semibold mb-1.5">
                Frontend Build Dependencies ({Array.isArray(sbom.frontend_dependencies) ? sbom.frontend_dependencies.length : Object.keys(sbom.frontend_dependencies || {}).length})
              </div>
              <div className="max-h-40 overflow-y-auto space-y-1 font-mono text-[11px]">
                {(Array.isArray(sbom.frontend_dependencies)
                  ? sbom.frontend_dependencies
                  : Object.entries(sbom.frontend_dependencies || {}).map(([name, ver]) => ({ name, version: ver, scope: "npm" }))
                ).map((dep: any) => (
                  <div key={`${dep.scope}-${dep.name}`} className="flex justify-between gap-2">
                    <span>{dep.name}</span>
                    <span className="text-[#556965]">{dep.version} ({dep.scope})</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>
      )}
    </div>
  );
};
