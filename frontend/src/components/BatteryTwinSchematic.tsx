import React, { useEffect, useState } from "react";
import { Pause, Play, RotateCcw } from "lucide-react";

interface BatteryTwinSchematicProps {
  simResult: Record<string, any> | null;
  dark: boolean;
}

export const BatteryTwinSchematic: React.FC<BatteryTwinSchematicProps> = ({ simResult, dark }) => {
  const [frameIdx, setFrameIdx] = useState(0);
  const [playing, setPlaying] = useState(false);

  const times: number[] = simResult?.time_s || [];
  const total = times.length;
  const clampedIdx = total > 0 ? Math.min(frameIdx, total - 1) : 0;

  useEffect(() => {
    setFrameIdx(0);
    setPlaying(false);
  }, [simResult]);

  useEffect(() => {
    if (!playing || total <= 1) return;
    const id = window.setInterval(() => {
      setFrameIdx((prev) => (prev + 1 >= total ? 0 : prev + 1));
    }, 180);
    return () => window.clearInterval(id);
  }, [playing, total]);

  const ecm = simResult?.ecm_params || { model_type: "1RC", r0_ohm: 0.015, r1_ohm: 0.012, c1_farad: 1800, r2_ohm: 0, c2_farad: 0 };
  const socPct = total > 0 ? (simResult!.soc_trace[clampedIdx] * 100).toFixed(1) : "72.0";
  const currentA = total > 0 ? Number(simResult!.current_a[clampedIdx]) : 0;
  const vTerm = total > 0 ? Number(simResult!.terminal_voltage_v[clampedIdx]) : 3.32;
  const ocvV = total > 0 ? Number(simResult!.ocv_v[clampedIdx]) : 3.32;
  const vRc1Mv = total > 0 ? Number(simResult!.v_rc1_v[clampedIdx]) * 1000 : 0;
  const tempC = total > 0 ? Number(simResult!.temperature_c[clampedIdx]) : 25.0;
  const qGenW = total > 0 ? Number(simResult!.heat_generation_w[clampedIdx]) : 0;
  const tSec = total > 0 ? Number(simResult!.time_s[clampedIdx]) : 0;

  const isDischarging = currentA > 0.25;
  const isCharging = currentA < -0.25;
  const flowColor = isDischarging ? "#FFAC32" : isCharging ? "#087F5B" : "#64748B";
  const thermalColor = tempC >= 35 ? "#C2410C" : tempC >= 29 ? "#FFAC32" : "#087F5B";
  const nodeBg = dark ? "#081F23" : "#FFFFFF";
  const strokeMain = dark ? "#193B40" : "#CBD5E1";
  const textMain = dark ? "#F8FAFC" : "#081F23";
  const textMuted = dark ? "#94A3B8" : "#475569";

  return (
    <div className="zenno-card p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="text-xs font-semibold">
            Live {ecm.model_type} Equivalent Circuit &amp; Lumped Electro-Thermal Schematic
          </div>
          <div className="text-[11px] text-slate-500">
            Positive current I_dc &gt; 0 discharges terminal voltage below OCV; I_dc &lt; 0 charges storage.
          </div>
        </div>
        {total > 1 && (
          <div className="flex items-center gap-2 text-xs">
            <button
              type="button"
              onClick={() => setPlaying((p) => !p)}
              className="px-2.5 py-1.5 rounded-lg bg-[#081F23] text-[#41E6AE] inline-flex items-center gap-1 font-medium"
            >
              {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              {playing ? "Pause" : "Play"}
            </button>
            <button
              type="button"
              onClick={() => {
                setPlaying(false);
                setFrameIdx(0);
              }}
              aria-label="Reset replay frame"
              className="p-1.5 rounded-lg border border-slate-300 dark:border-[#193B40]"
            >
              <RotateCcw className="w-3.5 h-3.5" />
            </button>
          </div>
        )}
      </div>

      <svg viewBox="0 0 860 235" className="w-full h-auto" role="img" aria-label="Battery Equivalent Circuit and Lumped Thermal Schematic">
        {/* Outer Battery Cell/String Boundary */}
        <rect x="14" y="14" width="600" height="206" rx="14" fill={dark ? "#0A2226" : "#F8FAFC"} stroke={strokeMain} strokeWidth="1.8" />
        <text x="30" y="36" fill={textMuted} fontSize="11" fontWeight="700">
          EQUIVALENT CIRCUIT NETWORK ({ecm.model_type})
        </text>

        {/* Bottom Return Rail */}
        <line x1="90" y1="184" x2="660" y2="184" stroke={strokeMain} strokeWidth="3" />
        {/* Top Main Current Path */}
        <line x1="90" y1="100" x2="175" y2="100" stroke={flowColor} strokeWidth="3" />
        <line x1="265" y1="100" x2="335" y2="100" stroke={flowColor} strokeWidth="3" />
        <line x1="485" y1="100" x2="660" y2="100" stroke={flowColor} strokeWidth="3" />

        {/* OCV(SOC) Source */}
        <line x1="90" y1="100" x2="90" y2="184" stroke={strokeMain} strokeWidth="2.5" />
        <circle cx="90" cy="142" r="32" fill={nodeBg} stroke="#087F5B" strokeWidth="2.5" />
        <text x="90" y="138" textAnchor="middle" fill={textMain} fontSize="10" fontWeight="700">OCV(SOC)</text>
        <text x="90" y="153" textAnchor="middle" fill="#087F5B" fontSize="11" fontWeight="700">{ocvV.toFixed(3)}V</text>

        {/* SOC Battery Tank Indicator */}
        <rect x="30" y="64" width="34" height="128" rx="6" fill={nodeBg} stroke={strokeMain} strokeWidth="1.5" />
        <rect
          x="33"
          y={67 + (1 - Math.max(0, Math.min(1, Number(socPct) / 100))) * 122}
          width="28"
          height={Math.max(2, (Math.max(0, Math.min(1, Number(socPct) / 100))) * 122)}
          rx="4"
          fill="#41E6AE"
        />
        <text x="47" y="56" textAnchor="middle" fill={textMain} fontSize="10" fontWeight="700">{socPct}%</text>

        {/* R0 Ohmic Resistor */}
        <rect x="175" y="80" width="90" height="40" rx="8" fill={nodeBg} stroke="#0E7490" strokeWidth="2" />
        <text x="220" y="98" textAnchor="middle" fill={textMain} fontSize="11" fontWeight="700">R₀</text>
        <text x="220" y="113" textAnchor="middle" fill={textMuted} fontSize="10">{Number(ecm.r0_ohm).toFixed(4)} Ω</text>

        {/* R1 || C1 Polarization Branch */}
        <rect x="335" y="56" width="150" height="92" rx="10" fill={nodeBg} stroke={ecm.model_type === "Rint" ? strokeMain : "#087F5B"} strokeWidth="2" opacity={ecm.model_type === "Rint" ? 0.45 : 1} />
        <text x="410" y="75" textAnchor="middle" fill={textMain} fontSize="11" fontWeight="700">
          {ecm.model_type === "Rint" ? "RC Disabled (Rint)" : "R₁ || C₁ Tank"}
        </text>
        <text x="410" y="95" textAnchor="middle" fill={textMuted} fontSize="10">
          R₁={Number(ecm.r1_ohm || 0).toFixed(4)} Ω · C₁={Number(ecm.c1_farad || 0).toFixed(0)} F
        </text>
        <text x="410" y="115" textAnchor="middle" fill="#2563EB" fontSize="10" fontWeight="700">
          V_rc1 = {vRc1Mv.toFixed(1)} mV
        </text>
        {ecm.model_type === "2RC" && (
          <text x="410" y="133" textAnchor="middle" fill={textMuted} fontSize="9.5">
            + R₂={Number(ecm.r2_ohm || 0).toFixed(4)} Ω || C₂={Number(ecm.c2_farad || 0).toFixed(0)} F
          </text>
        )}

        {/* Current Arrow + Terminal Voltage Readout */}
        <polygon
          points={isCharging ? "555,92 537,100 555,108" : "560,92 578,100 560,108"}
          fill={flowColor}
          opacity={Math.abs(currentA) > 0.1 ? 1 : 0.25}
        />
        <text x="558" y="82" textAnchor="middle" fill={flowColor} fontSize="11" fontWeight="700">
          {isDischarging ? "DISCHARGE" : isCharging ? "CHARGE" : "REST"} ({currentA.toFixed(1)} A)
        </text>

        <circle cx="660" cy="100" r="6" fill={flowColor} />
        <circle cx="660" cy="184" r="6" fill={strokeMain} />
        <text x="660" y="144" textAnchor="middle" fill={textMain} fontSize="12" fontWeight="700">V_term</text>
        <text x="660" y="160" textAnchor="middle" fill="#087F5B" fontSize="13" fontWeight="800">{vTerm.toFixed(3)} V</text>

        {/* Lumped Thermal Node Box */}
        <rect x="698" y="14" width="148" height="206" rx="14" fill={dark ? "#0A2226" : "#F8FAFC"} stroke={thermalColor} strokeWidth="2.2" />
        <text x="772" y="36" textAnchor="middle" fill={textMuted} fontSize="11" fontWeight="700">THERMAL NODE</text>
        <circle cx="772" cy="96" r="39" fill={nodeBg} stroke={thermalColor} strokeWidth="4" />
        <text x="772" y="94" textAnchor="middle" fill={thermalColor} fontSize="14" fontWeight="800">{tempC.toFixed(2)}°C</text>
        <text x="772" y="110" textAnchor="middle" fill={textMuted} fontSize="8.5">T_cell (Lumped)</text>
        <text x="772" y="154" textAnchor="middle" fill={textMain} fontSize="10.5" fontWeight="600">Q_gen: {qGenW.toFixed(1)} W</text>
        <text x="772" y="173" textAnchor="middle" fill={textMuted} fontSize="9.5">C_th={Number(simResult?.thermal_params?.c_th_j_per_k ?? 1200)} J/K</text>
        <text x="772" y="189" textAnchor="middle" fill={textMuted} fontSize="9.5">R_th={Number(simResult?.thermal_params?.r_th_k_per_w ?? 1.8)} K/W</text>
        <text x="772" y="206" textAnchor="middle" fill={textMuted} fontSize="9.5">t = {tSec.toFixed(0)} s</text>
      </svg>

      {total > 1 && (
        <div className="flex items-center gap-3 text-xs pt-1">
          <span className="text-slate-500 font-mono">Timeline:</span>
          <input
            type="range"
            min={0}
            max={total - 1}
            value={clampedIdx}
            onChange={(e) => {
              setPlaying(false);
              setFrameIdx(Number(e.target.value));
            }}
            aria-label="Digital twin replay timeline"
            className="flex-1 accent-[#087F5B]"
          />
          <span className="font-mono text-slate-600 dark:text-slate-300">
            t={tSec.toFixed(0)}s ({clampedIdx + 1}/{total})
          </span>
        </div>
      )}
    </div>
  );
};
