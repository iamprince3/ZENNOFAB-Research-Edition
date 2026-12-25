import React, { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  BatteryCharging,
  Cpu,
  Database,
  Flame,
  Info,
  Loader2,
  Lock,
  Play,
  ShieldAlert,
  Sliders,
} from "lucide-react";
import { api } from "../api/client";
import { BatteryTwinSchematic } from "../components/BatteryTwinSchematic";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { InfoTip } from "../components/InfoTip";
import { PlotlyChart } from "../components/PlotlyChart";
import { TechnicalOutputPanel } from "../components/TechnicalOutputPanel";
import type { AnalysisSummary, DatasetSummary, GlossaryEntry, NavSection, Project } from "../types/zenno";

interface DigitalTwinProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  glossary: Record<string, GlossaryEntry>;
  capabilities: Set<string>;
  dark: boolean;
  onNavigate?: (section: NavSection) => void;
  onAnalysisCreated: () => Promise<void>;
}

type TwinTab = "sim" | "soc" | "identify" | "audit";

export const DigitalTwinWorkspace: React.FC<DigitalTwinProps> = ({
  project,
  datasets,
  analyses,
  glossary,
  capabilities,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const vitDatasets = datasets.filter((d) => d.dataset_kind === "battery_telemetry_vit");
  const [sourceDatasetId, setSourceDatasetId] = useState<string>("");
  const [tab, setTab] = useState<TwinTab>("sim");

  // ECM & Thermal Controls
  const [modelType, setModelType] = useState<"Rint" | "1RC" | "2RC">("1RC");
  const [chemistry, setChemistry] = useState<"LFP" | "NMC">("LFP");
  const [protocol, setProtocol] = useState<string>("HPPC Pulse");
  const [capAh, setCapAh] = useState<number>(100);
  const [sohPct, setSohPct] = useState<number>(100);
  const [r0Ohm, setR0Ohm] = useState<number>(0.015);
  const [r1Ohm, setR1Ohm] = useState<number>(0.012);
  const [c1Farad, setC1Farad] = useState<number>(1800);
  const [r2Ohm, setR2Ohm] = useState<number>(0.008);
  const [c2Farad, setC2Farad] = useState<number>(6000);
  const [cTh, setCTh] = useState<number>(1200);
  const [rTh, setRTh] = useState<number>(1.8);
  const [ambTemp, setAmbTemp] = useState<number>(25);
  const [initSocPct, setInitSocPct] = useState<number>(72);
  const [linkDegradation, setLinkDegradation] = useState<boolean>(true);

  // SOC Estimator Experiment Controls
  const [socGuessPct, setSocGuessPct] = useState<number>(55);
  const [vNoiseMv, setVNoiseMv] = useState<number>(4.0);
  const [iBiasA, setIBiasA] = useState<number>(0.2);

  // Parameter ID Controls
  const [fitFractionPct, setFitFractionPct] = useState<number>(70);

  const [valStatus, setValStatus] = useState<Record<string, any> | null>(null);
  const [simRun, setSimRun] = useState<AnalysisSummary | null>(
    () => analyses.find((a) => a.analysis_type === "twin_simulation") || null
  );
  const [socRun, setSocRun] = useState<AnalysisSummary | null>(
    () => analyses.find((a) => a.analysis_type === "twin_soc") || null
  );
  const [idRun, setIdRun] = useState<AnalysisSummary | null>(
    () => analyses.find((a) => a.analysis_type === "twin_identification") || null
  );
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!project || !capabilities.has("digital_twin_sim")) return;
    api
      .getTwinValidationStatus(project.id)
      .then(setValStatus)
      .catch(() => setValStatus(null));
  }, [project?.id, datasets.length, capabilities]);

  const simData = simRun?.result;
  const socData = socRun?.result;
  const idData = idRun?.result;

  const simVoltageTraces = useMemo(() => {
    if (!simData?.time_s) return [];
    return [
      {
        x: simData.time_s,
        y: simData.ocv_v,
        name: "OCV(SOC) (V)",
        type: "scatter",
        mode: "lines",
        line: { color: "#087F5B", dash: "dash", width: 2 },
      },
      {
        x: simData.time_s,
        y: simData.terminal_voltage_v,
        name: "Terminal Voltage V(t)",
        type: "scatter",
        mode: "lines",
        line: { color: "#081F23", width: 2.3 },
      },
    ];
  }, [simData]);

  const simThermalTraces = useMemo(() => {
    if (!simData?.time_s) return [];
    return [
      {
        x: simData.time_s,
        y: simData.temperature_c,
        name: "Lumped Cell Temp (°C)",
        type: "scatter",
        mode: "lines",
        line: { color: "#C2410C", width: 2.2 },
      },
    ];
  }, [simData]);

  const socTraces = useMemo(() => {
    if (!socData?.time_s || !socData?.estimators) return [];
    const est = socData.estimators;
    const traces: any[] = [];
    if (socData.true_soc) {
      traces.push({
        x: socData.time_s,
        y: socData.true_soc.map((v: number) => v * 100),
        name: "True SOC (%)",
        type: "scatter",
        mode: "lines",
        line: { color: "#081F23", width: 2.5 },
      });
    }
    const ekf = est["Extended Kalman Filter (EKF)"];
    if (ekf?.low_soc && ekf?.high_soc) {
      traces.push({
        x: [...socData.time_s, ...[...socData.time_s].reverse()],
        y: [...ekf.high_soc.map((v: number) => v * 100), ...[...ekf.low_soc].reverse().map((v: number) => v * 100)],
        fill: "toself",
        fillcolor: "rgba(65, 230, 174, 0.16)",
        line: { color: "transparent" },
        name: "EKF ±2σ Band",
        type: "scatter",
      });
    }
    traces.push(
      {
        x: socData.time_s,
        y: est["Coulomb Counting"].soc.map((v: number) => v * 100),
        name: "Coulomb Counting",
        type: "scatter",
        mode: "lines",
        line: { color: "#C2410C", dash: "dot", width: 2 },
      },
      {
        x: socData.time_s,
        y: ekf.soc.map((v: number) => v * 100),
        name: "EKF (Joseph PSD)",
        type: "scatter",
        mode: "lines",
        line: { color: "#087F5B", width: 2.2 },
      },
      {
        x: socData.time_s,
        y: est["Unscented Kalman Filter (UKF)"].soc.map((v: number) => v * 100),
        name: "UKF (Sigma-Point)",
        type: "scatter",
        mode: "lines",
        line: { color: "#2563EB", dash: "dash", width: 2 },
      }
    );
    return traces;
  }, [socData]);

  const idTraces = useMemo(() => {
    if (!idData?.time_s) return [];
    const splitT = idData.time_s[idData.split_index] ?? idData.time_s[0];
    return {
      traces: [
        {
          x: idData.time_s,
          y: idData.voltage_measured_v,
          name: "Observed Voltage (V)",
          type: "scatter",
          mode: "lines",
          line: { color: "#94A3B8", width: 2 },
        },
        {
          x: idData.time_s,
          y: idData.voltage_predicted_v,
          name: `Identified ${idData.model_type} Model (V)`,
          type: "scatter",
          mode: "lines",
          line: { color: "#087F5B", width: 2.2 },
        },
      ],
      splitT,
    };
  }, [idData]);

  if (!project) {
    return (
      <EmptyStateCard
        icon={BatteryCharging}
        title="No Project Selected"
        description="Open or create a project before running Electro-Thermal Digital Twin, EKF/UKF SOC Estimation, and Parameter Identification."
        actionLabel="Go to Projects"
        onAction={() => onNavigate?.("projects")}
      />
    );
  }

  const canSim = capabilities.has("digital_twin_sim");
  const canId = capabilities.has("digital_twin_estimation");

  if (!canSim) {
    return (
      <div className="zenno-card p-6 border-amber-500/30 text-xs flex items-center gap-3">
        <Lock className="w-5 h-5 text-amber-500 shrink-0" />
        <div>
          <strong>ULTRA+ Required:</strong> Switch edition to <strong>ULTRA</strong>, <strong>PRO</strong>, or{" "}
          <strong>ULTRA PRO</strong> or <strong>ULTRA PRO MAX</strong> to unlock Electro-Thermal Digital Twin simulation and EKF/UKF SOC estimation.
        </div>
      </div>
    );
  }

  const ecmPayload = {
    model_type: modelType,
    chemistry,
    nominal_capacity_ah: capAh,
    soh: sohPct / 100,
    r0_ohm: r0Ohm,
    r1_ohm: modelType === "Rint" ? 0 : r1Ohm,
    c1_farad: modelType === "Rint" ? 0 : c1Farad,
    r2_ohm: modelType === "2RC" ? r2Ohm : 0,
    c2_farad: modelType === "2RC" ? c2Farad : 0,
  };
  const thermalPayload = {
    c_th_j_per_k: cTh,
    r_th_k_per_w: rTh,
    ambient_temp_c: ambTemp,
    initial_temp_c: ambTemp,
  };

  async function handleRunSim() {
    setBusy(true);
    setErr(null);
    try {
      const resp = await api.runTwinSimulate(project!.id, {
        dataset_id: sourceDatasetId || null,
        protocol,
        initial_soc: initSocPct / 100,
        include_degradation_link: capabilities.has("digital_twin_degradation") && linkDegradation,
        ecm: ecmPayload,
        thermal: thermalPayload,
      });
      setSimRun(resp.analysis);
      await onAnalysisCreated();
    } catch (ex: any) {
      setErr(ex.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleRunSoc() {
    setBusy(true);
    setErr(null);
    try {
      const resp = await api.runTwinSocEstimate(project!.id, {
        dataset_id: sourceDatasetId || null,
        protocol,
        true_initial_soc: initSocPct / 100,
        initial_soc_guess: socGuessPct / 100,
        voltage_noise_mv: vNoiseMv,
        current_bias_a: iBiasA,
        ecm: ecmPayload,
        thermal: thermalPayload,
      });
      setSocRun(resp.analysis);
      await onAnalysisCreated();
    } catch (ex: any) {
      setErr(ex.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleRunIdentify() {
    setBusy(true);
    setErr(null);
    try {
      const resp = await api.runTwinIdentify(project!.id, {
        dataset_id: sourceDatasetId || null,
        protocol,
        initial_soc: initSocPct / 100,
        fit_fraction: fitFractionPct / 100,
        model_type: modelType === "2RC" ? "1RC" : modelType,
        chemistry,
        nominal_capacity_ah: capAh,
      });
      setIdRun(resp.analysis);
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
            <BatteryCharging className="w-5 h-5 text-[#087F5B]" />
            Battery Digital Twin Studio
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Simulation-based Rint/1RC/2RC ECM, lumped thermal dynamics, causal CC/EKF/UKF SOC estimation &amp; Trust-Region parameter ID.
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-500">Input Stream:</span>
          <select
            aria-label="Digital twin telemetry source"
            value={sourceDatasetId}
            onChange={(e) => setSourceDatasetId(e.target.value)}
            className="rounded-xl border border-slate-300 dark:border-[#193B40] bg-white dark:bg-[#0C2428] px-3 py-2 font-medium"
          >
            <option value="">Synthetic V-I-T Benchmark ({protocol})</option>
            {vitDatasets.map((d) => (
              <option key={d.id} value={d.id}>
                Uploaded: {d.name} ({d.row_count} pts)
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Explicit Honesty Provenance Banner */}
      <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 px-4 py-2.5 text-xs flex items-start gap-2 text-amber-900 dark:text-amber-200">
        <Info className="w-4 h-4 shrink-0 mt-0.5" />
        <div>
          <strong>Model Provenance Boundary:</strong>{" "}
          {valStatus?.headline ||
            "Simulation-based digital battery model; built-in profiles are synthetic benchmarks unless measured V-I-T telemetry is uploaded."}
        </div>
      </div>

      {err && (
        <div className="rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-700 dark:text-rose-300 p-3 text-xs">
          {err}
        </div>
      )}

      {/* Sub-navigation */}
      <div className="inline-flex flex-wrap rounded-xl bg-white dark:bg-[#0C2428] border border-slate-200 dark:border-[#193B40] p-1 text-xs">
        {[
          { id: "sim" as const, label: "Electro-Thermal ECM (ULTRA+)", icon: Flame, unlocked: true },
          { id: "soc" as const, label: "Causal CC/EKF/UKF SOC (ULTRA+)", icon: Cpu, unlocked: true },
          { id: "identify" as const, label: "Parameter ID & Holdout (PRO+)", icon: Sliders, unlocked: canId },
          { id: "audit" as const, label: "Dataset & Validation Audit", icon: Database, unlocked: true },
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

      {/* Shared Model Parameter Bar on Sim/Soc/ID */}
      {tab !== "audit" && (
        <div className="zenno-card p-5 space-y-4">
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
            <div>
              <label className="block font-medium mb-1">ECM Topology</label>
              <select value={modelType} onChange={(e) => setModelType(e.target.value as any)} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-white dark:bg-[#0C2428] px-3 py-2">
                <option value="Rint">Rint (Ohmic)</option>
                <option value="1RC">1RC Thevenin</option>
                <option value="2RC">2RC Dual-Tank</option>
              </select>
            </div>
            <div>
              <label className="block font-medium mb-1">Chemistry OCV</label>
              <select value={chemistry} onChange={(e) => setChemistry(e.target.value as any)} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-white dark:bg-[#0C2428] px-3 py-2">
                <option value="LFP">LFP (3.2V Nominal)</option>
                <option value="NMC">NMC (3.7V Nominal)</option>
              </select>
            </div>
            <div>
              <label className="block font-medium mb-1">Drive / Pulse Protocol</label>
              <select value={protocol} onChange={(e) => setProtocol(e.target.value)} disabled={Boolean(sourceDatasetId)} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-white dark:bg-[#0C2428] px-3 py-2">
                <option value="HPPC Pulse">HPPC Pulse</option>
                <option value="Dynamic Drive">Dynamic Drive</option>
                <option value="Step Relaxation">Step Relaxation</option>
              </select>
            </div>
            <div>
              <label className="block font-medium mb-1">Nominal Ah</label>
              <input type="number" step="any" value={capAh} onChange={(e) => setCapAh(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
            </div>
            <div>
              <label className="block font-medium mb-1">R₀ Ohmic (Ω) <InfoTip entry={glossary.r0_ohm} /></label>
              <input type="number" step="0.001" value={r0Ohm} onChange={(e) => setR0Ohm(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
            </div>
            <div>
              <label className="block font-medium mb-1">R₁ Polarization (Ω) <InfoTip entry={glossary.r1_ohm} /></label>
              <input type="number" step="0.001" disabled={modelType === "Rint"} value={r1Ohm} onChange={(e) => setR1Ohm(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
            </div>
            <div>
              <label className="block font-medium mb-1">C₁ Capacitance (F) <InfoTip entry={glossary.c1_farad} /></label>
              <input type="number" step="100" disabled={modelType === "Rint"} value={c1Farad} onChange={(e) => setC1Farad(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
            </div>
            {modelType === "2RC" && (
              <>
                <div>
                  <label className="block font-medium mb-1">R₂ Slow (Ω)</label>
                  <input type="number" step="0.001" value={r2Ohm} onChange={(e) => setR2Ohm(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
                </div>
                <div>
                  <label className="block font-medium mb-1">C₂ Slow (F)</label>
                  <input type="number" step="500" value={c2Farad} onChange={(e) => setC2Farad(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
                </div>
              </>
            )}
            <div>
              <label className="block font-medium mb-1">C_th (J/K) <InfoTip entry={glossary.c_th_j_per_k} /></label>
              <input type="number" step="50" value={cTh} onChange={(e) => setCTh(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
            </div>
            <div>
              <label className="block font-medium mb-1">R_th (K/W) <InfoTip entry={glossary.r_th_k_per_w} /></label>
              <input type="number" step="0.1" value={rTh} onChange={(e) => setRTh(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
            </div>
            <div>
              <label className="block font-medium mb-1">Ambient Temp (°C)</label>
              <input type="number" step="1" value={ambTemp} onChange={(e) => setAmbTemp(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
            </div>
            <div>
              <label className="block font-medium mb-1">SOH (%) / Init SOC (%)</label>
              <div className="flex gap-2">
                <input type="number" value={sohPct} onChange={(e) => setSohPct(Number(e.target.value))} className="w-1/2 rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-2.5 py-2" />
                <input type="number" value={initSocPct} onChange={(e) => setInitSocPct(Number(e.target.value))} className="w-1/2 rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-2.5 py-2" />
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 1: ELECTRO-THERMAL SIMULATION */}
      {tab === "sim" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="inline-flex items-center gap-2 text-xs">
              <input
                type="checkbox"
                checked={linkDegradation}
                disabled={!capabilities.has("digital_twin_degradation")}
                onChange={(e) => setLinkDegradation(e.target.checked)}
              />
              Compute Digital Twin Aging Stress Link ({capabilities.has("digital_twin_degradation") ? "Unlocked in PRO+" : "PRO+ only"})
            </label>
            <button
              type="button"
              disabled={busy}
              onClick={handleRunSim}
              className="rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-5 py-2.5 text-xs font-semibold inline-flex items-center gap-1.5 transition"
            >
              {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
              Run Electro-Thermal Digital Twin
            </button>
          </div>

          <BatteryTwinSchematic simResult={simData || null} dark={dark} />

          {simData && (
            <div className="space-y-4">
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                {[
                  { label: "Final SOC", value: `${simData.summary.final_soc_pct}%`, sub: `Initial ${simData.summary.initial_soc_pct}%` },
                  { label: "Voltage Envelope", value: `${simData.summary.min_voltage_v.toFixed(3)}–${simData.summary.max_voltage_v.toFixed(3)} V`, sub: `${simData.chemistry} ${simData.model_type}` },
                  { label: "Peak Lumped Temp", value: `${simData.summary.peak_temperature_c.toFixed(2)} °C`, sub: `Heat ${simData.summary.total_heat_gen_kj.toFixed(2)} kJ` },
                  { label: "Thermal Conservation", value: `${simData.summary.heat_rejected_kj.toFixed(2)} kJ rejected`, sub: `ΔStored ${simData.summary.stored_thermal_delta_kj.toFixed(2)} kJ` },
                ].map((c) => (
                  <div key={c.label} className="zenno-card p-4">
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">{c.label}</div>
                    <div className="text-lg font-bold text-[#087F5B] dark:text-[#41E6AE] mt-1">{c.value}</div>
                    <div className="text-[11px] text-slate-500 mt-0.5">{c.sub}</div>
                  </div>
                ))}
              </div>

              {simData.degradation_link && (
                <div className="zenno-card p-4 border-[#087F5B]/30 text-xs flex flex-wrap justify-between gap-2">
                  <div>
                    <strong>Digital Twin Degradation Stress Proxy:</strong> {simData.degradation_link.efc_per_run} EFC/run at{" "}
                    {simData.degradation_link.effective_temperature_c}°C → projected Year-1 hypothetical SOH{" "}
                    <strong>{simData.degradation_link.projected_year1_soh_pct}%</strong>.
                  </div>
                  <span className="text-slate-500">{simData.degradation_link.evidence_boundary}</span>
                </div>
              )}

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="zenno-card p-4">
                  <PlotlyChart data={simVoltageTraces} layout={{ title: { text: "Terminal Voltage vs Open-Circuit Potential (V)" }, xaxis: { title: { text: "Elapsed (s)" } }, yaxis: { title: { text: "Voltage (V)" } } }} dark={dark} height={300} />
                </div>
                <div className="zenno-card p-4">
                  <PlotlyChart data={simThermalTraces} layout={{ title: { text: "Lumped Cell/String Temperature (°C)" }, xaxis: { title: { text: "Elapsed (s)" } }, yaxis: { title: { text: "Temp (°C)" } } }} dark={dark} height={300} />
                </div>
              </div>

              {simData.explanation && (
                <TechnicalOutputPanel
                  title="Electro-Thermal Model Verification"
                  summaryContent={<p className="text-xs text-slate-600 dark:text-slate-300">{simData.explanation.what_happened}</p>}
                  rawPayload={simData}
                  limitations={simData.explanation.what_limitations_remain}
                  downloadFilename="zenno-digital-twin-sim.json"
                />
              )}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: CAUSAL SOC ESTIMATION (CC vs EKF vs UKF) */}
      {tab === "soc" && (
        <div className="space-y-4">
          <div className="zenno-card p-5 grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs items-end">
            <div>
              <label className="block font-medium mb-1">Initial Estimator Guess (%) <InfoTip entry={glossary.ekf_ukf_soc} /></label>
              <input type="number" step="1" value={socGuessPct} onChange={(e) => setSocGuessPct(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
            </div>
            <div>
              <label className="block font-medium mb-1">Voltage Noise (mV RMS)</label>
              <input type="number" step="0.5" value={vNoiseMv} onChange={(e) => setVNoiseMv(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
            </div>
            <div>
              <label className="block font-medium mb-1">Current Sensor Bias (A)</label>
              <input type="number" step="0.2" value={iBiasA} onChange={(e) => setIBiasA(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={handleRunSoc}
              className="rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-4 py-2.5 font-semibold inline-flex items-center justify-center gap-1.5 transition"
            >
              {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
              Run Causal CC / EKF / UKF
            </button>
          </div>

          {socData && (
            <div className="space-y-4">
              <div className="zenno-card p-4">
                <PlotlyChart
                  data={socTraces}
                  layout={{ title: { text: "Strictly Causal SOC Recovery: Coulomb Counting vs EKF vs UKF" }, xaxis: { title: { text: "Elapsed (s)" } }, yaxis: { title: { text: "State of Charge (%)" } } }}
                  dark={dark}
                  height={330}
                />
              </div>

              <div className="zenno-card overflow-x-auto">
                <table className="w-full text-xs">
                  <thead className="bg-slate-50 dark:bg-[#081F23] text-slate-500">
                    <tr>
                      <th className="text-left px-3 py-2.5">Causal Estimator</th>
                      <th className="text-right px-3 py-2.5">SOC MAE (pp)</th>
                      <th className="text-right px-3 py-2.5">SOC RMSE (pp)</th>
                      <th className="text-right px-3 py-2.5">95% Band Cov (%)</th>
                      <th className="text-right px-3 py-2.5">V RMSE (mV)</th>
                      <th className="text-right px-3 py-2.5">PSD Stable</th>
                      <th className="text-right px-3 py-2.5">Runtime (ms)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200/70 dark:divide-[#193B40]">
                    {Object.entries(socData.estimators || {}).map(([name, info]: [string, any]) => (
                      <tr key={name}>
                        <td className="px-3 py-2.5 font-semibold">{name}</td>
                        <td className="px-3 py-2.5 text-right">{info.soc_metrics ? info.soc_metrics.mae_pp.toFixed(3) : "—"}</td>
                        <td className="px-3 py-2.5 text-right font-semibold">{info.soc_metrics ? info.soc_metrics.rmse_pp.toFixed(3) : "—"}</td>
                        <td className="px-3 py-2.5 text-right">{info.soc_metrics?.coverage_95_pct != null ? `${info.soc_metrics.coverage_95_pct}%` : "N/A"}</td>
                        <td className="px-3 py-2.5 text-right">{info.voltage_rmse_mv.toFixed(2)}</td>
                        <td className="px-3 py-2.5 text-right">{info.psd_stable ? "Yes" : "Clamped"}</td>
                        <td className="px-3 py-2.5 text-right">{info.runtime_ms.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: PARAMETER IDENTIFICATION */}
      {tab === "identify" && (
        !canId ? (
          <div className="zenno-card p-6 border-amber-500/30 text-xs flex items-center gap-3">
            <Lock className="w-5 h-5 text-amber-500 shrink-0" />
            <div>
              <strong>ULTRA PRO MAX Edition Required:</strong> Upgrade edition switcher to <strong>ULTRA PRO MAX</strong> to unlock bounded Trust-Region ECM parameter identification and holdout error testing.
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="zenno-card p-5 flex flex-wrap items-end justify-between gap-3 text-xs">
              <div className="w-56">
                <label className="block font-medium mb-1">Chronological Fit Split (%)</label>
                <input type="number" min={30} max={90} value={fitFractionPct} onChange={(e) => setFitFractionPct(Number(e.target.value))} className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2" />
              </div>
              <button
                type="button"
                disabled={busy}
                onClick={handleRunIdentify}
                className="rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-5 py-2.5 font-semibold inline-flex items-center gap-1.5 transition"
              >
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
                Identify ECM Parameters (Trust-Region)
              </button>
            </div>

            {idData && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                  {[
                    { label: "Identified R₀", value: `${idData.identified_params.r0_ohm.toFixed(5)} Ω`, sub: `SE ±${idData.identified_params.r0_se_ohm ?? "N/A"}` },
                    { label: "Identified R₁ / C₁", value: `${idData.identified_params.r1_ohm.toFixed(5)} Ω / ${idData.identified_params.c1_farad.toFixed(0)} F`, sub: `τ₁ = ${idData.identified_params.tau1_seconds} s` },
                    { label: "Fit Window RMSE", value: `${idData.fit_metrics.rmse_mv.toFixed(2)} mV`, sub: `${idData.fit_samples} samples` },
                    { label: "Untouched Holdout RMSE", value: `${idData.holdout_metrics.rmse_mv.toFixed(2)} mV`, sub: `${idData.holdout_samples} held-out pts · MAE ${idData.holdout_metrics.mae_mv.toFixed(2)} mV` },
                  ].map((c) => (
                    <div key={c.label} className="zenno-card p-4">
                      <div className="text-[11px] uppercase tracking-wider text-slate-400">{c.label}</div>
                      <div className="text-lg font-bold text-[#087F5B] dark:text-[#41E6AE] mt-1">{c.value}</div>
                      <div className="text-[11px] text-slate-500 mt-0.5">{c.sub}</div>
                    </div>
                  ))}
                </div>

                {idData.poorly_conditioned && (
                  <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-3 text-xs text-amber-800 dark:text-amber-200 flex items-center gap-2">
                    <ShieldAlert className="w-4 h-4 shrink-0" />
                    High Jacobian condition number ({idData.jacobian_condition_number}); excitation may correlate parameters.
                  </div>
                )}

                <div className="zenno-card p-4">
                  <PlotlyChart
                    data={(idTraces as any).traces || []}
                    layout={{
                      title: { text: "Parameter Identification: Measured vs Predicted Voltage (Fit / Holdout)" },
                      xaxis: { title: { text: "Elapsed (s)" } },
                      yaxis: { title: { text: "Voltage (V)" } },
                      shapes: [
                        {
                          type: "line",
                          x0: (idTraces as any).splitT,
                          x1: (idTraces as any).splitT,
                          y0: 0,
                          y1: 1,
                          yref: "paper",
                          line: { color: "#FFAC32", width: 2, dash: "dash" },
                        },
                      ],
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

      {/* TAB 4: DATASET PROVENANCE & VALIDATION AUDIT */}
      {tab === "audit" && (
        <div className="zenno-card p-5 space-y-4 text-xs">
          <div className="font-semibold flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-amber-500" />
            Local Battery Dataset Suitability Audit for Dynamic Digital Twin Validation
          </div>
          <p className="text-slate-600 dark:text-slate-300">
            ZENNO distinguishes cycle-level capacity aging archives from sub-second dynamic V-I-T waveforms:
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 dark:bg-[#081F23] text-slate-500">
                <tr>
                  <th className="text-left px-3 py-2">Artifact</th>
                  <th className="text-left px-3 py-2">License</th>
                  <th className="text-left px-3 py-2">Dynamic V-I-T Suitable</th>
                  <th className="text-left px-3 py-2">Provenance / Audit Finding</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200/70 dark:divide-[#193B40]">
                {(valStatus?.local_cached_datasets_audit || []).map((row: any) => (
                  <tr key={row.artifact}>
                    <td className="px-3 py-2 font-mono">{row.artifact}</td>
                    <td className="px-3 py-2">{row.license}</td>
                    <td className="px-3 py-2">{row.suitable_for_dynamic_ecm_vit ? "Yes" : "No (Checkups Only)"}</td>
                    <td className="px-3 py-2">{row.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
