import React, { useState } from "react";
import { motion } from "framer-motion";
import { Bot, Download, FileSpreadsheet, FileText, Loader2, Presentation, Sparkles } from "lucide-react";
import { api, downloadBlob } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import type { EditionId, Project, ReportSummary } from "../types/zenno";

interface ReportsProps {
  project: Project | null;
  reports: ReportSummary[];
  edition: EditionId;
  capabilities: Set<string>;
  exportFormats: string[];
  onRefreshProject: (id: string) => Promise<void>;
}

const PPTX_STYLES = [
  "Academic Research",
  "Technical Engineering",
  "Competition Presentation",
  "Industrial Management Summary",
];

export const ReportsStudioWorkspace: React.FC<ReportsProps> = ({
  project,
  reports,
  edition,
  capabilities,
  exportFormats,
  onRefreshProject,
}) => {
  const [title, setTitle] = useState(`${project?.name || "ZENNO"} Engineering Report`);
  const [mode, setMode] = useState<"quick" | "detailed" | "presentation">("quick");
  const [style, setStyle] = useState("Technical Engineering");
  const [execSummary, setExecSummary] = useState("");
  const [objectives, setObjectives] = useState("");
  const [discussion, setDiscussion] = useState("");
  const [conclusion, setConclusion] = useState("");

  const [activeReport, setActiveReport] = useState<ReportSummary | null>(reports[0] || null);
  const [slides, setSlides] = useState<any[] | null>(null);
  const [aiSections, setAiSections] = useState<string[]>(["metadata", "inputs", "results", "limitations"]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  if (!project) {
    return (
      <EmptyStateCard
        icon={FileText}
        title="No Project Selected"
        description="Select or create a project first to generate verified engineering deliverables and 16:9 Presentation Studio slides."
      />
    );
  }

  const allowedModes: Array<{ id: "quick" | "detailed" | "presentation"; label: string }> = [
    { id: "quick", label: "Quick Report" },
  ];
  if (capabilities.has("detailed_report")) {
    allowedModes.push({ id: "detailed", label: "Detailed Technical Report" });
  }
  if (capabilities.has("presentation_studio")) {
    allowedModes.push({ id: "presentation", label: "Presentation Studio (PPTX)" });
  }

  const effectiveMode = allowedModes.some((m) => m.id === mode) ? mode : "quick";

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    setBusy(true);
    try {
      const res = await api.createReport(project.id, {
        title: title || `${project.name} Report`,
        mode: effectiveMode,
        style,
        narrative: {
          executive_summary: execSummary,
          engineering_objectives: objectives,
          discussion,
          conclusion,
        },
      });
      setActiveReport(res.report);
      setSlides(res.slides);
      await onRefreshProject(project.id);
      setMsg(`Generated ${effectiveMode} report snapshot "${res.report.title}".`);
    } catch (e2: any) {
      setErr(e2.message || "Report generation failed.");
    } finally {
      setBusy(false);
    }
  };

  const docFormats = exportFormats.filter((f) => !f.startsWith("ai_") && (effectiveMode === "presentation" || f !== "pptx"));

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold">ZENNO Report & Presentation Studio</h1>
        <p className="text-xs text-slate-500">
          Generate verified reports directly from completed project analyses. Active Edition: <strong>{edition}</strong>.
        </p>
      </div>

      {err && (
        <div className="rounded-xl bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800/60 p-3 text-xs text-red-800 dark:text-red-200">
          {err}
        </div>
      )}
      {msg && (
        <div className="rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800/60 p-3 text-xs text-emerald-900 dark:text-emerald-100">
          {msg}
        </div>
      )}

      {/* Report Builder Form */}
      <form
        onSubmit={handleGenerate}
        className="zenno-card p-5 space-y-4 text-xs"
      >
        <div className="inline-flex flex-wrap gap-1 rounded-xl p-1 bg-slate-100 dark:bg-[#061518] border border-slate-200 dark:border-[#193B40]">
          {allowedModes.map((m) => (
            <button
              key={m.id}
              type="button"
              onClick={() => setMode(m.id)}
              className={`px-3.5 py-1.5 rounded-lg font-semibold transition-all duration-150 cursor-pointer ${
                effectiveMode === m.id
                  ? "bg-[#081F23] text-[#41E6AE] shadow-sm"
                  : "text-slate-600 dark:text-slate-300 hover:text-[#081F23] dark:hover:text-white"
              }`}
            >
              {m.label}
            </button>
          ))}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block font-medium mb-1">Report Title</label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
            />
          </div>
          {effectiveMode === "presentation" && (
            <div>
              <label className="block font-medium mb-1">Presentation Style</label>
              <select
                value={style}
                onChange={(e) => setStyle(e.target.value)}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              >
                {PPTX_STYLES.map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block font-medium mb-1">Executive Summary (optional custom narrative)</label>
            <textarea
              rows={2}
              placeholder="Leave blank to auto-populate from project metadata and computed outcomes..."
              value={execSummary}
              onChange={(e) => setExecSummary(e.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
            />
          </div>
          <div>
            <label className="block font-medium mb-1">Conclusion (optional custom narrative)</label>
            <textarea
              rows={2}
              placeholder="Leave blank to auto-populate from verified findings..."
              value={conclusion}
              onChange={(e) => setConclusion(e.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
            />
          </div>
        </div>

        {effectiveMode === "detailed" && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block font-medium mb-1">Engineering Objectives</label>
              <textarea
                rows={2}
                value={objectives}
                onChange={(e) => setObjectives(e.target.value)}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-medium mb-1">Engineering Discussion</label>
              <textarea
                rows={2}
                value={discussion}
                onChange={(e) => setDiscussion(e.target.value)}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>
          </div>
        )}

        <motion.button
          whileTap={{ scale: 0.98 }}
          type="submit"
          disabled={busy}
          className="inline-flex items-center gap-2 rounded-xl bg-[#087F5B] hover:bg-[#066548] disabled:opacity-50 text-white px-5 py-2.5 font-semibold transition cursor-pointer"
        >
          {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
          {busy ? "Building…" : `Generate ${effectiveMode === "presentation" ? "Presentation Preview" : "Report Preview"}`}
        </motion.button>
      </form>

      {/* Live Preview & Downloads */}
      {activeReport && (
        <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 dark:border-[#193B40] pb-3">
            <div>
              <h2 className="text-sm font-semibold">{activeReport.title}</h2>
              <p className="text-[11px] text-slate-500">
                Mode: {activeReport.mode} · Created {activeReport.created_at.slice(0, 16).replace("T", " ")}
              </p>
            </div>

            <div className="flex flex-wrap gap-2">
              {docFormats.map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  data-export={fmt}
                  onClick={() =>
                    downloadBlob(
                      `/api/projects/${project.id}/reports/${activeReport.id}/download?format=${fmt}`,
                      `zenno-report.${fmt}`
                    )
                  }
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#081F23] hover:bg-[#102D2C] text-[#41E6AE] px-3.5 py-2 text-xs font-semibold uppercase"
                >
                  {fmt === "xlsx" ? (
                    <FileSpreadsheet className="w-3.5 h-3.5" />
                  ) : fmt === "pptx" ? (
                    <Presentation className="w-3.5 h-3.5" />
                  ) : (
                    <Download className="w-3.5 h-3.5" />
                  )}
                  Export {fmt}
                </button>
              ))}
            </div>
          </div>

          {slides ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {slides.map((sl) => (
                <div
                  key={sl.index}
                  className="rounded-xl border border-slate-200 dark:border-[#193B40] overflow-hidden bg-slate-50 dark:bg-[#081F23]"
                >
                  <div className="bg-[#081F23] text-white px-4 py-2.5 flex items-center justify-between text-xs font-semibold">
                    <span>{sl.title}</span>
                    <span className="text-[#41E6AE]">Slide {sl.index}</span>
                  </div>
                  <ul className="p-4 space-y-1.5 text-xs">
                    {(sl.bullets || []).map((b: string, i: number) => (
                      <li key={i} className="flex items-start gap-2">
                        <span className="text-[#087F5B]">•</span>
                        <span>{b}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          ) : (
            <div className="space-y-3 text-xs">
              <div className="rounded-xl bg-slate-50 dark:bg-[#081F23] p-4">
                <div className="font-semibold mb-1 flex items-center gap-1.5">
                  <FileText className="w-3.5 h-3.5 text-[#087F5B]" />
                  Report Preview — Key Computed Findings
                </div>
                <ul className="list-disc pl-5 space-y-1">
                  {(activeReport.snapshot?.key_findings || []).map((f: string, idx: number) => (
                    <li key={idx}>{f}</li>
                  ))}
                </ul>
              </div>
              <p className="text-slate-500">
                Limitations: {(activeReport.snapshot?.limitations || []).join(" ")}
              </p>
            </div>
          )}
        </div>
      )}

      {/* AI-Ready Research Export (ULTRA PRO MAX) */}
      {capabilities.has("ai_research_export") && (
        <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-3 text-xs">
          <div className="flex items-center gap-2 font-semibold text-sm">
            <Bot className="w-4 h-4 text-[#087F5B]" />
            AI-Ready Research Export (Offline Local Pack)
          </div>
          <p className="text-slate-500">
            Select sections to bundle for external research assistants. Authentication tokens and private secrets are never included or auto-transmitted.
          </p>
          <div className="flex flex-wrap gap-3">
            {[
              ["metadata", "Project Metadata"],
              ["inputs", "Inputs & Datasets"],
              ["results", "Calculated Results"],
              ["limitations", "Equations & Limitations"],
            ].map(([k, lbl]) => (
              <label key={k} className="inline-flex items-center gap-1.5 font-medium">
                <input
                  type="checkbox"
                  checked={aiSections.includes(k)}
                  onChange={(e) =>
                    setAiSections((prev) => (e.target.checked ? [...prev, k] : prev.filter((x) => x !== k)))
                  }
                />
                {lbl}
              </label>
            ))}
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() =>
                downloadBlob(`/api/projects/${project.id}/reports/ai-export`, "zenno-ai-research.json", {
                  method: "POST",
                  body: JSON.stringify({ sections: aiSections, format: "json" }),
                })
              }
              className="rounded-xl border border-[#081F23] px-3.5 py-2 font-semibold"
            >
              Download AI JSON
            </button>
            <button
              type="button"
              onClick={() =>
                downloadBlob(`/api/projects/${project.id}/reports/ai-export`, "zenno-ai-research.md", {
                  method: "POST",
                  body: JSON.stringify({ sections: aiSections, format: "markdown" }),
                })
              }
              className="rounded-xl border border-[#087F5B] text-[#087F5B] px-3.5 py-2 font-semibold"
            >
              Download AI Markdown
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
