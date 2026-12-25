import React, { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, BookOpen, Command, Cpu, Database, FileText, FolderKanban, Search, X } from "lucide-react";
import type { AnalysisSummary, DatasetSummary, EditionId, NavSection, Project } from "../types/zenno";

const SEARCHABLE_KNOWLEDGE: Array<{ title: string; subtitle: string; nav: NavSection }> = [
  { title: "Downing & Socie (1982) Rainflow Counting", subtitle: "Evidence DOI 10.1016/0142-1123(82)90018-4 · Cycle aging (D2)", nav: "research" },
  { title: "Rockafellar & Uryasev (2000) CVaR Tail Risk", subtitle: "Evidence DOI 10.21314/JOR.2000.038 · Decision Assurance risk", nav: "research" },
  { title: "Wilson (1927) Binomial Confidence Interval", subtitle: "Evidence DOI 10.1080/01621459.1927.10502953 · Feasibility CI", nav: "research" },
  { title: "Holmberg et al. / PVWatts Solar & Wind Models", subtitle: "NREL/TP-6A20-62641 · Renewable simulation limits", nav: "research" },
  { title: "Academy: AC Sign Convention & SOC Denominator", subtitle: "EQUATIONS.md · +kW discharge, SOH = available / nominal", nav: "simulation" },
  { title: "Academy: Global MILP vs Rolling-Horizon Decomposition", subtitle: "HiGHS MILP <=168 intervals vs 96-step rolling ledger", nav: "optimization" },
  { title: "Academy: Multi-Model Disagreement & Decision Assurance", subtitle: "Recommended / Conditional / Rejected / Insufficient Evidence", nav: "research" },
];

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  navItems: NavSection[];
  projects: Project[];
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  currentEdition: EditionId;
  onNavigate: (nav: NavSection) => void;
  onSelectProject: (id: string) => void;
}

const NAV_COMMANDS: Array<{ nav: NavSection; title: string; subtitle: string }> = [
  { nav: "home", title: "Home · Command Center", subtitle: "Workspace overview, workflow stage, and readiness checks" },
  { nav: "projects", title: "Projects", subtitle: "Create, configure BESS & tariff bounds, or switch active projects" },
  { nav: "data", title: "Data Center", subtitle: "Universal CSV/XLSX/XLS/JSON/PDF upload, missing-value taxonomy & Rows Viewer" },
  { nav: "enterprise", title: "Enterprise & Sites", subtitle: "Multi-site normalized comparisons, recorded replay & Scope 2 carbon" },
  { nav: "simulation", title: "Simulation & Sizing", subtitle: "AC Energy Ledger verification, battery step & analytical sizing" },
  { nav: "optimization", title: "Optimization & Planning Economics", subtitle: "S1/S2/S3 HiGHS MILP Dispatch, Robust S4, Lifecycle DCF & Pareto" },
  { nav: "predictive", title: "Predictive Lab", subtitle: "Causal forecasting, conformal PI, anomaly trust & counterfactuals" },
  { nav: "battery_intelligence", title: "Battery Intelligence", subtitle: "Calendar/cycle aging, AR(1) risk, S3-A MPC & cell health ML" },
  { nav: "digital_twin", title: "Digital Twin / ZENNO World", subtitle: "ECM/EKF/UKF pack twin, 3D spatial builder & AC/DC/OPF power flow" },
  { nav: "reports", title: "Reports Studio & Audit Archive", subtitle: "Verification ledger, PDF, DOCX, XLSX, HTML & 16:9 PPTX Presentation Studio" },
  { nav: "copilot", title: "Copilot / Intelligence", subtitle: "Dataset-grounded Q&A, audited workflows & 8 specialized agents" },
  { nav: "research", title: "Research & Benchmarks", subtitle: "IEEE 33-Bus benchmarks, sequential AC, Future Lab & scientific certification" },
  { nav: "settings", title: "Settings & Governance", subtitle: "Guided/Expert mode, 5-tier editions, theme, motion & RBAC access" },
];

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  open,
  onClose,
  navItems,
  projects,
  datasets,
  analyses,
  onNavigate,
  onSelectProject,
}) => {
  const [query, setQuery] = useState("");
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (open) {
      setQuery("");
      setTimeout(() => inputRef.current?.focus(), 20);
    }
  }, [open]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const isInput = target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        if (open) onClose();
        else {
          // Trigger handled cleanly by parent hotkey listener; close when open
        }
      } else if (e.key === "Escape" && open) {
        onClose();
      } else if (isInput) {
        return;
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    const allowedNav = new Set(navItems);
    const items: Array<{ id: string; group: string; title: string; subtitle: string; icon: React.ComponentType<{ className?: string }>; action: () => void }> = [];

    for (const c of NAV_COMMANDS) {
      if (!allowedNav.has(c.nav)) continue;
      if (!q || c.title.toLowerCase().includes(q) || c.subtitle.toLowerCase().includes(q)) {
        items.push({
          id: `nav-${c.nav}`,
          group: "Workspaces & Models",
          title: c.title,
          subtitle: c.subtitle,
          icon: Cpu,
          action: () => {
            onNavigate(c.nav);
            onClose();
          },
        });
      }
    }

    for (const p of projects) {
      if (!q || p.name.toLowerCase().includes(q) || (p.site_name || "").toLowerCase().includes(q)) {
        items.push({
          id: `proj-${p.id}`,
          group: "Projects",
          title: p.name,
          subtitle: `${p.site_name || "Site"} · ${p.edition}`,
          icon: FolderKanban,
          action: () => {
            onSelectProject(p.id);
            onClose();
          },
        });
      }
    }

    for (const d of datasets.slice(0, 8)) {
      if (!q || d.name.toLowerCase().includes(q) || d.dataset_kind.toLowerCase().includes(q)) {
        items.push({
          id: `ds-${d.id}`,
          group: "Datasets",
          title: d.name,
          subtitle: `${d.dataset_kind} · ${d.row_count} rows · ${d.provenance}`,
          icon: Database,
          action: () => {
            onNavigate("data");
            onClose();
          },
        });
      }
    }

    for (const a of analyses.slice(0, 8)) {
      if (!q || a.title.toLowerCase().includes(q) || a.analysis_type.toLowerCase().includes(q)) {
        items.push({
          id: `an-${a.id}`,
          group: "Completed Analyses",
          title: a.title,
          subtitle: `${a.analysis_type} · ${a.status}`,
          icon: FileText,
          action: () => {
            onNavigate("reports");
            onClose();
          },
        });
      }
    }

    for (const k of SEARCHABLE_KNOWLEDGE) {
      if (!q || k.title.toLowerCase().includes(q) || k.subtitle.toLowerCase().includes(q)) {
        items.push({
          id: `know-${k.title.slice(0, 14)}`,
          group: "Evidence & Academy",
          title: k.title,
          subtitle: k.subtitle,
          icon: BookOpen,
          action: () => {
            onNavigate(k.nav);
            onClose();
          },
        });
      }
    }

    return items.slice(0, 16);
  }, [query, navItems, projects, datasets, analyses, onNavigate, onSelectProject, onClose]);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 flex items-start justify-center pt-[12vh] px-4 bg-[#10171C]/60 backdrop-blur-sm"
          onClick={onClose}
        >
          <motion.div
            initial={{ opacity: 0, y: -12, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -8, scale: 0.98 }}
            transition={{ duration: 0.16 }}
            onClick={(e) => e.stopPropagation()}
            className="w-full max-w-xl rounded-2xl border border-[#DCE2E7] dark:border-[#304047] bg-white dark:bg-[#182329] shadow-2xl overflow-hidden"
          >
            <div className="flex items-center gap-3 px-4 py-3 border-b border-[#DCE2E7] dark:border-[#304047]">
              <Search className="w-4 h-4 text-[#047857] dark:text-[#10B981]" />
              <input
                ref={inputRef}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Jump to workspace, model, project, dataset, or report..."
                className="flex-1 bg-transparent text-sm text-[#151D24] dark:text-[#E8EDF0] placeholder:text-[#64748B] focus:outline-none"
              />
              <kbd className="hidden sm:inline-flex items-center gap-1 text-[10px] font-mono px-1.5 py-0.5 rounded border border-[#DCE2E7] dark:border-[#304047] text-[#64748B]">
                ESC
              </kbd>
              <button type="button" onClick={onClose} className="p-1 text-[#64748B] hover:text-[#151D24] dark:hover:text-white cursor-pointer" aria-label="Close command palette">
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="max-h-[55vh] overflow-y-auto p-2 space-y-1">
              {results.length === 0 ? (
                <div className="py-8 text-center text-xs text-[#64748B]">No matching workspaces, datasets, or projects.</div>
              ) : (
                results.map((item) => {
                  const Icon = item.icon;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={item.action}
                      className="w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-xl text-left hover:bg-[#F5F6F8] dark:hover:bg-[#10171C] transition cursor-pointer group"
                    >
                      <div className="flex items-center gap-3 min-w-0">
                        <div className="p-1.5 rounded-lg bg-[#10B981]/10 text-[#047857] dark:text-[#10B981]">
                          <Icon className="w-4 h-4" />
                        </div>
                        <div className="min-w-0">
                          <div className="text-xs font-semibold text-[#151D24] dark:text-[#E8EDF0] truncate">{item.title}</div>
                          <div className="text-[11px] text-[#64748B] dark:text-slate-400 truncate">
                            {item.group} · {item.subtitle}
                          </div>
                        </div>
                      </div>
                      <ArrowRight className="w-3.5 h-3.5 text-[#64748B] opacity-0 group-hover:opacity-100 transition shrink-0" />
                    </button>
                  );
                })
              )}
            </div>

            <div className="px-4 py-2 border-t border-[#DCE2E7] dark:border-[#304047] flex items-center justify-between text-[10px] text-[#64748B] font-mono">
              <span className="inline-flex items-center gap-1">
                <Command className="w-3 h-3" /> Ctrl+K Quick Launcher
              </span>
              <span>Deterministic local search</span>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
