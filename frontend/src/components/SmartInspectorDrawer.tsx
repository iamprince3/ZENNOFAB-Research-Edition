import React from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronRight,
  Compass,
  Cpu,
  GraduationCap,
  PanelRightClose,
  Sliders,
} from "lucide-react";
import { recommendNextEngineeringStep, useWorkspaceStore } from "../store/workspaceStore";
import type { AnalysisSummary, DatasetSummary, EditionId, NavSection, Project, ReportSummary } from "../types/zenno";

interface SmartInspectorDrawerProps {
  activeNav: NavSection;
  activeProject: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  reports: ReportSummary[];
  currentEdition: EditionId;
  onNavigate: (nav: NavSection) => void;
}

const WORKSPACE_MODELS: Record<NavSection, { model: string; inputs: string; boundary: string }> = {
  home: {
    model: "ZENNOFAB System Overview",
    inputs: "Active project specification, registered datasets, saved verification records",
    boundary: "Displays persisted SQLite workspace state only; zero hidden synthetic data.",
  },
  projects: {
    model: "SQLite Project & BESS Registry",
    inputs: "Name, site metadata, BatterySpec (kWh, kW, eta, SOH), GridLimits, TariffConfig",
    boundary: "Strict user_id row isolation; new projects start cleanly empty.",
  },
  data: {
    model: "Universal File Importer + SHA-256 Quality Ledger",
    inputs: "CSV, XLSX, BIFF8 XLS, TSV, TXT, JSON, PDF, UConn .csv.gz, V-I-T telemetry",
    boundary: "Formula prefixes neutralized; 4-state zero/missing/imputed taxonomy preserved.",
  },
  enterprise: {
    model: "Multi-Site Portfolio & Recorded Telemetry Replay",
    inputs: "Explicit dataset_id per site, period-hours denominator, Scope 2 emission factor",
    boundary: "Offline historical replay only; site comparisons warn on period mismatch.",
  },
  simulation: {
    model: "AC Energy Ledger & Analytical BESS Sizing",
    inputs: "site_energy profile + BatterySpec + GridLimits",
    boundary: "Constant interval-average AC power (+discharge / -charge); 0-tolerance balance.",
  },
  optimization: {
    model: "HiGHS MILP Dispatch (S1–S4), Pareto & Lifecycle Economics",
    inputs: "site_energy + INR/multi-currency tariff + CAPEX/replacement proxy",
    boundary: "Matched terminal SOC required; >168 steps uses disclosed rolling horizon.",
  },
  predictive: {
    model: "Causal Walk-Forward Forecasting, Conformal PI & Trust Engine",
    inputs: "Chronological site channels (>=12 pts, >=5s sub-minute resolution preserved)",
    boundary: "Strict causal splits with zero future leakage; statistical trust tiers.",
  },
  battery_intelligence: {
    model: "Calendar/Cycle Aging, AR(1) Risk, S3-A MPC & Cell Health ML",
    inputs: "Dispatch profiles + UConn/TUM/CityU cycle sequences + Q10 thermal parameters",
    boundary: "Cell capacity Ah ML kept strictly separate from pack kWh operational SOH.",
  },
  digital_twin: {
    model: "Rint/1RC/2RC ECM + Causal EKF/UKF + ZENNO World 3D & AC/DC Power Flow",
    inputs: "V-I-T telemetry, Spatial nodes/lines, transformers (z_pct/tap), weather",
    boundary: "Simulation-verified unless measured dynamic V-I-T telemetry is bound.",
  },
  reports: {
    model: "Verification Archive & Multi-Format Deliverable Studio",
    inputs: "Frozen SQLite snapshot of completed runs across 9 verifier checks",
    boundary: "Reports synthesize persisted verified runs cleanly across 8 formats.",
  },
  copilot: {
    model: "Dataset-Grounded Engineering Copilot & Audited Agent Workflows",
    inputs: "Engineering objective, project datasets, verified DAG steps",
    boundary: "Read/simulate-only deterministic contracts with mandatory user approval.",
  },
  research: {
    model: "IEEE / 33-Bus Benchmarks, Sequential AC & Future Lab",
    inputs: "Canonical test feeders, parameter sweeps, explicit synthetic opt-in",
    boundary: "Cross-checked against SciPy solver; sequential AC steps use real imported rows.",
  },
  settings: {
    model: "ZENNOFAB Preferences, 4-Tier Edition Matrix & RBAC Governance",
    inputs: "Guided/Expert default, Day/Dark/System theme, reduced motion, audio, edition, user role",
    boundary: "Persisted across sessions with role write-protection enforced server-side.",
  },
};

export const SmartInspectorDrawer: React.FC<SmartInspectorDrawerProps> = ({
  activeNav,
  activeProject,
  datasets,
  analyses,
  reports,
  currentEdition,
  onNavigate,
}) => {
  const {
    mode,
    setMode,
    inspectorOpen,
    setInspectorOpen,
    selectedObjectLabel,
    selectedObjectMeta,
    solverStatus,
  } = useWorkspaceStore();

  if (!inspectorOpen) return null;

  const meta = WORKSPACE_MODELS[activeNav];
  const batteryConfigured = Boolean(
    activeProject?.battery_config && activeProject.battery_config.enabled && activeProject.battery_config.nominal_energy_kwh > 0
  );
  const validAnalysesCount = analyses.filter((a) => a.feasible !== false).length;
  const nextStep = recommendNextEngineeringStep({
    hasProject: Boolean(activeProject),
    batteryConfigured,
    datasetCount: datasets.length,
    analysesCount: analyses.length,
    validAnalysesCount,
    reportsCount: reports.length,
    edition: currentEdition,
  });

  const validationChecks = [
    {
      label: "Active Project Context",
      ok: Boolean(activeProject),
      detail: activeProject ? activeProject.name : "Select or create a project",
    },
    {
      label: "Battery Spec & SOH Denominator",
      ok: Boolean(activeProject?.battery_config && activeProject.battery_config.enabled && activeProject.battery_config.nominal_energy_kwh > 0),
      detail:
        activeProject?.battery_config && activeProject.battery_config.enabled
          ? `${activeProject.battery_config.nominal_energy_kwh} kWh · SOH ${(activeProject.battery_config.soh * 100).toFixed(0)}%`
          : "Battery disabled or pending config",
    },
    {
      label: "Registered Telemetry",
      ok: datasets.length > 0,
      detail: datasets.length > 0 ? `${datasets.length} canonical dataset(s)` : "Import CSV/XLSX in Data Center",
    },
  ];

  return (
    <aside
      aria-label="Smart Engineering Inspector"
      className="hidden xl:flex flex-col w-80 shrink-0 border-l border-[#DCE3E0] dark:border-[#22343A] bg-white dark:bg-[#131E22] h-[calc(100vh-3.5rem)] sticky top-14 overflow-y-auto"
    >
      <div className="px-4 py-3 border-b border-[#DCE3E0] dark:border-[#22343A] flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Cpu className="w-4 h-4 text-[#0B6E52] dark:text-[#10B981]" />
          <span className="text-xs font-display font-semibold uppercase tracking-wider text-[#0D1B1A] dark:text-[#ECF2F0]">
            Smart Inspector
          </span>
        </div>
        <button
          type="button"
          onClick={() => setInspectorOpen(false)}
          className="p-1 rounded-lg text-[#556965] hover:bg-[#EEF2F1] dark:hover:bg-[#19272C] cursor-pointer"
          aria-label="Collapse Smart Inspector"
          title="Collapse Inspector"
        >
          <PanelRightClose className="w-4 h-4" />
        </button>
      </div>

      <div className="p-4 space-y-4 text-xs">
        {/* Guided vs Expert Toggle */}
        <div className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] p-2.5 bg-[#F6F8F7] dark:bg-[#0B1214]">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-[#556965] mb-2">
            Complexity Mode
          </div>
          <div className="grid grid-cols-2 gap-1.5">
            <button
              type="button"
              onClick={() => setMode("guided")}
              className={`flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-[11px] font-semibold transition cursor-pointer ${
                mode === "guided"
                  ? "bg-[#0B6E52] text-white shadow-sm"
                  : "text-[#556965] hover:text-[#0D1B1A] dark:hover:text-white"
              }`}
            >
              <GraduationCap className="w-3.5 h-3.5" /> Guided
            </button>
            <button
              type="button"
              onClick={() => setMode("expert")}
              className={`flex items-center justify-center gap-1.5 py-1.5 rounded-lg text-[11px] font-semibold transition cursor-pointer ${
                mode === "expert"
                  ? "bg-[#0D1B1A] dark:bg-[#10B981] text-white dark:text-[#0B1214] shadow-sm"
                  : "text-[#556965] hover:text-[#0D1B1A] dark:hover:text-white"
              }`}
            >
              <Sliders className="w-3.5 h-3.5" /> Expert
            </button>
          </div>
        </div>

        {/* Deterministic Next Step */}
        <div className="rounded-xl border border-emerald-200 dark:border-[#10B981]/30 bg-emerald-50/70 dark:bg-[#10B981]/10 p-3.5">
          <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-[#0B6E52] dark:text-[#34D399]">
            <Compass className="w-3.5 h-3.5" /> Recommended Next Step
          </div>
          <div className="mt-1 font-display font-semibold text-sm text-[#0D1B1A] dark:text-[#ECF2F0]">
            {nextStep.label}
          </div>
          <p className="mt-1 text-[11px] text-[#556965] dark:text-[#8FA39E] leading-relaxed">{nextStep.detail}</p>
          <button
            type="button"
            onClick={() => onNavigate(nextStep.nav)}
            className="mt-2.5 zenno-btn-primary px-3 py-1.5 text-[11px]"
          >
            {nextStep.nav === "reports" ? "Open Reports Studio" : nextStep.label}
            <ArrowRight className="w-3 h-3" />
          </button>
        </div>

        {/* Active Mathematical Model */}
        <div className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] p-3.5 space-y-2 bg-[#F8FAF9] dark:bg-[#19272C]/50">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-[#556965]">Active Model Card</div>
          <div className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0]">{selectedObjectLabel || meta.model}</div>
          <div className="text-[11px] text-[#556965] dark:text-[#8FA39E]">
            <span className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0]">Inputs:</span> {meta.inputs}
          </div>
          <div className="text-[11px] text-[#556965] dark:text-[#8FA39E]">
            <span className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0]">Boundary:</span> {meta.boundary}
          </div>
          {selectedObjectMeta && mode === "expert" && (
            <div className="pt-2 border-t border-[#DCE3E0] dark:border-[#22343A] font-mono text-[10px] space-y-1">
              {Object.entries(selectedObjectMeta)
                .slice(0, 6)
                .map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-2">
                    <span className="text-[#556965] truncate">{k}</span>
                    <span className="text-[#0D1B1A] dark:text-[#ECF2F0]">{String(v)}</span>
                  </div>
                ))}
            </div>
          )}
        </div>

        {/* Pre-flight Validation */}
        <div className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] p-3.5 space-y-2.5">
          <div className="text-[10px] font-semibold uppercase tracking-wider text-[#556965]">Readiness Checks</div>
          {validationChecks.map((chk) => (
            <div key={chk.label} className="flex items-start gap-2">
              {chk.ok ? (
                <CheckCircle2 className="w-3.5 h-3.5 text-[#10B981] shrink-0 mt-0.5" />
              ) : (
                <AlertTriangle className="w-3.5 h-3.5 text-[#D97706] shrink-0 mt-0.5" />
              )}
              <div className="min-w-0">
                <div className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0]">{chk.label}</div>
                <div className="text-[11px] text-[#556965] dark:text-[#8FA39E] truncate">{chk.detail}</div>
              </div>
            </div>
          ))}
        </div>

        {/* Solver Status */}
        <div className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] px-3 py-2.5 flex items-center justify-between">
          <span className="text-[11px] text-[#556965]">Compute State</span>
          <span className="font-mono text-[11px] text-[#0B6E52] dark:text-[#34D399] inline-flex items-center gap-1">
            <ChevronRight className="w-3 h-3" /> {solverStatus}
          </span>
        </div>
      </div>
    </aside>
  );
};
