import React, { useEffect, useId, useRef, useState } from "react";
import { Info, X } from "lucide-react";
import type { GlossaryEntry } from "../types/zenno";

interface InfoTipProps {
  entry?: GlossaryEntry;
  fallbackTitle?: string;
  fallbackText?: string;
}

export const InfoTip: React.FC<InfoTipProps> = ({ entry, fallbackTitle, fallbackText }) => {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLSpanElement>(null);
  const tipId = useId();

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent | TouchEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("touchstart", onDocClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("touchstart", onDocClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!entry && !fallbackText) return null;

  return (
    <span
      ref={wrapRef}
      className="relative inline-flex items-center align-middle ml-1.5"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        aria-label={`Explain ${entry?.label || fallbackTitle || "parameter"}`}
        aria-expanded={open}
        aria-describedby={open ? tipId : undefined}
        onClick={(e) => {
          e.preventDefault();
          e.stopPropagation();
          setOpen((v) => !v);
        }}
        onFocus={() => setOpen(true)}
        onBlur={(e) => {
          if (!wrapRef.current?.contains(e.relatedTarget as Node)) {
            setOpen(false);
          }
        }}
        className="w-4 h-4 rounded-full inline-flex items-center justify-center text-[#087F5B] bg-emerald-50 border border-emerald-200 hover:bg-emerald-100 focus:outline-none focus:ring-2 focus:ring-[#41E6AE] transition-colors"
      >
        <Info className="w-2.5 h-2.5" />
      </button>

      {open && (
        <div
          id={tipId}
          role="tooltip"
          className="fixed sm:absolute z-50 left-4 right-4 sm:left-1/2 sm:right-auto sm:-translate-x-1/2 top-auto bottom-4 sm:bottom-full sm:mb-2 w-auto sm:w-80 rounded-xl bg-[#081F23] text-slate-100 p-3.5 shadow-2xl border border-[#102D2C] text-xs leading-relaxed"
        >
          <div className="flex items-start justify-between gap-2 mb-1.5">
            <span className="font-semibold text-[#41E6AE]">{entry?.label || fallbackTitle}</span>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="sm:hidden text-slate-400 hover:text-white"
              aria-label="Close parameter explanation"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
          {entry ? (
            <div className="space-y-1.5">
              <p className="text-slate-100">{entry.meaning}</p>
              <p className="text-slate-300">
                <strong className="text-white">Why it matters:</strong> {entry.why_it_matters}
              </p>
              <div className="grid grid-cols-2 gap-1.5 pt-1 border-t border-white/10 text-[11px]">
                <div>
                  <span className="text-slate-400">Unit:</span> <span className="text-[#41E6AE]">{entry.unit}</span>
                </div>
                <div>
                  <span className="text-slate-400">Example:</span> <span className="text-[#FFAC32]">{entry.example}</span>
                </div>
              </div>
              <p className="text-[11px] text-slate-300">
                <strong className="text-slate-200">Where to find:</strong> {entry.source_hint}
              </p>
              <p className="text-[11px] text-slate-300">
                <strong className="text-slate-200">Valid range:</strong> {entry.valid_range}
              </p>
              <p className="text-[11px] text-emerald-200/90">
                <strong className="text-[#41E6AE]">Model effect:</strong> {entry.calculation_effect}
              </p>
            </div>
          ) : (
            <p className="text-slate-200">{fallbackText}</p>
          )}
        </div>
      )}
    </span>
  );
};
