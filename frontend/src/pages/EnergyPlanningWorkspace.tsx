import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  BatteryCharging,
  Compass,
  Database,
  IndianRupee,
  Layers,
  Loader2,
  Lock,
  Play,
  TrendingUp,
} from "lucide-react";
import { api, formatMoney } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { InfoTip } from "../components/InfoTip";
import { PlotlyChart } from "../components/PlotlyChart";
import { TechnicalOutputPanel } from "../components/TechnicalOutputPanel";
import type { AnalysisSummary, DatasetSummary, GlossaryEntry, NavSection, Project } from "../types/zenno";

interface EnergyPlanningProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  glossary: Record<string, GlossaryEntry>;
  capabilities: Set<string>;
  dark: boolean;
  onNavigate?: (section: NavSection) => void;
  onAnalysisCreated: () => Promise<void>;
}

type PlanTab = "sizing" | "configs" | "pareto" | "sensitivity";

export const EnergyPlanningWorkspace: React.FC<EnergyPlanningProps> = ({
  project,
  datasets,
  analyses,
  glossary,
  capabilities,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const siteDatasets = datasets.filter((d) => d.dataset_kind === "site_energy");
  const [dsId, setDsId] = useState(siteDatasets[0]?.id || "");
  const [tab, setTab] = useState<PlanTab>("sizing");

  // Sizing state
  const [peakTargetKw, setPeakTargetKw] = useState<string>("55");
  const [backupHours, setBackupHours] = useState<number>(2.0);
  const [criticalLoadKw, setCriticalLoadKw] = useState<string>("");
  const [solarCapturePct, setSolarCapturePct] = useState<number>(100);
  const [reserveKwh, setReserveKwh] = useState<number>(5);
  const [sohPct, setSohPct] = useState<number>(() => (project?.battery_config?.soh ?? 0.8) * 100);
  const [minSocPct, setMinSocPct] = useState<number>(() => (project?.battery_config?.min_soc ?? 0.1) * 100);
  const [maxSocPct, setMaxSocPct] = useState<number>(() => (project?.battery_config?.max_soc ?? 0.9) * 100);

  // Lifecycle & solar+BESS config comparison state
  const [solarKwp, setSolarKwp] = useState<number>(50);
  const [solarScale, setSolarScale] = useState<number>(1.0);
  const [battCapex, setBattCapex] = useState<number>(18000);
  const [pcsCapex, setPcsCapex] = useState<number>(4500);
  const [solarCapex, setSolarCapex] = useState<number>(42000);
  const [bosCapex, setBosCapex] = useState<number>(50000);
  const [horizonYrs, setHorizonYrs] = useState<number>(15);
  const [discountRatePct, setDiscountRatePct] = useState<number>(10.0);
  const [escalationPct, setEscalationPct] = useState<number>(3.0);
  const [replacementYr, setReplacementYr] = useState<string>("10");
  const [replacementFracPct, setReplacementFracPct] = useState<number>(65);

  // Pareto state
  const [paretoEnergiesText, setParetoEnergiesText] = useState<string>("0, 50, 100, 150, 200");
  const [paretoSolarScalesText, setParetoSolarScalesText] = useState<string>("0.5, 1.0, 1.5");

  const [sizingRun, setSizingRun] = useState<AnalysisSummary | null>(
    () => analyses.find((a) => a.analysis_type === "planning_sizing") || null
  );
  const [configsRun, setConfigsRun] = useState<AnalysisSummary | null>(
    () => analyses.find((a) => a.analysis_type === "planning_configs") || null
  );
  const [paretoRun, setParetoRun] = useState<AnalysisSummary | null>(
    () => analyses.find((a) => a.analysis_type === "planning_pareto") || null
  );
  const [sensRun, setSensRun] = useState<AnalysisSummary | null>(
    () => analyses.find((a) => a.analysis_type === "planning_sensitivity") || null
  );

  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const effectiveDsId = siteDatasets.some((d) => d.id === dsId) ? dsId : siteDatasets[0]?.id || "";
  const assumptionsPayload = {
    currency: project?.tariff_config?.tariff_kind === "Custom USD" ? "USD" : "INR",
    battery_capex_per_kwh: battCapex,
    pcs_capex_per_kw: pcsCapex,
    solar_capex_per_kwp: solarCapex,
    fixed_bos_capex: bosCapex,
    analysis_horizon_years: horizonYrs,
    discount_rate: discountRatePct / 100,
    tariff_escalation_rate: escalationPct / 100,
    replacement_year: replacementYr.trim() === "" ? null : Number(replacementYr),
    replacement_cost_fraction: replacementFracPct / 100,
  };

  const sData = sizingRun?.result;
  const cData = configsRun?.result;
  const pData = paretoRun?.result;
  const tData = sensRun?.result;

  const sizingTraces = useMemo(() => {
    if (!sData) return [];
    return [
      {
        y: ["Usable After Reserve", "Total Usable Window", "Available (SOH)", "Nominal Nameplate"],
        x: [
          sData.usable_after_reserve_kwh,
          sData.usable_energy_kwh,
          sData.available_energy_kwh,
          sData.nominal_energy_kwh,
        ],
        type: "bar",
        orientation: "h",
        marker: { color: ["#41E6AE", "#087F5B", "#0E7490", "#081F23"] },
        name: "Capacity Hierarchy (kWh)",
      },
    ];
  }, [sData]);

  const configNpvTraces = useMemo(() => {
    if (!cData?.configurations) return [];
    const feasible = cData.configurations.filter((c: any) => c.feasible && c.lifecycle);
    return [
      {
        x: feasible.map((c: any) => c.configuration),
        y: feasible.map((c: any) => c.lifecycle.npv),
        name: `NPV (${cData.currency})`,
        type: "bar",
        marker: {
          color: feasible.map((c: any) => (c.lifecycle.npv >= 0 ? "#087F5B" : "#C2410C")),
        },
      },
      {
        x: feasible.map((c: any) => c.configuration),
        y: feasible.map((c: any) => c.lifecycle.annualized_total_system_cost),
        name: `Annualized System Cost (${cData.currency}/yr)`,
        type: "bar",
        marker: { color: "#102D2C" },
      },
    ];
  }, [cData]);

  const cashflowTraces = useMemo(() => {
    if (!cData?.configurations) return [];
    const palette = ["#475569", "#087F5B", "#FFAC32", "#2563EB"];
    return cData.configurations
      .filter((c: any) => c.feasible && c.lifecycle?.cashflows)
      .map((c: any, idx: number) => ({
        x: c.lifecycle.cashflows.map((r: any) => `Yr ${r.year}`),
        y: c.lifecycle.cashflows.map((r: any) => r.cumulative_discounted_cashflow),
        name: `${c.configuration}`,
        type: "scatter",
        mode: "lines+markers",
        line: { color: palette[idx % palette.length], width: 2.3 },
      }));
  }, [cData]);

  const paretoTraces = useMemo(() => {
    if (!pData?.candidates) return [];
    const feasible = pData.candidates.filter((c: any) => c.feasible);
    const frontier = feasible
      .filter((c: any) => c.pareto_optimal)
      .sort((a: any, b: any) => a.lifecycle.annualized_total_system_cost - b.lifecycle.annualized_total_system_cost);
    const dominated = feasible.filter((c: any) => !c.pareto_optimal);
    return [
      {
        x: dominated.map((c: any) => c.lifecycle.annualized_total_system_cost),
        y: dominated.map((c: any) => c.grid_import_kwh),
        text: dominated.map((c: any) => c.configuration),
        name: "Dominated Candidates",
        type: "scatter",
        mode: "markers",
        marker: { size: 9, color: "#94A3B8" },
      },
      {
        x: frontier.map((c: any) => c.lifecycle.annualized_total_system_cost),
        y: frontier.map((c: any) => c.grid_import_kwh),
        text: frontier.map((c: any) => c.configuration),
        name: "Pareto Frontier (Nondominated)",
        type: "scatter",
        mode: "lines+markers",
        marker: { size: 12, symbol: "star", color: "#087F5B" },
        line: { color: "#087F5B", dash: "dot", width: 2 },
      },
    ];
  }, [pData]);

  const tornadoTraces = useMemo(() => {
    if (!tData?.tornado) return [];
    const rows = [...tData.tornado].reverse();
    const baseNpv = tData.scenarios?.Base?.npv ?? 0;
    return [
      {
        y: rows.map((r: any) => r.driver),
        x: rows.map((r: any) => (r.low_npv ?? baseNpv) - baseNpv),
        name: "Downside (ΔNPV < 0)",
        type: "bar",
        orientation: "h",
        marker: { color: "#C2410C" },
      },
      {
        y: rows.map((r: any) => r.driver),
        x: rows.map((r: any) => (r.high_npv ?? baseNpv) - baseNpv),
        name: "Upside (ΔNPV > 0)",
        type: "bar",
        orientation: "h",
        marker: { color: "#087F5B" },
      },
    ];
  }, [tData]);

  if (!project) {
    return (
      <EmptyStateCard
        icon={Compass}
        title="No Project Selected"
        description="Select or create a project to launch battery sizing, Solar+BESS configuration comparison, and INR lifecycle planning."
        actionLabel="Go to Projects"
        onAction={() => onNavigate?.("projects")}
      />
    );
  }

  if (siteDatasets.length === 0) {
    return (
      <EmptyStateCard
        icon={Database}
        title="Site Load & Solar Data Required"
        description="Upload a real site CSV/Excel profile or explicitly load a labeled sample in Data Center before running sizing and economic planning."
        actionLabel="Open Data Center"
        onAction={() => onNavigate?.("data")}
      />
    );
  }

  const canConfigs = capabilities.has("planning_economics");
  const canPareto = capabilities.has("planning_pareto");

  async function handleRunSizing() {
    setBusy(true);
    setErr(null);
    try {
      const resp = await api.runPlanningSize(project!.id, {
        dataset_id: effectiveDsId,
        peak_demand_target_kw: peakTargetKw.trim() === "" ? null : Number(peakTargetKw),
        backup_hours: backupHours,
        critical_load_kw: criticalLoadKw.trim() === "" ? null : Number(criticalLoadKw),
        solar_surplus_capture_fraction: solarCapturePct / 100,
        reserve_kwh: reserveKwh,
        soh: sohPct / 100,
        min_soc: minSocPct / 100,
        max_soc: maxSocPct / 100,
        initial_soc: project?.battery_config?.initial_soc ?? 0.5,
      });
      setSizingRun(resp.analysis);
      await onAnalysisCreated();
    } catch (ex: any) {
      setErr(ex.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleRunConfigs() {
    setBusy(true);
    setErr(null);
    try {
      const resp = await api.runPlanningConfigs(project!.id, {
        dataset_id: effectiveDsId,
        solar_kwp: solarKwp,
        solar_scale: solarScale,
        temperature_c: project?.battery_config?.temperature_c ?? 25,
        assumptions: assumptionsPayload,
      });
      setConfigsRun(resp.analysis);
      await onAnalysisCreated();
    } catch (ex: any) {
      setErr(ex.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleRunPareto() {
    setBusy(true);
    setErr(null);
    try {
      const energies = paretoEnergiesText
        .split(",")
        .map((x) => Number(x.trim()))
        .filter((x) => Number.isFinite(x) && x >= 0);
      const scales = paretoSolarScalesText
        .split(",")
        .map((x) => Number(x.trim()))
        .filter((x) => Number.isFinite(x) && x >= 0);
      const resp = await api.runPlanningPareto(project!.id, {
        dataset_id: effectiveDsId,
        candidate_energy_kwh: energies.length ? energies : [0, 50, 100, 150, 200],
        candidate_solar_scales: scales.length ? scales : [1.0],
        base_solar_kwp: solarKwp,
        assumptions: assumptionsPayload,
      });
      setParetoRun(resp.analysis);
      await onAnalysisCreated();
    } catch (ex: any) {
      setErr(ex.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleRunSensitivity() {
    setBusy(true);
    setErr(null);
    try {
      const resp = await api.runPlanningSensitivity(project!.id, {
        dataset_id: effectiveDsId,
        solar_kwp: solarKwp,
        solar_scale: solarScale,
        assumptions: assumptionsPayload,
      });
      setSensRun(resp.analysis);
      await onAnalysisCreated();
    } catch (ex: any) {
      setErr(ex.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight flex items-center gap-2">
            <Compass className="w-5 h-5 text-[#087F5B]" />
            Energy Planning Intelligence
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Analytical sizing, Solar + BESS comparison, INR lifecycle DCF economics, Pareto trade-offs, and sensitivity analysis.
          </p>
        </div>

        <select
          aria-label="Planning dataset"
          value={effectiveDsId}
          onChange={(e) => setDsId(e.target.value)}
          className="rounded-xl border border-slate-300 dark:border-[#193B40] bg-white dark:bg-[#0C2428] px-3 py-2 text-xs font-medium"
        >
          {siteDatasets.map((d) => (
            <option key={d.id} value={d.id}>
              {d.name} ({d.row_count} pts)
            </option>
          ))}
        </select>
      </div>

      {err && (
        <div className="rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300 p-3 text-xs">
          {err}
        </div>
      )}

      {/* Sub-navigation bar */}
      <div className="inline-flex flex-wrap rounded-xl bg-white dark:bg-[#0C2428] border border-slate-200 dark:border-[#193B40] p-1 text-xs">
        {[
          { id: "sizing" as const, label: "Battery Sizing (BASIC+)", icon: BatteryCharging, unlocked: true },
          { id: "configs" as const, label: "Solar+BESS & INR Lifecycle (PRO+)", icon: IndianRupee, unlocked: canConfigs },
          { id: "pareto" as const, label: "Capacity Pareto (PRO+)", icon: Layers, unlocked: canPareto },
          { id: "sensitivity" as const, label: "Sensitivity & Tornado (PRO+)", icon: TrendingUp, unlocked: canPareto },
        ].map((item) => {
          const Icon = item.icon;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`px-3.5 py-2 rounded-lg font-medium flex items-center gap-1.5 transition ${
                tab === item.id ? "bg-[#081F23] text-[#41E6AE]" : "text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
              }`}
            >
              {!item.unlocked ? <Lock className="w-3.5 h-3.5 text-amber-500" /> : <Icon className="w-3.5 h-3.5" />}
              {item.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: ANALYTICAL + LEDGER BATTERY SIZING */}
      {tab === "sizing" && (
        <div className="space-y-5">
          <div className="zenno-card p-5 space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
              <div>
                <label className="block font-medium mb-1">
                  Peak Demand Target (kW) <InfoTip entry={glossary.peak_demand_target_kw} />
                </label>
                <input
                  type="number"
                  step="any"
                  value={peakTargetKw}
                  onChange={(e) => setPeakTargetKw(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium mb-1">
                  Backup Duration (h) <InfoTip entry={glossary.backup_hours} />
                </label>
                <input
                  type="number"
                  step="0.5"
                  value={backupHours}
                  onChange={(e) => setBackupHours(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium mb-1">Critical Load (kW, optional)</label>
                <input
                  type="number"
                  step="any"
                  placeholder="Auto = mean site load"
                  value={criticalLoadKw}
                  onChange={(e) => setCriticalLoadKw(e.target.value)}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium mb-1">Solar Surplus Capture (%)</label>
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={solarCapturePct}
                  onChange={(e) => setSolarCapturePct(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium mb-1">
                  Reserve Buffer (kWh) <InfoTip entry={glossary.reserve_kwh} />
                </label>
                <input
                  type="number"
                  step="any"
                  value={reserveKwh}
                  onChange={(e) => setReserveKwh(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium mb-1">Active SOH (%)</label>
                <input
                  type="number"
                  step="1"
                  value={sohPct}
                  onChange={(e) => setSohPct(Number(e.target.value))}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
              <div>
                <label className="block font-medium mb-1">SOC Window (% min / max)</label>
                <div className="flex gap-2">
                  <input
                    type="number"
                    value={minSocPct}
                    onChange={(e) => setMinSocPct(Number(e.target.value))}
                    className="w-1/2 rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-2.5 py-2"
                  />
                  <input
                    type="number"
                    value={maxSocPct}
                    onChange={(e) => setMaxSocPct(Number(e.target.value))}
                    className="w-1/2 rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-2.5 py-2"
                  />
                </div>
              </div>
              <div className="flex items-end">
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleRunSizing}
                  className="w-full rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-4 py-2.5 font-semibold inline-flex items-center justify-center gap-1.5 transition"
                >
                  {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
                  Calculate & Verify Size
                </button>
              </div>
            </div>
          </div>

          {sData && (
            <div className="space-y-4">
              {sData.infeasibility_diagnostics?.length > 0 && (
                <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-3 text-xs text-amber-800 dark:text-amber-300 flex gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                  <div>{sData.infeasibility_diagnostics.join(" ")}</div>
                </div>
              )}

              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                {[
                  { label: "Nominal Nameplate", value: `${sData.nominal_energy_kwh} kWh`, sub: "Reference SOH = 100%" },
                  { label: "Available Capacity", value: `${sData.available_energy_kwh} kWh`, sub: "SOH-scaled storage" },
                  { label: "Usable Energy Window", value: `${sData.usable_energy_kwh} kWh`, sub: `${sData.usable_after_reserve_kwh} kWh after reserve` },
                  { label: "Recommended PCS Power", value: `${sData.discharge_power_kw} kW`, sub: `Charge ${sData.charge_power_kw} kW · ${sData.governing_constraint || sData.sizing_status}` },
                ].map((card) => (
                  <div key={card.label} className="zenno-card p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">{card.label}</div>
                    <div className="text-xl font-bold text-[#087F5B] dark:text-[#41E6AE] mt-1">{card.value}</div>
                    <div className="text-[11px] text-slate-500 mt-0.5">{card.sub}</div>
                  </div>
                ))}
              </div>

              <div className="zenno-card p-4">
                <PlotlyChart
                  data={sizingTraces}
                  layout={{
                    title: { text: "Battery Capacity Basis Decomposition (Nominal vs Available vs Usable)" },
                    xaxis: { title: { text: "Energy (kWh)" } },
                    yaxis: { title: { text: "Capacity Basis" } },
                    margin: { l: 145, r: 22, t: 38, b: 46 },
                  }}
                  dark={dark}
                  height={280}
                />
              </div>

              {sData.explanation && (
                <TechnicalOutputPanel
                  title="Battery Sizing Verification & Ledger Audit"
                  summaryContent={
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                      <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#081F23]">
                        <div className="text-slate-400 text-[10px] uppercase">Ledger Feasibility</div>
                        <div className="font-semibold mt-0.5">{sData.ledger_verification?.scheduled_feasible ? "Feasible" : "Infeasible"}</div>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#081F23]">
                        <div className="text-slate-400 text-[10px] uppercase">Baseline Peak Import</div>
                        <div className="font-semibold mt-0.5">{sData.ledger_verification?.baseline_peak_kw} kW</div>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#081F23]">
                        <div className="text-slate-400 text-[10px] uppercase">Scheduled Peak Import</div>
                        <div className="font-semibold mt-0.5">{sData.ledger_verification?.scheduled_peak_kw} kW</div>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-[#081F23]">
                        <div className="text-slate-400 text-[10px] uppercase">AC Balance Residual</div>
                        <div className="font-semibold mt-0.5">{sData.ledger_verification?.balance_residual_kwh} kWh</div>
                      </div>
                    </div>
                  }
                  rawPayload={sData}
                  limitations={sData.explanation?.what_limitations_remain}
                  downloadFilename="zenno-battery-sizing.json"
                />
              )}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: SOLAR + BESS & INR LIFECYCLE ECONOMICS */}
      {tab === "configs" && (
        !canConfigs ? (
          <div className="zenno-card p-6 border-amber-500/30 text-xs flex items-center gap-3">
            <Lock className="w-5 h-5 text-amber-500 shrink-0" />
            <div>
              <strong>PRO Edition Required:</strong> Upgrade edition switcher to <strong>PRO</strong> or higher to evaluate Solar + BESS configurations and INR lifecycle NPV/IRR/Payback/LCOS.
            </div>
          </div>
        ) : (
          <div className="space-y-5">
            <div className="zenno-card p-5 space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-5 gap-3 text-xs">
                <div>
                  <label className="block font-medium mb-1">Solar PV Capacity (kWp)</label>
                  <input type="number" step="any" value={solarKwp} onChange={(e) => setSolarKwp(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
                </div>
                <div>
                  <label className="block font-medium mb-1">Solar Scale Factor</label>
                  <input type="number" step="0.1" value={solarScale} onChange={(e) => setSolarScale(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
                </div>
                <div>
                  <label className="block font-medium mb-1">Battery CAPEX (INR/kWh) <InfoTip entry={glossary.battery_capex_per_kwh} /></label>
                  <input type="number" step="500" value={battCapex} onChange={(e) => setBattCapex(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
                </div>
                <div>
                  <label className="block font-medium mb-1">PCS CAPEX (INR/kW)</label>
                  <input type="number" step="500" value={pcsCapex} onChange={(e) => setPcsCapex(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
                </div>
                <div>
                  <label className="block font-medium mb-1">Solar CAPEX (INR/kWp)</label>
                  <input type="number" step="1000" value={solarCapex} onChange={(e) => setSolarCapex(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
                </div>
                <div>
                  <label className="block font-medium mb-1">BOS CAPEX (INR)</label>
                  <input type="number" step="5000" value={bosCapex} onChange={(e) => setBosCapex(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
                </div>
                <div>
                  <label className="block font-medium mb-1">Horizon (Years)</label>
                  <input type="number" min={1} max={50} value={horizonYrs} onChange={(e) => setHorizonYrs(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
                </div>
                <div>
                  <label className="block font-medium mb-1">Discount Rate (%) <InfoTip entry={glossary.discount_rate} /></label>
                  <input type="number" step="0.5" value={discountRatePct} onChange={(e) => setDiscountRatePct(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
                </div>
                <div>
                  <label className="block font-medium mb-1">Tariff Escalation (%) <InfoTip entry={glossary.tariff_escalation_rate} /></label>
                  <input type="number" step="0.5" value={escalationPct} onChange={(e) => setEscalationPct(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
                </div>
                <div>
                  <label className="block font-medium mb-1">Replacement Year (opt)</label>
                  <input type="number" placeholder="None" value={replacementYr} onChange={(e) => setReplacementYr(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
                </div>
              </div>
              <div className="flex items-center justify-between gap-3 flex-wrap">
                <div className="text-[11px] text-slate-500">
                  Anti-double-counting guard active: battery replacement CAPEX replaces per-cycle wear expense inside cash flows.
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleRunConfigs}
                  className="rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-5 py-2.5 text-xs font-semibold inline-flex items-center gap-1.5 transition"
                >
                  {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
                  Compare Solar + BESS Architectures
                </button>
              </div>
            </div>

            {cData && (
              <div className="space-y-4">
                <div className="rounded-xl bg-[#087F5B]/10 border border-[#087F5B]/30 px-4 py-3 text-xs">
                  <strong>Engineering Verdict:</strong> {cData.battery_economic_verdict} · Solar provenance: <code>{cData.solar_provenance}</code>.
                </div>

                <div className="zenno-card overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead className="bg-slate-50 dark:bg-[#081F23] text-slate-500">
                      <tr>
                        <th className="text-left px-3 py-2.5">Configuration</th>
                        <th className="text-left px-3 py-2.5">Feasible</th>
                        <th className="text-right px-3 py-2.5">CAPEX ({cData.currency})</th>
                        <th className="text-right px-3 py-2.5">NPV ({cData.currency})</th>
                        <th className="text-right px-3 py-2.5">IRR (%)</th>
                        <th className="text-right px-3 py-2.5">Payback (yr)</th>
                        <th className="text-right px-3 py-2.5">LCOS</th>
                        <th className="text-right px-3 py-2.5">Annualized Cost</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200/70 dark:divide-[#193B40]">
                      {(cData.configurations || []).map((cfg: any) => {
                        const lc = cfg.lifecycle || {};
                        return (
                          <tr key={cfg.configuration}>
                            <td className="px-3 py-2.5 font-semibold">{cfg.configuration}</td>
                            <td className="px-3 py-2.5">{cfg.feasible ? "Feasible" : cfg.status}</td>
                            <td className="px-3 py-2.5 text-right">{lc.capex != null ? formatMoney(lc.capex, cData.currency, true) : "—"}</td>
                            <td className="px-3 py-2.5 text-right font-semibold">{lc.npv != null ? formatMoney(lc.npv, cData.currency, true) : "—"}</td>
                            <td className="px-3 py-2.5 text-right">{lc.irr_pct != null ? `${lc.irr_pct.toFixed(1)}%` : (lc.irr_status === "not_applicable_zero_capex" ? "N/A (Zero CAPEX)" : lc.irr_status === "non_unique_multiple_roots" ? "Non-unique IRR" : "N/A")}</td>
                            <td className="px-3 py-2.5 text-right">{lc.simple_payback_years != null ? `${lc.simple_payback_years} yr` : "Never"}</td>
                            <td className="px-3 py-2.5 text-right">{lc.lcos_per_kwh != null ? `${formatMoney(lc.lcos_per_kwh, cData.currency)}/kWh` : "N/A"}</td>
                            <td className="px-3 py-2.5 text-right">{lc.annualized_total_system_cost != null ? `${formatMoney(lc.annualized_total_system_cost, cData.currency, true)}/yr` : "—"}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  <div className="zenno-card p-4">
                    <PlotlyChart
                      data={configNpvTraces}
                      layout={{
                        title: { text: "NPV vs Annualized Total Cost" },
                        barmode: "group",
                        xaxis: { title: { text: "Architecture" } },
                        yaxis: { title: { text: cData.currency } },
                      }}
                      dark={dark}
                      height={310}
                    />
                  </div>
                  <div className="zenno-card p-4">
                    <PlotlyChart
                      data={cashflowTraces}
                      layout={{
                        title: { text: "Cumulative Discounted Cash Flow Curve" },
                        xaxis: { title: { text: "Project Year" } },
                        yaxis: { title: { text: cData.currency } },
                      }}
                      dark={dark}
                      height={310}
                    />
                  </div>
                </div>
              </div>
            )}
          </div>
        )
      )}

      {/* TAB 3: MULTI-OBJECTIVE PARETO */}
      {tab === "pareto" && (
        !canPareto ? (
          <div className="zenno-card p-6 border-amber-500/30 text-xs flex items-center gap-3">
            <Lock className="w-5 h-5 text-amber-500 shrink-0" />
            <div>
              <strong>ULTRA PRO MAX Edition Required:</strong> Upgrade edition switcher to <strong>ULTRA PRO MAX</strong> for multi-objective capacity Pareto optimization.
            </div>
          </div>
        ) : (
          <div className="space-y-5">
            <div className="zenno-card p-5 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs items-end">
              <div>
                <label className="block font-medium mb-1">Candidate Capacities (kWh, comma-separated)</label>
                <input type="text" value={paretoEnergiesText} onChange={(e) => setParetoEnergiesText(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
              </div>
              <div>
                <label className="block font-medium mb-1">Candidate Solar Scale Multipliers</label>
                <input type="text" value={paretoSolarScalesText} onChange={(e) => setParetoSolarScalesText(e.target.value)} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
              </div>
              <button
                type="button"
                disabled={busy}
                onClick={handleRunPareto}
                className="rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-5 py-2.5 font-semibold inline-flex items-center justify-center gap-1.5 transition"
              >
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
                Solve Capacity Pareto Frontier
              </button>
            </div>

            {pData && (
              <div className="space-y-4">
                <div className="zenno-card p-4">
                  <PlotlyChart
                    data={paretoTraces}
                    layout={{
                      title: { text: `Multi-Objective Capacity Frontier (${pData.pareto_count} Nondominated / ${pData.feasible_count} Feasible)` },
                      xaxis: { title: { text: `Annualized Total Cost (${pData.currency}/yr)` } },
                      yaxis: { title: { text: "Grid Import (kWh / window)" } },
                    }}
                    dark={dark}
                    height={330}
                  />
                  <div className="text-[11px] text-slate-500 mt-2">{pData.optimality_disclaimer}</div>
                </div>
              </div>
            )}
          </div>
        )
      )}

      {/* TAB 4: SENSITIVITY & TORNADO */}
      {tab === "sensitivity" && (
        !canPareto ? (
          <div className="zenno-card p-6 border-amber-500/30 text-xs flex items-center gap-3">
            <Lock className="w-5 h-5 text-amber-500 shrink-0" />
            <div>
              <strong>ULTRA PRO MAX Edition Required:</strong> Upgrade edition switcher to <strong>ULTRA PRO MAX</strong> for investment scenario and tornado sensitivity analysis.
            </div>
          </div>
        ) : (
          <div className="space-y-5">
            <div className="zenno-card p-5 flex items-center justify-between flex-wrap gap-3 text-xs">
              <div>
                Evaluates <strong>Base</strong>, <strong>Optimistic</strong>, and <strong>Pessimistic</strong> financial scenarios plus a 6-factor CAPEX/Tariff/Discount/Horizon/RTE/PV Tornado sweep.
              </div>
              <button
                type="button"
                disabled={busy}
                onClick={handleRunSensitivity}
                className="rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-5 py-2.5 font-semibold inline-flex items-center gap-1.5 transition"
              >
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
                Run Sensitivity & Tornado Sweep
              </button>
            </div>

            {tData && (
              <div className="space-y-4">
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                  {(["Base", "Optimistic", "Pessimistic"] as const).map((k) => {
                    const s = tData.scenarios[k];
                    return (
                      <div key={k} className="zenno-card p-4">
                        <div className="text-xs font-bold uppercase tracking-wider text-slate-400">{k} Scenario</div>
                        <div className="text-xl font-bold text-[#087F5B] dark:text-[#41E6AE] mt-1">
                          {formatMoney(s?.npv, tData.currency, true)}
                        </div>
                        <div className="text-[11px] text-slate-500 mt-1">
                          IRR: {s?.irr_pct != null ? `${s.irr_pct.toFixed(1)}%` : "N/A"} · Payback: {s?.simple_payback_years ?? "Never"} yr
                        </div>
                      </div>
                    );
                  })}
                </div>
                <div className="zenno-card p-4">
                  <PlotlyChart
                    data={tornadoTraces}
                    layout={{
                      title: { text: "NPV Sensitivity Tornado Chart" },
                      barmode: "relative",
                      xaxis: { title: { text: `ΔNPV vs Base (${tData.currency})` } },
                      yaxis: { title: { text: "Economic Driver" } },
                      margin: { l: 175, r: 22, t: 38, b: 46 },
                    }}
                    dark={dark}
                    height={320}
                  />
                </div>
              </div>
            )}
          </div>
        )
      )}
    </div>
  );
};
