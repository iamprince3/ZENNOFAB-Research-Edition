import React, { useState } from "react";
import { Activity, BookOpen, Compass } from "lucide-react";
import type { AnalysisSummary, DatasetSummary, GlossaryEntry, NavSection, Project } from "../types/zenno";
import { ApplicabilityBadge } from "../components/CompletenessPanels";
import { ModelAssumptionsBar } from "../components/ModelAssumptionsBar";
import { ModelStudioPanel } from "../components/ModelStudioPanel";
import { EnergyPlanningWorkspace } from "./EnergyPlanningWorkspace";
import { SimulationWorkspace } from "./SimulationWorkspace";

interface SimulationHubProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  glossary: Record<string, GlossaryEntry>;
  capabilities: Set<string>;
  dark: boolean;
  onNavigate?: (section: NavSection) => void;
  onAnalysisCreated: (analysis?: AnalysisSummary) => Promise<void>;
}

export const SimulationHubWorkspace: React.FC<SimulationHubProps> = ({
  project,
  datasets,
  analyses,
  glossary,
  capabilities,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const [tab, setTab] = useState<"ledger" | "sizing" | "model_studio">("ledger");

  return (
    <div className="space-y-4">
      <ModelAssumptionsBar
        modelTitle="Deterministic AC Energy Ledger & Analytical Battery Sizing"
        formulaSummary="load_served + charge_ac + export = solar_used + discharge_ac + import (zero unallocated balance)"
        dataScope={project ? `Project: ${project.name} · ${datasets.length} dataset(s)` : "Select project"}
        limitations={[
          "Uses constant interval-average AC power per timestep; sub-interval transients are out of scope.",
          "Zero synthetic fill: missing intervals remain explicit until validated.",
        ]}
        expertDetails={[
          "SOC denominator = available capacity (nominal_kwh * SOH); SOH = available / nominal.",
          "Sign convention: +kW battery power discharges to AC bus; -kW charges from AC bus.",
        ]}
      />

      <ApplicabilityBadge project={project} datasets={datasets} modelId="ac_simulation" />

      <div className="inline-flex flex-wrap rounded-xl bg-[#EEF2F1] dark:bg-[#19272C] p-1 border border-[#DCE3E0] dark:border-[#22343A]">
        <button
          type="button"
          onClick={() => setTab("ledger")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "ledger"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <Activity className="w-3.5 h-3.5" />
          AC Ledger Simulation
        </button>
        <button
          type="button"
          onClick={() => setTab("sizing")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "sizing"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <Compass className="w-3.5 h-3.5" />
          Analytical Battery Sizing
        </button>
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

      {tab === "ledger" ? (
        <SimulationWorkspace
          project={project}
          datasets={datasets}
          analyses={analyses}
          glossary={glossary}
          dark={dark}
          onNavigate={onNavigate}
          onAnalysisCreated={onAnalysisCreated}
        />
      ) : tab === "sizing" ? (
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
      ) : (
        <ModelStudioPanel />
      )}
    </div>
  );
};
