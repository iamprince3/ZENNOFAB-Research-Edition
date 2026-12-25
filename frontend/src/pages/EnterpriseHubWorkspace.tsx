import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Building2,
  CheckCircle2,
  Cpu,
  Factory,
  History,
  Layers,
  Plus,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { api, formatINR } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { PlotlyChart } from "../components/PlotlyChart";
import { TechnicalOutputPanel } from "../components/TechnicalOutputPanel";
import type { DatasetSummary, NavSection, Project } from "../types/zenno";

interface EnterpriseHubWorkspaceProps {
  project: Project | null;
  datasets: DatasetSummary[];
  capabilities: Set<string>;
  dark: boolean;
  onNavigate: (section: NavSection) => void;
}

type EnterpriseTab = "overview" | "multisite" | "assets_replay" | "governance";

export const EnterpriseHubWorkspace: React.FC<EnterpriseHubWorkspaceProps> = ({
  project,
  datasets,
  capabilities,
  dark,
  onNavigate,
}) => {
  const [tab, setTab] = useState<EnterpriseTab>("overview");
  const [cc, setCc] = useState<Record<string, any> | null>(null);
  const [filterCategory, setFilterCategory] = useState("");
  const [sites, setSites] = useState<any[]>([]);
  const [siteComparison, setSiteComparison] = useState<Record<string, any> | null>(null);
  const [assets, setAssets] = useState<any[]>([]);
  const [auditEvents, setAuditEvents] = useState<any[]>([]);
  const [replayRes, setReplayRes] = useState<Record<string, any> | null>(null);

  const [newSiteName, setNewSiteName] = useState("Pune Industrial Unit B");
  const [newSiteMode, setNewSiteMode] = useState<"modeled" | "measured">("modeled");
  const [newSiteProd, setNewSiteProd] = useState(1200);
  const [newSiteEf, setNewSiteEf] = useState(0.716);
  const [newSiteDatasetId, setNewSiteDatasetId] = useState("");
  const [newSitePeriodHours, setNewSitePeriodHours] = useState<number>(8760);
  const [allowModeledCompare, setAllowModeledCompare] = useState(false);

  const [newAssetName, setNewAssetName] = useState("BESS Block 200kWh");
  const [newAssetType, setNewAssetType] = useState("battery_container");
  const [newAssetKw, setNewAssetKw] = useState(50);
  const [newAssetKwh, setNewAssetKwh] = useState(200);
  const [selectedDsId, setSelectedDsId] = useState("");

  const [busy, setBusy] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ kind: "ok" | "err" | "warn"; text: string } | null>(null);

  const canAssets = capabilities.has("asset_registry");
  const canMultiSite = capabilities.has("multi_site_compare");
  const canReplay = capabilities.has("recorded_replay");
  const canGovernance = capabilities.has("enterprise_governance");

  const siteDatasets = useMemo(() => datasets.filter((d) => d.dataset_kind === "site_energy" || d.dataset_kind === "measurement_record"), [datasets]);

  const loadAll = useCallback(async () => {
    try {
      const ccRes = await api.enterpriseCommandCenter({
        project_id: project?.id,
        asset_category: filterCategory || undefined,
      });
      setCc(ccRes);
      if (project) {
        const sRes = await api.listSites(project.id);
        setSites(sRes.sites || []);
        if (canAssets) {
          const aRes = await api.listAssets(project.id);
          setAssets(aRes.assets || []);
        }
        if (canGovernance) {
          try {
            const aud = await api.listEnterpriseAudit(project.id);
            setAuditEvents(aud.audit_events || []);
          } catch {
            setAuditEvents([]);
          }
        }
      }
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Failed loading enterprise center." });
    }
  }, [project, filterCategory, canAssets, canGovernance]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreateSite = async () => {
    if (!project || !newSiteName.trim()) return;
    setBusy("site");
    setBanner(null);
    try {
      await api.createSite(project.id, {
        name: newSiteName.trim(),
        data_mode: newSiteMode,
        annual_production_units: newSiteProd,
        grid_emission_factor_kg_kwh: newSiteEf,
        dataset_id: newSiteDatasetId || undefined,
        production_period_hours: newSitePeriodHours,
      });
      await loadAll();
      setBanner({ kind: "ok", text: `Registered ${newSiteMode} site '${newSiteName}'.` });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Site creation failed." });
    } finally {
      setBusy(null);
    }
  };

  const handleAssignSiteDataset = async (siteId: string, datasetId: string) => {
    if (!project || !datasetId) return;
    setBusy("assign");
    setBanner(null);
    try {
      await api.assignSiteDataset(project.id, siteId, {
        dataset_id: datasetId,
        production_period_hours: newSitePeriodHours,
      });
      await loadAll();
      setBanner({ kind: "ok", text: "Explicitly bound site to selected dataset." });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Dataset assignment failed." });
    } finally {
      setBusy(null);
    }
  };

  const handleCompareSites = async () => {
    if (!project || !canMultiSite) return;
    setBusy("cmp");
    setBanner(null);
    try {
      const res = await api.compareSites(project.id, allowModeledCompare);
      setSiteComparison(res);
      setBanner({ kind: "ok", text: `Compared ${res.sites_compared} sites cleanly (including normalized & Scope 2 emissions metrics).` });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Comparison failed." });
    } finally {
      setBusy(null);
    }
  };

  const handleCreateAsset = async () => {
    if (!project || !canAssets || !newAssetName.trim()) return;
    setBusy("asset");
    setBanner(null);
    try {
      await api.upsertAsset(project.id, {
        site_id: sites[0]?.id || null,
        name: newAssetName.trim(),
        asset_type: newAssetType,
        rated_kw: newAssetKw,
        rated_kwh: newAssetKwh,
      });
      await loadAll();
      setBanner({ kind: "ok", text: `Registered asset '${newAssetName}'.` });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Asset registration failed." });
    } finally {
      setBusy(null);
    }
  };

  const handleReplay = async () => {
    if (!project || !selectedDsId || !canReplay) return;
    setBusy("replay");
    setBanner(null);
    try {
      const res = await api.recordedReplay(project.id, selectedDsId);
      setReplayRes(res);
      setBanner({ kind: "ok", text: `Recorded replay finished across ${res.aligned_intervals} intervals.` });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Recorded replay error." });
    } finally {
      setBusy(null);
    }
  };

  if (!project) {
    return (
      <EmptyStateCard
        icon={Building2}
        title="Select a Project for Enterprise Intelligence"
        description="View multi-site portfolios, asset registry, recorded historical replay, operational carbon metrics, and governance logs."
        actionLabel="Go to Projects"
        onAction={() => onNavigate("projects")}
      />
    );
  }

  return (
    <div className="space-y-4">
      <div className="zenno-card p-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-[11px] font-mono uppercase tracking-wider text-slate-500">ZENNOFAB · ENTERPRISE ENERGY INTELLIGENCE</div>
          <h2 className="text-base sm:text-lg font-semibold flex items-center gap-2">
            <Building2 className="w-4 h-4 text-[#047857] dark:text-[#10B981]" />
            Enterprise Command Center &amp; Multi-Site Registry
          </h2>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "overview" as const, label: "Command Center", icon: Layers },
            { id: "multisite" as const, label: "Multi-Site & Carbon", icon: Factory },
            { id: "assets_replay" as const, label: "Assets & Recorded Replay", icon: History },
            { id: "governance" as const, label: "RBAC & Audit Governance", icon: ShieldCheck },
          ].map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 cursor-pointer ${
                  tab === t.id ? "bg-[#047857] text-white dark:bg-[#10B981] dark:text-[#071418]" : "hover:bg-slate-100 dark:hover:bg-slate-800/70 text-slate-600 dark:text-slate-300"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      {banner && (
        <div
          role="status"
          className={`px-3.5 py-2.5 rounded-xl text-xs flex items-center gap-2 border ${
            banner.kind === "err"
              ? "bg-red-500/10 border-red-500/30 text-red-700 dark:text-red-300"
              : banner.kind === "warn"
              ? "bg-amber-500/10 border-amber-500/30 text-amber-700 dark:text-amber-300"
              : "bg-emerald-500/10 border-emerald-500/30 text-emerald-700 dark:text-emerald-300"
          }`}
        >
          {banner.kind === "ok" ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertTriangle className="w-4 h-4 shrink-0" />}
          <span>{banner.text}</span>
        </div>
      )}

      {tab === "overview" && cc && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
            <span>{cc.organization_scope} · Verification: <strong>{cc.verification_status}</strong></span>
            <div className="flex items-center gap-2">
              <select value={filterCategory} onChange={(e) => setFilterCategory(e.target.value)} className="zenno-input text-xs px-2 py-1">
                <option value="">All Asset Categories</option>
                <option value="battery_container">Battery Containers</option>
                <option value="solar_pv">Solar PV</option>
                <option value="ev_station">EV Infrastructure</option>
              </select>
              <button type="button" onClick={loadAll} className="zenno-btn-secondary text-xs px-2.5 py-1">
                <RefreshCw className="w-3.5 h-3.5" /> Refresh
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5">
            {[
              { k: "Projects", v: cc.counts.projects },
              { k: "Sites", v: cc.counts.sites },
              { k: "Assets", v: cc.counts.assets },
              { k: "Datasets", v: cc.counts.datasets },
              { k: "Analyses", v: cc.counts.analyses },
              { k: "Worlds", v: cc.counts.spatial_scenarios },
              { k: "Experiments", v: cc.counts.research_experiments },
              { k: "Reports", v: cc.counts.reports },
            ].map((m) => (
              <div key={m.k} className="zenno-card p-3 text-center">
                <div className="text-[11px] text-slate-500">{m.k}</div>
                <div className="text-base font-mono font-bold mt-0.5">{m.v}</div>
              </div>
            ))}
          </div>

          <div className="zenno-card p-4 text-xs text-slate-500">
            {cc.non_certification_notice}
          </div>
        </div>
      )}

      {tab === "multisite" && (
        <div className="space-y-4">
          <div className="zenno-card p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold">Register Modeled or Measured Site (Explicit Dataset Binding — Defect S01 Fixed)</h3>
              <div className="flex items-center gap-2">
                <label className="inline-flex items-center gap-1.5 text-[11px] text-slate-600 dark:text-slate-300">
                  <input
                    type="checkbox"
                    checked={allowModeledCompare}
                    onChange={(e) => setAllowModeledCompare(e.target.checked)}
                  />
                  Allow synthetic modeling
                </label>
                <button type="button" onClick={handleCompareSites} disabled={!canMultiSite || busy !== null || sites.length === 0} className="zenno-btn-primary text-xs px-3 py-1.5">
                  <Activity className="w-3.5 h-3.5" /> Compare Sites &amp; Carbon
                </button>
              </div>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-6 gap-2 text-xs">
              <input value={newSiteName} onChange={(e) => setNewSiteName(e.target.value)} className="zenno-input px-2.5 py-1.5" placeholder="Site Name" />
              <select value={newSiteMode} onChange={(e) => setNewSiteMode(e.target.value as any)} className="zenno-input px-2 py-1.5">
                <option value="modeled">Modeled Site</option>
                <option value="measured">Measured Site</option>
              </select>
              <select
                aria-label="Site Dataset"
                value={newSiteDatasetId}
                onChange={(e) => setNewSiteDatasetId(e.target.value)}
                className="zenno-input px-2 py-1.5"
              >
                <option value="">Unassigned (Explicit)</option>
                {datasets
                  .filter((d) => d.dataset_kind === "site_energy")
                  .map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name} ({d.row_count}r)
                    </option>
                  ))}
              </select>
              <input type="number" min={1} value={newSiteProd} onChange={(e) => setNewSiteProd(Number(e.target.value))} className="zenno-input px-2 py-1.5" aria-label="Production Units" title="Production Units" />
              <input type="number" min={1} value={newSitePeriodHours} onChange={(e) => setNewSitePeriodHours(Number(e.target.value))} className="zenno-input px-2 py-1.5" aria-label="Production Period Hours" title="Production Period Hours (e.g. 8760)" />
              <button type="button" onClick={handleCreateSite} disabled={busy !== null} className="zenno-btn-secondary px-3 py-1.5">
                <Plus className="w-3.5 h-3.5" /> Add Site
              </button>
            </div>

            {sites.length > 0 && (
              <div className="space-y-1.5 pt-2 border-t border-slate-200 dark:border-slate-800 text-xs">
                <div className="text-[11px] font-semibold text-slate-500">Registered Sites &amp; Explicit Dataset Binding</div>
                {sites.map((s: any) => (
                  <div key={s.id} className="flex flex-wrap items-center justify-between gap-2 p-2 rounded-lg bg-slate-50 dark:bg-slate-900/50">
                    <div>
                      <span className="font-medium">{s.name}</span>{" "}
                      <span className="font-mono text-[10px] text-slate-500">({s.data_mode})</span> ·{" "}
                      {s.dataset_id ? (
                        <span className="font-mono text-[11px] text-emerald-700 dark:text-emerald-300">
                          Dataset: {datasets.find((d) => d.id === s.dataset_id)?.name || s.dataset_id}
                        </span>
                      ) : (
                        <span className="font-mono text-[11px] text-amber-600 dark:text-amber-400">
                          UNRESOLVED — No Dataset Bound
                        </span>
                      )}
                    </div>
                    <select
                      aria-label={`Bind dataset to ${s.name}`}
                      value={s.dataset_id || ""}
                      onChange={(e) => e.target.value && handleAssignSiteDataset(s.id, e.target.value)}
                      className="zenno-input px-2 py-1 text-[11px]"
                    >
                      <option value="">Assign dataset…</option>
                      {datasets
                        .filter((d) => d.dataset_kind === "site_energy")
                        .map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.name} ({d.row_count}r)
                          </option>
                        ))}
                    </select>
                  </div>
                ))}
              </div>
            )}
          </div>

          {siteComparison && (
            <div className="zenno-card p-4 space-y-3">
              {siteComparison.warnings?.length > 0 && (
                <div className="p-2.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-xs text-amber-700 dark:text-amber-300">
                  {siteComparison.warnings.join(" · ")}
                </div>
              )}
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left border-b border-slate-200 dark:border-slate-800 text-slate-500">
                      <th className="py-1.5 pr-3">Site</th>
                      <th className="py-1.5 pr-3">Mode</th>
                      <th className="py-1.5 pr-3">Import (kWh)</th>
                      <th className="py-1.5 pr-3">INR/kWh</th>
                      <th className="py-1.5 pr-3">kWh/Unit</th>
                      <th className="py-1.5 pr-3">Scope 2 Delta (kgCO2e)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(siteComparison.comparisons || []).map((c: any) => (
                      <tr key={c.site_id} className="border-b border-slate-100 dark:border-slate-900 font-mono text-[11px]">
                        <td className="py-1.5 pr-3 font-sans font-medium">{c.name}</td>
                        <td className="py-1.5 pr-3">{c.data_mode}</td>
                        <td className="py-1.5 pr-3">{c.grid_import_kwh}</td>
                        <td className="py-1.5 pr-3">{c.cost_per_kwh_inr ?? "—"}</td>
                        <td className="py-1.5 pr-3">{c.kwh_per_production_unit ?? c.status ?? "N/A"}</td>
                        <td className="py-1.5 pr-3">{c.emissions?.estimated_operational_delta_kg_co2e ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <PlotlyChart
                height={210}
                dark={dark}
                data={[
                  {
                    type: "bar",
                    name: "Grid Import (kWh)",
                    x: (siteComparison.comparisons || []).map((c: any) => c.name),
                    y: (siteComparison.comparisons || []).map((c: any) => c.grid_import_kwh),
                    marker: { color: "#10B981" },
                  },
                ]}
                layout={{ title: { text: "Multi-Site Grid Electricity Comparison" } }}
              />
            </div>
          )}
        </div>
      )}

      {tab === "assets_replay" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="zenno-card p-4 space-y-3">
            <h3 className="text-xs font-semibold flex items-center gap-1.5">
              <Cpu className="w-4 h-4 text-emerald-500" />
              Versioned Asset Intelligence Registry
            </h3>
            <div className="grid grid-cols-2 gap-2 text-xs">
              <input value={newAssetName} onChange={(e) => setNewAssetName(e.target.value)} className="zenno-input px-2.5 py-1.5" />
              <select value={newAssetType} onChange={(e) => setNewAssetType(e.target.value)} className="zenno-input px-2 py-1.5">
                <option value="battery_container">BESS Container</option>
                <option value="solar_pv">Solar PV Array</option>
                <option value="transformer">Step-Down Transformer</option>
                <option value="ev_station">EV Fleet Hub</option>
              </select>
              <input type="number" value={newAssetKw} onChange={(e) => setNewAssetKw(Number(e.target.value))} className="zenno-input px-2 py-1.5" placeholder="Rated kW" />
              <input type="number" value={newAssetKwh} onChange={(e) => setNewAssetKwh(Number(e.target.value))} className="zenno-input px-2 py-1.5" placeholder="Rated kWh" />
            </div>
            <button type="button" onClick={handleCreateAsset} disabled={!canAssets || busy !== null} className="zenno-btn-secondary text-xs px-3 py-1.5">
              <Plus className="w-3.5 h-3.5" /> Register Asset
            </button>
            <div className="space-y-1.5 text-xs">
              {assets.map((a) => (
                <div key={a.id} className="p-2 rounded-lg border border-slate-200 dark:border-slate-800 flex justify-between font-mono text-[11px]">
                  <span>{a.name} ({a.asset_type})</span>
                  <span>v{a.version_num} · {a.rated_kw} kW / {a.rated_kwh} kWh</span>
                </div>
              ))}
            </div>
          </div>

          <div className="zenno-card p-4 space-y-3">
            <h3 className="text-xs font-semibold">Recorded Measurement Historical Replay (Non-Live)</h3>
            <div className="flex gap-2">
              <select value={selectedDsId} onChange={(e) => setSelectedDsId(e.target.value)} className="zenno-input text-xs px-2.5 py-1.5 flex-1">
                <option value="">Select recorded dataset...</option>
                {siteDatasets.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} ({d.provenance})
                  </option>
                ))}
              </select>
              <button type="button" onClick={handleReplay} disabled={!canReplay || !selectedDsId || busy !== null} className="zenno-btn-primary text-xs px-3 py-1.5">
                Replay
              </button>
            </div>
            {replayRes && (
              <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 text-xs space-y-1 font-mono">
                <div className="text-amber-600 dark:text-amber-300">{replayRes.replay_mode}</div>
                <div>Intervals: {replayRes.aligned_intervals} · Feasible: {String(replayRes.feasible)}</div>
                <div>Serving Residual MAE: {replayRes.load_serving_mae_kw} kW · RMSE: {replayRes.load_serving_rmse_kw} kW</div>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "governance" && (
        <div className="zenno-card p-4 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-xs font-semibold">Enterprise RBAC &amp; Centralized Immutable Audit Log</h3>
              <p className="text-[11px] text-slate-500">Viewer role enforces server-side HTTP 403 rejection on mutations &amp; audit endpoints (separate from Editions).</p>
            </div>
            <div className="flex items-center gap-2 text-xs">
              <span>Role test:</span>
              {(["administrator", "engineer", "researcher", "analyst", "viewer"] as const).map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={async () => {
                    try {
                      await api.patchRbacRole({ rbac_role: r });
                      await loadAll();
                      setBanner({ kind: "ok", text: `Updated active user role to '${r}'.` });
                    } catch (e: any) {
                      setBanner({ kind: "err", text: e.message || "RBAC update denied." });
                    }
                  }}
                  className="zenno-btn-secondary text-[11px] px-2 py-1 capitalize"
                >
                  {r}
                </button>
              ))}
            </div>
          </div>

          <div className="max-h-64 overflow-y-auto space-y-1 text-xs">
            {auditEvents.map((ev) => (
              <div key={ev.id} className="p-2 rounded border border-slate-200 dark:border-slate-800 flex flex-wrap justify-between font-mono text-[11px]">
                <span>{ev.action} ({ev.target_type})</span>
                <span className="text-slate-500">{ev.actor_role} · {ev.created_at}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <TechnicalOutputPanel
        title="ZENNOFAB V10 Enterprise Telemetry & Governance Snapshot"
        summaryContent={<div className="text-xs text-slate-600 dark:text-slate-300">{cc?.non_certification_notice || "Enterprise intelligence backed by SQLite."}</div>}
        rawPayload={{ cc, siteComparison, replayRes }}
        limitations={["Not certified for industrial SCADA dispatch or carbon credit offset registries."]}
        downloadFilename={`zenno-enterprise-${project.id}.json`}
      />
    </div>
  );
};
