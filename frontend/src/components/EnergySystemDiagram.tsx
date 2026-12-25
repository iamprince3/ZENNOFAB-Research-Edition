import React, { useEffect, useState } from "react";
import { AlertTriangle, Pause, Play, RotateCcw, Zap } from "lucide-react";
import type { IntervalFlow } from "../types/zenno";

interface EnergySystemDiagramProps {
  flows: IntervalFlow[];
  dataSource?: string;
  dark?: boolean;
}

const fmtKw = (val: number | null | undefined) =>
  val === null || val === undefined || Number.isNaN(val) ? "—" : `${val.toFixed(2)} kW`;

export const EnergySystemDiagram: React.FC<EnergySystemDiagramProps> = ({ flows, dataSource, dark = false }) => {
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speedMs, setSpeedMs] = useState(1100);

  useEffect(() => {
    setIndex(0);
    setPlaying(false);
  }, [flows.length, dataSource]);

  useEffect(() => {
    if (!playing || flows.length <= 1) return;
    const timer = window.setInterval(() => {
      setIndex((prev) => (prev + 1) % flows.length);
    }, speedMs);
    return () => window.clearInterval(timer);
  }, [playing, flows.length, speedMs]);

  const flow = flows[Math.min(index, Math.max(0, flows.length - 1))];

  if (!flow) {
    return (
      <div className="zenno-card border-dashed p-8 text-center space-y-2">
        <div className="w-10 h-10 rounded-xl bg-[#081F23] text-[#41E6AE] mx-auto flex items-center justify-center">
          <Zap className="w-5 h-5" />
        </div>
        <div className="text-sm font-semibold">Interactive AC Energy System Model Ready</div>
        <p className="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
          Select an imported site energy profile above and click <strong>Run Battery Simulation</strong> to animate interval power flows and SOC trajectories directly from Python ledger results.
        </p>
      </div>
    );
  }

  const solarActive = flow.solar_to_bus_kw > 0.001;
  const exporting = flow.grid_export_kw > 0.001;
  const importing = flow.grid_import_kw > 0.001;
  const gridActive = exporting || importing;
  const gridKw = exporting ? flow.grid_export_kw : flow.grid_import_kw;

  const charging = (flow.battery_charge_kw ?? 0) > 0.001;
  const discharging = (flow.battery_discharge_kw ?? 0) > 0.001;
  const batteryActive = charging || discharging;
  const loadActive = flow.load_served_kw > 0.001;
  const socPct = flow.end_soc !== null ? Math.max(0, Math.min(100, flow.end_soc * 100)) : null;

  const cardFill = dark ? "#0D272B" : "#FFFFFF";
  const cardStroke = dark ? "#1E4347" : "#D1E3E0";
  const titleFill = dark ? "#E6F1F0" : "#081F23";
  const subFill = dark ? "#94A3B8" : "#64748B";
  const inactiveStroke = dark ? "#244347" : "#CBD5E1";

  return (
    <div
      className={`rounded-2xl border p-4 sm:p-5 transition-colors ${
        dark ? "bg-[#0C2428] border-[#193B40] text-slate-100" : "bg-white border-slate-200/80 text-[#101827] shadow-sm"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div>
          <h3 className="text-sm font-semibold tracking-tight flex items-center gap-2">
            Interactive AC Energy System Model
            <span
              className={`text-[11px] px-2 py-0.5 rounded-full font-medium ${
                flow.feasible
                  ? "bg-emerald-500/15 text-[#087F5B] dark:text-[#41E6AE]"
                  : "bg-amber-500/20 text-amber-700"
              }`}
            >
              {flow.feasible ? "Ledger Balanced & Feasible" : "Infeasible Diagnostic Interval"}
            </span>
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            {flow.start_utc.replace("T", " ").slice(0, 16)} UTC → {flow.end_utc.replace("T", " ").slice(11, 16)} UTC
            {dataSource ? ` · ${dataSource}` : ""}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setPlaying((p) => !p)}
            disabled={flows.length <= 1}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-[#081F23] text-white hover:bg-[#102D2C] disabled:opacity-40 transition"
          >
            {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
            {playing ? "Pause" : "Play"}
          </button>
          <button
            type="button"
            onClick={() => {
              setPlaying(false);
              setIndex(0);
            }}
            aria-label="Reset timeline"
            className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-100 text-slate-600"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
          <select
            aria-label="Playback interval speed"
            value={speedMs}
            onChange={(e) => setSpeedMs(Number(e.target.value))}
            className="text-xs border border-slate-200 rounded-lg px-2 py-1.5 bg-transparent"
          >
            <option value={1600}>0.7× Slow</option>
            <option value={1100}>1.0× Normal</option>
            <option value={550}>2.0× Fast</option>
          </select>
        </div>
      </div>

      {/* Pure Vector SVG Diagram driven strictly by computed backend flow values */}
      <div className="w-full overflow-hidden rounded-xl bg-gradient-to-br from-[#F7FAFB] to-[#EEF4F5] dark:from-[#081F23] dark:to-[#0D2A2E] border border-slate-200/70 dark:border-[#1E3F44] p-2">
        <svg
          viewBox="0 0 920 280"
          className="w-full h-auto"
          role="img"
          aria-label="Dynamic AC energy system flow diagram"
        >
          <defs>
            <filter id="zenno-bus-glow" x="-20%" y="-20%" width="140%" height="140%">
              <feDropShadow dx="0" dy="0" stdDeviation="4" floodColor="#41E6AE" floodOpacity="0.28" />
            </filter>
            <marker id="zenno-arrow-g" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#087F5B" />
            </marker>
            <marker id="zenno-arrow-a" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#FFAC32" />
            </marker>
            <marker id="zenno-arrow-b" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="#2563EB" />
            </marker>
          </defs>

          {/* Flow Paths */}
          {/* 1. Solar PV -> AC Bus */}
          <path
            d="M 185 74 H 335 Q 355 74 355 94 V 115 Q 355 128 375 128 H 400"
            fill="none"
            stroke={solarActive ? "#087F5B" : inactiveStroke}
            strokeWidth={solarActive ? 4 : 2.5}
            markerEnd={solarActive ? "url(#zenno-arrow-g)" : undefined}
          />
          {solarActive && (
            <path
              d="M 185 74 H 335 Q 355 74 355 94 V 115 Q 355 128 375 128 H 400"
              fill="none"
              stroke="#41E6AE"
              strokeWidth="4"
              className="flow-animate-fwd"
            />
          )}

          {/* 2. Utility Grid <-> AC Bus */}
          <path
            d="M 185 206 H 335 Q 355 206 355 186 V 165 Q 355 152 375 152 H 400"
            fill="none"
            stroke={exporting ? "#FFAC32" : importing ? "#2563EB" : inactiveStroke}
            strokeWidth={gridActive ? 4 : 2.5}
            markerStart={exporting ? "url(#zenno-arrow-a)" : undefined}
            markerEnd={importing ? "url(#zenno-arrow-b)" : undefined}
          />
          {gridActive && (
            <path
              d="M 185 206 H 335 Q 355 206 355 186 V 165 Q 355 152 375 152 H 400"
              fill="none"
              stroke={exporting ? "#FFD180" : "#60A5FA"}
              strokeWidth="4"
              className={exporting ? "flow-animate-rev" : "flow-animate-fwd"}
            />
          )}

          {/* 3. AC Bus -> Industrial Load */}
          <path
            d="M 520 128 H 545 Q 565 128 565 110 V 94 Q 565 74 585 74 H 735"
            fill="none"
            stroke={loadActive ? (dark ? "#41E6AE" : "#081F23") : inactiveStroke}
            strokeWidth={loadActive ? 4 : 2.5}
            markerEnd={loadActive ? "url(#zenno-arrow-g)" : undefined}
          />
          {loadActive && (
            <path
              d="M 520 128 H 545 Q 565 128 565 110 V 94 Q 565 74 585 74 H 735"
              fill="none"
              stroke="#41E6AE"
              strokeWidth="4"
              className="flow-animate-fwd"
            />
          )}

          {/* 4. AC Bus <-> Energy Storage (charging goes bus->battery, discharging goes battery->bus) */}
          <path
            d="M 520 152 H 545 Q 565 152 565 170 V 186 Q 565 206 585 206 H 735"
            fill="none"
            stroke={discharging ? "#087F5B" : charging ? "#FFAC32" : inactiveStroke}
            strokeWidth={batteryActive ? 4 : 2.5}
            markerStart={discharging ? "url(#zenno-arrow-g)" : undefined}
            markerEnd={charging ? "url(#zenno-arrow-a)" : undefined}
          />
          {batteryActive && (
            <path
              d="M 520 152 H 545 Q 565 152 565 170 V 186 Q 565 206 585 206 H 735"
              fill="none"
              stroke={discharging ? "#41E6AE" : "#FFAC32"}
              strokeWidth="4"
              className={discharging ? "flow-animate-rev" : "flow-animate-fwd"}
            />
          )}

          {/* Node 1: Solar PV */}
          <g transform="translate(22, 22)">
            <rect width="164" height="104" rx="14" fill={cardFill} stroke={solarActive ? "#087F5B" : cardStroke} strokeWidth="1.5" />
            <g transform="translate(14, 18)">
              <polygon points="8,24 22,6 54,6 40,24" fill="#081F23" stroke="#41E6AE" strokeWidth="1.2" />
              <line x1="22" y1="6" x2="14" y2="24" stroke="#41E6AE" strokeWidth="0.9" opacity="0.6" />
              <line x1="38" y1="6" x2="28" y2="24" stroke="#41E6AE" strokeWidth="0.9" opacity="0.6" />
              <line x1="15" y1="15" x2="47" y2="15" stroke="#41E6AE" strokeWidth="0.9" opacity="0.6" />
              <circle cx="52" cy="8" r="5" fill="#FFAC32" opacity="0.85" />
            </g>
            <text x="16" y="64" fontSize="13" fontWeight="700" fill={titleFill}>Solar PV Array</text>
            <text x="16" y="83" fontSize="14" fontWeight="700" fill={dark ? "#41E6AE" : "#087F5B"}>{fmtKw(flow.solar_kw)}</text>
            <text x="16" y="97" fontSize="10" fill={subFill}>Admitted: {fmtKw(flow.solar_to_bus_kw)}</text>
          </g>

          {/* Node 2: Utility Grid */}
          <g transform="translate(22, 154)">
            <rect width="164" height="104" rx="14" fill={cardFill} stroke={gridActive ? (exporting ? "#FFAC32" : "#2563EB") : cardStroke} strokeWidth="1.5" />
            <g transform="translate(18, 12)">
              <path d="M18 32 L26 6 L34 32 M14 16 H38 M12 24 H40" stroke={titleFill} strokeWidth="2" fill="none" strokeLinecap="round" />
            </g>
            <text x="16" y="64" fontSize="13" fontWeight="700" fill={titleFill}>
              {exporting ? "Grid Export" : "Utility Grid"}
            </text>
            <text x="16" y="83" fontSize="14" fontWeight="700" fill={exporting ? "#FFAC32" : (dark ? "#60A5FA" : "#2563EB")}>
              {fmtKw(gridKw)}
            </text>
            <text x="16" y="97" fontSize="10" fill={subFill}>
              {exporting ? "Exporting surplus" : importing ? "Importing to site" : "Zero exchange"}
            </text>
          </g>

          {/* Center Node: Modeled AC Energy Bus */}
          <g transform="translate(400, 92)" filter="url(#zenno-bus-glow)">
            <rect width="120" height="96" rx="16" fill="#081F23" stroke="#41E6AE" strokeWidth="2" />
            <circle cx="60" cy="30" r="13" fill="#102D2C" stroke="#41E6AE" strokeWidth="1.5" className="zenno-pulse-glow" />
            <path d="M56 30 L61 23 L60 29 L65 29 L59 37 L60 31 Z" fill="#41E6AE" />
            <text x="60" y="62" textAnchor="middle" fontSize="12.5" fontWeight="700" fill="#FFFFFF">AC Energy Bus</text>
            <text x="60" y="79" textAnchor="middle" fontSize="10" fill="#41E6AE">
              {flow.balance_ok ? "Residual ≈ 0 kWh" : "Check ledger"}
            </text>
          </g>

          {/* Node 3: Industrial Load */}
          <g transform="translate(734, 22)">
            <rect width="164" height="104" rx="14" fill={cardFill} stroke={loadActive ? "#087F5B" : cardStroke} strokeWidth="1.5" />
            <g transform="translate(16, 12)">
              <path d="M4 32 V16 L16 22 V16 L28 22 V10 H40 V32 Z" fill={dark ? "#1E4B48" : "#102D2C"} />
              <rect x="10" y="25" width="6" height="7" fill="#41E6AE" />
              <rect x="22" y="25" width="6" height="7" fill="#41E6AE" />
            </g>
            <text x="16" y="64" fontSize="13" fontWeight="700" fill={titleFill}>Industrial Load</text>
            <text x="16" y="83" fontSize="14" fontWeight="700" fill={titleFill}>{fmtKw(flow.load_requested_kw)}</text>
            <text x="16" y="97" fontSize="10" fill={subFill}>Served: {fmtKw(flow.load_served_kw)}</text>
          </g>

          {/* Node 4: ZENNO Storage */}
          <g transform="translate(734, 154)">
            <rect width="164" height="104" rx="14" fill={cardFill} stroke={batteryActive ? (charging ? "#FFAC32" : "#087F5B") : cardStroke} strokeWidth="1.5" />
            {/* Live SOC gauge inside battery icon */}
            <g transform="translate(16, 15)">
              <rect x="0" y="2" width="44" height="22" rx="4" fill={dark ? "#081F23" : "#F1F5F9"} stroke={titleFill} strokeWidth="1.6" />
              <rect x="44" y="8" width="4" height="10" rx="1" fill={titleFill} />
              {socPct !== null && (
                <rect x="3" y="5" width={Math.max(2, (38 * socPct) / 100)} height="16" rx="2" fill={charging ? "#FFAC32" : "#087F5B"} />
              )}
            </g>
            <text x="72" y="30" fontSize="14" fontWeight="700" fill={dark ? "#41E6AE" : "#087F5B"}>
              {socPct !== null ? `${socPct.toFixed(1)}%` : "Disabled"}
            </text>
            <text x="16" y="62" fontSize="13" fontWeight="700" fill={titleFill}>ZENNO Storage</text>
            <text x="16" y="81" fontSize="14" fontWeight="700" fill={charging ? "#FFAC32" : (dark ? "#41E6AE" : "#087F5B")}>
              {flow.battery_request_kw > 0 ? `+${flow.battery_request_kw.toFixed(2)} kW` : `${flow.battery_request_kw.toFixed(2)} kW`}
            </text>
            <text x="16" y="96" fontSize="10" fill={subFill}>
              {charging ? "Charging (− AC)" : discharging ? "Discharging (+ AC)" : "Idle"}
            </text>
          </g>

          {/* Inline Flow Labels */}
          <text x="270" y="64" textAnchor="middle" fontSize="11" fontWeight="600" fill={dark ? "#41E6AE" : "#087F5B"}>
            {fmtKw(flow.solar_to_bus_kw)}
          </text>
          <text x="270" y="224" textAnchor="middle" fontSize="11" fontWeight="600" fill={exporting ? "#D97706" : (dark ? "#60A5FA" : "#2563EB")}>
            {exporting ? `Export ${fmtKw(gridKw)}` : `Import ${fmtKw(gridKw)}`}
          </text>
          <text x="645" y="64" textAnchor="middle" fontSize="11" fontWeight="600" fill={dark ? "#E2E8F0" : "#081F23"}>
            {fmtKw(flow.load_served_kw)}
          </text>
          <text x="645" y="224" textAnchor="middle" fontSize="11" fontWeight="600" fill={charging ? "#D97706" : (dark ? "#41E6AE" : "#087F5B")}>
            {charging ? `Charge ${fmtKw(flow.battery_charge_kw)}` : discharging ? `Discharge ${fmtKw(flow.battery_discharge_kw)}` : "Idle 0.00 kW"}
          </text>
        </svg>
      </div>

      {/* Timeline Slider & Telemetry Summary */}
      <div className="mt-3 space-y-2.5">
        <div className="flex items-center gap-3">
          <span className="text-xs font-mono text-slate-500 whitespace-nowrap">
            Interval {index + 1} / {flows.length}
          </span>
          <input
            type="range"
            aria-label="Simulation timeline interval"
            min={0}
            max={Math.max(0, flows.length - 1)}
            value={index}
            onChange={(e) => {
              setPlaying(false);
              setIndex(Number(e.target.value));
            }}
            className="w-full accent-[#087F5B] cursor-pointer"
          />
          <span className="text-xs font-mono text-slate-500 whitespace-nowrap">
            {flow.start_utc.slice(11, 16)} UTC
          </span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
          <div className="rounded-lg bg-slate-50 dark:bg-[#081F23] px-3 py-2 border border-slate-200/70 dark:border-[#193B40]">
            <div className="text-slate-500">Solar Curtailed</div>
            <div className="font-semibold">{fmtKw(flow.curtailed_solar_kw)}</div>
          </div>
          <div className="rounded-lg bg-slate-50 dark:bg-[#081F23] px-3 py-2 border border-slate-200/70 dark:border-[#193B40]">
            <div className="text-slate-500">Conversion Loss</div>
            <div className="font-semibold">{flow.battery_loss_kwh.toFixed(3)} kWh</div>
          </div>
          <div className="rounded-lg bg-slate-50 dark:bg-[#081F23] px-3 py-2 border border-slate-200/70 dark:border-[#193B40]">
            <div className="text-slate-500">Unserved Load</div>
            <div className={`font-semibold ${flow.unserved_load_kwh > 0 ? "text-amber-600" : ""}`}>
              {flow.unserved_load_kwh.toFixed(3)} kWh
            </div>
          </div>
          <div className="rounded-lg bg-slate-50 dark:bg-[#081F23] px-3 py-2 border border-slate-200/70 dark:border-[#193B40]">
            <div className="text-slate-500">Unserved Charge</div>
            <div className={`font-semibold ${flow.unserved_charge_kwh > 0 ? "text-amber-600" : ""}`}>
              {flow.unserved_charge_kwh.toFixed(3)} kWh
            </div>
          </div>
          <div className="rounded-lg bg-slate-50 dark:bg-[#081F23] px-3 py-2 border border-slate-200/70 dark:border-[#193B40]">
            <div className="text-slate-500">Unallocated Surplus</div>
            <div className={`font-semibold ${flow.unallocated_surplus_kwh > 0 ? "text-amber-600" : ""}`}>
              {flow.unallocated_surplus_kwh.toFixed(3)} kWh
            </div>
          </div>
        </div>

        {!flow.feasible && (
          <div className="flex items-start gap-2 rounded-xl bg-amber-50 border border-amber-200 p-2.5 text-xs text-amber-900">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-600" />
            <span>
              Diagnostic interval: site grid limits prevented supplying or exporting the requested flow. Battery SOC and power reflect the requested diagnostic trajectory.
            </span>
          </div>
        )}
      </div>
    </div>
  );
};
