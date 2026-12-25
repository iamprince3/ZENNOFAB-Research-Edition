import React, { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { CheckCircle2, Download, Eye, FileSpreadsheet, FlaskConical, Gauge, Save, ShieldCheck, Upload, Zap } from "lucide-react";
import { api, downloadBlob } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { InfoTip } from "../components/InfoTip";
import type { BatteryConfig, DatasetSummary, EditionId, GlossaryEntry, GridConfig, Project, TariffConfig } from "../types/zenno";

interface DataCenterProps {
  project: Project | null;
  datasets: DatasetSummary[];
  glossary: Record<string, GlossaryEntry>;
  edition: EditionId;
  capabilities: Set<string>;
  onRefreshProject: (id: string) => Promise<void>;
  onGoSimulation: () => void;
}

const DEFAULT_BATTERY: BatteryConfig = {
  enabled: true,
  nominal_energy_kwh: 100,
  max_charge_kw: 25,
  max_discharge_kw: 25,
  charge_efficiency: 0.9,
  discharge_efficiency: 0.8,
  soh: 0.8,
  min_soc: 0.1,
  max_soc: 0.9,
  initial_soc: 0.5,
  temperature_c: 25,
  replacement_inr_per_kwh: 18000,
};

const DEFAULT_TARIFF: TariffConfig = {
  tariff_kind: "Custom INR",
  off_peak: 7,
  peak: 12,
  peak_start_utc: 11,
  peak_end_utc: 13,
  export_credit: 2,
  demand_charge: 35,
  replacement_per_kwh: 18000,
  power_factor: 0.95,
};

export const DataCenterWorkspace: React.FC<DataCenterProps> = ({
  project,
  datasets,
  glossary,
  edition,
  capabilities,
  onRefreshProject,
  onGoSimulation,
}) => {
  const [tab, setTab] = useState<"battery" | "energy" | "financial" | "research">("battery");
  const [battery, setBattery] = useState<BatteryConfig>(DEFAULT_BATTERY);
  const [grid, setGrid] = useState<GridConfig>({ max_import_kw: null, max_export_kw: null });
  const [tariff, setTariff] = useState<TariffConfig>(DEFAULT_TARIFF);

  // Import wizard state: UPLOAD -> SHEET -> PREVIEW -> MAP -> VALIDATE -> CONFIRM
  const [fileObj, setFileObj] = useState<File | null>(null);
  const [inspectData, setInspectData] = useState<Record<string, any> | null>(null);
  const [selectedSheet, setSelectedSheet] = useState<string>("");
  const [datasetKind, setDatasetKind] = useState<string>("site_energy");
  const [datasetName, setDatasetName] = useState<string>("");
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [intervalMin, setIntervalMin] = useState<number>(60);
  const [assumeNaiveUtc, setAssumeNaiveUtc] = useState<boolean>(false);
  const [sourceTimezone, setSourceTimezone] = useState<string>("");
  const [missingDataPolicy, setMissingDataPolicy] = useState<"strict" | "preserve_flag">("strict");
  const [extractionConfirmed, setExtractionConfirmed] = useState<boolean>(false);
  const [powerUnit, setPowerUnit] = useState<"kW" | "W">("kW");
  const [validationPreview, setValidationPreview] = useState<Record<string, any> | null>(null);
  const [templates, setTemplates] = useState<any[]>([]);
  const [templateName, setTemplateName] = useState<string>("Site Energy Standard");
  const [rowsView, setRowsView] = useState<{
    datasetName: string;
    datasetId: string;
    totalRows: number;
    offset: number;
    limit: number;
    columns: string[];
    rows: Record<string, any>[];
  } | null>(null);
  const [selectedQualityDs, setSelectedQualityDs] = useState<DatasetSummary | null>(null);

  // Manual entry
  const [manualText, setManualText] = useState(
    "2026-12-04T09:00:00Z,30,0,0\n2026-12-04T10:00:00Z,40,50,-20\n2026-12-04T11:00:00Z,80,10,14.4\n2026-12-04T12:00:00Z,50,0,0"
  );
  const [manualName, setManualName] = useState("Manual Site Entry");
  const [manualCadence, setManualCadence] = useState(60);

  // Explicit synthetic demo loader
  const [synthScenario, setSynthScenario] = useState("Normal");
  const [synthMinutes, setSynthMinutes] = useState(60);

  // Tariff sheet manual confirmation
  const [pendingTariffDs, setPendingTariffDs] = useState<DatasetSummary | null>(null);
  const [tariffConfirmVals, setTariffConfirmVals] = useState({
    off_peak: 7,
    peak: 12,
    export_credit: 2,
    demand_charge: 35,
  });

  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (!project) return;
    setBattery(project.battery_config || DEFAULT_BATTERY);
    setGrid(project.grid_config || { max_import_kw: null, max_export_kw: null });
    setTariff(project.tariff_config || DEFAULT_TARIFF);
  }, [project?.id, project?.updated_at]);

  if (!project) {
    return (
      <EmptyStateCard
        icon={FileSpreadsheet}
        title="No Active Project"
        description="Select or create a project first before configuring battery parameters or importing CSV/Excel telemetry."
      />
    );
  }

  const handleSaveBatteryGrid = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    setBusy(true);
    try {
      await api.updateProject(project.id, { battery_config: battery, grid_config: grid });
      await onRefreshProject(project.id);
      setMsg("Battery & grid limits validated and saved.");
    } catch (e2: any) {
      setErr(e2.message || "Invalid battery or grid parameters.");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveTariff = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    setBusy(true);
    try {
      await api.updateProject(project.id, { tariff_config: tariff });
      await onRefreshProject(project.id);
      setMsg("Tariff settings saved.");
    } catch (e2: any) {
      setErr(e2.message || "Invalid tariff settings.");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    api.listMappingTemplates().then((r) => setTemplates(r.templates || [])).catch(() => {});
  }, []);

  const handleFileInspect = async (file: File, sheet?: string) => {
    setErr(null);
    setMsg(null);
    setValidationPreview(null);
    setBusy(true);
    try {
      const res = await api.inspectUpload(file, sheet);
      setFileObj(file);
      setInspectData(res);
      setSelectedSheet(res.selected_sheet || "");
      setDatasetKind(res.recommended_kind || "site_energy");
      setDatasetName(file.name.replace(/\.[^.]+$/, ""));
      setMapping(res.suggested_mapping || {});
      setExtractionConfirmed(res.extraction_tier === "native_exact");
      if (res.detected_timezone_hint) {
        setSourceTimezone(res.detected_timezone_hint);
      }
    } catch (e2: any) {
      setErr(e2.message || "File inspection failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleValidateOrConfirm = async (confirmSave: boolean) => {
    if (!fileObj) return;
    setErr(null);
    setMsg(null);
    setBusy(true);
    try {
      const res = await api.importDataset(project.id, {
        file: fileObj,
        dataset_name: datasetName || fileObj.name,
        dataset_kind: datasetKind,
        sheet_name: selectedSheet || undefined,
        column_mapping: mapping,
        interval_minutes: intervalMin,
        assume_naive_utc: assumeNaiveUtc,
        source_timezone: sourceTimezone || undefined,
        power_unit: powerUnit,
        missing_data_policy: missingDataPolicy,
        extraction_confirmed: extractionConfirmed,
        confirm_save: confirmSave,
      });
      if (!confirmSave) {
        setValidationPreview(res.dataset);
        setMsg("Validation passed! Review quality report & compatible models below, then click Confirm & Save Dataset.");
      } else {
        setValidationPreview(null);
        setInspectData(null);
        setFileObj(null);
        await onRefreshProject(project.id);
        if (res.dataset.dataset_kind === "tariff_sheet") {
          const full = await api.getDataset(project.id, res.dataset.id);
          setPendingTariffDs(full.dataset);
          const rows = full.dataset.payload?.tariff_rows || [];
          const rates = rows.map((r: any) => r.import_rate_inr_kwh).filter((v: any) => typeof v === "number");
          setTariffConfirmVals({
            off_peak: rates.length ? Math.min(...rates) : 7,
            peak: rates.length ? Math.max(...rates) : 12,
            export_credit: rows[0]?.export_credit_inr_kwh ?? 2,
            demand_charge: rows[0]?.demand_charge_inr_kw ?? 35,
          });
        }
        setMsg(`Dataset "${res.dataset.name}" validated and persisted (${res.dataset.row_count} rows).`);
      }
    } catch (e2: any) {
      setErr(e2.message || "Dataset validation failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleLoadRowsPage = async (ds: DatasetSummary, offset = 0) => {
    if (!project) return;
    setBusy(true);
    try {
      const res = await api.getDatasetRows(project.id, ds.id, offset, 50);
      const rowsArr = res.rows || [];
      const colsArr = res.columns && res.columns.length > 0 ? res.columns : (rowsArr.length > 0 ? Object.keys(rowsArr[0]) : []);
      setRowsView({
        datasetName: ds.name,
        datasetId: ds.id,
        totalRows: res.total_rows || rowsArr.length,
        offset: res.offset || 0,
        limit: res.limit || 50,
        columns: colsArr,
        rows: rowsArr,
      });
    } catch (e2: any) {
      setErr(e2.message || "Failed loading dataset rows.");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveTemplate = async () => {
    if (!templateName.trim()) return;
    try {
      const res = await api.saveMappingTemplate({
        name: templateName.trim(),
        dataset_kind: datasetKind,
        mapping,
        source_timezone: sourceTimezone || undefined,
      });
      setTemplates((prev) => [res.template, ...prev]);
      setMsg(`Saved mapping template "${res.template.name}".`);
    } catch (e2: any) {
      setErr(e2.message || "Could not save mapping template.");
    }
  };

  const handleManualSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    setBusy(true);
    try {
      const lines = manualText
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter(Boolean);
      const rows = lines.map((line) => {
        const parts = line.split(",").map((x) => x.trim());
        return {
          start_utc: parts[0],
          load_kw: Number(parts[1]),
          solar_kw: Number(parts[2] ?? 0),
          battery_power_kw: Number(parts[3] ?? 0),
        };
      });
      const res = await api.saveManualDataset(project.id, {
        name: manualName,
        interval_minutes: manualCadence,
        assume_naive_utc: false,
        rows,
      });
      await onRefreshProject(project.id);
      setMsg(`Manual dataset "${res.dataset.name}" saved (${res.dataset.row_count} intervals).`);
    } catch (e2: any) {
      setErr(e2.message || "Invalid manual interval rows.");
    } finally {
      setBusy(false);
    }
  };

  const handleLoadSynthetic = async () => {
    setErr(null);
    setMsg(null);
    setBusy(true);
    try {
      const res = await api.loadSyntheticBenchmark(project.id, {
        scenario_name: synthScenario,
        interval_minutes: synthMinutes,
        include_battery_preset: true,
      });
      await onRefreshProject(project.id);
      setMsg(`Loaded labeled synthetic benchmark "${res.dataset.name}".`);
    } catch (e2: any) {
      setErr(e2.message || "Failed to load synthetic benchmark.");
    } finally {
      setBusy(false);
    }
  };

  const mapTargets =
    datasetKind === "site_energy"
      ? [
          { key: "start_utc", label: "Timestamp (UTC) *" },
          { key: "load_kw", label: "Industrial Load *" },
          { key: "solar_kw", label: "Solar PV Generation" },
          { key: "battery_power_kw", label: "Battery AC Power (±)" },
        ]
      : datasetKind === "cell_capacity"
        ? [
            { key: "cell", label: "Cell ID *" },
            { key: "protocol", label: "Protocol *" },
            { key: "ordinal", label: "Ordinal *" },
            { key: "elapsed_h", label: "Elapsed Hours *" },
            { key: "capacity_ah", label: "Capacity (Ah) *" },
            { key: "discharged_ah", label: "Cumulative Discharged (Ah) *" },
          ]
        : datasetKind === "measurement_record"
          ? [
              { key: "timestamp", label: "Timestamp *" },
              { key: "power_kw", label: "Power (kW)" },
              { key: "energy_kwh", label: "Energy (kWh)" },
              { key: "voltage_v", label: "Voltage (V)" },
              { key: "current_a", label: "Current (A)" },
              { key: "temperature_c", label: "Temperature (°C)" },
              { key: "soc_pct", label: "SOC (%)" },
              { key: "source_id", label: "Source ID" },
              { key: "quality_flag", label: "Quality Flag" },
            ]
          : datasetKind === "battery_telemetry_vit"
            ? [
                { key: "time_s", label: "Elapsed Seconds (time_s) *" },
                { key: "current_a", label: "Current (A) *" },
                { key: "voltage_v", label: "Terminal Voltage (V) *" },
                { key: "temperature_c", label: "Temperature (°C)" },
                { key: "soc_truth", label: "Reference SOC (opt)" },
              ]
          : [
              { key: "period_label", label: "Period Label" },
              { key: "import_rate_inr_kwh", label: "Import Rate (INR/kWh) *" },
              { key: "export_credit_inr_kwh", label: "Export Credit (INR/kWh)" },
              { key: "demand_charge_inr_kw", label: "Demand Charge (INR/kW)" },
              { key: "start_hour_utc", label: "Start Hour (UTC)" },
              { key: "end_hour_utc", label: "End Hour (UTC)" },
            ];

  const availableTabs: Array<{ id: "battery" | "energy" | "financial" | "research"; label: string; icon: React.ComponentType<any> }> = [
    { id: "battery", label: "Battery & Grid", icon: Gauge },
    { id: "energy", label: "Energy Data & Import", icon: FileSpreadsheet },
  ];
  if (capabilities.has("energy_economics")) {
    availableTabs.push({ id: "financial", label: "Financial Data (INR)", icon: Zap });
  }
  availableTabs.push({ id: "research", label: "Measurements & Cell Data", icon: FlaskConical });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Intelligent Data Center</h1>
          <p className="text-xs text-slate-500">
            Configure battery ratings, import Excel/CSV site profiles, validate measurements, and inspect templates.
          </p>
        </div>
        {datasets.some((d) => d.dataset_kind === "site_energy") && (
          <button
            type="button"
            onClick={onGoSimulation}
            className="rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-4 py-2 text-xs font-semibold"
          >
            Proceed to Simulation →
          </button>
        )}
      </div>

      {/* Animated Section Switcher */}
      <div className="inline-flex flex-wrap gap-1 rounded-xl p-1 bg-slate-200/70 dark:bg-[#061518] border border-slate-200 dark:border-[#193B40]">
        {availableTabs.map((t) => {
          const Icon = t.icon;
          const active = tab === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-semibold transition-all duration-150 cursor-pointer ${
                active
                  ? "bg-[#081F23] text-[#41E6AE] shadow-sm"
                  : "text-slate-600 dark:text-slate-300 hover:text-[#081F23] dark:hover:text-white"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{t.label}</span>
            </button>
          );
        })}
      </div>

      {err && (
        <div className="rounded-xl bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800/60 p-3 text-xs text-red-800 dark:text-red-200">
          {err}
        </div>
      )}
      {msg && (
        <div className="rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800/60 p-3 text-xs text-emerald-900 dark:text-emerald-100 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 text-[#087F5B] dark:text-[#41E6AE]" />
          {msg}
        </div>
      )}

      {/* TAB 1: BATTERY & GRID */}
      {tab === "battery" && (
        <form
          onSubmit={handleSaveBatteryGrid}
          className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-5"
        >
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Battery Storage & Grid Interconnection Configuration</h2>
            <label className="inline-flex items-center gap-2 text-xs font-medium">
              <input
                type="checkbox"
                checked={battery.enabled}
                onChange={(e) => setBattery({ ...battery, enabled: e.target.checked })}
                className="accent-[#087F5B]"
              />
              Battery Enabled
            </label>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 text-xs">
            <div>
              <label className="block font-medium mb-1">
                Rated Energy Capacity (kWh) *
                <InfoTip entry={glossary.nominal_energy_kwh} />
              </label>
              <input
                type="number"
                step="any"
                disabled={!battery.enabled}
                value={battery.nominal_energy_kwh}
                onChange={(e) => setBattery({ ...battery, nominal_energy_kwh: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-medium mb-1">
                Charge Power Limit (kW) *
                <InfoTip entry={glossary.max_charge_kw} />
              </label>
              <input
                type="number"
                step="any"
                disabled={!battery.enabled}
                value={battery.max_charge_kw}
                onChange={(e) => setBattery({ ...battery, max_charge_kw: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-medium mb-1">
                Discharge Power Limit (kW) *
                <InfoTip entry={glossary.max_discharge_kw} />
              </label>
              <input
                type="number"
                step="any"
                disabled={!battery.enabled}
                value={battery.max_discharge_kw}
                onChange={(e) => setBattery({ ...battery, max_discharge_kw: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>

            <div>
              <label className="block font-medium mb-1">
                Initial SOC (%) *
                <InfoTip entry={glossary.initial_soc} />
              </label>
              <input
                type="number"
                step="any"
                disabled={!battery.enabled}
                value={Number((battery.initial_soc * 100).toFixed(4))}
                onChange={(e) => setBattery({ ...battery, initial_soc: Number(e.target.value) / 100 })}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-medium mb-1">
                Minimum SOC (%) *
                <InfoTip entry={glossary.min_soc} />
              </label>
              <input
                type="number"
                step="any"
                disabled={!battery.enabled}
                value={Number((battery.min_soc * 100).toFixed(4))}
                onChange={(e) => setBattery({ ...battery, min_soc: Number(e.target.value) / 100 })}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-medium mb-1">
                Maximum SOC (%) *
                <InfoTip entry={glossary.max_soc} />
              </label>
              <input
                type="number"
                step="any"
                disabled={!battery.enabled}
                value={Number((battery.max_soc * 100).toFixed(4))}
                onChange={(e) => setBattery({ ...battery, max_soc: Number(e.target.value) / 100 })}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>

            <div>
              <label className="block font-medium mb-1">
                State of Health — SOH (%) *
                <InfoTip entry={glossary.soh} />
              </label>
              <input
                type="number"
                step="any"
                disabled={!battery.enabled}
                value={Number((battery.soh * 100).toFixed(4))}
                onChange={(e) => setBattery({ ...battery, soh: Number(e.target.value) / 100 })}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-medium mb-1">
                Charge Efficiency (%) *
                <InfoTip entry={glossary.charge_efficiency} />
              </label>
              <input
                type="number"
                step="any"
                disabled={!battery.enabled}
                value={Number((battery.charge_efficiency * 100).toFixed(4))}
                onChange={(e) => setBattery({ ...battery, charge_efficiency: Number(e.target.value) / 100 })}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-medium mb-1">
                Discharge Efficiency (%) *
                <InfoTip entry={glossary.discharge_efficiency} />
              </label>
              <input
                type="number"
                step="any"
                disabled={!battery.enabled}
                value={Number((battery.discharge_efficiency * 100).toFixed(4))}
                onChange={(e) => setBattery({ ...battery, discharge_efficiency: Number(e.target.value) / 100 })}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>

            <div>
              <label className="block font-medium mb-1">
                Assumed Cell Temperature (°C)
                <InfoTip entry={glossary.temperature_c} />
              </label>
              <input
                type="number"
                step="any"
                value={battery.temperature_c}
                onChange={(e) => setBattery({ ...battery, temperature_c: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-medium mb-1">
                Grid Import Limit (kW, blank = unrestricted)
                <InfoTip entry={glossary.max_import_kw} />
              </label>
              <input
                type="number"
                step="any"
                placeholder="Unrestricted"
                value={grid.max_import_kw ?? ""}
                onChange={(e) =>
                  setGrid({ ...grid, max_import_kw: e.target.value === "" ? null : Number(e.target.value) })
                }
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-medium mb-1">
                Grid Export Limit (kW, 0 = zero export)
                <InfoTip entry={glossary.max_export_kw} />
              </label>
              <input
                type="number"
                step="any"
                placeholder="Unrestricted"
                value={grid.max_export_kw ?? ""}
                onChange={(e) =>
                  setGrid({ ...grid, max_export_kw: e.target.value === "" ? null : Number(e.target.value) })
                }
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={busy}
            className="rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-5 py-2.5 text-xs font-semibold transition"
          >
            Save Battery & Grid Configuration
          </button>
        </form>
      )}

      {/* TAB 2: ENERGY DATA & IMPORT PIPELINE */}
      {tab === "energy" && (
        <div className="space-y-5">
          {/* Templates Bar */}
          <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-4">
            <div className="text-xs font-semibold mb-2">Download Sample Templates (CSV / Excel / JSON)</div>
            <div className="flex flex-wrap gap-2 text-[11px]">
              {[
                ["site_combined", "Site Energy Profile (CSV)", "csv"],
                ["site_combined", "Site Energy Profile (XLSX)", "xlsx"],
                ["industrial_load", "Industrial Load (CSV)", "csv"],
                ["solar_generation", "Solar PV (CSV)", "csv"],
                ["battery_config", "Battery Spec (JSON)", "json"],
                ["electricity_tariff", "INR Tariff (XLSX)", "xlsx"],
                ["measurement_record", "Measurement Log (CSV)", "csv"],
                ["cell_capacity", "Cell Capacity (CSV)", "csv"],
                ["planning_site_profile", "Planning Site Profile (CSV)", "csv"],
                ["economic_assumptions", "Economic Assumptions (XLSX)", "xlsx"],
                ["battery_telemetry_vit", "Battery Telemetry V-I-T (CSV)", "csv"],
                ["battery_model_params", "Digital Twin Params (JSON)", "json"],
                ["experiment_config", "Experiment Config (JSON)", "json"],
              ].map(([kind, label, fmt]) => (
                <button
                  key={`${kind}-${fmt}`}
                  type="button"
                  onClick={() => downloadBlob(`/api/templates/${kind}?format=${fmt}`, `${kind}.${fmt}`)}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-slate-100 dark:bg-[#081F23] hover:bg-emerald-50 border border-slate-200 dark:border-[#193B40] font-medium"
                >
                  <Download className="w-3 h-3 text-[#087F5B]" />
                  {label}
                </button>
              ))}
            </div>
          </div>

          {/* 6-Stage File Upload Pipeline */}
          <div className="zenno-card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-sm font-semibold flex items-center gap-2">
                <Upload className="w-4 h-4 text-[#087F5B] dark:text-[#41E6AE]" />
                Excel &amp; CSV Import Pipeline
              </h2>
              <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-semibold">
                {[
                  { label: "1. Upload", done: Boolean(fileObj) },
                  { label: "2. Inspect & Map", done: Boolean(inspectData) },
                  { label: "3. Validate", done: Boolean(validationPreview) },
                  { label: "4. Save", done: !inspectData && datasets.length > 0 },
                ].map((st) => (
                  <span
                    key={st.label}
                    className={`px-2 py-0.5 rounded-full ${
                      st.done
                        ? "bg-emerald-500/15 text-[#087F5B] dark:text-[#41E6AE]"
                        : "bg-slate-100 dark:bg-[#081F23] text-slate-500 dark:text-slate-400"
                    }`}
                  >
                    {st.label}
                  </span>
                ))}
              </div>
            </div>

            <input
              type="file"
              accept=".csv,.xlsx,.xls,.json,.tsv,.txt,.gz,.pdf,.png,.jpg,.jpeg"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleFileInspect(f);
              }}
              className="block w-full text-xs file:mr-4 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-semibold file:bg-[#0B6E52] file:text-white hover:file:bg-[#095942]"
            />

            {busy && (
              <div className="rounded-xl border border-emerald-200 dark:border-emerald-800/60 bg-emerald-50/70 dark:bg-emerald-950/30 p-3 space-y-1.5 text-xs">
                <div className="flex items-center justify-between font-semibold text-[#0B6E52] dark:text-[#34D399]">
                  <span>Processing workbook / dataset asynchronously…</span>
                  <span className="font-mono text-[11px]">Inspect → Normalize TZ → Validate → Persist</span>
                </div>
                <div className="h-1.5 w-full rounded-full bg-emerald-200/70 dark:bg-emerald-900 overflow-hidden">
                  <div className="h-full w-2/3 rounded-full bg-[#0B6E52] dark:bg-[#10B981] animate-pulse" />
                </div>
              </div>
            )}

            {/* 4-Category Missing-Value & Zero Taxonomy */}
            <div className="rounded-xl border border-[#DCE3E0] dark:border-[#22343A] bg-[#F8FAF9] dark:bg-[#19272C]/40 px-3.5 py-2.5 flex flex-wrap items-center gap-2 text-[11px]">
              <span className="font-semibold text-[#0D1B1A] dark:text-[#ECF2F0] mr-1">Value Taxonomy:</span>
              <span className="px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/60 border border-emerald-200 dark:border-emerald-800 text-[#0B6E52] dark:text-[#34D399]">
                Measured Zero (0.0 preserved)
              </span>
              <span className="px-2 py-0.5 rounded-full bg-teal-50 dark:bg-teal-950/60 border border-teal-200 dark:border-teal-800 text-teal-800 dark:text-teal-300">
                User-Entered Zero (explicit)
              </span>
              <span className="px-2 py-0.5 rounded-full bg-amber-50 dark:bg-amber-950/60 border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-300">
                Missing Gap (null preserved when policy = preserve)
              </span>
              <span className="px-2 py-0.5 rounded-full bg-sky-50 dark:bg-sky-950/60 border border-sky-200 dark:border-sky-800 text-sky-800 dark:text-sky-300">
                Imputed (flagged only if policy = interpolate)
              </span>
            </div>

            {inspectData && (
              <div className="space-y-4 pt-3 border-t border-slate-200 dark:border-[#193B40]">
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs bg-slate-50 dark:bg-[#081F23] p-3 rounded-xl">
                  <div className="min-w-0 truncate" title={inspectData.filename}>
                    <span className="text-slate-500">File:</span> <strong>{inspectData.filename}</strong>
                  </div>
                  <div className="min-w-0 truncate">
                    <span className="text-slate-500">Type &amp; Tier:</span>{" "}
                    <strong className="uppercase">{inspectData.file_type}</strong>{" "}
                    <span className="font-mono text-[10px] text-emerald-700 dark:text-emerald-300">
                      ({inspectData.extraction_tier || "native_exact"})
                    </span>
                  </div>
                  <div>
                    <span className="text-slate-500">Rows:</span> <strong>{inspectData.row_count}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">Columns:</span> <strong>{(inspectData.columns || []).length}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500">TZ Hint:</span>{" "}
                    <strong>{inspectData.detected_timezone_hint || "Not specified"}</strong>
                  </div>
                </div>

                {inspectData.sheet_profiles?.length > 1 && (
                  <div className="flex flex-wrap gap-1.5 text-[11px]">
                    {inspectData.sheet_profiles.map((sp: any) => (
                      <button
                        key={sp.sheet_name}
                        type="button"
                        onClick={() => {
                          setSelectedSheet(sp.sheet_name);
                          if (fileObj) handleFileInspect(fileObj, sp.sheet_name);
                        }}
                        className={`px-2.5 py-1 rounded-lg border cursor-pointer ${
                          selectedSheet === sp.sheet_name
                            ? "border-[#087F5B] bg-emerald-500/15 font-semibold"
                            : "border-slate-200 dark:border-[#193B40] opacity-80"
                        }`}
                        title={sp.reason}
                      >
                        {sp.sheet_name} · <span className="font-mono">{sp.classification}</span>
                      </button>
                    ))}
                  </div>
                )}

                {inspectData.requires_confirmation &&
                  inspectData.extraction_tier !== "native_exact" &&
                  inspectData.extraction_tier !== "native_structured" && (
                  <label className="flex items-start gap-2 rounded-xl bg-amber-50 dark:bg-amber-950/35 border border-amber-300 dark:border-amber-700/60 p-3 text-xs">
                    <input
                      type="checkbox"
                      checked={extractionConfirmed}
                      onChange={(e) => setExtractionConfirmed(e.target.checked)}
                      className="mt-0.5 accent-[#087F5B]"
                    />
                    <span>
                      <strong>Extracted/Experimental Adapter ({inspectData.extraction_tier}):</strong> I have inspected the preview rows and extracted page/OCR locations and confirm these numeric values before persisting.
                    </span>
                  </label>
                )}

                <div className="grid grid-cols-1 sm:grid-cols-5 gap-3 text-xs">
                  <div>
                    <label className="block font-medium mb-1">Dataset Name</label>
                    <input
                      type="text"
                      value={datasetName}
                      onChange={(e) => setDatasetName(e.target.value)}
                      className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                    />
                  </div>
                  <div>
                    <label className="block font-medium mb-1">Worksheet</label>
                    <select
                      value={selectedSheet}
                      onChange={(e) => {
                        setSelectedSheet(e.target.value);
                        if (fileObj) handleFileInspect(fileObj, e.target.value);
                      }}
                      className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                    >
                      {(inspectData.sheet_names || []).map((s: string) => (
                        <option key={s} value={s}>
                          {s}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block font-medium mb-1">Source Timezone</label>
                    <select
                      aria-label="Source Timezone"
                      value={sourceTimezone}
                      onChange={(e) => setSourceTimezone(e.target.value)}
                      className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                    >
                      <option value="">Auto / Detect</option>
                      <option value="Asia/Kolkata">Asia/Kolkata (IST)</option>
                      <option value="UTC">UTC</option>
                      <option value="America/New_York">America/New_York</option>
                      <option value="Europe/London">Europe/London</option>
                      <option value="Asia/Dubai">Asia/Dubai</option>
                    </select>
                  </div>
                  <div>
                    <label className="block font-medium mb-1">Missing Data Policy</label>
                    <select
                      aria-label="Missing Data Policy"
                      value={missingDataPolicy}
                      onChange={(e) => setMissingDataPolicy(e.target.value as "strict" | "preserve_flag")}
                      className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                    >
                      <option value="strict">Strict (Reject missing)</option>
                      <option value="preserve_flag">Preserve NULL &amp; Flag</option>
                    </select>
                  </div>
                  <div>
                    <label className="block font-medium mb-1">Target Data Model</label>
                    <select
                      value={datasetKind}
                      onChange={(e) => setDatasetKind(e.target.value)}
                      className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                    >
                      <option value="site_energy">Site Energy Time Series</option>
                      <option value="measurement_record">Recorded Measurement Log</option>
                      {capabilities.has("digital_twin_sim") && <option value="battery_telemetry_vit">Battery Telemetry V-I-T</option>}
                      {capabilities.has("tariff_sheet_import") && <option value="tariff_sheet">Electricity Billing Tariff</option>}
                      {capabilities.has("battery_ml") && <option value="cell_capacity">Cell Capacity Diagnostics</option>}
                    </select>
                  </div>
                </div>

                {datasetKind === "site_energy" && (
                  <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-xs">
                    <div>
                      <label className="block font-medium mb-1">Cadence (min)</label>
                      <input
                        type="number"
                        step="any"
                        value={intervalMin}
                        onChange={(e) => setIntervalMin(Number(e.target.value))}
                        className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                      />
                    </div>
                    <div>
                      <label className="block font-medium mb-1">Power Unit</label>
                      <select
                        value={powerUnit}
                        onChange={(e) => setPowerUnit(e.target.value as "kW" | "W")}
                        className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                      >
                        <option value="kW">kW</option>
                        <option value="W">Watts (→ kW)</option>
                      </select>
                    </div>
                  </div>
                )}

                {/* Column Mapping */}
                {inspectData.file_type !== "uconn_gzip" && (
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <span className="font-semibold">Column Mapping &amp; Reusable Templates</span>
                      <div className="flex flex-wrap items-center gap-2">
                        {templates.length > 0 && (
                          <select
                            aria-label="Apply Mapping Template"
                            defaultValue=""
                            onChange={(e) => {
                              const t = templates.find((x) => x.id === e.target.value);
                              if (t) {
                                setMapping(t.mapping || {});
                                if (t.source_timezone) setSourceTimezone(t.source_timezone);
                              }
                            }}
                            className="rounded-lg border border-slate-300 dark:border-[#193B40] bg-transparent px-2 py-1 text-[11px]"
                          >
                            <option value="">Apply saved template…</option>
                            {templates.map((t) => (
                              <option key={t.id} value={t.id}>
                                {t.name} ({t.dataset_kind})
                              </option>
                            ))}
                          </select>
                        )}
                        <input
                          type="text"
                          value={templateName}
                          onChange={(e) => setTemplateName(e.target.value)}
                          placeholder="Template name"
                          className="rounded-lg border border-slate-300 dark:border-[#193B40] bg-transparent px-2 py-1 text-[11px] w-32"
                        />
                        <button
                          type="button"
                          onClick={handleSaveTemplate}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-300 dark:border-[#193B40] px-2 py-1 text-[11px] font-medium hover:bg-slate-100"
                        >
                          <Save className="w-3 h-3" /> Save Mapping
                        </button>
                        <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 dark:text-slate-300">
                          <input
                            type="checkbox"
                            checked={assumeNaiveUtc}
                            onChange={(e) => setAssumeNaiveUtc(e.target.checked)}
                          />
                          Treat naive timestamps as UTC
                        </label>
                      </div>
                    </div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs">
                      {mapTargets.map((t) => (
                        <div key={t.key}>
                          <label className="block text-[11px] text-slate-500 mb-1">{t.label}</label>
                          <select
                            value={mapping[t.key] || ""}
                            onChange={(e) => setMapping({ ...mapping, [t.key]: e.target.value })}
                            className="w-full rounded-lg border border-slate-300 dark:border-[#193B40] bg-transparent px-2.5 py-1.5"
                          >
                            <option value="">— Unmapped —</option>
                            {(inspectData.columns || []).map((c: string) => (
                              <option key={c} value={c}>
                                {c}
                              </option>
                            ))}
                          </select>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Preview Table */}
                {inspectData.preview_rows?.length > 0 && (
                  <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-[#193B40] max-h-48">
                    <table className="w-full text-[11px] text-left">
                      <thead className="bg-slate-100 dark:bg-[#081F23]">
                        <tr>
                          {(inspectData.columns || []).map((c: string) => (
                            <th key={c} className="px-2.5 py-1.5 font-semibold whitespace-nowrap">
                              {c}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {inspectData.preview_rows.slice(0, 6).map((row: Record<string, any>, idx: number) => (
                          <tr key={idx} className="border-t border-slate-100 dark:border-[#193B40]">
                            {(inspectData.columns || []).map((c: string) => (
                              <td key={c} className="px-2.5 py-1 whitespace-nowrap">
                                {String(row[c] ?? "")}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {validationPreview && (
                  <div className="rounded-xl bg-emerald-50 dark:bg-emerald-950/35 border border-emerald-200 dark:border-emerald-800/60 p-3 text-xs text-emerald-900 dark:text-emerald-100 space-y-2">
                    <div className="font-semibold">Quality Report &amp; Model Compatibility Matrix</div>
                    <div>
                      Rows: {validationPreview.row_count} · Range: {validationPreview.start_utc || "N/A"} to{" "}
                      {validationPreview.end_utc || "N/A"} · Completeness:{" "}
                      {validationPreview.quality?.completeness_pct ?? 100}% · Missing:{" "}
                      {validationPreview.validation?.missing_values ?? 0} · Observed Zeros:{" "}
                      {validationPreview.validation?.observed_zeros ?? 0}
                    </div>
                    {validationPreview.quality?.compatible_models && (
                      <div className="flex flex-wrap gap-1.5">
                        {Object.entries(validationPreview.quality.compatible_models).map(([mKey, mVal]: [string, any]) => (
                          <span
                            key={mKey}
                            title={mVal.reason}
                            className={`px-2 py-0.5 rounded font-mono text-[10px] border ${
                              mVal.compatible
                                ? "bg-emerald-500/15 border-emerald-500/40"
                                : "bg-slate-500/10 border-slate-400/30 opacity-70"
                            }`}
                          >
                            {mKey}: {mVal.compatible ? "READY" : "NO"}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleValidateOrConfirm(false)}
                    className="rounded-xl border border-[#081F23] px-4 py-2 text-xs font-semibold hover:bg-slate-100"
                  >
                    Validate Mapped Data
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => handleValidateOrConfirm(true)}
                    className="rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-4 py-2 text-xs font-semibold"
                  >
                    Confirm & Save Dataset
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* Manual Entry & Explicit Synthetic Benchmark */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <form
              onSubmit={handleManualSubmit}
              className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-3"
            >
              <h3 className="text-sm font-semibold">Manual Site Data Entry</h3>
              <p className="text-[11px] text-slate-500">
                Enter comma-separated rows: <code>start_utc, load_kw, solar_kw, battery_power_kw</code>
              </p>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <input
                  type="text"
                  value={manualName}
                  onChange={(e) => setManualName(e.target.value)}
                  placeholder="Dataset name"
                  className="rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-1.5"
                />
                <select
                  value={manualCadence}
                  onChange={(e) => setManualCadence(Number(e.target.value))}
                  className="rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-1.5"
                >
                  <option value={60}>60-minute intervals</option>
                  <option value={15}>15-minute intervals</option>
                </select>
              </div>
              <textarea
                rows={5}
                value={manualText}
                onChange={(e) => setManualText(e.target.value)}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent p-2.5 text-xs font-mono"
              />
              <button
                type="submit"
                disabled={busy}
                className="rounded-xl bg-[#081F23] hover:bg-[#102D2C] text-white px-4 py-2 text-xs font-semibold"
              >
                Validate & Save Manual Rows
              </button>
            </form>

            <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-3">
              <h3 className="text-sm font-semibold">Explicit Synthetic Benchmark Loader</h3>
              <p className="text-[11px] text-slate-500">
                Optional labeled synthetic profiles from the ZENNO validated benchmark suite. Never loaded silently.
              </p>
              <div className="grid grid-cols-2 gap-2 text-xs">
                <select
                  value={synthScenario}
                  onChange={(e) => setSynthScenario(e.target.value)}
                  className="rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                >
                  <option value="Normal">Normal (4h)</option>
                  <option value="Synthetic 24-hour day">Synthetic 24-hour day</option>
                  <option value="Excess solar">Excess solar</option>
                  <option value="Zero export">Zero export</option>
                  <option value="Limited import">Limited import</option>
                  <option value="Peak demand">Peak demand</option>
                  <option value="Reduced SOH">Reduced SOH</option>
                  <option value="Infeasible discharge">Infeasible discharge</option>
                </select>
                <select
                  value={synthMinutes}
                  onChange={(e) => setSynthMinutes(Number(e.target.value))}
                  className="rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                >
                  <option value={60}>60 min</option>
                  <option value={15}>15 min</option>
                </select>
              </div>
              <button
                type="button"
                disabled={busy}
                onClick={handleLoadSynthetic}
                className="rounded-xl border border-[#087F5B] text-[#087F5B] hover:bg-emerald-50 px-4 py-2 text-xs font-semibold"
              >
                Load Labeled Synthetic Dataset
              </button>
            </div>
          </div>

          {/* Pending Billing Confirmation */}
          {pendingTariffDs && (
            <div className="rounded-2xl bg-amber-50 dark:bg-amber-950/35 border border-amber-200 dark:border-amber-800/60 p-4 space-y-3 text-xs">
              <div className="font-semibold text-amber-900 dark:text-amber-200">
                Manual Tariff Confirmation Required ({pendingTariffDs.filename})
              </div>
              <p className="text-amber-800 dark:text-amber-300">
                Verify extracted INR billing parameters below before applying them. Missing fields were left blank and not invented.
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                <label>
                  Off-Peak (INR/kWh)
                  <input
                    type="number"
                    step="any"
                    value={tariffConfirmVals.off_peak}
                    onChange={(e) => setTariffConfirmVals({ ...tariffConfirmVals, off_peak: Number(e.target.value) })}
                    className="w-full rounded-lg border border-amber-300 dark:border-amber-700 bg-white dark:bg-[#081F23] px-2 py-1 mt-1"
                  />
                </label>
                <label>
                  Peak (INR/kWh)
                  <input
                    type="number"
                    step="any"
                    value={tariffConfirmVals.peak}
                    onChange={(e) => setTariffConfirmVals({ ...tariffConfirmVals, peak: Number(e.target.value) })}
                    className="w-full rounded-lg border border-amber-300 dark:border-amber-700 bg-white dark:bg-[#081F23] px-2 py-1 mt-1"
                  />
                </label>
                <label>
                  Export Credit (INR/kWh)
                  <input
                    type="number"
                    step="any"
                    value={tariffConfirmVals.export_credit}
                    onChange={(e) => setTariffConfirmVals({ ...tariffConfirmVals, export_credit: Number(e.target.value) })}
                    className="w-full rounded-lg border border-amber-300 dark:border-amber-700 bg-white dark:bg-[#081F23] px-2 py-1 mt-1"
                  />
                </label>
                <label>
                  Demand Charge (INR/kW)
                  <input
                    type="number"
                    step="any"
                    value={tariffConfirmVals.demand_charge}
                    onChange={(e) => setTariffConfirmVals({ ...tariffConfirmVals, demand_charge: Number(e.target.value) })}
                    className="w-full rounded-lg border border-amber-300 dark:border-amber-700 bg-white dark:bg-[#081F23] px-2 py-1 mt-1"
                  />
                </label>
              </div>
              <button
                type="button"
                onClick={async () => {
                  await api.confirmTariffSheet(project.id, {
                    dataset_id: pendingTariffDs.id,
                    ...tariffConfirmVals,
                    confirmed: true,
                  });
                  setPendingTariffDs(null);
                  await onRefreshProject(project.id);
                  setMsg("Confirmed extracted tariff fields and updated project tariff.");
                }}
                className="rounded-lg bg-amber-700 text-white px-3.5 py-1.5 font-semibold"
              >
                Confirm & Apply Tariff
              </button>
            </div>
          )}

          {/* Dataset Registry Table */}
          <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5">
            <h3 className="text-sm font-semibold mb-3">Project Dataset Registry ({datasets.length})</h3>
            {datasets.length === 0 ? (
              <p className="text-xs text-slate-500">No datasets imported yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="border-b border-slate-200 dark:border-[#193B40] text-slate-500">
                    <tr>
                      <th className="py-2 pr-3">Name &amp; Version</th>
                      <th className="py-2 pr-3">Kind</th>
                      <th className="py-2 pr-3">Rows</th>
                      <th className="py-2 pr-3">Provenance</th>
                      <th className="py-2">Inspect / Quality</th>
                    </tr>
                  </thead>
                  <tbody>
                    {datasets.map((d) => (
                      <tr key={d.id} className="border-b border-slate-100 dark:border-[#193B40]">
                        <td className="py-2 pr-3 font-semibold">
                          {d.name} <span className="font-mono text-[10px] text-slate-400">v{d.version_num || 1}</span>
                        </td>
                        <td className="py-2 pr-3 font-mono text-[11px]">{d.dataset_kind}</td>
                        <td className="py-2 pr-3">{d.row_count}</td>
                        <td className="py-2 pr-3 text-slate-500 max-w-xs truncate">{d.provenance}</td>
                        <td className="py-2 flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() => handleLoadRowsPage(d, 0)}
                            className="inline-flex items-center gap-1 text-slate-700 dark:text-slate-200 hover:underline font-medium cursor-pointer"
                          >
                            <Eye className="w-3 h-3" /> Rows
                          </button>
                          {d.quality && (
                            <button
                              type="button"
                              onClick={() => setSelectedQualityDs(d)}
                              className="inline-flex items-center gap-1 text-emerald-700 dark:text-emerald-300 hover:underline font-medium cursor-pointer"
                            >
                              <ShieldCheck className="w-3 h-3" /> Quality
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() =>
                              downloadBlob(
                                `/api/projects/${project.id}/datasets/${d.id}/validation-report`,
                                `validation-${d.id}.json`
                              )
                            }
                            className="inline-flex items-center gap-1 text-[#087F5B] hover:underline font-medium cursor-pointer"
                          >
                            <Download className="w-3 h-3" />
                            JSON
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {selectedQualityDs?.quality && (
              <div className="mt-4 rounded-xl bg-slate-50 dark:bg-[#081F23] border border-slate-200 dark:border-[#193B40] p-3 text-xs space-y-2">
                <div className="flex items-center justify-between font-semibold">
                  <span>Quality &amp; Model Compatibility — {selectedQualityDs.name}</span>
                  <button type="button" onClick={() => setSelectedQualityDs(null)} className="text-slate-500 hover:underline">
                    Close
                  </button>
                </div>
                <div>
                  Completeness: {selectedQualityDs.quality.completeness_pct ?? 100}% · Timezone: {selectedQualityDs.source_timezone || "UTC"} · Sheet: {selectedQualityDs.worksheet || "csv"}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {Object.entries(selectedQualityDs.quality.compatible_models || {}).map(([k, v]: [string, any]) => (
                    <span
                      key={k}
                      title={v.reason}
                      className={`px-2 py-0.5 rounded font-mono text-[10px] border ${
                        v.compatible ? "bg-emerald-500/15 border-emerald-500/30" : "opacity-60 border-slate-400/30"
                      }`}
                    >
                      {k}: {v.compatible ? "COMPATIBLE" : v.reason}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {rowsView && (
              <div className="mt-4 rounded-xl bg-slate-50 dark:bg-[#081F23] border border-slate-200 dark:border-[#193B40] p-3 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-semibold">
                    Rows Viewer — {rowsView.datasetName} ({rowsView.offset + 1}–{Math.min(rowsView.offset + rowsView.rows.length, rowsView.totalRows)} of {rowsView.totalRows})
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={rowsView.offset <= 0 || busy}
                      onClick={() => handleLoadRowsPage({ id: rowsView.datasetId, name: rowsView.datasetName } as DatasetSummary, Math.max(0, rowsView.offset - 50))}
                      className="px-2 py-1 rounded border border-slate-300 dark:border-[#193B40] disabled:opacity-40"
                    >
                      Prev 50
                    </button>
                    <button
                      type="button"
                      disabled={rowsView.offset + rowsView.limit >= rowsView.totalRows || busy}
                      onClick={() => handleLoadRowsPage({ id: rowsView.datasetId, name: rowsView.datasetName } as DatasetSummary, rowsView.offset + 50)}
                      className="px-2 py-1 rounded border border-slate-300 dark:border-[#193B40] disabled:opacity-40"
                    >
                      Next 50
                    </button>
                    <button type="button" onClick={() => setRowsView(null)} className="text-slate-500 hover:underline">
                      Close
                    </button>
                  </div>
                </div>
                <div className="overflow-x-auto max-h-56">
                  <table className="w-full text-[11px] font-mono text-left">
                    <thead>
                      <tr className="border-b border-slate-200 dark:border-[#193B40]">
                        {(rowsView.columns || []).map((c) => (
                          <th key={c} className="px-2 py-1 whitespace-nowrap">
                            {c}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {(rowsView.rows || []).map((r, i) => (
                        <tr key={i} className="border-b border-slate-100 dark:border-slate-900">
                          {(rowsView.columns || []).map((c) => (
                            <td key={c} className="px-2 py-1 whitespace-nowrap">
                              {r[c] === null || r[c] === undefined ? "NULL" : String(r[c])}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 3: FINANCIAL DATA (PRO+) */}
      {tab === "financial" && (
        <form
          onSubmit={handleSaveTariff}
          className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-4 text-xs"
        >
          <div>
            <h2 className="text-sm font-semibold">INR Energy Economics & Tariff Assumptions</h2>
            <p className="text-slate-500 mt-0.5">
              INR is the primary financial currency. MSEDCL HT I(A) provides scoped partial import charges (excludes monthly kVA demand, taxes, FAC, and export settlement).
            </p>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className="block font-medium mb-1">Tariff Structure</label>
              <select
                value={tariff.tariff_kind}
                onChange={(e) => setTariff({ ...tariff, tariff_kind: e.target.value })}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              >
                <option value="Custom INR">Custom INR Study Tariff</option>
                <option value="MSEDCL HT I(A)">MSEDCL HT I(A) · FY 2026–27 Partial</option>
                <option value="Custom USD">Archived USD Research Benchmark</option>
              </select>
            </div>
            <div>
              <label className="block font-medium mb-1">
                Replacement Cost Assumption
                <InfoTip entry={glossary.replacement_inr_per_kwh} />
              </label>
              <input
                type="number"
                step="any"
                value={tariff.replacement_per_kwh}
                onChange={(e) => setTariff({ ...tariff, replacement_per_kwh: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
              />
            </div>
            {tariff.tariff_kind === "MSEDCL HT I(A)" ? (
              <div>
                <label className="block font-medium mb-1">
                  Assumed Power Factor
                  <InfoTip entry={glossary.power_factor} />
                </label>
                <input
                  type="number"
                  step="0.01"
                  min={0.1}
                  max={1}
                  value={tariff.power_factor}
                  onChange={(e) => setTariff({ ...tariff, power_factor: Number(e.target.value) })}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
            ) : (
              <>
                <div>
                  <label className="block font-medium mb-1">
                    Off-Peak Import Rate
                    <InfoTip entry={glossary.off_peak_inr} />
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={tariff.off_peak}
                    onChange={(e) => setTariff({ ...tariff, off_peak: Number(e.target.value) })}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">
                    Peak Import Rate
                    <InfoTip entry={glossary.peak_inr} />
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={tariff.peak}
                    onChange={(e) => setTariff({ ...tariff, peak: Number(e.target.value) })}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">
                    Export Credit Rate
                    <InfoTip entry={glossary.export_credit_inr} />
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={tariff.export_credit}
                    onChange={(e) => setTariff({ ...tariff, export_credit: Number(e.target.value) })}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">
                    Window Demand Charge
                    <InfoTip entry={glossary.demand_charge_inr} />
                  </label>
                  <input
                    type="number"
                    step="any"
                    value={tariff.demand_charge}
                    onChange={(e) => setTariff({ ...tariff, demand_charge: Number(e.target.value) })}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
              </>
            )}
          </div>
          <button
            type="submit"
            disabled={busy}
            className="rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white px-5 py-2.5 font-semibold"
          >
            Save Financial Tariff
          </button>
        </form>
      )}

      {/* TAB 4: RESEARCH & READ-ONLY MEASUREMENT RECORDS */}
      {tab === "research" && (
        <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-4">
          <div>
            <h2 className="text-sm font-semibold">Read-Only Measurement Records & Cell Diagnostics</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Modular read-only adapter for prerecorded telemetry (voltage, current, power, temperature, SOC, quality flags). No physical hardware connections or control commands exist in this release.
            </p>
          </div>
          <div className="space-y-2 text-xs">
            {datasets.filter((d) => d.dataset_kind === "measurement_record" || d.dataset_kind === "cell_capacity").length ===
            0 ? (
              <p className="text-slate-500">
                Use the <strong>Energy Data & Import</strong> tab to upload a <code>measurement_record</code> CSV/XLSX or{" "}
                {capabilities.has("battery_ml") ? "a cell capacity dataset (.csv / uconn-reil.csv.gz)." : "switch to Ultra Pro for cell capacity datasets."}
              </p>
            ) : (
              datasets
                .filter((d) => d.dataset_kind === "measurement_record" || d.dataset_kind === "cell_capacity")
                .map((d) => (
                  <div
                    key={d.id}
                    className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-xl bg-slate-50 dark:bg-[#081F23] border border-slate-200 dark:border-[#193B40]"
                  >
                    <div>
                      <div className="font-semibold">{d.name}</div>
                      <div className="text-[11px] text-slate-500">
                        {d.dataset_kind} · {d.row_count} records · {d.provenance}
                      </div>
                    </div>
                    {d.dataset_kind === "measurement_record" && (
                      <button
                        type="button"
                        onClick={async () => {
                          setBusy(true);
                          try {
                            await api.convertMeasurementToSite(project.id, d.id, { interval_minutes: 60 });
                            await onRefreshProject(project.id);
                            setMsg(`Converted "${d.name}" into a validated site_energy dataset.`);
                          } catch (e2: any) {
                            setErr(e2.message);
                          } finally {
                            setBusy(false);
                          }
                        }}
                        className="rounded-lg bg-[#087F5B] text-white px-3 py-1.5 text-[11px] font-semibold"
                      >
                        Convert to Site Energy Profile
                      </button>
                    )}
                  </div>
                ))
            )}
          </div>
        </div>
      )}
    </div>
  );
};
