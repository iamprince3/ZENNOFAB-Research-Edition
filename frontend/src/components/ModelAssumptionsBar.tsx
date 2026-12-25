import React, { useState } from "react";
import { ChevronDown, ChevronUp, FileCheck2, Info, ShieldAlert } from "lucide-react";
import { useWorkspaceStore } from "../store/workspaceStore";

export interface ModelAssumptionsBarProps {
  modelTitle: string;
  formulaSummary: string;
  dataScope: string;
  signConvention?: string;
  limitations: string[];
  expertDetails?: string[];
}

/**
 * Standardized engineering disclosure strip shown across analytical workspaces.
 * Guided mode keeps it scannable; Expert mode reveals equations, denominators, and limits.
 */
export const ModelAssumptionsBar: React.FC<ModelAssumptionsBarProps> = ({
  modelTitle,
  formulaSummary,
  dataScope,
  signConvention = "AC Convention: +kW battery discharge, -kW charge; SOC on available capacity (kWh); SOH = available / nominal.",
  limitations,
  expertDetails = [],
}) => {
  const { mode } = useWorkspaceStore();
  const [expanded, setExpanded] = useState(false);
  const showDetails = mode === "expert" || expanded;

  return (
    <div className="rounded-2xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F8FAF9] dark:bg-[#131E22] px-4 py-3 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200/70 dark:border-emerald-800/50 text-[#0B6E52] dark:text-[#34D399] font-semibold">
            <FileCheck2 className="w-3.5 h-3.5" />
            {modelTitle}
          </span>
          <span className="text-[#556965] dark:text-[#8FA39E] truncate">{dataScope}</span>
        </div>
        <button
          type="button"
          onClick={() => setExpanded((prev) => !prev)}
          className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#0B6E52] dark:text-[#34D399] hover:underline cursor-pointer"
        >
          <Info className="w-3.5 h-3.5" />
          {showDetails ? "Hide Formula & Limits" : "Model Formula & Limits"}
          {showDetails ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
        </button>
      </div>

      {showDetails && (
        <div className="mt-3 pt-3 border-t border-[#DCE3E0] dark:border-[#22343A] grid grid-cols-1 lg:grid-cols-2 gap-3 text-[11px]">
          <div className="space-y-1.5">
            <div className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0]">Governing Model &amp; Conventions</div>
            <div className="font-mono bg-white dark:bg-[#0B1214] border border-[#DCE3E0] dark:border-[#22343A] rounded-lg px-2.5 py-1.5 text-[#0D1B1A] dark:text-[#ECF2F0]">
              {formulaSummary}
            </div>
            <div className="text-[#556965] dark:text-[#8FA39E]">{signConvention}</div>
            {expertDetails.map((d, idx) => (
              <div key={idx} className="text-[#556965] dark:text-[#8FA39E] font-mono text-[10.5px]">
                • {d}
              </div>
            ))}
          </div>
          <div className="space-y-1.5">
            <div className="font-semibold text-amber-800 dark:text-amber-300 flex items-center gap-1">
              <ShieldAlert className="w-3.5 h-3.5" />
              Model Assumptions &amp; Scope Boundaries
            </div>
            <ul className="space-y-1 text-[#556965] dark:text-[#8FA39E] list-disc pl-4">
              {limitations.map((lim, idx) => (
                <li key={idx}>{lim}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
};
