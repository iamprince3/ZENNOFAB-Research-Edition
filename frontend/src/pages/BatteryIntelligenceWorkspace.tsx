import React from "react";
import { ArrowRight, BatteryCharging, Lock } from "lucide-react";
import type { AnalysisSummary, DatasetSummary, GlossaryEntry, NavSection, Project } from "../types/zenno";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { ModelAssumptionsBar } from "../components/ModelAssumptionsBar";
import { IntelligenceWorkspace } from "./IntelligenceWorkspace";

interface BatteryIntelligenceProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  glossary: Record<string, GlossaryEntry>;
  capabilities: Set<string>;
  dark: boolean;
  onNavigate?: (section: NavSection) => void;
  onAnalysisCreated: (analysis?: AnalysisSummary) => Promise<void>;
}

export const BatteryIntelligenceWorkspace: React.FC<BatteryIntelligenceProps> = ({
  project,
  datasets,
  analyses,
  glossary,
  capabilities,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const hasUncertaintyOrMpc = capabilities.has("adaptive_dispatch") || capabilities.has("uncertainty_lab");

  return (
    <div className="space-y-4">
      <ModelAssumptionsBar
        modelTitle="Battery Intelligence · Degradation, Risk Frontiers & Cell Health ML"
        formulaSummary="Calendar(t, T) + Cycle(EFC, DOD) aging; AR(1) Monte Carlo; Causal MPC (S3-A); Cell Ah Regression (Ridge/RF/GBR)"
        dataScope={project ? `${project.name} · ${datasets.length} dataset(s)` : "No active project"}
        limitations={[
          "Cell-level capacity Ah ML (UConn/TUM/CityU checkups) is strictly decoupled from pack-level kWh SOH dispatch aging.",
          "Calendar & cycle Q10 aging projections use empirical proxy coefficients, not electrochemical SEI/plating warranty guarantees.",
        ]}
        expertDetails={[
          "PRO unlocks site degradation curve inside Optimization; ULTRA PRO unlocks AR(1) Uncertainty, MPC, S4 Robust & Cell ML.",
        ]}
      />

      {!hasUncertaintyOrMpc ? (
        <div className="space-y-4">
          <div className="zenno-card p-6 space-y-3">
            <div className="flex items-center gap-2 text-sm font-semibold text-[#0B6E52] dark:text-[#34D399]">
              <BatteryCharging className="w-4 h-4" />
              PRO Edition · Pack Degradation Foundation Active
            </div>
            <p className="text-xs text-[#556965] dark:text-[#8FA39E] leading-relaxed">
              Calendar &amp; Cycle Aging projections are active in the <strong>Optimization</strong> workspace. Switch to <strong>ULTRA PRO</strong> for AR(1) Monte Carlo Stress, Causal Receding-Horizon MPC, Minimax/CVaR S4 &amp; Cell Capacity SOH/RUL ML.
            </p>
            <div className="flex flex-wrap gap-2 pt-1">
              {onNavigate && (
                <button
                  type="button"
                  onClick={() => onNavigate("optimization")}
                  className="zenno-btn-primary px-3.5 py-2 text-xs"
                >
                  Open Aging &amp; Dispatch Lab
                  <ArrowRight className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>

          <EmptyStateCard
            icon={Lock}
            title="Full Stochastic Risk & Cell Health ML unlocks in ULTRA PRO / ULTRA PRO MAX"
            description="Your current PRO edition keeps navigation focused cleanly on dispatch economics, Copilot, and calendar/cycle aging."
            actionLabel="Switch Edition in Settings"
            onAction={onNavigate ? () => onNavigate("settings") : undefined}
          />
        </div>
      ) : (
        <IntelligenceWorkspace
          project={project}
          datasets={datasets}
          analyses={analyses}
          glossary={glossary}
          capabilities={capabilities}
          dark={dark}
          onNavigate={onNavigate}
          onAnalysisCreated={onAnalysisCreated}
        />
      )}
    </div>
  );
};
