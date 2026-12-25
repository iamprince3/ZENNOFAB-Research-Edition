import React from "react";
import { Activity, ChevronDown, ChevronUp, Terminal } from "lucide-react";
import { useWorkspaceStore } from "../store/workspaceStore";

export const BottomWorkspaceDock: React.FC = () => {
  const { dockOpen, setDockOpen, events, solverStatus, activeTool } = useWorkspaceStore();

  return (
    <div className="border-t border-[#DCE2E7] dark:border-[#304047] bg-white dark:bg-[#182329] text-xs select-none">
      <div className="px-4 py-1.5 flex items-center justify-between">
        <button
          type="button"
          onClick={() => setDockOpen(!dockOpen)}
          className="inline-flex items-center gap-2 text-[11px] font-semibold text-[#151D24] dark:text-[#E8EDF0] hover:text-[#047857] dark:hover:text-[#10B981] cursor-pointer"
        >
          <Terminal className="w-3.5 h-3.5 text-[#047857] dark:text-[#10B981]" />
          <span>Engineering Diagnostics &amp; Events ({events.length})</span>
          {dockOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronUp className="w-3.5 h-3.5" />}
        </button>

        <div className="flex items-center gap-4 text-[11px] font-mono text-[#64748B] dark:text-slate-400">
          <span>Tool: {activeTool}</span>
          <span className="inline-flex items-center gap-1.5 text-[#047857] dark:text-[#10B981]">
            <Activity className="w-3 h-3" /> {solverStatus}
          </span>
        </div>
      </div>

      {dockOpen && (
        <div className="max-h-36 overflow-y-auto px-4 pb-3 pt-1 border-t border-[#DCE2E7]/70 dark:border-[#304047]/70 space-y-1 font-mono text-[11px]">
          {events.map((ev) => (
            <div key={ev.id} className="flex items-center gap-3 text-[#64748B] dark:text-slate-300">
              <span className="text-[10px] opacity-70 shrink-0">{ev.time}</span>
              <span
                className={`px-1.5 py-0.2 rounded text-[10px] shrink-0 ${
                  ev.level === "error"
                    ? "bg-red-500/15 text-red-600 dark:text-red-400"
                    : ev.level === "warn"
                      ? "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                      : "bg-emerald-500/12 text-[#047857] dark:text-[#10B981]"
                }`}
              >
                {ev.source}
              </span>
              <span className="truncate">{ev.message}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
