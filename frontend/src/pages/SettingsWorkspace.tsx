import React from "react";
import { motion } from "framer-motion";
import {
  CheckCircle2,
  Film,
  GraduationCap,
  Lock,
  Moon,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Sparkles,
  Sun,
  Volume2,
  VolumeX,
} from "lucide-react";
import { useWorkspaceStore } from "../store/workspaceStore";
import type { AuthCapabilities, AuthSession, EditionId, EditionsPayload } from "../types/zenno";
import { ReadinessAndSbomPanel } from "../components/CompletenessPanels";
import { UI_VERSION_FULL } from "../version";

interface SettingsProps {
  session: AuthSession;
  authCaps: AuthCapabilities | null;
  editions: EditionsPayload;
  currentEdition: EditionId;
  onEditionChange: (ed: EditionId) => void;
  dark: boolean;
  themeMode?: "day" | "dark" | "system";
  onThemeModeChange?: (mode: "day" | "dark" | "system") => void;
  onToggleDark: () => void;
  reducedMotion: boolean;
  onToggleReducedMotion: () => void;
  muted: boolean;
  onToggleMute: () => void;
  volume: number;
  onVolumeChange: (val: number) => void;
  onReplayIntro: () => void;
}

export const SettingsWorkspace: React.FC<SettingsProps> = ({
  session,
  authCaps,
  editions,
  currentEdition,
  onEditionChange,
  dark,
  themeMode = dark ? "dark" : "day",
  onThemeModeChange,
  onToggleDark,
  reducedMotion,
  onToggleReducedMotion,
  muted,
  onToggleMute,
  volume,
  onVolumeChange,
  onReplayIntro,
}) => {
  const isOnlineConfigured = Boolean(authCaps?.online_mode_enabled);
  const { mode, setMode } = useWorkspaceStore();

  return (
    <div className="space-y-6 text-xs">
      <div>
        <h1 className="text-xl font-display font-semibold tracking-tight">Settings &amp; Governance</h1>
        <p className="text-[#556965] dark:text-[#8FA39E] mt-0.5">
          Configure Day / Dark / System theme, Guided vs Expert complexity depth, reduced motion, intro audio, 4-tier editions, and authentication posture.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* Appearance, Complexity & Accessibility */}
        <section className="zenno-card p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Sliders className="w-4 h-4 text-[#0B6E52] dark:text-[#34D399]" />
            Appearance, Complexity &amp; Accessibility
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 py-2 border-b border-[#DCE3E0] dark:border-[#22343A]">
            <div>
              <div className="font-semibold">Color Theme</div>
              <div className="text-[#556965] dark:text-[#8FA39E]">
                Light-first Day canvas (#F8FAF9), Dark (#071D25), or automatic System preference.
              </div>
            </div>
            <div className="inline-flex rounded-xl bg-[#EEF2F1] dark:bg-[#19272C] p-1 border border-[#DCE3E0] dark:border-[#22343A]">
              {(["day", "dark", "system"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => (onThemeModeChange ? onThemeModeChange(t) : onToggleDark())}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold capitalize cursor-pointer ${
                    themeMode === t ? "bg-[#0B6E52] text-white" : "text-[#556965] dark:text-[#8FA39E]"
                  }`}
                >
                  {t === "dark" ? <Moon className="w-3 h-3" /> : t === "day" ? <Sun className="w-3 h-3" /> : <Sparkles className="w-3 h-3" />}
                  {t}
                </button>
              ))}
            </div>
          </div>

          <div className="flex items-center justify-between gap-3 py-2 border-b border-[#DCE3E0] dark:border-[#22343A]">
            <div>
              <div className="font-semibold">Progressive Complexity Depth</div>
              <div className="text-[#556965] dark:text-[#8FA39E]">
                Guided hides solver internals cleanly; Expert exposes equations, tolerances &amp; provenance metadata.
              </div>
            </div>
            <div className="inline-flex rounded-xl bg-[#EEF2F1] dark:bg-[#19272C] p-1 border border-[#DCE3E0] dark:border-[#22343A]">
              <button
                type="button"
                onClick={() => setMode("guided")}
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold cursor-pointer ${
                  mode === "guided" ? "bg-[#0B6E52] text-white" : "text-[#556965]"
                }`}
              >
                <GraduationCap className="w-3.5 h-3.5" /> Guided
              </button>
              <button
                type="button"
                onClick={() => setMode("expert")}
                className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg font-semibold cursor-pointer ${
                  mode === "expert" ? "bg-[#0D1B1A] dark:bg-[#10B981] text-white dark:text-[#0B1214]" : "text-[#556965]"
                }`}
              >
                <Sliders className="w-3.5 h-3.5" /> Expert
              </button>
            </div>
          </div>

          <div className="flex items-center justify-between gap-3 py-2 border-b border-[#DCE3E0] dark:border-[#22343A]">
            <div>
              <div className="font-semibold">Reduced Motion Mode</div>
              <div className="text-[#556965] dark:text-[#8FA39E]">
                Respects OS preferences automatically; override here to minimize transitions.
              </div>
            </div>
            <button
              type="button"
              onClick={onToggleReducedMotion}
              className={`rounded-xl px-3.5 py-2 font-semibold transition cursor-pointer ${
                reducedMotion
                  ? "bg-[#0B6E52] text-white"
                  : "zenno-btn-secondary"
              }`}
            >
              {reducedMotion ? "Reduced Motion: ON" : "Standard Motion"}
            </button>
          </div>

          <div className="space-y-2 pt-1">
            <div className="font-semibold">Active 4-Tier Capability Edition</div>
            <div className="flex flex-wrap gap-2">
              {editions.order.map((ed) => (
                <button
                  key={ed}
                  type="button"
                  onClick={() => onEditionChange(ed)}
                  className={`px-3 py-1.5 rounded-xl font-semibold transition cursor-pointer ${
                    ed === currentEdition
                      ? "bg-[#0B6E52] text-white shadow-xs"
                      : "bg-[#EEF2F1] dark:bg-[#19272C] text-[#556965] dark:text-[#8FA39E] hover:text-[#0D1B1A]"
                  }`}
                >
                  {ed}
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Minimalist Intro & Audio */}
        <section className="zenno-card p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Film className="w-4 h-4 text-[#0B6E52] dark:text-[#34D399]" />
            Minimalist Brand Intro &amp; Audio
          </div>
          <p className="text-[#556965] dark:text-[#8FA39E] leading-relaxed">
            Sound preferences are persisted locally. ZENNOFAB never plays background music while engineering solvers run.
          </p>

          <div className="flex flex-wrap items-center justify-between gap-3 py-2 border-b border-[#DCE3E0] dark:border-[#22343A]">
            <div>
              <div className="font-semibold">Intro Soundtrack Mute</div>
              <div className="text-[#556965] dark:text-[#8FA39E]">Offline procedural audio track synced to 7.5s intro.</div>
            </div>
            <button
              type="button"
              onClick={onToggleMute}
              className="zenno-btn-secondary px-3.5 py-2 font-semibold"
            >
              {muted ? <VolumeX className="w-4 h-4 text-amber-500" /> : <Volume2 className="w-4 h-4 text-[#0B6E52]" />}
              {muted ? "Sound Muted" : "Sound Enabled"}
            </button>
          </div>

          <div className="flex items-center justify-between gap-3 py-2 border-b border-[#DCE3E0] dark:border-[#22343A]">
            <div className="font-semibold">Audio Volume ({Math.round(volume * 100)}%)</div>
            <input
              type="range"
              aria-label="Settings intro audio volume"
              min={0}
              max={100}
              value={Math.round(volume * 100)}
              onChange={(e) => onVolumeChange(Number(e.target.value) / 100)}
              className="w-36 accent-[#0B6E52] cursor-pointer"
            />
          </div>

          <motion.button
            whileTap={{ scale: 0.98 }}
            type="button"
            onClick={onReplayIntro}
            className="zenno-btn-primary px-4 py-2.5 text-xs"
          >
            <Sparkles className="w-4 h-4" />
            Replay 7.5s ZENNOFAB Intro
          </motion.button>
        </section>

        {/* Authentication & Security Readiness */}
        <section className="zenno-card p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-semibold">
            {session.auth_mode === "online" ? (
              <ShieldCheck className="w-4 h-4 text-[#0B6E52]" />
            ) : (
              <Lock className="w-4 h-4 text-[#D97706]" />
            )}
            Account, Security &amp; Authentication Status
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] border border-[#DCE3E0] dark:border-[#22343A] p-3">
              <div className="text-[#556965]">Active User</div>
              <div className="font-semibold mt-0.5">{session.display_name}</div>
              <div className="text-[11px] text-[#0B6E52] dark:text-[#34D399] mt-0.5">{session.access_badge}</div>
            </div>
            <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] border border-[#DCE3E0] dark:border-[#22343A] p-3">
              <div className="text-[#556965]">Session TTL</div>
              <div className="font-semibold mt-0.5 tabular-nums">{authCaps?.session_ttl_hours ?? 24} hours</div>
              <div className="text-[11px] text-[#556965] mt-0.5">HMAC-SHA256 HttpOnly cookie</div>
            </div>
          </div>

          <div
            className={`rounded-xl border p-3.5 space-y-1.5 ${
              isOnlineConfigured
                ? "bg-emerald-50/70 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800/60"
                : "bg-amber-50/70 dark:bg-amber-950/30 border-amber-200 dark:border-amber-800/60"
            }`}
          >
            <div className="font-semibold flex items-center gap-1.5">
              {isOnlineConfigured ? (
                <>
                  <CheckCircle2 className="w-4 h-4 text-[#0B6E52]" />
                  Online Passwordless Verification: Configured
                </>
              ) : (
                <>
                  <ShieldAlert className="w-4 h-4 text-amber-600" />
                  Online Email Verification: Paused (SMTP Unconfigured)
                </>
              )}
            </div>
            <p className="text-[#556965] dark:text-[#8FA39E] leading-relaxed">
              {authCaps?.security_note ||
                "ZENNOFAB stores user-isolated workspaces locally in SQLite and never bypasses email verification silently."}
            </p>
          </div>
        </section>

        {/* System Provenance & Boundaries */}
        <section className="zenno-card p-5 space-y-3">
          <h2 className="text-sm font-semibold">Platform &amp; Runtime Boundaries</h2>
          <div className="grid grid-cols-2 gap-2.5 text-[11px]">
            <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] p-3 border border-[#DCE3E0] dark:border-[#22343A]">
              <div className="text-[#556965]">Platform Release</div>
              <div className="font-semibold mt-0.5">ZENNOFAB v{UI_VERSION_FULL}</div>
            </div>
            <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] p-3 border border-[#DCE3E0] dark:border-[#22343A]">
              <div className="text-[#556965]">Scientific Baseline</div>
              <div className="font-semibold mt-0.5">Preserved Core v5.0.1</div>
            </div>
            <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] p-3 border border-[#DCE3E0] dark:border-[#22343A]">
              <div className="text-[#556965]">Hardware Control</div>
              <div className="font-semibold mt-0.5 text-amber-700 dark:text-amber-300">Disabled (Advisory Only)</div>
            </div>
            <div className="rounded-xl bg-[#F6F8F7] dark:bg-[#0B1214] p-3 border border-[#DCE3E0] dark:border-[#22343A]">
              <div className="text-[#556965]">Transport TLS</div>
              <div className="font-semibold mt-0.5">Loopback / Reverse Proxy</div>
            </div>
          </div>
        </section>
      </div>

      {/* 5-Tier Edition Comparison Table */}
      <section className="zenno-card p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold">ZENNOFAB 4-Tier Edition Matrix</h2>
          <span className="text-[11px] font-mono text-[#0B6E52] dark:text-[#34D399]">Current: {currentEdition}</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-[#DCE3E0] dark:border-[#22343A] text-[11px] text-[#556965]">
                <th className="py-2 pr-3">Tier</th>
                <th className="py-2 pr-3">Scope</th>
                <th className="py-2 pr-3">Navigation Modules</th>
                <th className="py-2 pr-3">Exports</th>
              </tr>
            </thead>
            <tbody>
              {editions.order.map((ed) => {
                const sp = editions.editions[ed];
                const isCur = ed === currentEdition;
                return (
                  <tr
                    key={ed}
                    className={`border-b border-[#DCE3E0]/60 dark:border-[#22343A]/60 ${
                      isCur ? "bg-emerald-50/50 dark:bg-emerald-950/20" : ""
                    }`}
                  >
                    <td className="py-2.5 pr-3 font-semibold font-mono text-[#0B6E52] dark:text-[#34D399] whitespace-nowrap">
                      {sp.id}
                    </td>
                    <td className="py-2.5 pr-3 text-[#0D1B1A] dark:text-[#ECF2F0]">{sp.tagline}</td>
                    <td className="py-2.5 pr-3 font-mono text-[11px]">{sp.nav_sections.length} / 13</td>
                    <td className="py-2.5 pr-3 font-mono text-[11px] uppercase">{sp.export_formats.join(", ")}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <ReadinessAndSbomPanel />
    </div>
  );
};
