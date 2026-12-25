import React, { useState } from "react";
import { BatteryCharging, Box } from "lucide-react";
import type { AnalysisSummary, DatasetSummary, EditionId, GlossaryEntry, NavSection, Project } from "../types/zenno";
import { ModelAssumptionsBar } from "../components/ModelAssumptionsBar";
import { DigitalTwinWorkspace } from "./DigitalTwinWorkspace";
import { SpatialWorldWorkspace } from "./SpatialWorldWorkspace";

interface DigitalTwinHubProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  glossary: Record<string, GlossaryEntry>;
  capabilities: Set<string>;
  currentEdition: EditionId;
  dark: boolean;
  onNavigate: (section: NavSection) => void;
  onAnalysisCreated: () => Promise<void>;
}

export const DigitalTwinHubWorkspace: React.FC<DigitalTwinHubProps> = ({
  project,
  datasets,
  analyses,
  glossary,
  capabilities,
  currentEdition,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const [tab, setTab] = useState<"pack" | "world">("pack");

  return (
    <div className="space-y-4">
      <ModelAssumptionsBar
        modelTitle="Electro-Thermal Pack Digital Twin & 3D Spatial Smart Grid"
        formulaSummary="ECM ZOH ODE (Rint/1RC/2RC) + Causal EKF/UKF SOC; Balanced AC Newton-Raphson Power Flow (V_pu, delta)"
        dataScope={project ? `${project.name} · ${datasets.length} dataset(s) · ${currentEdition}` : "No active project"}
        limitations={[
          "Pack twin remains simulation-verified until measured dynamic V-I-T telemetry is bound.",
          "Spatial AC power flow uses balanced single-phase per-unit network abstraction.",
        ]}
        expertDetails={[
          "3D mesh coordinates are decoupled from electrical impedance ratings (r_pu, x_pu, z_pct).",
        ]}
      />

      <div className="inline-flex rounded-xl bg-[#EEF2F1] dark:bg-[#19272C] p-1 border border-[#DCE3E0] dark:border-[#22343A]">
        <button
          type="button"
          onClick={() => setTab("pack")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "pack"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <BatteryCharging className="w-3.5 h-3.5" />
          Battery Pack ECM &amp; EKF/UKF Twin
        </button>
        <button
          type="button"
          onClick={() => setTab("world")}
          className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
            tab === "world"
              ? "bg-white dark:bg-[#131E22] text-[#0B6E52] dark:text-[#34D399] shadow-xs"
              : "text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
          }`}
        >
          <Box className="w-3.5 h-3.5" />
          ZENNO World 3D &amp; Power Flow
        </button>
      </div>

      {tab === "pack" ? (
        <DigitalTwinWorkspace
          project={project}
          datasets={datasets}
          analyses={analyses}
          glossary={glossary}
          capabilities={capabilities}
          dark={dark}
          onNavigate={onNavigate}
          onAnalysisCreated={onAnalysisCreated}
        />
      ) : (
        <SpatialWorldWorkspace
          project={project}
          datasets={datasets}
          analyses={analyses}
          capabilities={capabilities}
          currentEdition={currentEdition}
          dark={dark}
          onNavigate={onNavigate}
          onAnalysisCreated={onAnalysisCreated}
        />
      )}
    </div>
  );
};
