import React, { useState } from "react";
import { BarChart3, Bug, FileText } from "lucide-react";
import type { AnalysisSummary, EditionId, NavSection, Project, ReportSummary } from "../types/zenno";
import { TimelineAndDebuggerPanel } from "../components/CompletenessPanels";
import { ReportsStudioWorkspace } from "./ReportsStudioWorkspace";
import { ResultsCenterWorkspace } from "./ResultsCenterWorkspace";

interface ReportsCenterProps {
  project: Project | null;
  analyses: AnalysisSummary[];
  reports: ReportSummary[];
  edition: EditionId;
  capabilities: Set<string>;
  exportFormats: string[];
  onRefreshProject: (id: string) => Promise<void>;
  onNavigate?: (section: NavSection) => void;
}

export const ReportsCenterWorkspace: React.FC<ReportsCenterProps> = ({
  project,
  analyses,
  reports,
  edition,
  capabilities,
  exportFormats,
  onRefreshProject,
  onNavigate,
}) => {
  const [tab, setTab] = useState<"studio" | "ledger" | "timeline">("studio");

  return (
    <div className="space-y-4">
      <div className="inline-flex rounded-xl bg-[#EEF2F1] dark:bg-[#19272C] p-1 border border-[#DCE3E0] dark:border-[#22343A]">
        <button
          type="button"
          onClick={() => setTab("studio")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "studio"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <FileText className="w-3.5 h-3.5" />
          Deliverables &amp; Presentation Studio
        </button>
        <button
          type="button"
          onClick={() => setTab("ledger")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "ledger"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <BarChart3 className="w-3.5 h-3.5" />
          Verification Archive ({analyses.length})
        </button>
        <button
          type="button"
          onClick={() => setTab("timeline")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "timeline"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <Bug className="w-3.5 h-3.5" />
          Timeline &amp; Math Debugger
        </button>
      </div>

      {tab === "studio" ? (
        <ReportsStudioWorkspace
          project={project}
          reports={reports}
          edition={edition}
          capabilities={capabilities}
          exportFormats={exportFormats}
          onRefreshProject={onRefreshProject}
        />
      ) : tab === "ledger" ? (
        <ResultsCenterWorkspace project={project} analyses={analyses} onNavigate={onNavigate} />
      ) : (
        <TimelineAndDebuggerPanel project={project} analyses={analyses} onRefreshProject={onRefreshProject} />
      )}
    </div>
  );
};
