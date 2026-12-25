import React, { useState } from "react";
import { CheckCircle2, MessageSquarePlus, ShieldAlert, X } from "lucide-react";
import { api } from "../api/client";
import type { EditionId, NavSection } from "../types/zenno";

interface TesterFeedbackModalProps {
  open: boolean;
  onClose: () => void;
  activeNav: NavSection;
  currentEdition: EditionId;
  projectId?: string | null;
}

export const TesterFeedbackModal: React.FC<TesterFeedbackModalProps> = ({
  open,
  onClose,
  activeNav,
  currentEdition,
  projectId,
}) => {
  const [category, setCategory] = useState("mathematical_error");
  const [severity, setSeverity] = useState("medium");
  const [expectedBehavior, setExpectedBehavior] = useState("");
  const [actualBehavior, setActualBehavior] = useState("");
  const [reproSteps, setReproSteps] = useState("");
  const [runId, setRunId] = useState("");
  const [consent, setConsent] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submittedId, setSubmittedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!expectedBehavior.trim() || !actualBehavior.trim()) {
      setError("Please describe both expected and observed behavior.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const res = await api.submitFeedback({
        project_id: projectId || null,
        module: activeNav,
        category,
        severity,
        expected_behavior: expectedBehavior.trim(),
        actual_behavior: actualBehavior.trim(),
        repro_steps: reproSteps.trim(),
        run_id: runId.trim() || null,
        consent_attach_diagnostics: consent,
        edition: currentEdition,
        route: `/${activeNav}`,
        user_agent: consent && typeof navigator !== "undefined" ? navigator.userAgent : null,
      });
      setSubmittedId(res.feedback?.id || "recorded");
    } catch (err: any) {
      setError(err?.message || "Failed to submit feedback.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#10171C]/60 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        data-testid="tester-feedback-modal"
        className="w-full max-w-lg rounded-2xl border border-[#DCE3E0] dark:border-[#22343A] bg-white dark:bg-[#131E22] shadow-2xl p-5 space-y-4 text-xs"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#0B6E52] dark:text-[#34D399]">
              <MessageSquarePlus className="w-3.5 h-3.5" />
              Structured Beta Feedback (Section 12)
            </div>
            <h2 className="text-base font-display font-semibold mt-0.5">Report Observation or Defect</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close feedback dialog"
            className="p-1 text-[#556965] hover:text-[#0D1B1A] dark:hover:text-white cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {submittedId ? (
          <div className="rounded-xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800/50 p-4 space-y-2">
            <div className="flex items-center gap-2 font-semibold text-[#0B6E52] dark:text-[#34D399]">
              <CheckCircle2 className="w-4 h-4" />
              Feedback Recorded Locally ({submittedId})
            </div>
            <p className="text-[#556965] dark:text-[#8FA39E]">
              Stored in project-isolated local SQLite (`tester_feedback`) without credentials or cookies.
            </p>
            <div className="pt-2 flex justify-end">
              <button
                type="button"
                onClick={() => {
                  setSubmittedId(null);
                  setExpectedBehavior("");
                  setActualBehavior("");
                  setReproSteps("");
                  onClose();
                }}
                className="zenno-btn-primary px-3.5 py-1.5"
              >
                Done
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-3">
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] font-semibold text-[#556965] mb-1">Category</label>
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="w-full rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] px-2.5 py-1.5"
                >
                  <option value="mathematical_error">Mathematical Error</option>
                  <option value="scientific_limitation">Scientific Limitation</option>
                  <option value="software_bug">Software Bug</option>
                  <option value="data_integrity">Data Integrity Issue</option>
                  <option value="ui_ux_issue">UI/UX Issue</option>
                  <option value="performance_issue">Performance Issue</option>
                  <option value="feature_suggestion">Feature Suggestion</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-[#556965] mb-1">Severity</label>
                <select
                  value={severity}
                  onChange={(e) => setSeverity(e.target.value)}
                  className="w-full rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] px-2.5 py-1.5"
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="critical">Critical / Blocker</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-[#556965] mb-1">Expected Behavior *</label>
              <textarea
                rows={2}
                value={expectedBehavior}
                onChange={(e) => setExpectedBehavior(e.target.value)}
                placeholder="What engineering output or UI state did you expect?"
                className="w-full rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] px-2.5 py-1.5"
              />
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-[#556965] mb-1">Observed Behavior *</label>
              <textarea
                rows={2}
                value={actualBehavior}
                onChange={(e) => setActualBehavior(e.target.value)}
                placeholder="What actually occurred?"
                className="w-full rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] px-2.5 py-1.5"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div>
                <label className="block text-[11px] font-semibold text-[#556965] mb-1">Run ID (optional)</label>
                <input
                  value={runId}
                  onChange={(e) => setRunId(e.target.value)}
                  placeholder="e.g. ana_1234abcd"
                  className="w-full rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] px-2.5 py-1.5 font-mono"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-[#556965] mb-1">Context</label>
                <div className="px-2.5 py-1.5 rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] font-mono text-[11px] text-[#556965]">
                  {activeNav} · {currentEdition}
                </div>
              </div>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-[#556965] mb-1">Steps to Reproduce</label>
              <input
                value={reproSteps}
                onChange={(e) => setReproSteps(e.target.value)}
                placeholder="1. Open tab -> 2. Select dataset -> 3. Run..."
                className="w-full rounded-lg border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] px-2.5 py-1.5"
              />
            </div>

            <label className="flex items-start gap-2 rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F6F8F7] dark:bg-[#0B1214] p-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
                className="mt-0.5"
              />
              <span className="text-[11px] text-[#556965] dark:text-[#8FA39E]">
                Consent to attach sanitized diagnostics (route, edition, user-agent). Zero secrets, API tokens, or raw cookies are ever included.
              </span>
            </label>

            {error && (
              <div className="flex items-center gap-1.5 text-red-600 text-[11px] font-medium">
                <ShieldAlert className="w-3.5 h-3.5" />
                {error}
              </div>
            )}

            <div className="flex items-center justify-end gap-2 pt-1">
              <button type="button" onClick={onClose} className="zenno-btn-secondary px-3 py-1.5">
                Cancel
              </button>
              <button type="submit" disabled={submitting} className="zenno-btn-primary px-3.5 py-1.5">
                {submitting ? "Submitting..." : "Submit Feedback"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
