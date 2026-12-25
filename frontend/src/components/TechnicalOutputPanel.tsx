import React, { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, Check, ChevronDown, ChevronRight, Code2, Copy, Download, History, ShieldAlert, Sparkles } from "lucide-react";

export interface AuditEntry {
  id: string;
  timestamp: string;
  actor: string;
  action: string;
  scope?: string;
  summary: string;
}

interface TechnicalOutputPanelProps {
  title?: string;
  summaryContent: React.ReactNode;
  rawPayload: unknown;
  limitations?: string[];
  auditTrail?: AuditEntry[];
  downloadFilename?: string;
  defaultRawExpanded?: boolean;
}

export const TechnicalOutputPanel: React.FC<TechnicalOutputPanelProps> = ({
  title,
  summaryContent,
  rawPayload,
  limitations = [],
  auditTrail = [],
  downloadFilename = "zenno-execution-output.json",
  defaultRawExpanded = false,
}) => {
  const [tab, setTab] = useState<"summary" | "technical" | "limitations" | "audit">("summary");
  const [rawExpanded, setRawExpanded] = useState(defaultRawExpanded);
  const [copied, setCopied] = useState(false);

  const jsonString = React.useMemo(() => JSON.stringify(rawPayload, null, 2), [rawPayload]);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(jsonString);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Fallback ignored if clipboard blocked in restricted context
    }
  };

  const handleDownload = () => {
    const blob = new Blob([jsonString], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = downloadFilename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const tabs: Array<{ id: "summary" | "technical" | "limitations" | "audit"; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { id: "summary", label: "Summary", icon: Sparkles },
    { id: "technical", label: "Technical Output", icon: Code2 },
    { id: "limitations", label: `Limitations (${limitations.length})`, icon: ShieldAlert },
    { id: "audit", label: `Audit Trail (${auditTrail.length})`, icon: History },
  ];

  return (
    <div className="zenno-card overflow-hidden">
      <div className="px-4 sm:px-5 py-3 border-b border-slate-200/80 dark:border-[#193B40] flex flex-wrap items-center justify-between gap-3 bg-slate-50/70 dark:bg-[#081F23]/60">
        {title && <h3 className="text-sm font-semibold tracking-tight">{title}</h3>}
        <div role="tablist" className="inline-flex flex-wrap items-center gap-1 rounded-xl bg-slate-200/70 dark:bg-[#061518] p-1">
          {tabs.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setTab(t.id)}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[11px] font-semibold transition cursor-pointer ${
                  active
                    ? "bg-[#081F23] text-[#41E6AE] shadow-sm"
                    : "text-slate-600 dark:text-slate-300 hover:text-[#081F23] dark:hover:text-white"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="p-4 sm:p-5">
        <AnimatePresence mode="wait">
          {tab === "summary" && (
            <motion.div
              key="summary"
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.16 }}
            >
              {summaryContent}
            </motion.div>
          )}

          {tab === "technical" && (
            <motion.div
              key="technical"
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.16 }}
              className="space-y-3 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={() => setRawExpanded((v) => !v)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 dark:border-[#193B40] px-3 py-1.5 font-semibold hover:bg-slate-50 dark:hover:bg-white/5 transition cursor-pointer"
                >
                  {rawExpanded ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                  {rawExpanded ? "Hide Raw Execution Payload" : "Reveal Raw Execution Payload"}
                </button>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleCopy}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 dark:border-[#193B40] px-3 py-1.5 font-semibold hover:bg-slate-50 dark:hover:bg-white/5 transition cursor-pointer"
                  >
                    {copied ? <Check className="w-3.5 h-3.5 text-[#087F5B]" /> : <Copy className="w-3.5 h-3.5" />}
                    {copied ? "Copied JSON" : "Copy JSON"}
                  </button>
                  <button
                    type="button"
                    onClick={handleDownload}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#081F23] text-[#41E6AE] hover:bg-[#102D2C] px-3 py-1.5 font-semibold transition cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5" />
                    Download JSON
                  </button>
                </div>
              </div>

              {rawExpanded ? (
                <pre className="rounded-xl bg-[#081F23] text-emerald-100 p-4 text-[11px] font-mono overflow-x-auto max-h-96 border border-[#193B40]">
                  {jsonString}
                </pre>
              ) : (
                <div className="rounded-xl border border-dashed border-slate-300 dark:border-[#193B40] p-4 text-slate-500 dark:text-slate-400">
                  Raw JSON payload collapsed by default to keep results readable ({jsonString.length.toLocaleString()} bytes). Expand above or download for offline replay.
                </div>
              )}
            </motion.div>
          )}

          {tab === "limitations" && (
            <motion.div
              key="limitations"
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.16 }}
              className="rounded-xl bg-amber-50/80 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800/50 p-4 text-xs text-amber-950 dark:text-amber-100 space-y-2"
            >
              <div className="font-semibold flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4 text-amber-600 dark:text-amber-400" />
                Scope, Assumptions & Limitations
              </div>
              {limitations.length > 0 ? (
                <ul className="list-disc pl-5 space-y-1">
                  {limitations.map((lim, i) => (
                    <li key={i}>{lim}</li>
                  ))}
                </ul>
              ) : (
                <p>No additional limitations reported for this execution record.</p>
              )}
            </motion.div>
          )}

          {tab === "audit" && (
            <motion.div
              key="audit"
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -4 }}
              transition={{ duration: 0.16 }}
              className="space-y-2 text-xs"
            >
              {auditTrail.length === 0 ? (
                <p className="text-slate-500 dark:text-slate-400">
                  No supplementary audit trail entries recorded for this selection yet.
                </p>
              ) : (
                auditTrail.map((entry) => (
                  <div
                    key={entry.id}
                    className="rounded-xl bg-slate-50 dark:bg-[#081F23] border border-slate-200/80 dark:border-[#193B40] p-3 flex flex-wrap items-start justify-between gap-2"
                  >
                    <div>
                      <div className="font-semibold flex items-center gap-2">
                        <span>{entry.actor}</span>
                        <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-emerald-500/10 text-[#087F5B] dark:text-[#41E6AE]">
                          {entry.action}
                        </span>
                        {entry.scope && (
                          <span className="font-mono text-[10px] text-slate-500">{entry.scope}</span>
                        )}
                      </div>
                      <p className="text-slate-600 dark:text-slate-300 mt-1">{entry.summary}</p>
                    </div>
                    <span className="text-[11px] font-mono text-slate-500 shrink-0">
                      {entry.timestamp.slice(0, 19).replace("T", " ")} UTC
                    </span>
                  </div>
                ))
              )}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
};
