import React, { useEffect, useMemo, useState } from "react";
import { motion } from "framer-motion";
import { Database, Flame, Loader2, Play, SlidersHorizontal } from "lucide-react";
import { api, formatMoney } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { InfoTip } from "../components/InfoTip";
import { PlotlyChart } from "../components/PlotlyChart";
import type { AnalysisSummary, DatasetSummary, GlossaryEntry, NavSection, Project } from "../types/zenno";

interface OptimizationProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  glossary: Record<string, GlossaryEntry>;
  dark: boolean;
  onNavigate?: (section: NavSection) => void;
  onAnalysisCreated: (analysis: AnalysisSummary) => Promise<void>;
}

export const OptimizationWorkspace: React.FC<OptimizationProps> = ({
  project,
  datasets,
  analyses,
  glossary,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const siteDatasets = datasets.filter((d) => d.dataset_kind === "site_energy");
  const [dsId, setDsId] = useState(siteDatasets[0]?.id || "");
  const [subTab, setSubTab] = useState<"dispatch" | "degradation">("dispatch");
  const [terminalSocPct, setTerminalSocPct] = useState(
    () => (project?.battery_config?.initial_soc ?? 0.5) * 100
  );
  const [tariffKind, setTariffKind] = useState(project?.tariff_config?.tariff_kind || "Custom INR");
  const [offPeak, setOffPeak] = useState(project?.tariff_config?.off_peak ?? 7);
  const [peak, setPeak] = useState(project?.tariff_config?.peak ?? 12);
  const [exportCredit, setExportCredit] = useState(project?.tariff_config?.export_credit ?? 2);
  const [demandCharge, setDemandCharge] = useState(project?.tariff_config?.demand_charge ?? 35);
  const [replacementRate, setReplacementRate] = useState(project?.tariff_config?.replacement_per_kwh ?? 18000);
  const [powerFactor, setPowerFactor] = useState(project?.tariff_config?.power_factor ?? 0.95);
  const [horizon, setHorizon] = useState<number>(24);
  const [idleProbeIdx, setIdleProbeIdx] = useState<number>(0);

  // Degradation controls
  const [degModel, setDegModel] = useState("Hypothetical linear baseline");
  const [degTemp, setDegTemp] = useState(25);
  const [degReps, setDegReps] = useState(30);
  const [degCalPct, setDegCalPct] = useState(2.0);
  const [degCycPct, setDegCycPct] = useState(0.004);

  const [dispatchRun, setDispatchRun] = useState<AnalysisSummary | null>(
    () => analyses.find((a) => a.analysis_type === "dispatch") || null
  );
  const [degRun, setDegRun] = useState<AnalysisSummary | null>(
    () => analyses.find((a) => a.analysis_type === "degradation") || null
  );
  const [selectedStrategy, setSelectedStrategy] = useState("S3 Degradation-aware");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const effectiveDsId = siteDatasets.some((d) => d.id === dsId) ? dsId : siteDatasets[0]?.id || "";
  const selectedDs = siteDatasets.find((d) => d.id === effectiveDsId);
  const dData = dispatchRun?.result;
  const gData = degRun?.result;

  useEffect(() => {
    if (!project) return;
    let alive = true;
    if (dispatchRun?.id && !dispatchRun.result) {
      api.getAnalysis(project.id, dispatchRun.id).then((r) => {
        if (alive && r.analysis) setDispatchRun(r.analysis);
      }).catch(() => {});
    }
    if (degRun?.id && !degRun.result) {
      api.getAnalysis(project.id, degRun.id).then((r) => {
        if (alive && r.analysis) setDegRun(r.analysis);
      }).catch(() => {});
    }
    return () => { alive = false; };
  }, [project?.id, dispatchRun?.id, dispatchRun?.result, degRun?.id, degRun?.result]);

  const strategyTraces = useMemo(() => {
    if (!dData?.strategies) return [];
    const strat = dData.strategies[selectedStrategy];
    if (!strat?.feasible) return [];
    const x = dData.timestamps_utc;
    return [
      { x, y: dData.load_kw, name: "Load (kW)", type: "scatter", mode: "lines", line: { shape: "hv", color: "#081F23", width: 2 } },
      { x, y: dData.solar_kw, name: "Solar (kW)", type: "scatter", mode: "lines", line: { shape: "hv", color: "#087F5B", width: 2 } },
      { x, y: strat.power_kw, name: `${selectedStrategy} (±kW)`, type: "scatter", mode: "lines+markers", line: { shape: "hv", color: "#FFAC32", width: 2.5 } },
    ];
  }, [dData, selectedStrategy]);

  const degTraces = useMemo(() => {
    if (!gData?.projection) return [];
    return [
      {
        x: gData.projection.map((p: any) => p.elapsed_days),
        y: gData.projection.map((p: any) => p.projected_soh_pct),
        name: "Projected SOH (%)",
        type: "scatter",
        mode: "lines+markers",
        line: { color: "#087F5B", width: 2.5 },
      },
    ];
  }, [gData]);

  if (!project) {
    return (
      <EmptyStateCard
        icon={SlidersHorizontal}
        title="No Project Selected"
        description="Open or create a project to run HiGHS MILP economic optimization or battery degradation sensitivity analysis."
        actionLabel="Go to Projects"
        onAction={() => onNavigate?.("projects")}
      />
    );
  }

  const runDispatch = async (withIdleProbe = false) => {
    if (!effectiveDsId) {
      setErr("Upload or enter a site energy dataset in Data Center first.");
      return;
    }
    setErr(null);
    setBusy(true);
    try {
      const maxRows = selectedDs?.row_count || 24;
      const res = await api.runDispatch(project.id, {
        dataset_id: effectiveDsId,
        horizon: Math.min(maxRows, Math.max(1, horizon)),
        terminal_soc: terminalSocPct / 100,
        tariff_override: {
          tariff_kind: tariffKind,
          off_peak: offPeak,
          peak,
          peak_start_utc: 11,
          peak_end_utc: 13,
          export_credit: exportCredit,
          demand_charge: demandCharge,
          replacement_per_kwh: replacementRate,
          power_factor: powerFactor,
        },
        idle_probe_interval: withIdleProbe ? idleProbeIdx : null,
        idle_probe_strategy: withIdleProbe ? selectedStrategy : null,
      });
      setDispatchRun(res.analysis);
      await onAnalysisCreated(res.analysis);
    } catch (e2: any) {
      setErr(e2.message || "Economic dispatch failed.");
    } finally {
      setBusy(false);
    }
  };

  const runDegradation = async () => {
    if (!effectiveDsId) {
      setErr("Upload or enter a site energy dataset first.");
      return;
    }
    setErr(null);
    setBusy(true);
    try {
      const s3Powers =
        dData?.strategies?.[selectedStrategy]?.feasible && dData?.timestamps_utc?.length === selectedDs?.row_count
          ? dData.strategies[selectedStrategy].power_kw
          : undefined;
      const res = await api.runDegradation(project.id, {
        dataset_id: effectiveDsId,
        model_name: degModel,
        temperature_c: degTemp,
        profile_repetitions: degReps,
        calendar_loss_per_year: degCalPct / 100,
        cycle_loss_per_efc: degCycPct / 100,
        replacement_inr_per_kwh: replacementRate,
        schedule_kw: s3Powers,
      });
      setDegRun(res.analysis);
      await onAnalysisCreated(res.analysis);
    } catch (e2: any) {
      setErr(e2.message || "Degradation calculation rejected.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Economic Optimization &amp; Degradation</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Real-data MILP dispatch using uploaded site profiles, INR/MSEDCL tariffs, and modeled battery wear.
          </p>
        </div>
        <div className="inline-flex gap-1 rounded-xl p-1 bg-slate-200/70 dark:bg-[#061518] border border-slate-200 dark:border-[#193B40]">
          <button
            type="button"
            onClick={() => setSubTab("dispatch")}
            className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-all duration-150 cursor-pointer ${
              subTab === "dispatch"
                ? "bg-[#081F23] text-[#41E6AE] shadow-sm"
                : "text-slate-600 dark:text-slate-300 hover:text-[#081F23] dark:hover:text-white"
            }`}
          >
            <SlidersHorizontal className="w-3.5 h-3.5" />
            <span>Economic Dispatch (S1/S2/S3)</span>
          </button>
          <button
            type="button"
            onClick={() => setSubTab("degradation")}
            className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-all duration-150 cursor-pointer ${
              subTab === "degradation"
                ? "bg-[#081F23] text-[#41E6AE] shadow-sm"
                : "text-slate-600 dark:text-slate-300 hover:text-[#081F23] dark:hover:text-white"
            }`}
          >
            <Flame className="w-3.5 h-3.5" />
            <span>Battery Degradation</span>
          </button>
        </div>
      </div>

      {err && (
        <div className="rounded-xl bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800/60 p-3 text-xs text-red-800 dark:text-red-200">
          {err}
        </div>
      )}

      {siteDatasets.length === 0 ? (
        <EmptyStateCard
          icon={Database}
          title="Site Energy Dataset Required"
          description="Economic MILP dispatch (S1/S2/S3) and multi-cycle aging models operate strictly on verified project site energy series."
          steps={["Import site load & PV data", "Confirm INR tariff assumptions", "Solve S1, S2 & S3 dispatch"]}
          actionLabel="Open Data Center"
          onAction={() => onNavigate?.("data")}
        />
      ) : subTab === "dispatch" ? (
        <div className="space-y-5">
          <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-4 text-xs">
            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
              <div>
                <label className="block font-medium mb-1">Project Site Dataset</label>
                <select
                  value={effectiveDsId}
                  onChange={(e) => setDsId(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                >
                  {siteDatasets.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name} ({d.row_count} intervals)
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium mb-1">Tariff Basis</label>
                <select
                  value={tariffKind}
                  onChange={(e) => setTariffKind(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                >
                  <option value="Custom INR">Custom INR Study Tariff</option>
                  <option value="MSEDCL HT I(A)">MSEDCL HT I(A) FY 2026–27 Partial</option>
                  <option value="Custom USD">Archived USD Research Preset</option>
                </select>
              </div>
              <div>
                <label className="block font-medium mb-1">
                  Terminal SOC (%)
                  <InfoTip entry={glossary.terminal_soc} />
                </label>
                <input
                  type="number"
                  step="any"
                  value={terminalSocPct}
                  onChange={(e) => setTerminalSocPct(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium mb-1">Optimization Horizon (intervals)</label>
                <input
                  type="number"
                  min={1}
                  max={168}
                  value={horizon}
                  onChange={(e) => setHorizon(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
            </div>

            {tariffKind !== "MSEDCL HT I(A)" ? (
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                <div>
                  <label className="block font-medium mb-1">
                    Off-Peak ({tariffKind === "Custom USD" ? "USD" : "INR"}/kWh)
                    <InfoTip entry={glossary.off_peak_inr} />
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={offPeak}
                    onChange={(e) => setOffPeak(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">
                    Peak ({tariffKind === "Custom USD" ? "USD" : "INR"}/kWh)
                    <InfoTip entry={glossary.peak_inr} />
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={peak}
                    onChange={(e) => setPeak(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">
                    Export Credit
                    <InfoTip entry={glossary.export_credit_inr} />
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={exportCredit}
                    onChange={(e) => setExportCredit(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">
                    Demand Charge
                    <InfoTip entry={glossary.demand_charge_inr} />
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={demandCharge}
                    onChange={(e) => setDemandCharge(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">
                    Replacement Rate
                    <InfoTip entry={glossary.replacement_inr_per_kwh} />
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={replacementRate}
                    onChange={(e) => setReplacementRate(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block font-medium mb-1">
                    Power Factor
                    <InfoTip entry={glossary.power_factor} />
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={powerFactor}
                    onChange={(e) => setPowerFactor(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">Replacement Rate (INR/kWh)</label>
                  <input
                    type="number"
                    step="any"
                    value={replacementRate}
                    onChange={(e) => setReplacementRate(Number(e.target.value))}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
              </div>
            )}

            <motion.button
              whileTap={{ scale: 0.98 }}
              type="button"
              disabled={busy || !effectiveDsId}
              onClick={() => runDispatch(false)}
              className="inline-flex items-center gap-2 rounded-xl bg-[#087F5B] hover:bg-[#066548] disabled:opacity-40 text-white px-5 py-2.5 font-semibold transition cursor-pointer"
            >
              {busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
              {busy ? "Solving MILP…" : "Run Real-Data Economic Optimization"}
            </motion.button>
          </div>

          {dData && (
            <>
              <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-sm font-semibold">Strategy Comparison ({dData.currency})</h2>
                  <span className="text-[11px] text-slate-500">{dData.tariff_scope}</span>
                </div>
                {dData.baseline?.costs && (
                  <div className="text-xs text-slate-600 dark:text-slate-300">
                    No-Battery Baseline Bill:{" "}
                    <strong>{formatMoney(dData.baseline.costs[`bill_${dData.unit}`], dData.currency)}</strong> · Peak:{" "}
                    <strong>{dData.baseline.costs.peak_kw.toFixed(2)} kW</strong>
                  </div>
                )}
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="border-b border-slate-200 dark:border-[#193B40] text-slate-500">
                      <tr>
                        <th className="py-2 pr-3">Strategy</th>
                        <th className="py-2 pr-3">Status</th>
                        <th className="py-2 pr-3">Window Bill</th>
                        <th className="py-2 pr-3">Gross Savings</th>
                        <th className="py-2 pr-3">Modeled Wear</th>
                        <th className="py-2 pr-3">Net Benefit</th>
                        <th className="py-2">Peak (kW)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(dData.strategies || {}).map(([name, payload]: [string, any]) => {
                        const c = payload.costs || {};
                        const u = dData.unit;
                        return (
                          <tr key={name} className="border-b border-slate-100 dark:border-[#193B40]">
                            <td className="py-2 pr-3 font-semibold">{name}</td>
                            <td className="py-2 pr-3">{payload.status}</td>
                            <td className="py-2 pr-3 font-mono">{formatMoney(c[`bill_${u}`], dData.currency)}</td>
                            <td className="py-2 pr-3 font-mono">{formatMoney(c[`gross_${u}`], dData.currency)}</td>
                            <td className="py-2 pr-3 font-mono">{formatMoney(c[`wear_${u}`], dData.currency)}</td>
                            <td className="py-2 pr-3 font-mono font-semibold text-[#087F5B]">
                              {formatMoney(c[`net_${u}`], dData.currency)}
                            </td>
                            <td className="py-2 font-mono">{c.peak_kw !== undefined ? c.peak_kw.toFixed(2) : "—"}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold">Inspect Dispatch Trajectory</h3>
                  <select
                    value={selectedStrategy}
                    onChange={(e) => setSelectedStrategy(e.target.value)}
                    className="rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-1.5 text-xs"
                  >
                    {Object.keys(dData.strategies || {}).map((k) => (
                      <option key={k} value={k}>
                        {k}
                      </option>
                    ))}
                  </select>
                </div>
                <PlotlyChart data={strategyTraces} dark={dark} layout={{ yaxis: { title: { text: "Power (kW)" } } }} />

                {selectedStrategy !== "S1 Rule-based" && (
                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-100 text-xs">
                    <span>Test forcing interval index idle:</span>
                    <select
                      value={idleProbeIdx}
                      onChange={(e) => setIdleProbeIdx(Number(e.target.value))}
                      className="rounded-lg border border-slate-300 px-2 py-1"
                    >
                      {(dData.timestamps_utc || []).map((t: string, i: number) => (
                        <option key={t} value={i}>
                          {t.slice(0, 16)}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      onClick={() => runDispatch(true)}
                      className="rounded-lg bg-[#081F23] text-white px-3 py-1 font-medium"
                    >
                      Re-solve with Interval Idle
                    </button>
                    {dData.idle_probe && <span className="font-semibold text-[#087F5B]">{dData.idle_probe}</span>}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      ) : (
        <div className="space-y-5">
          <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-4 text-xs">
            <h2 className="text-sm font-semibold">Battery Degradation Sensitivity Laboratory</h2>
            <div className="grid grid-cols-1 sm:grid-cols-5 gap-3">
              <div>
                <label className="block font-medium mb-1">Aging Model</label>
                <select
                  value={degModel}
                  onChange={(e) => setDegModel(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                >
                  <option value="Hypothetical linear baseline">Hypothetical linear baseline</option>
                  <option value="BLAST-Lite LFP (unavailable)">BLAST-Lite LFP (unavailable)</option>
                </select>
              </div>
              <div>
                <label className="block font-medium mb-1">
                  Temperature (°C)
                  <InfoTip entry={glossary.temperature_c} />
                </label>
                <input
                  type="number"
                  value={degTemp}
                  onChange={(e) => setDegTemp(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium mb-1">Profile Repetitions (1–365)</label>
                <input
                  type="number"
                  min={1}
                  max={365}
                  value={degReps}
                  onChange={(e) => setDegReps(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium mb-1">Calendar Fade (%/yr)</label>
                <input
                  type="number"
                  step="any"
                  value={degCalPct}
                  onChange={(e) => setDegCalPct(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium mb-1">Cycle Fade (%/EFC)</label>
                <input
                  type="number"
                  step="any"
                  value={degCycPct}
                  onChange={(e) => setDegCycPct(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={runDegradation}
              className="rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-5 py-2.5 font-semibold"
            >
              Estimate Capacity Fade
            </button>
          </div>

          {gData && (
            <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                <div className="rounded-xl bg-slate-50 dark:bg-[#081F23] p-3">
                  <div className="text-slate-500">Projected SOH</div>
                  <div className="text-lg font-bold text-[#087F5B]">{gData.projected_soh_pct.toFixed(4)}%</div>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-[#081F23] p-3">
                  <div className="text-slate-500">Capacity Loss</div>
                  <div className="text-lg font-bold">{gData.capacity_loss_kwh.toFixed(4)} kWh</div>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-[#081F23] p-3">
                  <div className="text-slate-500">Cumulative EFC</div>
                  <div className="text-lg font-bold">{gData.equivalent_full_cycles.toFixed(3)}</div>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-[#081F23] p-3">
                  <div className="text-slate-500">Wear Cost Proxy</div>
                  <div className="text-lg font-bold">{formatMoney(gData.wear_cost_inr, "INR")}</div>
                </div>
              </div>
              <PlotlyChart data={degTraces} dark={dark} layout={{ yaxis: { title: { text: "SOH (%)" } }, xaxis: { title: { text: "Days" } } }} />
            </div>
          )}
        </div>
      )}
    </div>
  );
};
