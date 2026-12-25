import { create } from "zustand";
import { api } from "../api/client";
import type { NavSection } from "../types/zenno";

export type ExperienceMode = "guided" | "expert";
export type WorkspaceTool = "select" | "move" | "rotate" | "connect" | "measure";
export type GraphicsQuality = "LOW" | "MEDIUM" | "HIGH";

export interface WorkspaceEvent {
  id: string;
  time: string;
  level: "info" | "warn" | "error";
  source: string;
  message: string;
}

interface WorkspaceStoreState {
  mode: ExperienceMode;
  inspectorOpen: boolean;
  copilotOpen: boolean;
  dockOpen: boolean;
  focusMode: boolean;
  commandPaletteOpen: boolean;
  activeTool: WorkspaceTool;
  graphicsQuality: GraphicsQuality;
  selectedObjectId: string | null;
  selectedObjectLabel: string | null;
  selectedObjectMeta: Record<string, any> | null;
  solverStatus: string;
  soundEffectsEnabled: boolean;
  events: WorkspaceEvent[];
  setMode: (mode: ExperienceMode) => void;
  setInspectorOpen: (open: boolean) => void;
  setCopilotOpen: (open: boolean) => void;
  setDockOpen: (open: boolean) => void;
  setFocusMode: (focus: boolean) => void;
  setCommandPaletteOpen: (open: boolean) => void;
  setActiveTool: (tool: WorkspaceTool) => void;
  setGraphicsQuality: (q: GraphicsQuality) => void;
  setSelectedObject: (id: string | null, label?: string | null, meta?: Record<string, any> | null) => void;
  setSolverStatus: (status: string) => void;
  setSoundEffectsEnabled: (enabled: boolean) => void;
  pushEvent: (source: string, message: string, level?: "info" | "warn" | "error") => void;
  hydratePrefs: () => Promise<void>;
  persistPrefs: (patch: Record<string, any>) => void;
}

export const useWorkspaceStore = create<WorkspaceStoreState>((set, get) => ({
  mode: "guided",
  inspectorOpen: true,
  copilotOpen: false,
  dockOpen: false,
  focusMode: false,
  commandPaletteOpen: false,
  activeTool: "select",
  graphicsQuality: "MEDIUM",
  selectedObjectId: null,
  selectedObjectLabel: null,
  selectedObjectMeta: null,
  solverStatus: "Ready (Local CPU)",
  soundEffectsEnabled: false,
  events: [
    {
      id: "init-1",
      time: new Date().toLocaleTimeString(),
      level: "info",
      source: "ZENNOFAB Core",
      message: "Engineering intelligence workspace initialized cleanly on offline local runtime.",
    },
  ],

  setMode: (mode) => {
    set({ mode });
    get().persistPrefs({ mode });
  },
  setInspectorOpen: (inspectorOpen) => {
    set({ inspectorOpen });
    get().persistPrefs({ inspector_open: inspectorOpen });
  },
  setCopilotOpen: (copilotOpen) => set({ copilotOpen }),
  setDockOpen: (dockOpen) => {
    set({ dockOpen });
    get().persistPrefs({ dock_open: dockOpen });
  },
  setFocusMode: (focusMode) => {
    set({ focusMode, inspectorOpen: focusMode ? false : true, dockOpen: focusMode ? false : get().dockOpen });
  },
  setCommandPaletteOpen: (commandPaletteOpen) => set({ commandPaletteOpen }),
  setActiveTool: (activeTool) => set({ activeTool }),
  setGraphicsQuality: (graphicsQuality) => {
    set({ graphicsQuality });
    get().persistPrefs({ graphics_quality: graphicsQuality });
  },
  setSelectedObject: (selectedObjectId, selectedObjectLabel = null, selectedObjectMeta = null) =>
    set({ selectedObjectId, selectedObjectLabel, selectedObjectMeta }),
  setSolverStatus: (solverStatus) => set({ solverStatus }),
  setSoundEffectsEnabled: (soundEffectsEnabled) => {
    set({ soundEffectsEnabled });
    get().persistPrefs({ sound_fx: soundEffectsEnabled });
  },
  pushEvent: (source, message, level = "info") =>
    set((s) => ({
      events: [
        { id: `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`, time: new Date().toLocaleTimeString(), level, source, message },
        ...s.events.slice(0, 29),
      ],
    })),

  hydratePrefs: async () => {
    try {
      const res = await api.getWorkspacePrefs();
      const prefs = res.prefs || {};
      set({
        mode: prefs.mode === "expert" ? "expert" : "guided",
        inspectorOpen: prefs.inspector_open !== false,
        dockOpen: Boolean(prefs.dock_open),
        graphicsQuality:
          prefs.graphics_quality === "LOW" || prefs.graphics_quality === "HIGH" ? prefs.graphics_quality : "MEDIUM",
        soundEffectsEnabled: Boolean(prefs.sound_fx),
      });
    } catch {
      // Safe fallback to defaults when session isn't initialized yet
    }
  },

  persistPrefs: (patch) => {
    void api.patchWorkspacePrefs(patch).catch(() => {});
  },
}));

export function recommendNextEngineeringStep(params: {
  hasProject: boolean;
  batteryConfigured?: boolean;
  datasetCount: number;
  analysesCount: number;
  validAnalysesCount?: number;
  reportsCount: number;
  edition: string;
}): { label: string; detail: string; nav: NavSection } {
  if (!params.hasProject) {
    return { label: "Create Project", detail: "Start by naming an energy site and objective.", nav: "projects" };
  }
  if (params.datasetCount === 0) {
    return { label: "Import Site or Cell Data", detail: "Upload CSV/XLSX metering or select a benchmark.", nav: "data" };
  }
  if (params.batteryConfigured === false && params.analysesCount === 0) {
    return {
      label: "Configure Battery Parameters",
      detail: "Battery disabled or capacity missing; set kWh/kW specs or run a battery-free baseline in Simulation.",
      nav: "data",
    };
  }
  const validCount = params.validAnalysesCount ?? params.analysesCount;
  if (validCount === 0) {
    return {
      label: params.edition === "BASIC" || params.edition === "PRO" ? "Run Validated Simulation" : "Run Predictive or Simulation Study",
      detail: "No valid completed analysis exists yet. Compute an authoritative ledger before generating reports.",
      nav: "simulation",
    };
  }
  if (params.reportsCount === 0) {
    return { label: "Build Deliverable Report", detail: "Freeze verified PDF/XLSX/PPTX deliverable from completed runs.", nav: "reports" };
  }
  return { label: "Review Outputs & Audit Trail", detail: "Inspect ledger residuals, model cards, and dataset provenance.", nav: "reports" };
}
