import React, { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  BatteryCharging,
  Bell,
  Bot,
  Box,
  BrainCircuit,
  Building2,
  Cpu,
  Database,
  FileText,
  FlaskConical,
  FolderKanban,
  FolderPlus,
  GraduationCap,
  Home,
  Lock,
  LogOut,
  Menu,
  MessageSquarePlus,
  Moon,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightOpen,
  Search,
  Settings,
  ShieldCheck,
  Sliders,
  SlidersHorizontal,
  Sparkles,
  Sun,
  Upload,
  X,
} from "lucide-react";
import { useWorkspaceStore } from "../store/workspaceStore";
import type { AnalysisSummary, AuthSession, DatasetSummary, EditionId, EditionSpec, EditionsPayload, NavSection, Project, ReportSummary } from "../types/zenno";
import { UI_EXPERIENCE_NAME, UI_SPATIAL_TAGLINE } from "../version";
import { BottomWorkspaceDock } from "./BottomWorkspaceDock";
import { CopilotDrawer } from "./CopilotDrawer";
import { TesterFeedbackModal } from "./TesterFeedbackModal";
import { SmartInspectorDrawer } from "./SmartInspectorDrawer";
import { ZennoLogo } from "./ZennoLogo";

export const NAV_META: Record<NavSection, { label: string; icon: React.ComponentType<{ className?: string }> }> = {
  home: { label: "Home", icon: Home },
  projects: { label: "Projects", icon: FolderKanban },
  data: { label: "Data Center", icon: Database },
  enterprise: { label: "Enterprise & Sites", icon: Building2 },
  simulation: { label: "Simulation", icon: Activity },
  optimization: { label: "Optimization", icon: SlidersHorizontal },
  predictive: { label: "Predictive Lab", icon: BrainCircuit },
  battery_intelligence: { label: "Battery Intelligence", icon: BatteryCharging },
  digital_twin: { label: "Digital Twin / World", icon: Box },
  reports: { label: "Reports Studio", icon: FileText },
  copilot: { label: "Copilot / Intelligence", icon: Bot },
  research: { label: "Research & Benchmarks", icon: FlaskConical },
  settings: { label: "Settings / Governance", icon: Settings },
};

const NAV_GROUPS: Array<{ title: string; sections: NavSection[] }> = [
  { title: "Workspace", sections: ["home", "projects", "data", "enterprise"] },
  { title: "Engineering Engines", sections: ["simulation", "optimization", "predictive", "battery_intelligence", "digital_twin"] },
  { title: "Outputs & Intelligence", sections: ["reports", "copilot", "research", "settings"] },
];

interface LayoutProps {
  session: AuthSession;
  editions: EditionsPayload;
  currentEdition: EditionId;
  onEditionChange: (edition: EditionId) => void;
  activeNav: NavSection;
  onNavigate: (section: NavSection) => void;
  projects: Project[];
  activeProject: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  reports: ReportSummary[];
  datasetCount: number;
  onSelectProject: (projectId: string) => void;
  onLogout: () => void;
  dark: boolean;
  themeMode?: "day" | "dark" | "system";
  onThemeModeChange?: (mode: "day" | "dark" | "system") => void;
  onToggleDark: () => void;
  saveState: string;
  children: React.ReactNode;
}

const getInitials = (name: string) => {
  const parts = (name || "ZF").trim().split(/\s+/).filter(Boolean);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0] || ""}${parts[parts.length - 1][0] || ""}`.toUpperCase();
};

export const Layout: React.FC<LayoutProps> = ({
  session,
  editions,
  currentEdition,
  onEditionChange,
  activeNav,
  onNavigate,
  projects,
  activeProject,
  datasets,
  analyses,
  reports,
  datasetCount,
  onSelectProject,
  onLogout,
  dark,
  themeMode = dark ? "dark" : "day",
  onToggleDark,
  saveState,
  children,
}) => {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [feedbackOpen, setFeedbackOpen] = useState(false);

  const {
    inspectorOpen,
    setInspectorOpen,
    copilotOpen,
    setCopilotOpen,
    dockOpen,
    setDockOpen,
    focusMode,
    setFocusMode,
    setCommandPaletteOpen,
    mode,
    setMode,
    events,
  } = useWorkspaceStore();

  const spec: EditionSpec = editions.editions[currentEdition];
  const isVerifiedOnline = session.auth_mode === "online";

  // Contextual quick action CTA in top bar
  const quickAction = !activeProject
    ? { label: "New Project", icon: FolderPlus, target: "projects" as NavSection }
    : datasetCount === 0
      ? { label: "Import Data", icon: Upload, target: "data" as NavSection }
      : { label: "Run Simulation", icon: Activity, target: "simulation" as NavSection };
  const QuickIcon = quickAction.icon;

  const renderSidebarBody = (isCollapsed = false) => (
    <div className="flex flex-col h-full justify-between p-3.5 select-none">
      <div className="space-y-4">
        <div className={`flex items-center ${isCollapsed ? "justify-center flex-col gap-2" : "justify-between px-0.5"}`}>
          <ZennoLogo size={isCollapsed ? 28 : 36} lightText={dark} compact={isCollapsed} showTagline={!isCollapsed} />
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={isCollapsed ? "Expand navigation sidebar" : "Collapse navigation sidebar"}
            title={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            className="hidden lg:inline-flex p-1.5 rounded-lg text-[#556965] dark:text-[#8FA39E] hover:bg-[#EEF2F1] dark:hover:bg-[#19272C] hover:text-[#0D1B1A] dark:hover:text-white transition cursor-pointer"
          >
            {isCollapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
          </button>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="lg:hidden p-1.5 rounded-lg text-[#556965] hover:bg-[#EEF2F1] hover:text-[#0D1B1A] transition"
            aria-label="Close navigation menu"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Grouped 13-Section Edition-Filtered Navigation */}
        <nav aria-label="Primary navigation" className="space-y-3.5 pt-1">
          {NAV_GROUPS.map((group) => {
            const visible = group.sections.filter((sec) => spec.nav_sections.includes(sec));
            if (visible.length === 0) return null;
            return (
              <div key={group.title} className="space-y-0.5">
                {!isCollapsed && (
                  <div className="px-2.5 pb-1 text-[10px] uppercase tracking-[0.14em] text-[#556965] dark:text-[#8FA39E] font-semibold">
                    {group.title}
                  </div>
                )}
                {visible.map((section) => {
                  const meta = NAV_META[section];
                  const Icon = meta.icon;
                  const active = activeNav === section;
                  return (
                    <button
                      key={section}
                      type="button"
                      data-nav={section}
                      title={isCollapsed ? meta.label : undefined}
                      onClick={() => {
                        onNavigate(section);
                        setMobileOpen(false);
                      }}
                      className={`group relative w-full flex items-center ${isCollapsed ? "justify-center px-2" : "gap-2.5 px-2.5"} py-2 rounded-xl text-[13px] font-medium transition-colors cursor-pointer ${
                        active
                          ? "text-[#0B6E52] dark:text-[#34D399] font-semibold"
                          : "text-[#40524E] dark:text-[#A3B5B0] hover:text-[#0D1B1A] dark:hover:text-white hover:bg-[#EEF2F1]/80 dark:hover:bg-[#19272C]"
                      }`}
                    >
                      {active && (
                        <motion.span
                          layoutId="zennofab-sidebar-active"
                          transition={{ type: "spring", stiffness: 420, damping: 34 }}
                          className="absolute inset-0 rounded-xl bg-emerald-500/10 dark:bg-[#10B981]/15 border border-[#0B6E52]/20 dark:border-[#10B981]/30"
                        />
                      )}
                      <Icon
                        className={`relative z-10 w-4 h-4 shrink-0 transition-transform duration-150 ${
                          isCollapsed ? "" : "group-hover:translate-x-0.5"
                        } ${active ? "text-[#0B6E52] dark:text-[#34D399]" : "text-[#556965] dark:text-[#8FA39E]"}`}
                      />
                      {!isCollapsed && <span className="relative z-10 truncate">{meta.label}</span>}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </nav>
      </div>

      {/* Edition Summary & User Footer */}
      <div className="space-y-2.5 pt-4 border-t border-[#DCE3E0] dark:border-[#22343A] text-xs">
        {!isCollapsed && (
          <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] px-3 py-2.5 border border-[#DCE3E0] dark:border-[#22343A] flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[#0B6E52]/12 border border-[#0B6E52]/25 text-[#0B6E52] dark:text-[#34D399] font-semibold text-xs flex items-center justify-center shrink-0">
              {getInitials(session.display_name)}
            </div>
            <div className="min-w-0 flex-1">
              <div className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0] truncate text-xs">{session.display_name}</div>
              <div className="flex items-center gap-1 text-[10px] text-[#556965] dark:text-[#8FA39E] mt-0.5 truncate">
                {isVerifiedOnline ? (
                  <ShieldCheck className="w-3 h-3 shrink-0 text-[#10B981]" />
                ) : (
                  <Lock className="w-3 h-3 shrink-0 text-[#D97706]" />
                )}
                <span className="truncate">{isVerifiedOnline ? "Verified Account" : "Local Workstation"}</span>
              </div>
            </div>
          </div>
        )}
        <div className={`flex ${isCollapsed ? "flex-col gap-1.5" : "items-center gap-2"}`}>
          <button
            type="button"
            onClick={onToggleDark}
            aria-label="Toggle color theme"
            title={dark ? "Switch to Soft-Day Light Mode" : "Switch to Dark Mode"}
            className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 px-2 rounded-lg bg-[#F6F8F7] dark:bg-[#19272C] hover:bg-[#EEF2F1] dark:hover:bg-[#22343A] border border-[#DCE3E0] dark:border-[#22343A] text-[#0D1B1A] dark:text-[#ECF2F0] transition cursor-pointer"
          >
            {dark ? <Sun className="w-3.5 h-3.5 text-[#F59E0B]" /> : <Moon className="w-3.5 h-3.5 text-[#0B6E52]" />}
            {!isCollapsed && <span>{dark ? "Day" : "Dark"}</span>}
          </button>
          <button
            type="button"
            onClick={onLogout}
            title="Sign Out"
            aria-label="Sign Out"
            className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 px-2 rounded-lg bg-[#F6F8F7] dark:bg-[#19272C] hover:bg-red-50 dark:hover:bg-red-950/40 border border-[#DCE3E0] dark:border-[#22343A] hover:border-red-300 text-[#0D1B1A] dark:text-[#ECF2F0] hover:text-red-700 dark:hover:text-red-300 transition cursor-pointer"
          >
            <LogOut className="w-3.5 h-3.5" />
            {!isCollapsed && <span>Sign Out</span>}
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className={`min-h-screen flex ${dark ? "bg-[#0B1214] text-[#ECF2F0]" : "bg-[#F6F8F7] text-[#0D1B1A]"}`}>
      {/* Desktop Soft-Day / Dark Collapsible Sidebar */}
      {!focusMode && (
        <aside
          className={`hidden lg:block shrink-0 border-r transition-[width] duration-200 ${
            dark ? "bg-[#131E22] border-[#22343A]" : "bg-white border-[#DCE3E0]"
          } ${collapsed ? "w-[74px]" : "w-64"}`}
        >
          <div className="sticky top-0 h-screen overflow-y-auto">{renderSidebarBody(collapsed)}</div>
        </aside>
      )}

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileOpen && (
          <div className="fixed inset-0 z-50 lg:hidden flex">
            <motion.div
              initial={{ x: -280 }}
              animate={{ x: 0 }}
              exit={{ x: -280 }}
              transition={{ duration: 0.2 }}
              className={`w-72 h-full overflow-y-auto shadow-2xl border-r ${
                dark ? "bg-[#131E22] text-[#ECF2F0] border-[#22343A]" : "bg-white text-[#0D1B1A] border-[#DCE3E0]"
              }`}
            >
              {renderSidebarBody(false)}
            </motion.div>
            <motion.button
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              type="button"
              className="flex-1 bg-black/40 backdrop-blur-xs"
              aria-label="Close overlay"
              onClick={() => setMobileOpen(false)}
            />
          </div>
        )}
      </AnimatePresence>

      {/* Main Column */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Sticky Unified Top Command Bar */}
        <header
          className={`sticky top-0 z-30 border-b px-4 sm:px-6 min-h-14 py-2 flex flex-wrap items-center justify-between gap-2.5 zenno-glass ${
            dark ? "border-[#22343A]" : "border-[#DCE3E0]"
          }`}
        >
          {/* Left: Breadcrumb + Sticky Project Selector */}
          <div className="flex items-center gap-2.5 min-w-0 flex-wrap">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden p-2 rounded-lg border border-[#DCE3E0] dark:border-[#22343A]"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="text-xs flex items-center gap-1.5 text-[#556965] dark:text-[#8FA39E] min-w-0">
              <span className="lg:hidden inline-flex items-center">
                <ZennoLogo size={28} compact showTagline={false} />
              </span>
              <span className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0] truncate">
                {NAV_META[activeNav].label}
              </span>
            </div>

            {/* Sticky Project Selector */}
            <div className="flex items-center gap-1.5 pl-2 border-l border-[#DCE3E0] dark:border-[#22343A]">
              <select
                id="zenno-project-select"
                aria-label="Active project selector"
                value={activeProject?.id || ""}
                onChange={(e) => {
                  if (e.target.value) onSelectProject(e.target.value);
                }}
                className="max-w-[190px] bg-[#F6F8F7] dark:bg-[#19272C] text-[#0D1B1A] dark:text-[#ECF2F0] text-xs font-medium rounded-lg px-2.5 py-1.5 border border-[#DCE3E0] dark:border-[#22343A] focus:outline-none focus:border-[#0B6E52] transition"
              >
                <option value="" disabled>
                  {projects.length === 0 ? "No projects yet" : "Select project…"}
                </option>
                {projects.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
              {activeProject && (
                <>
                  <span className="hidden sm:inline-flex items-center px-1.5 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200/70 dark:border-emerald-800/50 text-[10px] font-mono text-[#0B6E52] dark:text-[#34D399] tabular-nums">
                    {datasetCount} DS
                  </span>
                  <span
                    title={`Persistence state: ${saveState}`}
                    className={`w-2 h-2 rounded-full ${
                      saveState === "Saved"
                        ? "bg-[#10B981]"
                        : saveState === "Error"
                          ? "bg-red-500"
                          : "bg-[#D97706] animate-pulse"
                    }`}
                  />
                </>
              )}
            </div>
          </div>

          {/* Right: 5-Tier Edition Selector, Mode, Search, Theme, Notifications, Account, Quick CTA */}
          <div className="flex items-center gap-1.5 flex-wrap">
            {/* Segmented 5-Tier Edition Selector */}
            <div
              role="group"
              aria-label="ZENNOFAB Edition Tier"
              className={`inline-flex items-center gap-0.5 rounded-xl p-1 border ${
                dark ? "bg-[#0B1214] border-[#22343A]" : "bg-[#EEF2F1] border-[#DCE3E0]"
              }`}
            >
              {editions.order.map((ed) => {
                const selected = ed === currentEdition;
                const isMax = ed === "ULTRA PRO MAX";
                return (
                  <button
                    key={ed}
                    type="button"
                    data-edition={ed}
                    onClick={() => onEditionChange(ed)}
                    className={`relative px-2.5 py-1 rounded-lg text-[11px] font-semibold tracking-wide transition-colors cursor-pointer ${
                      selected
                        ? "text-[#0B6E52] dark:text-[#34D399]"
                        : dark
                          ? "text-[#8FA39E] hover:text-white"
                          : "text-[#556965] hover:text-[#0D1B1A]"
                    }`}
                  >
                    {selected && (
                      <motion.span
                        layoutId="zennofab-edition-pill"
                        transition={{ type: "spring", stiffness: 420, damping: 32 }}
                        className="absolute inset-0 rounded-lg bg-white dark:bg-[#19272C] border border-[#DCE3E0] dark:border-[#304850] shadow-xs"
                      />
                    )}
                    <span className="relative z-10 inline-flex items-center gap-1 whitespace-nowrap">
                      {isMax && <Sparkles className={`w-3 h-3 ${selected ? "text-[#D97706]" : "text-amber-500"}`} />}
                      <span>{ed}</span>
                    </span>
                  </button>
                );
              })}
            </div>

            {/* Guided / Expert Complexity Toggle */}
            <button
              type="button"
              onClick={() => setMode(mode === "guided" ? "expert" : "guided")}
              title="Toggle Guided vs Expert complexity depth"
              className={`hidden md:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-[11px] font-semibold cursor-pointer transition ${
                mode === "expert"
                  ? "bg-[#0D1B1A] text-white border-[#0D1B1A] dark:bg-[#10B981] dark:text-[#0B1214]"
                  : "border-[#DCE3E0] dark:border-[#22343A] bg-white dark:bg-[#131E22] text-[#0D1B1A] dark:text-[#ECF2F0] hover:border-[#0B6E52]"
              }`}
            >
              {mode === "guided" ? <GraduationCap className="w-3.5 h-3.5 text-[#0B6E52]" /> : <Sliders className="w-3.5 h-3.5" />}
              <span>{mode === "guided" ? "Guided" : "Expert"}</span>
            </button>

            <button
              type="button"
              data-testid="command-palette-trigger"
              onClick={() => setCommandPaletteOpen(true)}
              aria-label="Command search"
              className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-white dark:bg-[#131E22] text-xs text-[#556965] hover:text-[#0D1B1A] dark:hover:text-white transition cursor-pointer"
            >
              <Search className="w-3.5 h-3.5 text-[#0B6E52] dark:text-[#10B981]" />
              <kbd className="text-[10px] font-mono">Ctrl+K</kbd>
            </button>

            <button
              type="button"
              data-testid="theme-cycle-trigger"
              onClick={onToggleDark}
              aria-label="Cycle Day, Dark, System theme"
              title={`Theme: ${themeMode.toUpperCase()} (click to switch Day / Dark / System)`}
              className="inline-flex items-center gap-1 px-2 py-1.5 rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-white dark:bg-[#131E22] text-[11px] font-medium text-[#556965] hover:text-[#0D1B1A] dark:hover:text-white cursor-pointer"
            >
              {dark ? <Sun className="w-3.5 h-3.5 text-[#F59E0B]" /> : <Moon className="w-3.5 h-3.5 text-[#0B6E52]" />}
              <span className="hidden xl:inline capitalize">{themeMode}</span>
            </button>

            <button
              type="button"
              data-testid="feedback-trigger"
              onClick={() => setFeedbackOpen(true)}
              aria-label="Submit Beta Feedback"
              title="Structured Beta Feedback"
              className="hidden sm:inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-white dark:bg-[#131E22] text-xs text-[#556965] hover:text-[#0D1B1A] dark:hover:text-white transition cursor-pointer"
            >
              <MessageSquarePlus className="w-3.5 h-3.5 text-[#0B6E52] dark:text-[#10B981]" />
              <span className="hidden lg:inline">Feedback</span>
            </button>

            <button
              type="button"
              onClick={() => setDockOpen(!dockOpen)}
              aria-label="Notifications and activity log"
              title="Notifications & Activity Log"
              className="relative p-1.5 rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-white dark:bg-[#131E22] text-[#556965] hover:text-[#0D1B1A] dark:hover:text-white cursor-pointer"
            >
              <Bell className="w-4 h-4" />
              {events.length > 0 && (
                <span className="absolute -top-1 -right-1 px-1 min-w-[15px] h-[15px] rounded-full bg-[#0B6E52] text-white text-[9px] font-mono flex items-center justify-center">
                  {Math.min(9, events.length)}
                </span>
              )}
            </button>

            {spec.capabilities.includes("copilot_basic") && (
              <button
                type="button"
                data-testid="copilot-toggle"
                onClick={() => setCopilotOpen(!copilotOpen)}
                className={`hidden sm:inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border text-xs font-medium cursor-pointer transition ${
                  copilotOpen
                    ? "bg-[#0B6E52] text-white border-[#0B6E52]"
                    : "border-[#DCE3E0] dark:border-[#22343A] bg-white dark:bg-[#131E22] hover:border-[#0B6E52]"
                }`}
              >
                <Bot className="w-3.5 h-3.5 text-[#10B981]" />
                <span>Copilot</span>
              </button>
            )}

            {/* Quick Contextual Primary CTA */}
            <button
              type="button"
              onClick={() => onNavigate(quickAction.target)}
              className="zenno-btn-primary px-3 py-1.5 text-xs"
            >
              <QuickIcon className="w-3.5 h-3.5" />
              <span className="hidden md:inline">{quickAction.label}</span>
            </button>

            {/* Account Menu Pill */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setAccountMenuOpen((o) => !o)}
                aria-label="Account menu"
                className="w-8 h-8 rounded-lg bg-[#0B6E52]/12 border border-[#0B6E52]/25 text-[#0B6E52] dark:text-[#34D399] font-semibold text-xs flex items-center justify-center cursor-pointer"
              >
                {getInitials(session.display_name)}
              </button>
              {accountMenuOpen && (
                <div
                  onMouseLeave={() => setAccountMenuOpen(false)}
                  className="absolute right-0 mt-2 w-56 rounded-2xl border border-[#DCE3E0] dark:border-[#22343A] bg-white dark:bg-[#131E22] shadow-xl p-3 text-xs space-y-2 z-50"
                >
                  <div className="border-b border-[#DCE3E0] dark:border-[#22343A] pb-2">
                    <div className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0]">{session.display_name}</div>
                    <div className="text-[11px] text-[#556965] truncate">{session.email || "Local SQLite Profile"}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setAccountMenuOpen(false);
                      onNavigate("settings");
                    }}
                    className="w-full text-left px-2 py-1.5 rounded-lg hover:bg-[#EEF2F1] dark:hover:bg-[#19272C] cursor-pointer"
                  >
                    Preferences &amp; Governance
                  </button>
                  <button
                    type="button"
                    onClick={onLogout}
                    className="w-full text-left px-2 py-1.5 rounded-lg text-red-600 hover:bg-red-50 dark:hover:bg-red-950/40 cursor-pointer"
                  >
                    Sign Out
                  </button>
                </div>
              )}
            </div>

            {focusMode && (
              <button
                type="button"
                onClick={() => setFocusMode(false)}
                className="px-2.5 py-1.5 rounded-lg bg-[#0B6E52] text-white text-[11px] font-semibold cursor-pointer"
              >
                Exit Focus
              </button>
            )}

            {!inspectorOpen && (
              <button
                type="button"
                onClick={() => setInspectorOpen(true)}
                aria-label="Open Smart Inspector"
                title="Open Smart Inspector"
                className="hidden xl:inline-flex p-1.5 rounded-lg border border-[#DCE3E0] dark:border-[#22343A] text-[#556965] hover:text-[#0D1B1A] dark:hover:text-white cursor-pointer"
              >
                <PanelRightOpen className="w-4 h-4" />
              </button>
            )}
          </div>
        </header>

        {/* Subtle Edition Scope Micro-Bar */}
        <motion.div
          key={spec.id}
          initial={{ opacity: 0.75, y: -2 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.16 }}
          className={`px-4 sm:px-6 py-1.5 text-xs border-b flex flex-wrap items-center justify-between gap-2 ${
            dark ? "bg-[#0E171A] border-[#22343A] text-[#8FA39E]" : "bg-[#F9FBFA] border-[#DCE3E0] text-[#556965]"
          }`}
        >
          <div className="flex items-center gap-2 min-w-0">
            <span className="px-2 py-0.5 rounded-md bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200/80 dark:border-emerald-800/50 text-[#0B6E52] dark:text-[#34D399] text-[10px] font-mono font-bold tracking-wider whitespace-nowrap shrink-0">
              {spec.id}
            </span>
            <span className="truncate">{spec.focus}</span>
          </div>
          <span className="hidden md:inline text-[11px] font-mono text-[#556965] dark:text-[#8FA39E]">
            {UI_EXPERIENCE_NAME} · {UI_SPATIAL_TAGLINE}
          </span>
        </motion.div>

        <div className="flex-1 flex min-w-0">
          <main className="flex-1 min-w-0 p-4 sm:p-6 max-w-7xl w-full mx-auto">{children}</main>
          <SmartInspectorDrawer
            activeNav={activeNav}
            activeProject={activeProject}
            datasets={datasets}
            analyses={analyses}
            reports={reports}
            currentEdition={currentEdition}
            onNavigate={onNavigate}
          />
          <CopilotDrawer
            activeProject={activeProject}
            capabilities={new Set(spec.capabilities)}
            onNavigate={onNavigate}
          />
        </div>

        <BottomWorkspaceDock />
        <TesterFeedbackModal
          open={feedbackOpen}
          onClose={() => setFeedbackOpen(false)}
          activeNav={activeNav}
          currentEdition={currentEdition}
          projectId={activeProject?.id}
        />
      </div>
    </div>
  );
};
