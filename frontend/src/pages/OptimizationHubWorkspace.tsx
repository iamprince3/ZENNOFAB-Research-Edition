import React, { useState } from "react";
import { BookOpen, Compass, ShieldCheck, SlidersHorizontal } from "lucide-react";
import type { AnalysisSummary, DatasetSummary, GlossaryEntry, NavSection, Project } from "../types/zenno";
import { ApplicabilityBadge } from "../components/CompletenessPanels";
import { DecisionAssurancePanel } from "../components/DecisionAssurancePanel";
import { ModelAssumptionsBar } from "../components/ModelAssumptionsBar";
import { ModelStudioPanel } from "../components/ModelStudioPanel";
import { EnergyPlanningWorkspace } from "./EnergyPlanningWorkspace";
import { OptimizationWorkspace } from "./OptimizationWorkspace";

interface OptimizationHubProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  glossary: Record<string, GlossaryEntry>;
  capabilities: Set<string>;
  dark: boolean;
  onNavigate?: (section: NavSection) => void;
  onAnalysisCreated: (analysis?: AnalysisSummary) => Promise<void>;
}

export const OptimizationHubWorkspace: React.FC<OptimizationHubProps> = ({
  project,
  datasets,
  analyses,
  glossary,
  capabilities,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const [tab, setTab] = useState<"dispatch" | "planning" | "assurance" | "model_studio">("dispatch");
  const canAssurance = capabilities.has("uncertainty_lab");

  return (
    <div className="space-y-4">
      <ModelAssumptionsBar
        modelTitle="HiGHS MILP Dispatch (S1–S4), Decision Assurance & Lifecycle Economics"
        formulaSummary="min sum(c_imp*imp - c_exp*exp + deg_wear) + c_dem*peak_kw s.t. SOC_t = SOC_{t-1} + (eta_c*chg - dis/eta_d)*dt"
        dataScope={project ? `Project: ${project.name} · Dispatch >168 steps uses 96-step rolling horizon` : "No active project"}
        limitations={[
          "Monolithic global MILP covers <=168 intervals; longer multi-month/annual runs use rolling-horizon SOC-continuous decomposition.",
          "Financial savings require matched start and terminal SOC boundary parity.",
        ]}
        expertDetails={[
          "Linear wear proxy uses replacement_inr_per_kwh / 2 * throughput; Wilson CI & CVaR unlock in ULTRA+.",
        ]}
      />

      <ApplicabilityBadge project={project} datasets={datasets} modelId="economic_dispatch" />

      <div className="inline-flex flex-wrap rounded-xl bg-[#EEF2F1] dark:bg-[#19272C] p-1 border border-[#DCE3E0] dark:border-[#22343A]">
        <button
          type="button"
          onClick={() => setTab("dispatch")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "dispatch"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <SlidersHorizontal className="w-3.5 h-3.5" />
          Economic Dispatch &amp; Aging
        </button>
        <button
          type="button"
          onClick={() => setTab("planning")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "planning"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <Compass className="w-3.5 h-3.5" />
          Lifecycle Economics, Pareto &amp; Tornado
        </button>
        {canAssurance && (
          <button
            type="button"
            onClick={() => setTab("assurance")}
            className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
              tab === "assurance"
                ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
                : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
            }`}
          >
            <ShieldCheck className="w-3.5 h-3.5" />
            Decision Assurance &amp; CVaR
          </button>
        )}
        <button
          type="button"
          onClick={() => setTab("model_studio")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "model_studio"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <BookOpen className="w-3.5 h-3.5" />
          Model Studio (KaTeX)
        </button>
      </div>

      {tab === "dispatch" ? (
        <OptimizationWorkspace
          project={project}
          datasets={datasets}
          analyses={analyses}
          glossary={glossary}
          dark={dark}
          onNavigate={onNavigate}
          onAnalysisCreated={onAnalysisCreated}
        />
      ) : tab === "planning" ? (
        <EnergyPlanningWorkspace
          project={project}
          datasets={datasets}
          analyses={analyses}
          glossary={glossary}
          capabilities={capabilities}
          dark={dark}
          onNavigate={onNavigate}
          onAnalysisCreated={async () => {
            await onAnalysisCreated();
          }}
        />
      ) : tab === "assurance" && canAssurance ? (
        <DecisionAssurancePanel
          project={project}
          datasets={datasets}
          capabilities={capabilities}
          onAnalysisCreated={async () => {
            await onAnalysisCreated();
          }}
        />
      ) : (
        <ModelStudioPanel />
      )}
    </div>
  );
};
