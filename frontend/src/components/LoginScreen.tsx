import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { ArrowRight, CheckCircle2, Film, KeyRound, Lock, Mail, ShieldAlert, ShieldCheck, Sparkles, UserPlus } from "lucide-react";
import { api, setAuthToken } from "../api/client";
import type { AuthCapabilities, AuthSession, LocalProfileSummary } from "../types/zenno";
import { ZennoLogo } from "./ZennoLogo";

interface LoginScreenProps {
  capabilities: AuthCapabilities | null;
  onAuthenticated: (session: AuthSession) => void;
  onReplayIntro?: () => void;
}

export const LoginScreen: React.FC<LoginScreenProps> = ({ capabilities, onAuthenticated, onReplayIntro }) => {
  const [mode, setMode] = useState<"online" | "local">("online");
  const [profiles, setProfiles] = useState<LocalProfileSummary[]>([]);
  const [displayName, setDisplayName] = useState("");
  const [org, setOrg] = useState("");
  const [roleTitle, setRoleTitle] = useState("");

  const [email, setEmail] = useState("");
  const [challengeId, setChallengeId] = useState<string | null>(null);
  const [otp, setOtp] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const localAllowed = capabilities ? capabilities.local_mode_enabled : true;

  useEffect(() => {
    if (!localAllowed) {
      setMode("online");
      return;
    }
    api.listLocalProfiles().then((res) => setProfiles(res.profiles)).catch(() => {});
  }, [localAllowed]);

  const handleCreateLocal = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res = await api.createLocalProfile({
        display_name: displayName,
        organization: org,
        role_title: roleTitle,
      });
      setAuthToken(res.session_token);
      onAuthenticated(res);
    } catch (err: any) {
      setError(err.message || "Failed to create local profile.");
    } finally {
      setBusy(false);
    }
  };

  const handleSelectLocal = async (userId: string) => {
    setError(null);
    setBusy(true);
    try {
      const res = await api.loginLocalProfile(userId);
      setAuthToken(res.session_token);
      onAuthenticated(res);
    } catch (err: any) {
      setError(err.message || "Failed to open local profile.");
    } finally {
      setBusy(false);
    }
  };

  const handleRequestOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const res = await api.requestOnlineOtp(email);
      setChallengeId(res.challenge_id);
      setNotice(`One-time verification code & sign-in link sent to ${res.email}.`);
    } catch (err: any) {
      setError(err.message || "Unable to send verification code.");
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!challengeId) return;
    setError(null);
    setBusy(true);
    try {
      const res = await api.verifyOnlineOtp({ challenge_id: challengeId, otp_code: otp });
      setAuthToken(res.session_token);
      onAuthenticated(res);
    } catch (err: any) {
      setError(err.message || "Verification failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F6F8F7] text-[#0D1B1A] flex items-center justify-center p-4 sm:p-8 relative overflow-hidden">
      <div className="pointer-events-none absolute inset-0 overflow-hidden">
        <div className="absolute -top-40 right-0 w-[34rem] h-[34rem] rounded-full bg-emerald-200/40 blur-3xl" />
        <div className="absolute -bottom-40 -left-20 w-[30rem] h-[30rem] rounded-full bg-teal-200/35 blur-3xl" />
      </div>

      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
        className="relative z-10 w-full max-w-5xl grid grid-cols-1 lg:grid-cols-12 rounded-3xl overflow-hidden bg-white border border-[#DCE3E0] shadow-[0_24px_64px_-20px_rgba(13,27,26,0.12)]"
      >
        {/* Left Identity Column */}
        <div className="lg:col-span-5 p-7 sm:p-10 bg-gradient-to-b from-[#F9FBFA] to-[#EEF4F1] flex flex-col justify-between border-b lg:border-b-0 lg:border-r border-[#DCE3E0]">
          <div>
            <ZennoLogo size={64} animated />
            <div className="mt-8 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-white border border-[#DCE3E0] text-[10px] font-semibold uppercase tracking-wider text-[#0B6E52]">
              <Sparkles className="w-3 h-3" />
              Engineering Decision Assurance
            </div>
            <h1 className="mt-4 text-2xl sm:text-3xl font-display font-semibold tracking-tight text-[#0D1B1A] leading-tight">
              Precision BESS, Grid &amp; Digital Twin Intelligence
            </h1>
            <p className="mt-3 text-sm text-[#556965] leading-relaxed">
              Deterministic AC energy ledgers, HiGHS dispatch optimization, multi-model uncertainty assurance, and verifiable deliverable reporting — with zero silent synthetic fallbacks.
            </p>
          </div>

          <div className="mt-8 space-y-3 text-xs text-[#556965]">
            <div className="flex items-start gap-2.5 bg-white rounded-2xl p-3.5 border border-[#DCE3E0]">
              <ShieldCheck className="w-4 h-4 text-[#0B6E52] shrink-0 mt-0.5" />
              <span>
                Research and engineering decision-support prototype. Deterministic Python compute (SciPy/HiGHS, scikit-learn, AC Energy Ledger) with user-isolated persistence.
              </span>
            </div>
            <div className="flex items-center justify-between gap-2 pt-1">
              <span className="text-[11px] text-[#556965]">Owner: Prince Kumar</span>
              {onReplayIntro && (
                <button
                  type="button"
                  onClick={onReplayIntro}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-white hover:bg-emerald-50 border border-[#DCE3E0] px-3 py-1.5 text-[11px] font-semibold text-[#0B6E52] transition cursor-pointer"
                >
                  <Film className="w-3.5 h-3.5" />
                  Replay 7.5s Intro
                </button>
              )}
            </div>
          </div>
        </div>

        {/* Right Sign-In Surface */}
        <div className="lg:col-span-7 p-7 sm:p-10 bg-white text-[#0D1B1A]">
          <div className="flex rounded-xl bg-[#EEF2F1] p-1 mb-6 relative">
            <button
              type="button"
              onClick={() => {
                setMode("online");
                setError(null);
              }}
              className={`relative flex-1 py-2 px-3 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
                mode === "online" ? "text-[#0D1B1A]" : "text-[#556965] hover:text-[#0D1B1A]"
              }`}
            >
              {mode === "online" && (
                <motion.span
                  layoutId="zennofab-login-mode"
                  transition={{ type: "spring", stiffness: 420, damping: 32 }}
                  className="absolute inset-0 rounded-lg bg-white shadow-sm border border-[#DCE3E0]/70"
                />
              )}
              <span className="relative z-10 inline-flex items-center justify-center gap-1.5">
                <Mail className="w-3.5 h-3.5 text-[#0B6E52]" />
                Email Access (OTP / Link)
              </span>
            </button>
            {localAllowed && (
              <button
                type="button"
                onClick={() => {
                  setMode("local");
                  setError(null);
                }}
                className={`relative flex-1 py-2 px-3 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
                  mode === "local" ? "text-[#0D1B1A]" : "text-[#556965] hover:text-[#0D1B1A]"
                }`}
              >
                {mode === "local" && (
                  <motion.span
                    layoutId="zennofab-login-mode"
                    transition={{ type: "spring", stiffness: 420, damping: 32 }}
                    className="absolute inset-0 rounded-lg bg-white shadow-sm border border-[#DCE3E0]/70"
                  />
                )}
                <span className="relative z-10 inline-flex items-center justify-center gap-1.5">
                  <Lock className="w-3.5 h-3.5 text-[#556965]" />
                  Local Workstation
                </span>
              </button>
            )}
          </div>

          {error && (
            <div className="mb-4 rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-xs text-red-800">
              {error}
            </div>
          )}
          {notice && (
            <div className="mb-4 rounded-xl bg-emerald-50 border border-emerald-200 px-3.5 py-2.5 text-xs text-emerald-900 flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-[#0B6E52] shrink-0" />
              <span>{notice}</span>
            </div>
          )}

          {mode === "online" ? (
            <div className="space-y-4">
              {!capabilities?.online_mode_enabled ? (
                <div className="rounded-2xl bg-[#F8FAF9] border border-[#DCE3E0] p-5 space-y-4">
                  <div className="flex items-start gap-3">
                    <div className="p-2 rounded-xl bg-amber-50 border border-amber-200 text-amber-700 shrink-0">
                      <ShieldAlert className="w-4 h-4" />
                    </div>
                    <div>
                      <div className="font-semibold text-sm text-[#0D1B1A]">
                        Passwordless Email Ready — SMTP Not Configured on Local Host
                      </div>
                      <p className="mt-1 text-xs text-[#556965] leading-relaxed">
                        {capabilities?.online_disabled_reason ||
                          "SMTP mail delivery is not configured in this offline workstation environment, so email OTP verification is paused safely without any fake bypass."}
                      </p>
                    </div>
                  </div>

                  <div className="rounded-xl bg-white border border-[#DCE3E0] p-4 space-y-3">
                      <div className="text-xs font-semibold text-[#0D1B1A]">
                        {localAllowed ? "Workstation Access Options" : "Public Hosted Authentication Blocker"}
                      </div>
                      {localAllowed && (
                        <div className="flex flex-wrap gap-2.5">
                          <button
                            type="button"
                            onClick={() => setMode("local")}
                            className="zenno-btn-primary px-4 py-2 text-xs"
                          >
                            Open Local Workstation Profile
                            <ArrowRight className="w-3.5 h-3.5" />
                          </button>
                          {profiles.length > 0 && (
                            <button
                              type="button"
                              disabled={busy}
                              onClick={() => handleSelectLocal(profiles[0].id)}
                              className="zenno-btn-secondary px-4 py-2 text-xs"
                            >
                              Quick Resume: {profiles[0].display_name}
                            </button>
                          )}
                        </div>
                      )}
                    <details className="text-[11px] text-[#556965] pt-1">
                      <summary className="cursor-pointer font-semibold text-[#0D1B1A]">
                        Administrator SMTP Configuration (Online Mode)
                      </summary>
                      <p className="mt-1.5 leading-relaxed">
                        Configure <code>ZENNO_SMTP_HOST</code>, <code>ZENNO_SMTP_PORT</code>, <code>ZENNO_SMTP_SENDER</code>, and credentials per <code>AUTHENTICATION_SETUP.md</code> to enable live OTP codes &amp; magic links.
                      </p>
                    </details>
                  </div>
                </div>
              ) : !challengeId ? (
                <form onSubmit={handleRequestOtp} className="space-y-4 bg-[#F8FAF9] p-5 rounded-2xl border border-[#DCE3E0]">
                  <div className="flex items-center gap-2 text-xs font-semibold text-[#0D1B1A]">
                    <Mail className="w-4 h-4 text-[#0B6E52]" />
                    Sign in with Verified Email
                  </div>
                  <p className="text-xs text-[#556965]">
                    Enter your engineering email address to receive a one-time 6-digit OTP verification code or magic sign-in link.
                  </p>
                  <input
                    type="email"
                    required
                    placeholder="engineer@company.com"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="zenno-input w-full px-3.5 py-2.5 text-sm"
                  />
                  <button type="submit" disabled={busy} className="zenno-btn-primary w-full py-2.5 text-sm">
                    Send Verification Code
                    <ArrowRight className="w-4 h-4" />
                  </button>
                </form>
              ) : (
                <form onSubmit={handleVerifyOtp} className="space-y-4 bg-[#F8FAF9] p-5 rounded-2xl border border-[#DCE3E0]">
                  <div className="flex items-center gap-2 text-xs font-semibold text-[#0D1B1A]">
                    <KeyRound className="w-4 h-4 text-[#0B6E52]" />
                    Enter Verification Code
                  </div>
                  <input
                    type="text"
                    required
                    placeholder="6-digit OTP"
                    value={otp}
                    onChange={(e) => setOtp(e.target.value)}
                    className="zenno-input w-full px-3.5 py-2.5 text-sm tracking-widest font-mono"
                  />
                  <div className="flex gap-2">
                    <button type="submit" disabled={busy} className="zenno-btn-primary flex-1 py-2.5 text-sm">
                      Verify &amp; Enter ZENNOFAB
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setChallengeId(null);
                        setOtp("");
                      }}
                      className="zenno-btn-secondary px-4 text-xs"
                    >
                      Back
                    </button>
                  </div>
                </form>
              )}
            </div>
          ) : (
            <div className="space-y-5">
              {profiles.length > 0 && (
                <div>
                  <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#556965] mb-2">
                    Saved Local Profiles
                  </h2>
                  <div className="space-y-2 max-h-40 overflow-y-auto pr-1">
                    {profiles.map((p) => (
                      <button
                        key={p.id}
                        type="button"
                        disabled={busy}
                        onClick={() => handleSelectLocal(p.id)}
                        className="w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl bg-[#F8FAF9] border border-[#DCE3E0] hover:border-[#0B6E52] hover:bg-white text-left transition group cursor-pointer"
                      >
                        <div>
                          <div className="text-sm font-semibold text-[#0D1B1A]">{p.display_name}</div>
                          <div className="text-[11px] text-[#556965]">
                            {[p.role_title, p.organization].filter(Boolean).join(" · ") || "Local Engineering Profile"}
                          </div>
                        </div>
                        <ArrowRight className="w-4 h-4 text-[#556965] group-hover:text-[#0B6E52]" />
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <form onSubmit={handleCreateLocal} className="space-y-3 bg-[#F8FAF9] p-4 rounded-2xl border border-[#DCE3E0]">
                <div className="flex items-center gap-2 text-xs font-semibold text-[#0D1B1A]">
                  <UserPlus className="w-4 h-4 text-[#0B6E52]" />
                  Create Isolated Local Profile
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#0D1B1A] mb-1">Engineer / Researcher Name *</label>
                  <input
                    type="text"
                    required
                    minLength={2}
                    maxLength={64}
                    placeholder="e.g., Prince Kumar"
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    className="zenno-input w-full px-3 py-2 text-sm"
                  />
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-[#0D1B1A] mb-1">Role (optional)</label>
                    <input
                      type="text"
                      placeholder="e.g., Systems Architect"
                      value={roleTitle}
                      onChange={(e) => setRoleTitle(e.target.value)}
                      className="zenno-input w-full px-3 py-2 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-[#0D1B1A] mb-1">Organization (optional)</label>
                    <input
                      type="text"
                      placeholder="e.g., Energy Lab"
                      value={org}
                      onChange={(e) => setOrg(e.target.value)}
                      className="zenno-input w-full px-3 py-2 text-sm"
                    />
                  </div>
                </div>
                <button type="submit" disabled={busy} className="zenno-btn-primary w-full mt-1 py-2.5 text-sm">
                  Open Offline Workstation
                  <ArrowRight className="w-4 h-4" />
                </button>
              </form>
            </div>
          )}
        </div>
      </motion.div>
    </div>
  );
};
