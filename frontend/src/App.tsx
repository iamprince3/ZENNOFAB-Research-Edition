import React, { Component, Suspense, lazy, useCallback, useEffect, useMemo, useState } from "react";
import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import { api, setAuthToken } from "./api/client";
import { UI_VERSION_SHORT } from "./version";
import { CinematicIntro } from "./components/CinematicIntro";
import { CommandPalette } from "./components/CommandPalette";
import { Layout } from "./components/Layout";
import { LoginScreen } from "./components/LoginScreen";
import ZennofabLogo from "./components/ZennofabLogo";
import { useWorkspaceStore } from "./store/workspaceStore";
import type {
  AnalysisSummary,
  AuthCapabilities,
  AuthSession,
  DatasetSummary,
  EditionId,
  EditionsPayload,
  GlossaryEntry,
  NavSection,
  Project,
  ReportSummary,
} from "./types/zenno";

const HomeCommandCenter = lazy(() =>
  import("./pages/HomeCommandCenter").then((m) => ({ default: m.HomeCommandCenter }))
);
const ProjectsWorkspace = lazy(() =>
  import("./pages/ProjectsWorkspace").then((m) => ({ default: m.ProjectsWorkspace }))
);
const DataCenterWorkspace = lazy(() =>
  import("./pages/DataCenterWorkspace").then((m) => ({ default: m.DataCenterWorkspace }))
);
const EnterpriseHubWorkspace = lazy(() =>
  import("./pages/EnterpriseHubWorkspace").then((m) => ({ default: m.EnterpriseHubWorkspace }))
);
const SimulationHubWorkspace = lazy(() =>
  import("./pages/SimulationHubWorkspace").then((m) => ({ default: m.SimulationHubWorkspace }))
);
const OptimizationHubWorkspace = lazy(() =>
  import("./pages/OptimizationHubWorkspace").then((m) => ({ default: m.OptimizationHubWorkspace }))
);
const PredictiveWorkspace = lazy(() =>
  import("./pages/PredictiveWorkspace").then((m) => ({ default: m.PredictiveWorkspace }))
);
const BatteryIntelligenceWorkspace = lazy(() =>
  import("./pages/BatteryIntelligenceWorkspace").then((m) => ({ default: m.BatteryIntelligenceWorkspace }))
);
const DigitalTwinHubWorkspace = lazy(() =>
  import("./pages/DigitalTwinHubWorkspace").then((m) => ({ default: m.DigitalTwinHubWorkspace }))
);
const ReportsCenterWorkspace = lazy(() =>
  import("./pages/ReportsCenterWorkspace").then((m) => ({ default: m.ReportsCenterWorkspace }))
);
const NexusAgentsWorkspace = lazy(() =>
  import("./pages/NexusAgentsWorkspace").then((m) => ({ default: m.NexusAgentsWorkspace }))
);
const ResearchHubWorkspace = lazy(() =>
  import("./pages/ResearchHubWorkspace").then((m) => ({ default: m.ResearchHubWorkspace }))
);
const SettingsWorkspace = lazy(() =>
  import("./pages/SettingsWorkspace").then((m) => ({ default: m.SettingsWorkspace }))
);

const INTRO_SEEN_KEY = "zennofab_intro_seen_v1";
const THEME_MODE_KEY = "zennofab_theme_mode";
const SOUND_MUTED_KEY = "zenno_sound_muted";
const SOUND_VOL_KEY = "zenno_sound_volume";
const REDUCED_MOTION_KEY = "zenno_reduced_motion";

export type ThemeMode = "day" | "dark" | "system";

function readThemePref(): ThemeMode {
  try {
    const raw = localStorage.getItem(THEME_MODE_KEY);
    if (raw === "dark" || raw === "system" || raw === "day") return raw;
  } catch {}
  return "day";
}

class WorkspaceErrorBoundary extends Component<
  { children: React.ReactNode; onResetHome: () => void },
  { hasError: boolean; message: string }
> {
  constructor(props: { children: React.ReactNode; onResetHome: () => void }) {
    super(props);
    this.state = { hasError: false, message: "" };
  }
  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error?.message || "Unexpected rendering error in workspace module." };
  }
  render() {
    if (this.state.hasError) {
      return (
        <div className="zenno-card p-6 border-red-200 dark:border-red-900/50 space-y-3 text-xs">
          <div className="font-semibold text-sm text-red-700 dark:text-red-300">Workspace Recovery Notice</div>
          <p className="text-[#556965] dark:text-[#8FA39E]">
            An unexpected display fault occurred: <code>{this.state.message}</code>. Saved project and dataset records remain intact.
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => this.setState({ hasError: false, message: "" })}
              className="zenno-btn-primary px-3 py-1.5"
            >
              Retry Workspace
            </button>
            <button
              type="button"
              onClick={() => {
                this.setState({ hasError: false, message: "" });
                this.props.onResetHome();
              }}
              className="zenno-btn-secondary px-3 py-1.5"
            >
              Return to Command Center
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

function readBoolPref(key: string, fallback: boolean): boolean {
  try {
    const raw = localStorage.getItem(key);
    if (raw === null) return fallback;
    return raw === "1" || raw === "true";
  } catch {
    return fallback;
  }
}

function readNumPref(key: string, fallback: number): number {
  try {
    const raw = localStorage.getItem(key);
    if (raw === null) return fallback;
    const v = Number(raw);
    return Number.isFinite(v) ? Math.max(0, Math.min(1, v)) : fallback;
  } catch {
    return fallback;
  }
}

export function App() {
  const [loading, setLoading] = useState(true);
  const [authCaps, setAuthCaps] = useState<AuthCapabilities | null>(null);
  const [session, setSession] = useState<AuthSession | null>(null);
  const [editions, setEditions] = useState<EditionsPayload | null>(null);
  const [glossary, setGlossary] = useState<Record<string, GlossaryEntry>>({});

  const [showIntro, setShowIntro] = useState<boolean>(() => !readBoolPref(INTRO_SEEN_KEY, false));
  const [muted, setMuted] = useState<boolean>(() => readBoolPref(SOUND_MUTED_KEY, false));
  const [volume, setVolume] = useState<number>(() => readNumPref(SOUND_VOL_KEY, 0.7));
  const [reducedMotion, setReducedMotion] = useState<boolean>(() => readBoolPref(REDUCED_MOTION_KEY, false));

  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProject, setActiveProject] = useState<Project | null>(null);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [analyses, setAnalyses] = useState<AnalysisSummary[]>([]);
  const [reports, setReports] = useState<ReportSummary[]>([]);

  const [currentEdition, setCurrentEdition] = useState<EditionId>("BASIC");
  const [activeNav, setActiveNav] = useState<NavSection>("home");
  // Light / Day is primary theme; supports Day, Dark, and System
  const [themeMode, setThemeMode] = useState<ThemeMode>(readThemePref);
  const [systemDark, setSystemDark] = useState<boolean>(() =>
    typeof window !== "undefined" && window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)").matches : false
  );
  const dark = themeMode === "dark" || (themeMode === "system" && systemDark);
  const [saveState, setSaveState] = useState("Saved");
  const { commandPaletteOpen, setCommandPaletteOpen, hydratePrefs } = useWorkspaceStore();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCommandPaletteOpen(!commandPaletteOpen);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [commandPaletteOpen, setCommandPaletteOpen]);

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const listener = (ev: MediaQueryListEvent) => setSystemDark(ev.matches);
    setSystemDark(mq.matches);
    mq.addEventListener("change", listener);
    return () => mq.removeEventListener("change", listener);
  }, []);

  useEffect(() => {
    document.body.classList.toggle("theme-dark", dark);
    document.body.classList.toggle("dark", dark);
    document.documentElement.setAttribute("data-theme", dark ? "dark" : "light");
    try {
      localStorage.setItem(THEME_MODE_KEY, themeMode);
    } catch {}
  }, [dark, themeMode]);

  const handleToggleDark = useCallback(() => {
    setThemeMode((prev) => (prev === "day" ? "dark" : prev === "dark" ? "system" : "day"));
  }, []);

  const handleToggleMute = useCallback(() => {
    setMuted((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(SOUND_MUTED_KEY, next ? "1" : "0");
      } catch {}
      return next;
    });
  }, []);

  const handleVolumeChange = useCallback((val: number) => {
    const clamped = Math.max(0, Math.min(1, val));
    setVolume(clamped);
    try {
      localStorage.setItem(SOUND_VOL_KEY, String(clamped));
    } catch {}
  }, []);

  const handleToggleReducedMotion = useCallback(() => {
    setReducedMotion((prev) => {
      const next = !prev;
      try {
        localStorage.setItem(REDUCED_MOTION_KEY, next ? "1" : "0");
      } catch {}
      return next;
    });
  }, []);

  const handleCompleteIntro = useCallback(() => {
    try {
      localStorage.setItem(INTRO_SEEN_KEY, "1");
    } catch {}
    setShowIntro(false);
  }, []);

  const loadBootstrap = useCallback(async () => {
    try {
      const [statusRes, edRes, glRes] = await Promise.all([api.authStatus(), api.editions(), api.glossary()]);
      setAuthCaps(statusRes.capabilities);
      setSession(statusRes.session);
      setEditions(edRes);
      setGlossary(glRes.parameters);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadBootstrap();
  }, [loadBootstrap]);

  const refreshProjectDetail = useCallback(async (projectId: string) => {
    const detail = await api.getProject(projectId);
    setActiveProject(detail.project);
    setProjects((prev) => prev.map((p) => (p.id === projectId ? { ...p, ...detail.project } : p)));
    setDatasets(detail.datasets);
    setAnalyses(detail.analyses);
    setReports(detail.reports);
    setCurrentEdition(detail.project.edition);
    setSaveState("Saved");
  }, []);

  const refreshProjects = useCallback(
    async (selectId?: string) => {
      const res = await api.listProjects();
      setProjects(res.projects);
      const targetId =
        selectId ||
        (activeProject && res.projects.some((p) => p.id === activeProject.id) ? activeProject.id : res.projects[0]?.id);
      if (targetId) {
        await refreshProjectDetail(targetId);
      } else {
        setActiveProject(null);
        setDatasets([]);
        setAnalyses([]);
        setReports([]);
      }
    },
    [activeProject, refreshProjectDetail]
  );

  useEffect(() => {
    if (session) {
      refreshProjects();
      void hydratePrefs();
    }
  }, [session?.user_id, hydratePrefs]);

  // Edition-gated navigation safeguard
  useEffect(() => {
    if (!editions) return;
    const allowedNav = editions.editions[currentEdition]?.nav_sections || [];
    if (!allowedNav.includes(activeNav)) {
      setActiveNav("home");
    }
  }, [currentEdition, activeNav, editions]);

  const handleEditionChange = async (ed: EditionId) => {
    setCurrentEdition(ed);
    if (editions && !editions.editions[ed].nav_sections.includes(activeNav)) {
      setActiveNav("home");
    }
    if (activeProject) {
      setSaveState("Saving…");
      try {
        await api.updateProject(activeProject.id, { edition: ed });
        await refreshProjectDetail(activeProject.id);
      } catch {
        setSaveState("Error");
      }
    }
  };

  const handleLogout = async () => {
    await api.logout().catch(() => {});
    setAuthToken(null);
    setSession(null);
    setProjects([]);
    setActiveProject(null);
    setActiveNav("home");
  };

  const capabilitySet = useMemo(() => {
    if (!editions || !editions.editions[currentEdition]) return new Set<string>();
    return new Set(editions.editions[currentEdition].capabilities);
  }, [editions, currentEdition]);

  if (loading || !editions) {
    return (
      <MotionConfig reducedMotion={reducedMotion ? "always" : "user"}>
        <div className="min-h-screen bg-[#F8FAF9] dark:bg-[#071D25] text-[#102A2B] dark:text-white flex flex-col items-center justify-center gap-4 text-sm">
          <ZennofabLogo size={48} reveal />
          <div className="flex items-center gap-2 text-xs text-[#556965] dark:text-[#C4DCD8]">
            <div className="w-4 h-4 rounded-full border-2 border-[#07866C]/30 border-t-[#07866C] animate-spin" />
            <span className="tracking-wide font-medium">Initializing {UI_VERSION_SHORT} Engineering Platform…</span>
          </div>
        </div>
      </MotionConfig>
    );
  }

  const introOverlay = showIntro ? (
    <CinematicIntro
      onComplete={handleCompleteIntro}
      reducedMotion={reducedMotion}
      onToggleReducedMotion={handleToggleReducedMotion}
      muted={muted}
      onToggleMute={handleToggleMute}
      volume={volume}
      onVolumeChange={handleVolumeChange}
    />
  ) : null;

  if (!session) {
    return (
      <MotionConfig reducedMotion={reducedMotion ? "always" : "user"}>
        {introOverlay || (
          <LoginScreen
            capabilities={authCaps}
            onReplayIntro={() => setShowIntro(true)}
            onAuthenticated={(s) => {
              setSession(s);
              setActiveNav("home");
            }}
          />
        )}
      </MotionConfig>
    );
  }

  const exportFormats = editions.editions[currentEdition]?.export_formats || [];
  const safeNavigate = (section: NavSection) => {
    if (editions.editions[currentEdition]?.nav_sections.includes(section)) {
      setActiveNav(section);
    }
  };

  return (
    <MotionConfig reducedMotion={reducedMotion ? "always" : "user"}>
      {introOverlay}
      <CommandPalette
        open={commandPaletteOpen}
        onClose={() => setCommandPaletteOpen(false)}
        navItems={editions.editions[currentEdition].nav_sections}
        projects={projects}
        datasets={datasets}
        analyses={analyses}
        currentEdition={currentEdition}
        onNavigate={safeNavigate}
        onSelectProject={(id) => refreshProjectDetail(id)}
      />
      <Layout
        session={session}
        editions={editions}
        currentEdition={currentEdition}
        onEditionChange={handleEditionChange}
        activeNav={activeNav}
        onNavigate={safeNavigate}
        projects={projects}
        activeProject={activeProject}
        datasets={datasets}
        analyses={analyses}
        reports={reports}
        datasetCount={datasets.length}
        onSelectProject={(id) => refreshProjectDetail(id)}
        onLogout={handleLogout}
        dark={dark}
        themeMode={themeMode}
        onThemeModeChange={setThemeMode}
        onToggleDark={handleToggleDark}
        saveState={saveState}
      >
        <WorkspaceErrorBoundary onResetHome={() => setActiveNav("home")}>
          <Suspense
            fallback={
              <div className="zenno-card p-10 flex flex-col items-center justify-center gap-3 text-xs text-[#556965]">
                <ZennofabLogo size={48} iconOnly />
                <div className="flex items-center gap-2">
                  <div className="w-4 h-4 rounded-full border-2 border-[#0B6E52]/30 border-t-[#0B6E52] animate-spin" />
                  Loading workspace…
                </div>
              </div>
            }
          >
          <AnimatePresence mode="wait">
            <motion.div
              key={activeNav}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.16, ease: "easeOut" }}
            >
              {activeNav === "home" && (
                <HomeCommandCenter
                  editions={editions}
                  currentEdition={currentEdition}
                  projects={projects}
                  activeProject={activeProject}
                  datasets={datasets}
                  analyses={analyses}
                  reports={reports}
                  onSelectProject={(id) => refreshProjectDetail(id)}
                  onNavigate={safeNavigate}
                  onQuickCreateProject={() => safeNavigate("projects")}
                />
              )}

              {activeNav === "projects" && (
                <ProjectsWorkspace
                  projects={projects}
                  activeProject={activeProject}
                  currentEdition={currentEdition}
                  onSelectProject={(id) => refreshProjectDetail(id)}
                  onRefreshProjects={refreshProjects}
                  onAfterCreate={() => safeNavigate("data")}
                />
              )}

              {activeNav === "data" && (
                <DataCenterWorkspace
                  project={activeProject}
                  datasets={datasets}
                  glossary={glossary}
                  edition={currentEdition}
                  capabilities={capabilitySet}
                  onRefreshProject={refreshProjectDetail}
                  onGoSimulation={() => safeNavigate("simulation")}
                />
              )}

              {activeNav === "enterprise" && capabilitySet.has("enterprise_command") && (
                <EnterpriseHubWorkspace
                  project={activeProject}
                  datasets={datasets}
                  capabilities={capabilitySet}
                  dark={dark}
                  onNavigate={safeNavigate}
                />
              )}

              {activeNav === "simulation" && (
                <SimulationHubWorkspace
                  project={activeProject}
                  datasets={datasets}
                  analyses={analyses}
                  glossary={glossary}
                  capabilities={capabilitySet}
                  dark={dark}
                  onNavigate={safeNavigate}
                  onAnalysisCreated={async () => {
                    if (activeProject) await refreshProjectDetail(activeProject.id);
                  }}
                />
              )}

              {activeNav === "optimization" && capabilitySet.has("economic_dispatch") && (
                <OptimizationHubWorkspace
                  project={activeProject}
                  datasets={datasets}
                  analyses={analyses}
                  glossary={glossary}
                  capabilities={capabilitySet}
                  dark={dark}
                  onNavigate={safeNavigate}
                  onAnalysisCreated={async () => {
                    if (activeProject) await refreshProjectDetail(activeProject.id);
                  }}
                />
              )}

              {activeNav === "predictive" &&
                (capabilitySet.has("predictive_forecasting") || capabilitySet.has("predictive_counterfactual")) && (
                  <PredictiveWorkspace
                    project={activeProject}
                    datasets={datasets}
                    analyses={analyses}
                    glossary={glossary}
                    edition={currentEdition}
                    capabilities={capabilitySet}
                    dark={dark}
                    onNavigate={safeNavigate}
                    onAnalysisCreated={async () => {
                      if (activeProject) await refreshProjectDetail(activeProject.id);
                    }}
                  />
                )}

              {activeNav === "battery_intelligence" && capabilitySet.has("degradation_analysis") && (
                <BatteryIntelligenceWorkspace
                  project={activeProject}
                  datasets={datasets}
                  analyses={analyses}
                  glossary={glossary}
                  capabilities={capabilitySet}
                  dark={dark}
                  onNavigate={safeNavigate}
                  onAnalysisCreated={async () => {
                    if (activeProject) await refreshProjectDetail(activeProject.id);
                  }}
                />
              )}

              {activeNav === "digital_twin" && (capabilitySet.has("digital_twin_sim") || capabilitySet.has("spatial_basic")) && (
                <DigitalTwinHubWorkspace
                  project={activeProject}
                  datasets={datasets}
                  analyses={analyses}
                  glossary={glossary}
                  capabilities={capabilitySet}
                  currentEdition={currentEdition}
                  dark={dark}
                  onNavigate={safeNavigate}
                  onAnalysisCreated={async () => {
                    if (activeProject) await refreshProjectDetail(activeProject.id);
                  }}
                />
              )}

              {activeNav === "reports" && (
                <ReportsCenterWorkspace
                  project={activeProject}
                  analyses={analyses}
                  reports={reports}
                  edition={currentEdition}
                  capabilities={capabilitySet}
                  exportFormats={exportFormats}
                  onRefreshProject={refreshProjectDetail}
                  onNavigate={safeNavigate}
                />
              )}

              {activeNav === "copilot" && capabilitySet.has("copilot_basic") && (
                <NexusAgentsWorkspace
                  project={activeProject}
                  capabilities={capabilitySet}
                  dark={dark}
                  onNavigate={safeNavigate}
                  onProjectRefresh={async () => {
                    if (activeProject) await refreshProjectDetail(activeProject.id);
                  }}
                />
              )}

              {activeNav === "research" && capabilitySet.has("research_studio") && (
                <ResearchHubWorkspace
                  project={activeProject}
                  datasets={datasets}
                  analyses={analyses}
                  capabilities={capabilitySet}
                  dark={dark}
                  onNavigate={safeNavigate}
                  onAnalysisCreated={async () => {
                    if (activeProject) await refreshProjectDetail(activeProject.id);
                  }}
                />
              )}

              {activeNav === "settings" && (
                <SettingsWorkspace
                  session={session}
                  authCaps={authCaps}
                  editions={editions}
                  currentEdition={currentEdition}
                  onEditionChange={handleEditionChange}
                  dark={dark}
                  themeMode={themeMode}
                  onThemeModeChange={setThemeMode}
                  onToggleDark={handleToggleDark}
                  reducedMotion={reducedMotion}
                  onToggleReducedMotion={handleToggleReducedMotion}
                  muted={muted}
                  onToggleMute={handleToggleMute}
                  volume={volume}
                  onVolumeChange={handleVolumeChange}
                  onReplayIntro={() => setShowIntro(true)}
                />
              )}
            </motion.div>
          </AnimatePresence>
        </Suspense>
        </WorkspaceErrorBoundary>
      </Layout>
    </MotionConfig>
  );
}

export default App;
