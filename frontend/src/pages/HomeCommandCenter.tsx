import React from "react";
import { motion } from "framer-motion";
import { ArrowRight, BarChart3, CheckCircle2, Database, FileText, FolderPlus, Layers, ShieldCheck, Sparkles } from "lucide-react";
import type {
  AnalysisSummary,
  DatasetSummary,
  EditionId,
  EditionSpec,
  EditionsPayload,
  NavSection,
  Project,
  ReportSummary,
} from "../types/zenno";

interface HomeProps {
  editions: EditionsPayload;
  currentEdition: EditionId;
  projects: Project[];
  activeProject: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  reports: ReportSummary[];
  onSelectProject: (id: string) => void;
  onNavigate: (nav: NavSection) => void;
  onQuickCreateProject: () => void;
}

export const HomeCommandCenter: React.FC<HomeProps> = ({
  editions,
  currentEdition,
  projects,
  activeProject,
  datasets,
  analyses,
  reports,
  onSelectProject,
  onNavigate,
  onQuickCreateProject,
}) => {
  const spec: EditionSpec = editions.editions[currentEdition];

  return (
    <div className="space-y-6">
      {/* Top Soft-Day Minimalist Hero Header */}
      <div className="rounded-3xl bg-white dark:bg-[#131E22] border border-[#DCE3E0] dark:border-[#22343A] p-6 sm:p-8 shadow-[0_8px_30px_-14px_rgba(13,27,26,0.08)] relative overflow-hidden">
        <div className="pointer-events-none absolute -top-24 -right-24 w-72 h-72 rounded-full bg-emerald-500/8 blur-3xl" />
        <div className="relative z-10 flex flex-wrap items-start justify-between gap-5">
          <div className="max-w-2xl">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200/70 dark:border-emerald-800/50 text-[11px] font-semibold uppercase tracking-wider text-[#0B6E52] dark:text-[#34D399] mb-3">
              <Sparkles className="w-3.5 h-3.5" />
              ZENNOFAB Command Center · {spec.id}
            </div>
            <h1 className="text-2xl sm:text-3xl font-display font-semibold tracking-tight text-[#0D1B1A] dark:text-[#ECF2F0]">
              {activeProject ? activeProject.name : "Welcome to ZENNOFAB Engineering Workstation"}
            </h1>
            <p className="mt-2 text-sm text-[#556965] dark:text-[#8FA39E] leading-relaxed">
              {activeProject
                ? activeProject.objective || "Configure battery bounds, bind validated telemetry datasets, and compute verifiable AC ledger, MILP optimization, and predictive engineering insights."
                : "Create an engineering project or open a saved workspace. Every project starts cleanly empty — ZENNOFAB never fabricates or substitutes synthetic profiles silently."}
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <button
              type="button"
              onClick={onQuickCreateProject}
              className="zenno-btn-primary px-4 py-2.5 text-xs"
            >
              <FolderPlus className="w-4 h-4" />
              New Project
            </button>
            {activeProject ? (
              <button
                type="button"
                onClick={() => onNavigate("data")}
                className="zenno-btn-secondary px-4 py-2.5 text-xs"
              >
                Open Data Center
                <ArrowRight className="w-4 h-4" />
              </button>
            ) : (
              projects.length > 0 && (
                <button
                  type="button"
                  onClick={() => onNavigate("projects")}
                  className="zenno-btn-secondary px-4 py-2.5 text-xs"
                >
                  Browse Projects
                  <ArrowRight className="w-4 h-4" />
                </button>
              )
            )}
          </div>
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="zenno-card p-4">
          <div className="flex items-center justify-between text-xs text-[#556965] dark:text-[#8FA39E]">
            <span>Isolated Projects</span>
            <Layers className="w-4 h-4 text-[#0B6E52] dark:text-[#34D399]" />
          </div>
          <div className="mt-2 text-2xl font-display font-semibold tabular-nums">{projects.length}</div>
          <div className="mt-1 text-[11px] text-[#556965] dark:text-[#8FA39E]">User-scoped workspace</div>
        </div>

        <div className="zenno-card p-4">
          <div className="flex items-center justify-between text-xs text-[#556965] dark:text-[#8FA39E]">
            <span>Registered Datasets</span>
            <Database className="w-4 h-4 text-[#0B6E52] dark:text-[#34D399]" />
          </div>
          <div className="mt-2 text-2xl font-display font-semibold tabular-nums">{activeProject ? datasets.length : "—"}</div>
          <div className="mt-1 text-[11px] text-[#556965] dark:text-[#8FA39E]">{activeProject ? "SHA-256 immutable" : "Select a project"}</div>
        </div>

        <div className="zenno-card p-4">
          <div className="flex items-center justify-between text-xs text-[#556965] dark:text-[#8FA39E]">
            <span>Verified Analyses</span>
            <BarChart3 className="w-4 h-4 text-[#0B6E52] dark:text-[#34D399]" />
          </div>
          <div className="mt-2 text-2xl font-display font-semibold tabular-nums">{activeProject ? analyses.length : "—"}</div>
          <div className="mt-1 text-[11px] text-[#556965] dark:text-[#8FA39E]">Deterministic SQLite log</div>
        </div>

        <div className="zenno-card p-4">
          <div className="flex items-center justify-between text-xs text-[#556965] dark:text-[#8FA39E]">
            <span>Deliverable Reports</span>
            <FileText className="w-4 h-4 text-[#0B6E52] dark:text-[#34D399]" />
          </div>
          <div className="mt-2 text-2xl font-display font-semibold tabular-nums">{activeProject ? reports.length : "—"}</div>
          <div className="mt-1 text-[11px] text-[#556965] dark:text-[#8FA39E]">Tier: {currentEdition}</div>
        </div>
      </div>

      {/* Engineering Workflow Progress Bar */}
      {activeProject && (
        <motion.div
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.18 }}
          data-testid="onboarding-checklist"
          className="zenno-card p-4 flex flex-col gap-3 text-xs"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[#0B6E52] dark:text-[#34D399]">
              Section 09 · 8-Step Engineering Workflow Guide
            </span>
            {(() => {
              const batOk = Boolean(activeProject?.battery_config?.enabled && Number(activeProject.battery_config.nominal_energy_kwh) > 0);
              const validCount = analyses.filter((a) => a.feasible !== false).length;
              const targetNav: NavSection =
                datasets.length === 0 ? "data" : !batOk && analyses.length === 0 ? "data" : validCount === 0 ? "simulation" : "reports";
              const targetLabel =
                datasets.length === 0
                  ? "Next: Import Site Data"
                  : !batOk && analyses.length === 0
                    ? "Next: Configure Battery Specs"
                    : validCount === 0
                      ? "Next: Run Validated Simulation"
                      : reports.length === 0
                        ? "Next: Build Deliverable Report"
                        : "Open Reports & Audit Trail";
              return (
                <button
                  type="button"
                  onClick={() => onNavigate(targetNav)}
                  className="inline-flex items-center gap-1.5 text-[#0B6E52] dark:text-[#34D399] font-semibold hover:underline cursor-pointer"
                >
                  <span>{targetLabel}</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              );
            })()}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {[
              { label: "1. Project", done: true, nav: "projects" as NavSection },
              { label: "2. Import Data", done: datasets.length > 0, nav: "data" as NavSection },
              { label: "3. Validate Quality", done: datasets.some((d) => d.row_count > 0), nav: "data" as NavSection },
              { label: "4. Configure BESS", done: Boolean(activeProject?.battery_config?.enabled && Number(activeProject.battery_config.nominal_energy_kwh) > 0), nav: "data" as NavSection },
              { label: "5. Simulate AC", done: analyses.some((a) => a.analysis_type.includes("simulation") && a.feasible !== false), nav: "simulation" as NavSection },
              { label: "6. Optimize MILP", done: analyses.some((a) => a.analysis_type.includes("dispatch") || a.analysis_type.includes("plan")), nav: (spec.nav_sections.includes("optimization") ? "optimization" : "simulation") as NavSection },
              { label: "7. Decision Assurance", done: analyses.some((a) => a.analysis_type.includes("assurance")), nav: (spec.nav_sections.includes("research") ? "research" : "reports") as NavSection },
              { label: "8. Export Report", done: reports.length > 0, nav: "reports" as NavSection },
            ].map((step) => (
              <button
                key={step.label}
                type="button"
                onClick={() => onNavigate(step.nav)}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full font-medium cursor-pointer transition ${
                  step.done
                    ? "bg-emerald-500/12 text-[#0B6E52] dark:text-[#34D399]"
                    : "bg-[#EEF2F1] dark:bg-[#19272C] text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
                }`}
              >
                <CheckCircle2 className={`w-3.5 h-3.5 ${step.done ? "text-[#0B6E52] dark:text-[#34D399]" : "opacity-40"}`} />
                {step.label}
              </button>
            ))}
          </div>
        </motion.div>
      )}

      {/* Main Two-Column Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-7 space-y-5">
          {/* Recent Projects */}
          <section className="zenno-card p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-sm font-semibold">Recent Projects</h2>
              <button
                type="button"
                onClick={() => onNavigate("projects")}
                className="text-xs font-semibold text-[#0B6E52] dark:text-[#34D399] hover:underline cursor-pointer"
              >
                Manage All
              </button>
            </div>
            {projects.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#DCE3E0] dark:border-[#22343A] p-6 text-center text-xs text-[#556965]">
                No saved projects yet. Click <strong>New Project</strong> above to start a verified engineering workflow.
              </div>
            ) : (
              <div className="space-y-2">
                {projects.slice(0, 5).map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => onSelectProject(p.id)}
                    className={`w-full flex items-center justify-between p-3 rounded-xl border text-left transition cursor-pointer ${
                      activeProject?.id === p.id
                        ? "border-[#0B6E52] bg-emerald-50/60 dark:bg-emerald-950/30"
                        : "border-[#DCE3E0] dark:border-[#22343A] hover:border-[#0B6E52]"
                    }`}
                  >
                    <div>
                      <div className="text-sm font-semibold">{p.name}</div>
                      <div className="text-[11px] text-[#556965] dark:text-[#8FA39E]">
                        {p.site_name || "Site configured"} · {p.location || "Region set"} · {p.dataset_count ?? 0} datasets · {p.analysis_count ?? 0} runs
                      </div>
                    </div>
                    <span className="text-[10px] font-mono font-semibold px-2 py-1 rounded-md bg-[#EEF2F1] dark:bg-[#19272C] text-[#0B6E52] dark:text-[#34D399]">
                      {p.edition}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </section>

          {/* Saved Analyses & Reports in Active Project */}
          {activeProject && (
            <section className="zenno-card p-5">
              <div className="flex items-center justify-between mb-3">
                <h2 className="text-sm font-semibold">Saved Analyses &amp; Deliverables</h2>
                <button
                  type="button"
                  onClick={() => onNavigate("reports")}
                  className="text-xs font-semibold text-[#0B6E52] dark:text-[#34D399] hover:underline cursor-pointer"
                >
                  Open Reports Studio
                </button>
              </div>
              {analyses.length === 0 && reports.length === 0 ? (
                <p className="text-xs text-[#556965] dark:text-[#8FA39E]">
                  No runs recorded yet in <strong>{activeProject.name}</strong>. Visit <strong>Data Center</strong> to bind your telemetry.
                </p>
              ) : (
                <div className="space-y-2 text-xs">
                  {analyses.slice(0, 4).map((a) => (
                    <div
                      key={a.id}
                      className="flex items-center justify-between px-3 py-2 rounded-lg bg-[#F6F8F7] dark:bg-[#0B1214] border border-[#DCE3E0] dark:border-[#22343A]"
                    >
                      <div className="min-w-0 truncate">
                        <span className="font-semibold">{a.title}</span>
                        <span className="ml-2 text-[#556965]">({a.analysis_type})</span>
                      </div>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-semibold shrink-0 ${
                          a.feasible ? "bg-emerald-500/15 text-[#0B6E52] dark:text-[#34D399]" : "bg-amber-500/15 text-amber-700"
                        }`}
                      >
                        {a.status}
                      </span>
                    </div>
                  ))}
                  {reports.slice(0, 2).map((r) => (
                    <div
                      key={r.id}
                      className="flex items-center justify-between px-3 py-2 rounded-lg bg-[#F6F8F7] dark:bg-[#0B1214] border border-[#DCE3E0] dark:border-[#22343A]"
                    >
                      <span className="font-medium">Report: {r.title}</span>
                      <span className="text-[10px] font-mono uppercase text-[#0B6E52] dark:text-[#34D399] font-semibold">{r.mode}</span>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}
        </div>

        {/* 5-Tier Edition Capability Summary */}
        <div className="lg:col-span-5">
          <section className="zenno-card p-5 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-[#0B6E52] dark:text-[#34D399]" />
                <h2 className="text-sm font-semibold">Edition Tier: {spec.label} ({spec.id})</h2>
              </div>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#EEF2F1] dark:bg-[#19272C] text-[#556965]">
                {spec.nav_sections.length} Modules
              </span>
            </div>
            <p className="text-xs text-[#556965] dark:text-[#8FA39E] leading-relaxed">{spec.focus}</p>

            <div>
              <div className="text-[11px] font-semibold uppercase tracking-wider text-[#556965] mb-1.5">
                Active Engineering Models
              </div>
              <ul className="space-y-1 text-xs">
                {spec.models.map((m) => (
                  <li key={m} className="flex items-center gap-2">
                    <span className="w-1.5 h-1.5 rounded-full bg-[#0B6E52] dark:bg-[#34D399] shrink-0" />
                    <span>{m}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div>
              <div className="text-[11px] font-semibold uppercase tracking-wider text-[#556965] mb-1.5">
                Export Formats Included
              </div>
              <div className="flex flex-wrap gap-1.5">
                {spec.export_formats.map((f) => (
                  <span
                    key={f}
                    className="px-2 py-0.5 rounded-md bg-emerald-50 dark:bg-[#0B1214] border border-emerald-200/80 dark:border-[#22343A] text-[11px] font-mono uppercase text-[#0B6E52] dark:text-[#34D399]"
                  >
                    {f}
                  </span>
                ))}
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
};
