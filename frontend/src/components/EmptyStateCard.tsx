import React from "react";
import { motion } from "framer-motion";
import { ArrowRight } from "lucide-react";

interface EmptyStateCardProps {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  description: string;
  steps?: string[];
  actionLabel?: string;
  onAction?: () => void;
  secondaryLabel?: string;
  onSecondary?: () => void;
}

export const EmptyStateCard: React.FC<EmptyStateCardProps> = ({
  icon: Icon,
  title,
  description,
  steps,
  actionLabel,
  onAction,
  secondaryLabel,
  onSecondary,
}) => (
  <motion.div
    initial={{ opacity: 0, y: 8 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.22 }}
    className="zenno-card p-6 sm:p-8 flex flex-col items-start gap-4 max-w-2xl mx-auto"
  >
    <div className="flex items-center gap-3">
      <div className="w-10 h-10 rounded-xl bg-[#081F23] text-[#41E6AE] border border-[#087F5B]/40 flex items-center justify-center shrink-0">
        <Icon className="w-5 h-5" />
      </div>
      <div>
        <h3 className="text-sm sm:text-base font-semibold tracking-tight">{title}</h3>
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{description}</p>
      </div>
    </div>

    {steps && steps.length > 0 && (
      <div className="w-full grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1">
        {steps.map((s, idx) => (
          <div
            key={s}
            className="rounded-xl bg-slate-50 dark:bg-[#081F23] border border-slate-200/80 dark:border-[#193B40] px-3 py-2 text-[11px] flex items-center gap-2"
          >
            <span className="w-5 h-5 rounded-full bg-[#087F5B]/15 text-[#087F5B] dark:text-[#41E6AE] font-semibold inline-flex items-center justify-center shrink-0">
              {idx + 1}
            </span>
            <span className="text-slate-700 dark:text-slate-200 font-medium">{s}</span>
          </div>
        ))}
      </div>
    )}

    {(actionLabel || secondaryLabel) && (
      <div className="flex flex-wrap items-center gap-2.5 pt-1">
        {actionLabel && onAction && (
          <motion.button
            whileTap={{ scale: 0.98 }}
            type="button"
            onClick={onAction}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-4 py-2 text-xs font-semibold transition cursor-pointer"
          >
            {actionLabel}
            <ArrowRight className="w-3.5 h-3.5" />
          </motion.button>
        )}
        {secondaryLabel && onSecondary && (
          <button
            type="button"
            onClick={onSecondary}
            className="rounded-xl border border-slate-300 dark:border-[#193B40] hover:bg-slate-100 dark:hover:bg-white/5 px-4 py-2 text-xs font-medium transition cursor-pointer"
          >
            {secondaryLabel}
          </button>
        )}
      </div>
    )}
  </motion.div>
);
