import React, { useState } from "react";
import { BookOpen, FlaskConical, ShieldCheck, Sparkles } from "lucide-react";
import type { AnalysisSummary, DatasetSummary, NavSection, Project } from "../types/zenno";
import { DecisionAssurancePanel } from "../components/DecisionAssurancePanel";
import { EvidenceAndAcademyPanel } from "../components/CompletenessPanels";
import { ModelAssumptionsBar } from "../components/ModelAssumptionsBar";
import { ModelStudioPanel } from "../components/ModelStudioPanel";
import { FutureLabWorkspace } from "./FutureLabWorkspace";
import { ResearchBenchmarksWorkspace } from "./ResearchBenchmarksWorkspace";

interface ResearchHubProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  capabilities: Set<string>;
  dark: boolean;
  onNavigate: (section: NavSection) => void;
  onAnalysisCreated: () => Promise<void>;
}

export const ResearchHubWorkspace: React.FC<ResearchHubProps> = ({
  project,
  datasets,
  analyses,
  capabilities,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const [tab, setTab] = useState<"benchmarks" | "assurance_exp" | "future" | "model_studio" | "evidence">("benchmarks");

  return (
    <div className="space-y-4">
      <ModelAssumptionsBar
        modelTitle="V10 Research Lab · Controlled 4-Arm Experiments, Benchmarks & Future Lab"
        formulaSummary="4-Arm Paired Evaluation (A/B/C/D) + Analytical Fixtures A-I + PyPSA/PyBaMM/MATPOWER/SAM/QuESt Comparators"
        dataScope={project ? `${project.name} · Explicit opt-in required for synthetic benchmark profiles` : "No active project"}
        limitations={[
          "Synthetic benchmarks and disturbance injections evaluate methodology sensitivity and are explicitly isolated from field telemetry.",
          "Cross-layer Future Lab runs are sequential engineering advisories, not closed-loop SCADA.",
        ]}
      />

      <div className="inline-flex flex-wrap rounded-xl bg-[#EEF2F1] dark:bg-[#19272C] p-1 border border-[#DCE3E0] dark:border-[#22343A]">
        <button
          type="button"
          onClick={() => setTab("benchmarks")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "benchmarks"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <FlaskConical className="w-3.5 h-3.5" />
          IEEE Benchmarks &amp; Sequential AC
        </button>
        <button
          type="button"
          onClick={() => setTab("assurance_exp")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "assurance_exp"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <ShieldCheck className="w-3.5 h-3.5" />
          4-Arm Experiment &amp; V10 Fixtures
        </button>
        <button
          type="button"
          onClick={() => setTab("future")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "future"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <Sparkles className="w-3.5 h-3.5" />
          Unified Future Lab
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
        <button
          type="button"
          onClick={() => setTab("evidence")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "evidence"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <BookOpen className="w-3.5 h-3.5" />
          Evidence, Academy &amp; Review
        </button>
      </div>

      {tab === "benchmarks" ? (
        <ResearchBenchmarksWorkspace
          project={project}
          datasets={datasets}
          analyses={analyses}
          capabilities={capabilities}
          dark={dark}
          onNavigate={onNavigate}
          onAnalysisCreated={onAnalysisCreated}
        />
      ) : tab === "assurance_exp" ? (
        <DecisionAssurancePanel
          project={project}
          datasets={datasets}
          capabilities={capabilities}
          onAnalysisCreated={onAnalysisCreated}
        />
      ) : tab === "future" ? (
        <FutureLabWorkspace
          project={project}
          datasets={datasets}
          analyses={analyses}
          capabilities={capabilities}
          dark={dark}
          onNavigate={onNavigate}
          onAnalysisCreated={onAnalysisCreated}
        />
      ) : tab === "model_studio" ? (
        <ModelStudioPanel />
      ) : (
        <EvidenceAndAcademyPanel project={project} analyses={analyses} onNavigate={onNavigate} />
      )}
    </div>
  );
};
