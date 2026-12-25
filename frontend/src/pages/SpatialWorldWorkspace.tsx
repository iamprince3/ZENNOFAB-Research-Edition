import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BatteryCharging,
  Box,
  CheckCircle2,
  CloudSun,
  Copy,
  GitBranch,
  Layers,
  Pause,
  Play,
  Plus,
  Redo2,
  RotateCcw,
  Save,
  Search,
  ShieldAlert,
  ShieldCheck,
  SkipBack,
  SkipForward,
  Sparkles,
  Trash2,
  Undo2,
  Zap,
} from "lucide-react";
import { api } from "../api/client";
import { EmptyStateCard } from "../components/EmptyStateCard";
import { NetworkFlowEditor } from "../components/NetworkFlowEditor";
import { PlotlyChart } from "../components/PlotlyChart";
import { SpatialCanvas3D } from "../components/SpatialCanvas3D";
import { TechnicalOutputPanel } from "../components/TechnicalOutputPanel";
import { useWorkspaceStore, type GraphicsQuality } from "../store/workspaceStore";
import type {
  AnalysisSummary,
  DatasetSummary,
  EditionId,
  NavSection,
  Project,
  SpatialEdge,
  SpatialNode,
  SpatialWeather,
  SpatialWorld,
} from "../types/zenno";

interface SpatialComponentSpec {
  id?: string;
  label: string;
  category: string;
  simulation_enabled: boolean;
  role?: string;
  model?: string;
  defaults: Record<string, any>;
}

interface SpatialWorldWorkspaceProps {
  project: Project | null;
  datasets: DatasetSummary[];
  analyses: AnalysisSummary[];
  capabilities: Set<string>;
  currentEdition: EditionId;
  dark: boolean;
  onNavigate: (section: NavSection) => void;
  onAnalysisCreated: () => Promise<void>;
}

type SpatialViewTab = "world3d" | "network" | "heatmap" | "analytics" | "physics";

const DECOR_TYPES = new Set(["road", "green_space", "building_decor"]);
const MAX_HISTORY = 30;

function cloneNodesEdges(nodes: SpatialNode[], edges: SpatialEdge[]) {
  return {
    nodes: nodes.map((n) => ({
      ...n,
      position: [...n.position] as [number, number, number],
      rotation: [...n.rotation] as [number, number, number],
      scale: [...n.scale] as [number, number, number],
      params: { ...n.params },
    })),
    edges: edges.map((e) => ({ ...e })),
  };
}

export const SpatialWorldWorkspace: React.FC<SpatialWorldWorkspaceProps> = ({
  project,
  datasets,
  analyses,
  capabilities,
  dark,
  onNavigate,
  onAnalysisCreated,
}) => {
  const { graphicsQuality, setGraphicsQuality, setSelectedObject, pushEvent, setSolverStatus } = useWorkspaceStore();

  const [componentsCatalog, setComponentsCatalog] = useState<Record<string, SpatialComponentSpec>>({});
  const [worlds, setWorlds] = useState<SpatialWorld[]>([]);
  const [activeWorldId, setActiveWorldId] = useState<string>("");
  const [worldName, setWorldName] = useState("Default Microgrid Site");
  const [nodes, setNodes] = useState<SpatialNode[]>([]);
  const [edges, setEdges] = useState<SpatialEdge[]>([]);
  const [weather, setWeather] = useState<SpatialWeather>({
    irradiance_w_m2: 820,
    wind_ms: 6.5,
    ambient_temp_c: 28,
    cloud_cover_pct: 15,
  });

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [connectTargetId, setConnectTargetId] = useState<string>("");
  const [activeTab, setActiveTab] = useState<SpatialViewTab>("world3d");
  const [viewPreset, setViewPreset] = useState<"perspective" | "isometric" | "top">("perspective");
  const [heatmapMode, setHeatmapMode] = useState<"none" | "voltage" | "loading">("none");
  const [force2D, setForce2D] = useState(false);

  // Spatial Time Machine (Strict time-indexed playback tied to timeseries_network output — Defect V01)
  const [playingTime, setPlayingTime] = useState(false);
  const [timeStepIndex, setTimeStepIndex] = useState(0);
  const [playSpeedMs, setPlaySpeedMs] = useState(800);
  const [tsNetDatasetId, setTsNetDatasetId] = useState<string>("");
  const [tsNetResult, setTsNetResult] = useState<Record<string, any> | null>(null);

  // Undo / Redo history
  const [undoStack, setUndoStack] = useState<Array<{ nodes: SpatialNode[]; edges: SpatialEdge[] }>>([]);
  const [redoStack, setRedoStack] = useState<Array<{ nodes: SpatialNode[]; edges: SpatialEdge[] }>>([]);

  // Component search & Smart Grid run states
  const [compSearch, setCompSearch] = useState("");
  const [pfMethod, setPfMethod] = useState<"ac_newton" | "dc_approx" | "dc_opf">("ac_newton");
  const [powerflowResult, setPowerflowResult] = useState<Record<string, any> | null>(null);
  const [powerflowStale, setPowerflowStale] = useState(false);

  const [evChargers, setEvChargers] = useState(8);
  const [evKw, setEvKw] = useState(22);
  const [v2gEnabled, setV2gEnabled] = useState(true);
  const [evResult, setEvResult] = useState<Record<string, any> | null>(null);

  const [vppIslanded, setVppIslanded] = useState(false);
  const [vppDatasetId, setVppDatasetId] = useState<string>("");
  const [vppResult, setVppResult] = useState<Record<string, any> | null>(null);

  const [hcResource, setHcResource] = useState<"solar_pv" | "ev_station">("solar_pv");
  const [hcStepKw, setHcStepKw] = useState(25);
  const [hcMaxKw, setHcMaxKw] = useState(300);
  const [hcResult, setHcResult] = useState<Record<string, any> | null>(null);

  const [resilienceResult, setResilienceResult] = useState<Record<string, any> | null>(null);

  const [busy, setBusy] = useState<string | null>(null);
  const [banner, setBanner] = useState<{ kind: "ok" | "err" | "warn"; text: string } | null>(null);
  const loadedProjectIdRef = useRef<string | null>(null);

  const canConfigure = capabilities.has("spatial_configure");
  const canClone = capabilities.has("spatial_clone");
  const canPowerflow = capabilities.has("spatial_powerflow");
  const canNetwork = capabilities.has("spatial_network");
  const canWeather = capabilities.has("spatial_weather");
  const canVpp = capabilities.has("spatial_vpp");
  const canEv = capabilities.has("spatial_ev");
  const canHosting = capabilities.has("spatial_hosting");
  const canResilience = capabilities.has("spatial_resilience");
  const canFutureLab = capabilities.has("future_lab");

  const applyWorldToState = useCallback((w: SpatialWorld) => {
    setActiveWorldId(w.id || "");
    setWorldName(w.name || "Spatial World");
    setNodes(w.nodes || []);
    setEdges(w.edges || []);
    setWeather(
      w.weather || {
        irradiance_w_m2: 820,
        wind_ms: 6.5,
        ambient_temp_c: 28,
        cloud_cover_pct: 15,
      }
    );
    setPowerflowResult(w.last_powerflow || null);
    setPowerflowStale(false);
    setUndoStack([]);
    setRedoStack([]);
    setSelectedId((w.nodes && w.nodes[0]?.id) || null);
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const compRes = await api.spatialComponents();
        if (!active) return;
        setComponentsCatalog(compRes.components || {});
        if (!project) {
          applyWorldToState(compRes.default_world as SpatialWorld);
        }
      } catch {
        // handled cleanly below if API unavailable
      }
    })();
    return () => {
      active = false;
    };
  }, [applyWorldToState, project]);

  useEffect(() => {
    if (!project) return;
    if (loadedProjectIdRef.current === project.id && worlds.length > 0) return;
    loadedProjectIdRef.current = project.id;
    let active = true;
    (async () => {
      try {
        const [compRes, worldRes] = await Promise.all([api.spatialComponents(), api.listWorlds(project.id)]);
        if (!active) return;
        setComponentsCatalog(compRes.components || {});
        const wList = (worldRes.worlds || []) as SpatialWorld[];
        setWorlds(wList);
        if (wList.length > 0) {
          applyWorldToState(wList[0]);
        } else {
          applyWorldToState(compRes.default_world as SpatialWorld);
        }
      } catch (e: any) {
        if (active) setBanner({ kind: "err", text: e.message || "Failed to load spatial worlds." });
      }
    })();
    return () => {
      active = false;
    };
  }, [project, applyWorldToState, worlds.length]);

  const tsSteps = (tsNetResult?.timeseries as any[]) || [];
  const hasTsPlayback = tsSteps.length > 0;
  const currentTsStep = hasTsPlayback ? tsSteps[Math.min(timeStepIndex, tsSteps.length - 1)] : null;

  useEffect(() => {
    if (!playingTime || !hasTsPlayback) return;
    const timer = window.setInterval(() => {
      setTimeStepIndex((prev) => (prev + 1) % tsSteps.length);
    }, playSpeedMs);
    return () => window.clearInterval(timer);
  }, [playingTime, playSpeedMs, hasTsPlayback, tsSteps.length]);

  const pushHistory = useCallback(() => {
    setUndoStack((prev) => [...prev.slice(-(MAX_HISTORY - 1)), cloneNodesEdges(nodes, edges)]);
    setRedoStack([]);
  }, [nodes, edges]);

  const handleUndo = useCallback(() => {
    if (undoStack.length === 0) return;
    const prev = undoStack[undoStack.length - 1];
    setRedoStack((r) => [...r, cloneNodesEdges(nodes, edges)]);
    setUndoStack((u) => u.slice(0, -1));
    setNodes(prev.nodes);
    setEdges(prev.edges);
    if (powerflowResult) setPowerflowStale(true);
    pushEvent("Spatial World", "Undid spatial edit");
  }, [undoStack, nodes, edges, powerflowResult, pushEvent]);

  const handleRedo = useCallback(() => {
    if (redoStack.length === 0) return;
    const next = redoStack[redoStack.length - 1];
    setUndoStack((u) => [...u, cloneNodesEdges(nodes, edges)]);
    setRedoStack((r) => r.slice(0, -1));
    setNodes(next.nodes);
    setEdges(next.edges);
    if (powerflowResult) setPowerflowStale(true);
    pushEvent("Spatial World", "Redid spatial edit");
  }, [redoStack, nodes, edges, powerflowResult, pushEvent]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z" && !e.shiftKey) {
        e.preventDefault();
        handleUndo();
      } else if ((e.ctrlKey || e.metaKey) && (e.key.toLowerCase() === "y" || (e.key.toLowerCase() === "z" && e.shiftKey))) {
        e.preventDefault();
        handleRedo();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [handleUndo, handleRedo]);

  const selectedNode = useMemo(() => nodes.find((n) => n.id === selectedId) || null, [nodes, selectedId]);

  useEffect(() => {
    if (selectedNode) {
      setSelectedObject(selectedNode.id, selectedNode.name, selectedNode.params);
    } else {
      setSelectedObject(null);
    }
  }, [selectedNode, setSelectedObject]);

  const markStale = useCallback(() => {
    setPowerflowStale(true);
  }, []);

  const handleAddComponent = (typeKey: string) => {
    if (!canConfigure) {
      setBanner({ kind: "warn", text: "PRO or higher edition required to add/configure world components." });
      return;
    }
    const spec = componentsCatalog[typeKey];
    if (!spec) return;
    pushHistory();
    const idx = nodes.length + 1;
    const ringAngle = (idx * 0.85) % (Math.PI * 2);
    const radius = 3.5 + (idx % 4) * 2.0;
    const newNode: SpatialNode = {
      id: `${typeKey}-${Date.now().toString(36).slice(-4)}`,
      type: typeKey,
      name: `${spec.label} ${idx}`,
      position: [Number((Math.cos(ringAngle) * radius).toFixed(1)), 0, Number((Math.sin(ringAngle) * radius).toFixed(1))],
      rotation: [0, 0, 0],
      scale: [1, 1, 1],
      params: { ...(spec.defaults || {}) },
    };
    setNodes((prev) => [...prev, newNode]);
    setSelectedId(newNode.id);
    if (!DECOR_TYPES.has(typeKey) && powerflowResult) markStale();
    setBanner({ kind: "ok", text: `Added ${newNode.name} to ZENNO World.` });
    pushEvent("Spatial World", `Added ${newNode.name}`);
  };

  const handleUpdateSelectedNode = (patch: Partial<SpatialNode>, logicalChange: boolean) => {
    if (!selectedNode || !canConfigure) return;
    pushHistory();
    setNodes((prev) => prev.map((n) => (n.id === selectedNode.id ? { ...n, ...patch } : n)));
    if (logicalChange && powerflowResult) markStale();
  };

  const handleUpdateSelectedParam = (key: string, val: number) => {
    if (!selectedNode || !canConfigure) return;
    pushHistory();
    setNodes((prev) =>
      prev.map((n) =>
        n.id === selectedNode.id ? { ...n, params: { ...n.params, [key]: Number.isFinite(val) ? val : 0 } } : n
      )
    );
    if (!DECOR_TYPES.has(selectedNode.type) && powerflowResult) markStale();
  };

  const handleDuplicateSelected = () => {
    if (!selectedNode || !canConfigure) return;
    pushHistory();
    const copy: SpatialNode = {
      ...selectedNode,
      id: `${selectedNode.type}-${Date.now().toString(36).slice(-4)}`,
      name: `${selectedNode.name} Copy`,
      position: [Number((selectedNode.position[0] + 2.2).toFixed(1)), 0, Number((selectedNode.position[2] + 1.5).toFixed(1))],
      rotation: [...selectedNode.rotation] as [number, number, number],
      scale: [...selectedNode.scale] as [number, number, number],
      params: { ...selectedNode.params },
    };
    setNodes((prev) => [...prev, copy]);
    setSelectedId(copy.id);
    if (!DECOR_TYPES.has(copy.type) && powerflowResult) markStale();
  };

  const handleDeleteSelected = () => {
    if (!selectedNode || !canConfigure) return;
    pushHistory();
    const delId = selectedNode.id;
    setNodes((prev) => prev.filter((n) => n.id !== delId));
    setEdges((prev) => prev.filter((e) => e.from !== delId && e.to !== delId));
    setSelectedId(null);
    if (!DECOR_TYPES.has(selectedNode.type) && powerflowResult) markStale();
  };

  const handleAddEdge = (fromId: string, toId: string) => {
    if (!canConfigure) {
      setBanner({ kind: "warn", text: "PRO or higher edition required to modify network topology." });
      return;
    }
    if (!fromId || !toId || fromId === toId) {
      setBanner({ kind: "err", text: "Select two distinct equipment buses to connect." });
      return;
    }
    const nFrom = nodes.find((n) => n.id === fromId);
    const nTo = nodes.find((n) => n.id === toId);
    if (!nFrom || !nTo) return;
    if (DECOR_TYPES.has(nFrom.type) || DECOR_TYPES.has(nTo.type)) {
      setBanner({
        kind: "err",
        text: `Topology blocked: decorative site asset (${nFrom.name} / ${nTo.name}) cannot carry electrical branches.`,
      });
      return;
    }
    if (edges.some((e) => (e.from === fromId && e.to === toId) || (e.from === toId && e.to === fromId))) {
      setBanner({ kind: "warn", text: `Line between ${nFrom.name} and ${nTo.name} already exists.` });
      return;
    }
    pushHistory();
    const newEdge: SpatialEdge = {
      id: `line-${Date.now().toString(36).slice(-4)}`,
      from: fromId,
      to: toId,
      r_pu: 0.014,
      x_pu: 0.032,
      rating_kva: 250,
      in_service: true,
    };
    setEdges((prev) => [...prev, newEdge]);
    if (powerflowResult) markStale();
    setBanner({ kind: "ok", text: `Connected ${nFrom.name} ↔ ${nTo.name}.` });
  };

  const handleToggleEdgeService = (edgeId: string) => {
    if (!canConfigure) return;
    pushHistory();
    setEdges((prev) => prev.map((e) => (e.id === edgeId ? { ...e, in_service: !e.in_service } : e)));
    if (powerflowResult) markStale();
  };

  const ensureSavedWorldId = async (): Promise<string | null> => {
    if (!project) return null;
    if (activeWorldId) {
      const updated = await api.updateWorld(project.id, activeWorldId, {
        name: worldName,
        nodes,
        edges,
        weather,
      });
      setWorlds((prev) => prev.map((w) => (w.id === activeWorldId ? updated.world : w)));
      return activeWorldId;
    }
    const created = await api.createWorld(project.id, {
      name: worldName,
      nodes,
      edges,
      weather,
    });
    const w = created.world as SpatialWorld;
    setWorlds((prev) => [w, ...prev]);
    setActiveWorldId(w.id || "");
    return w.id || null;
  };

  const handleSaveWorld = async () => {
    if (!project || !canConfigure) return;
    setBusy("save");
    setBanner(null);
    try {
      const wid = await ensureSavedWorldId();
      if (wid) {
        setBanner({ kind: "ok", text: `Saved ZENNO World '${worldName}' to SQLite.` });
        pushEvent("Spatial World", `Saved World ${worldName}`);
      }
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Failed to save world." });
    } finally {
      setBusy(null);
    }
  };


  const handleCreateNewWorld = async () => {
    if (!project || !canConfigure) return;
    setBusy("create");
    setBanner(null);
    try {
      const compRes = await api.spatialComponents();
      const defWorld = compRes.default_world as SpatialWorld;
      const newName = `Microgrid Site #${worlds.length + 1}`;
      const created = await api.createWorld(project.id, {
        name: newName,
        nodes: defWorld.nodes,
        edges: defWorld.edges,
        weather: defWorld.weather,
      });
      const w = created.world as SpatialWorld;
      setWorlds((prev) => [w, ...prev]);
      applyWorldToState(w);
      setBanner({ kind: "ok", text: `Created new ZENNO World '${w.name}'.` });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Failed to create world." });
    } finally {
      setBusy(null);
    }
  };


  const handleCloneWorld = async () => {
    if (!project || !canClone) return;
    setBusy("clone");
    setBanner(null);
    try {
      const wid = await ensureSavedWorldId();
      if (!wid) return;
      const res = await api.cloneWorld(project.id, wid);
      const cloned = res.world as SpatialWorld;
      setWorlds((prev) => [cloned, ...prev]);
      applyWorldToState(cloned);
      setBanner({ kind: "ok", text: `Cloned scenario '${cloned.name}' ready for A/B testing.` });
      pushEvent("Spatial World", `Cloned World ${cloned.name}`);
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Failed to clone world." });
    } finally {
      setBusy(null);
    }
  };


  const handleRunPowerflow = async () => {
    if (!project || !canPowerflow) return;
    setBusy("pf");
    setSolverStatus("Solving Power Flow");
    setBanner(null);
    try {
      const wid = canConfigure ? await ensureSavedWorldId() : activeWorldId || undefined;
      const res = await api.runSpatialPowerflow(project.id, {
        world_id: wid,
        world: { name: worldName, nodes, edges, weather },
        method: pfMethod,
        s_base_mva: 1.0,
      });
      const out = res.analysis.result;
      setPowerflowResult(out);
      setPowerflowStale(false);
      await onAnalysisCreated();
      setSolverStatus(out.converged ? "Converged" : "Check Topology");
      setBanner({
        kind: out.converged ? "ok" : "err",
        text: out.converged
          ? `${pfMethod.toUpperCase()} converged (${out.iterations} iter) · Min V ${out.summary?.min_v_pu} pu · Max Loading ${out.summary?.max_branch_loading_pct}%`
          : `Power flow warning: ${out.topology?.errors?.[0] || out.status}`,
      });
      pushEvent("Spatial World", `Solved ${pfMethod} power flow`);
    } catch (e: any) {
      setSolverStatus("Failed");
      setBanner({ kind: "err", text: e.message || "Power flow failed." });
    } finally {
      setBusy(null);
    }
  };


  const handleRunEv = async () => {
    if (!project || !canEv) return;
    setBusy("ev");
    setBanner(null);
    try {
      const res = await api.runSpatialEv(project.id, {
        num_chargers: evChargers,
        charger_kw: evKw,
        v2g_enabled: v2gEnabled,
      });
      setEvResult(res.analysis.result);
      await onAnalysisCreated();
      setBanner({ kind: "ok", text: `EV Smart + V2G study finished (${res.analysis.result.summary?.peak_shaved_pct}% peak shaved).` });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "EV simulation failed." });
    } finally {
      setBusy(null);
    }
  };


  const handleRunVpp = async () => {
    if (!project || !canVpp) return;
    setBusy("vpp");
    setBanner(null);
    try {
      const wid = canConfigure ? await ensureSavedWorldId() : activeWorldId || undefined;
      const res = await api.runSpatialVpp(project.id, {
        world_id: wid,
        dataset_id: vppDatasetId || null,
        islanded: vppIslanded,
      });
      setVppResult(res.analysis.result);
      await onAnalysisCreated();
      setBanner({ kind: "ok", text: `VPP Coordinator (${vppIslanded ? "Islanded" : "Grid-Connected"}) completed.` });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "VPP run failed." });
    } finally {
      setBusy(null);
    }
  };


  const handleRunHosting = async () => {
    if (!project || !canHosting) return;
    setBusy("hc");
    setBanner(null);
    try {
      const wid = canConfigure ? await ensureSavedWorldId() : activeWorldId || undefined;
      const res = await api.runSpatialHosting(project.id, {
        world_id: wid,
        resource_type: hcResource,
        step_kw: hcStepKw,
        max_added_kw: hcMaxKw,
      });
      setHcResult(res.analysis.result);
      await onAnalysisCreated();
      setBanner({
        kind: "ok",
        text: `Hosting Capacity Limit: +${res.analysis.result.max_hosted_kw} kW (${res.analysis.result.limiting_factor}).`,
      });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Hosting capacity sweep failed." });
    } finally {
      setBusy(null);
    }
  };


  const handleRunResilience = async () => {
    if (!project || !canResilience) return;
    setBusy("res");
    setBanner(null);
    try {
      const wid = canConfigure ? await ensureSavedWorldId() : activeWorldId || undefined;
      const res = await api.runSpatialResilience(project.id, { world_id: wid });
      const data = res.analysis.result;
      setResilienceResult(data);
      await onAnalysisCreated();
      const feasN = (data.scenarios || []).filter((s: any) => s.feasible_bounds).length;
      const totN = (data.scenarios || []).length;
      setBanner({
        kind: feasN === totN ? "ok" : "warn",
        text: `N-1 Resilience tested ${totN} contingencies (${feasN}/${totN} within voltage & thermal bounds).`,
      });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "N-1 resilience test failed." });
    } finally {
      setBusy(null);
    }
  };

  const handleRunSpatialTimeSeries = async () => {
    if (!project) return;
    const siteDs = datasets.filter((d) => d.dataset_kind === "site_energy");
    const targetDs = tsNetDatasetId || siteDs[0]?.id || "";
    if (!targetDs) {
      setBanner({ kind: "err", text: "Import a site energy dataset in Data Center before running Time-Series AC playback." });
      return;
    }
    setBusy("tsnet");
    setBanner(null);
    try {
      const wid = canConfigure ? await ensureSavedWorldId() : activeWorldId || undefined;
      const res = await api.runTimeSeriesNetwork(project.id, {
        world_id: wid,
        world: { name: worldName, nodes, edges, weather },
        dataset_id: targetDs,
      });
      const out = res.analysis.result;
      setTsNetResult(out);
      setTimeStepIndex(0);
      setPlayingTime(false);
      await onAnalysisCreated();
      setBanner({
        kind: out.feasible ? "ok" : "warn",
        text: `Time-Series AC loaded ${out.steps} verified steps (converged ${out.converged_steps}/${out.steps}, min V ${out.worst_min_v_pu ?? "—"} pu).`,
      });
    } catch (e: any) {
      setBanner({ kind: "err", text: e.message || "Time-Series AC run failed." });
    } finally {
      setBusy(null);
    }
  };

  if (!project) {
    return (
      <EmptyStateCard
        icon={Box}
        title="No Project Selected for ZENNO World"
        description="Select or create an engineering project first to design spatial sites and run power flow."
        actionLabel="Go to Projects"
        onAction={() => onNavigate("projects")}
      />
    );
  }

  const catalogEntries = Object.entries(componentsCatalog).filter(
    ([k, spec]) =>
      !compSearch.trim() ||
      spec.label.toLowerCase().includes(compSearch.toLowerCase()) ||
      k.toLowerCase().includes(compSearch.toLowerCase())
  );

  const weatherSolarMultiplier = Math.max(
    0,
    Math.min(1.15, (weather.irradiance_w_m2 / 1000) * (1 - 0.65 * (weather.cloud_cover_pct / 100)) * (1 - 0.004 * Math.max(0, weather.ambient_temp_c - 25)))
  );
  const weatherWindMultiplier =
    weather.wind_ms < 3 ? 0 : weather.wind_ms >= 12 ? 1.0 : Number(Math.pow((weather.wind_ms - 3) / 9, 3).toFixed(3));

  const pastPowerflows = analyses.filter((a) => a.analysis_type === "spatial_powerflow").slice(0, 6);
  const siteDatasets = datasets.filter((d) => d.dataset_kind === "site_energy");

  const pvVerification = powerflowResult?.physics_verification;

  return (
    <div className="space-y-4">
      {/* Top Action & World Selector Strip */}
      <div className="zenno-card p-3.5 sm:p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <div>
            <div className="text-[11px] font-mono uppercase tracking-wider text-slate-500">ZENNOFAB V10 · SPATIAL ENGINEERING</div>
            <h2 className="text-base sm:text-lg font-semibold tracking-tight flex items-center gap-2">
              <Box className="w-4 h-4 text-[#047857] dark:text-[#10B981]" />
              ZENNO World & Smart Grid Twin
            </h2>
          </div>
          <span
            className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
              powerflowStale
                ? "bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30"
                : powerflowResult
                ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30"
                : "bg-slate-200 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
            }`}
          >
            {powerflowStale ? "Stale · Re-run Solver" : powerflowResult ? "Converged & Synced" : "Design Mode"}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {worlds.length > 0 && (
            <select
              aria-label="Active Spatial World"
              value={activeWorldId}
              onChange={(e) => {
                const chosen = worlds.find((w) => w.id === e.target.value);
                if (chosen) applyWorldToState(chosen);
              }}
              className="zenno-input text-xs py-1.5 px-2.5 min-w-[160px]"
            >
              {worlds.map((w) => (
                <option key={w.id || w.name} value={w.id || ""}>
                  {w.name}
                </option>
              ))}
            </select>
          )}
          <input
            aria-label="World Name"
            value={worldName}
            disabled={!canConfigure}
            onChange={(e) => setWorldName(e.target.value)}
            className="zenno-input text-xs py-1.5 px-2.5 w-44"
            placeholder="World Name"
          />
          {canConfigure && (
            <>
              <button
                type="button"
                onClick={handleCreateNewWorld}
                disabled={busy !== null}
                className="zenno-btn-secondary text-xs px-2.5 py-1.5"
              >
                <Plus className="w-3.5 h-3.5" /> New
              </button>
              <button
                type="button"
                onClick={handleSaveWorld}
                disabled={busy !== null}
                className="zenno-btn-secondary text-xs px-2.5 py-1.5"
              >
                <Save className="w-3.5 h-3.5" /> Save
              </button>
            </>
          )}
          {canClone && (
            <button
              type="button"
              onClick={handleCloneWorld}
              disabled={busy !== null}
              className="zenno-btn-secondary text-xs px-2.5 py-1.5"
            >
              <Copy className="w-3.5 h-3.5" /> Clone
            </button>
          )}
          {canPowerflow && (
            <button
              type="button"
              onClick={handleRunPowerflow}
              disabled={busy !== null}
              className="zenno-btn-primary text-xs px-3 py-1.5"
            >
              <Zap className="w-3.5 h-3.5" /> {busy === "pf" ? "Solving..." : "Run Power Flow"}
            </button>
          )}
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

      {/* Synchronized View Switcher & Graphics Controls */}
      <div className="zenno-card p-2 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1">
          {[
            { id: "world3d" as const, label: "3D World", icon: Box, enabled: true },
            { id: "network" as const, label: "Electrical Network", icon: GitBranch, enabled: canNetwork || true },
            { id: "heatmap" as const, label: "Heatmap & Weather", icon: CloudSun, enabled: canWeather || true },
            { id: "analytics" as const, label: "Smart Grid Analytics", icon: Activity, enabled: canPowerflow },
            { id: "physics" as const, label: "Physics Verification", icon: ShieldCheck, enabled: true },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                disabled={!tab.enabled}
                onClick={() => {
                  setActiveTab(tab.id);
                  if (tab.id === "heatmap" && heatmapMode === "none") setHeatmapMode("voltage");
                }}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition ${
                  active
                    ? "bg-[#047857] text-white dark:bg-[#10B981] dark:text-[#071418]"
                    : "hover:bg-slate-100 dark:hover:bg-slate-800/70 text-slate-600 dark:text-slate-300 disabled:opacity-40"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {tab.label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="flex items-center gap-1 bg-slate-100 dark:bg-slate-900/70 p-0.5 rounded-lg">
            {(["perspective", "isometric", "top"] as const).map((preset) => (
              <button
                key={preset}
                type="button"
                onClick={() => setViewPreset(preset)}
                className={`px-2 py-1 rounded text-[11px] capitalize ${
                  viewPreset === preset ? "bg-white dark:bg-slate-800 font-semibold shadow-sm" : "text-slate-500"
                }`}
              >
                {preset}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => setForce2D((v) => !v)}
            className={`px-2.5 py-1 rounded-lg border text-[11px] font-medium ${
              force2D
                ? "bg-cyan-500/15 border-cyan-500/40 text-cyan-700 dark:text-cyan-300"
                : "border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300"
            }`}
          >
            {force2D ? "2D Fallback Active" : "2D Fallback"}
          </button>

          <select
            aria-label="Graphics Quality"
            value={graphicsQuality}
            onChange={(e) => setGraphicsQuality(e.target.value as GraphicsQuality)}
            className="zenno-input text-[11px] py-1 px-2"
          >
            <option value="LOW">Graphics: LOW</option>
            <option value="MEDIUM">Graphics: MEDIUM</option>
            <option value="HIGH">Graphics: HIGH</option>
          </select>

          <div className="flex items-center gap-1 border-l border-slate-200 dark:border-slate-800 pl-2">
            <button
              type="button"
              title="Undo (Ctrl+Z)"
              disabled={undoStack.length === 0}
              onClick={handleUndo}
              className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35"
            >
              <Undo2 className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              title="Redo (Ctrl+Y)"
              disabled={redoStack.length === 0}
              onClick={handleRedo}
              className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35"
            >
              <Redo2 className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Main 3-Column Spatial Workstation Grid */}
      {(activeTab === "world3d" || activeTab === "network" || activeTab === "heatmap") && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Left: Component Library */}
          <div className="lg:col-span-3 zenno-card p-3 flex flex-col gap-2.5 max-h-[560px]">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-[#047857] dark:text-[#10B981]" />
                Component Library
              </span>
              <span className="text-[10px] font-mono text-slate-400">{catalogEntries.length}</span>
            </div>
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
              <input
                aria-label="Search spatial components"
                value={compSearch}
                onChange={(e) => setCompSearch(e.target.value)}
                placeholder="Search solar, BESS, EV..."
                className="zenno-input text-xs pl-8 py-1.5 w-full"
              />
            </div>
            <div className="overflow-y-auto space-y-1.5 pr-1 flex-1">
              {catalogEntries.map(([key, spec]) => (
                <button
                  key={key}
                  type="button"
                  disabled={!canConfigure}
                  onClick={() => handleAddComponent(key)}
                  className="w-full text-left p-2 rounded-lg border border-slate-200/80 dark:border-slate-800 hover:border-emerald-500/50 hover:bg-emerald-500/5 transition flex items-center justify-between gap-2 disabled:opacity-50"
                >
                  <div>
                    <div className="text-xs font-medium">{spec.label}</div>
                    <div className="text-[10px] text-slate-500 font-mono">
                      {spec.category} · {spec.simulation_enabled ? "Electrical" : "Decor"}
                    </div>
                  </div>
                  <Plus className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400 shrink-0" />
                </button>
              ))}
            </div>
          </div>

          {/* Center: 3D Viewport / Network Flow / Weather Heatmap + Time Machine */}
          <div className="lg:col-span-6 space-y-3">
            {activeTab === "network" ? (
              canNetwork ? (
                <NetworkFlowEditor
                  nodes={nodes}
                  edges={edges}
                  powerflow={powerflowResult}
                  selectedId={selectedId}
                  onSelectNode={setSelectedId}
                  onAddEdge={handleAddEdge}
                  onToggleEdgeService={handleToggleEdgeService}
                  dark={dark}
                />
              ) : (
                <EmptyStateCard
                  icon={GitBranch}
                  title="Electrical Network Editor Requires ULTRA PRO+"
                  description="Switch to ULTRA PRO or ULTRA PRO MAX to edit topological branches and switch outages."
                />
              )
            ) : (
              <div className="relative">
                <SpatialCanvas3D
                  nodes={nodes}
                  edges={edges}
                  selectedId={selectedId}
                  onSelectNode={setSelectedId}
                  viewPreset={viewPreset}
                  heatmapMode={activeTab === "heatmap" && heatmapMode === "none" ? "voltage" : heatmapMode}
                  powerflow={powerflowResult}
                  graphicsQuality={graphicsQuality}
                  force2D={force2D}
                  dark={dark}
                  playingTime={playingTime && hasTsPlayback}
                  timeStepIndex={timeStepIndex}
                  activeTsStep={currentTsStep}
                />
                {activeTab === "heatmap" && (
                  <div className="mt-2 zenno-card p-3 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-semibold flex items-center gap-1.5">
                        <CloudSun className="w-3.5 h-3.5 text-cyan-500" />
                        Virtual Weather & Heatmap Overlay
                      </span>
                      <div className="flex items-center gap-1 text-[11px]">
                        {(["none", "voltage", "loading"] as const).map((hm) => (
                          <button
                            key={hm}
                            type="button"
                            onClick={() => setHeatmapMode(hm)}
                            className={`px-2 py-0.5 rounded border capitalize ${
                              heatmapMode === hm ? "bg-cyan-600 text-white border-cyan-600" : "border-slate-300 dark:border-slate-700"
                            }`}
                          >
                            {hm}
                          </button>
                        ))}
                      </div>
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                      <label className="space-y-1">
                        <span className="text-[11px] text-slate-500">Irradiance ({weather.irradiance_w_m2} W/m²)</span>
                        <input
                          type="range"
                          min={0}
                          max={1100}
                          step={20}
                          disabled={!canWeather}
                          value={weather.irradiance_w_m2}
                          onChange={(e) => {
                            setWeather((w) => ({ ...w, irradiance_w_m2: Number(e.target.value) }));
                            if (powerflowResult) markStale();
                          }}
                          className="w-full"
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[11px] text-slate-500">Cloud ({weather.cloud_cover_pct}%)</span>
                        <input
                          type="range"
                          min={0}
                          max={100}
                          step={5}
                          disabled={!canWeather}
                          value={weather.cloud_cover_pct}
                          onChange={(e) => {
                            setWeather((w) => ({ ...w, cloud_cover_pct: Number(e.target.value) }));
                            if (powerflowResult) markStale();
                          }}
                          className="w-full"
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[11px] text-slate-500">Wind ({weather.wind_ms} m/s)</span>
                        <input
                          type="range"
                          min={0}
                          max={20}
                          step={0.5}
                          disabled={!canWeather}
                          value={weather.wind_ms}
                          onChange={(e) => {
                            setWeather((w) => ({ ...w, wind_ms: Number(e.target.value) }));
                            if (powerflowResult) markStale();
                          }}
                          className="w-full"
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[11px] text-slate-500">Ambient ({weather.ambient_temp_c} °C)</span>
                        <input
                          type="range"
                          min={-10}
                          max={50}
                          step={1}
                          disabled={!canWeather}
                          value={weather.ambient_temp_c}
                          onChange={(e) => {
                            setWeather((w) => ({ ...w, ambient_temp_c: Number(e.target.value) }));
                            if (powerflowResult) markStale();
                          }}
                          className="w-full"
                        />
                      </label>
                    </div>
                    <div className="text-[11px] font-mono text-slate-500 flex flex-wrap gap-4">
                      <span>Effective PV Factor: {(weatherSolarMultiplier * 100).toFixed(1)}%</span>
                      <span>Effective Wind Factor: {(weatherWindMultiplier * 100).toFixed(1)}%</span>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Spatial Time Machine Playback Strip — locked cleanly unless time-indexed AC results exist (Defect V01) */}
            <div className="zenno-card p-2.5 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={!hasTsPlayback}
                    title="Restart Time Machine"
                    onClick={() => {
                      setPlayingTime(false);
                      setTimeStepIndex(0);
                    }}
                    className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    disabled={!hasTsPlayback}
                    title="Previous Interval"
                    onClick={() => setTimeStepIndex((i) => (i + tsSteps.length - 1) % Math.max(1, tsSteps.length))}
                    className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35"
                  >
                    <SkipBack className="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    disabled={!hasTsPlayback}
                    onClick={() => setPlayingTime((p) => !p)}
                    className="px-2.5 py-1 rounded-lg bg-[#047857] text-white dark:bg-[#10B981] dark:text-[#071418] text-xs font-medium flex items-center gap-1 disabled:opacity-35"
                  >
                    {playingTime ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                    {hasTsPlayback ? (playingTime ? "Pause" : "Play Time-Series") : "Snapshot Only"}
                  </button>
                  <button
                    type="button"
                    disabled={!hasTsPlayback}
                    title="Next Interval"
                    onClick={() => setTimeStepIndex((i) => (i + 1) % Math.max(1, tsSteps.length))}
                    className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35"
                  >
                    <SkipForward className="w-3.5 h-3.5" />
                  </button>
                </div>

                <div className="flex items-center gap-2 flex-1 min-w-[160px]">
                  <input
                    aria-label="Time Machine Interval"
                    type="range"
                    disabled={!hasTsPlayback}
                    min={0}
                    max={Math.max(0, tsSteps.length - 1)}
                    value={hasTsPlayback ? Math.min(timeStepIndex, tsSteps.length - 1) : 0}
                    onChange={(e) => setTimeStepIndex(Number(e.target.value))}
                    className="w-full"
                  />
                  <span data-testid="spatial-time-label" className="text-[11px] font-mono whitespace-nowrap">
                    {currentTsStep
                      ? `Step ${timeStepIndex + 1}/${tsSteps.length} · ${String(currentTsStep.timestamp_utc || "").slice(11, 16) || `#${currentTsStep.step}`}`
                      : "Snapshot (No Time-Series)"}
                  </span>
                </div>

                <div className="flex items-center gap-1.5">
                  <select
                    aria-label="Select Dataset for Spatial Time-Series"
                    value={tsNetDatasetId || datasets.find((d) => d.dataset_kind === "site_energy")?.id || ""}
                    onChange={(e) => setTsNetDatasetId(e.target.value)}
                    className="rounded border border-slate-200 dark:border-slate-700 bg-transparent px-1.5 py-1 text-[11px] max-w-[140px]"
                  >
                    <option value="">Select dataset…</option>
                    {datasets
                      .filter((d) => d.dataset_kind === "site_energy")
                      .map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.name} ({d.row_count}r)
                        </option>
                      ))}
                  </select>
                  <button
                    type="button"
                    disabled={busy !== null}
                    onClick={handleRunSpatialTimeSeries}
                    className="px-2 py-1 rounded border border-[#087F5B] text-[#087F5B] dark:text-[#41E6AE] text-[11px] font-medium hover:bg-emerald-500/10"
                  >
                    Load Time-Series AC
                  </button>
                  <button
                    type="button"
                    disabled={!hasTsPlayback}
                    onClick={() => setPlaySpeedMs((s) => (s === 800 ? 400 : 800))}
                    className="px-2 py-1 rounded border border-slate-200 dark:border-slate-700 text-[11px] font-mono disabled:opacity-35"
                  >
                    {playSpeedMs === 400 ? "2x" : "1x"}
                  </button>
                </div>
              </div>
              {currentTsStep && (
                <div className="flex flex-wrap gap-3 text-[11px] font-mono text-slate-600 dark:text-slate-300 border-t border-slate-200/70 dark:border-slate-800 pt-1.5">
                  <span>Load: {currentTsStep.load_kw} kW</span>
                  <span>Solar: {currentTsStep.solar_kw} kW</span>
                  <span>BESS: {currentTsStep.battery_kw} kW</span>
                  <span>SOC: {currentTsStep.soc_pct ?? "—"}%</span>
                  <span>Min V: {currentTsStep.min_v_pu ?? "NONCONV"} pu</span>
                  <span>Loading: {currentTsStep.max_loading_pct ?? "—"}%</span>
                  <span>Converged: {String(currentTsStep.converged)}</span>
                </div>
              )}
            </div>
          </div>

          {/* Right: Equipment & Topology Inspector */}
          <div className="lg:col-span-3 zenno-card p-3 space-y-3 max-h-[560px] overflow-y-auto">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold">Spatial Asset Inspector</span>
              {selectedNode && (
                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800">
                  {selectedNode.type}
                </span>
              )}
            </div>

            {selectedNode ? (
              <div className="space-y-2.5 text-xs">
                <label className="block space-y-1">
                  <span className="text-[11px] text-slate-500">Asset Label</span>
                  <input
                    value={selectedNode.name}
                    disabled={!canConfigure}
                    onChange={(e) => handleUpdateSelectedNode({ name: e.target.value }, false)}
                    className="zenno-input text-xs py-1 px-2 w-full"
                  />
                </label>

                <div className="grid grid-cols-3 gap-1.5">
                  <label className="space-y-0.5">
                    <span className="text-[10px] text-slate-500">X (m)</span>
                    <input
                      type="number"
                      step={0.5}
                      disabled={!canConfigure}
                      value={selectedNode.position[0]}
                      onChange={(e) =>
                        handleUpdateSelectedNode(
                          { position: [Number(e.target.value), selectedNode.position[1], selectedNode.position[2]] },
                          false
                        )
                      }
                      className="zenno-input text-xs py-1 px-1.5 w-full font-mono"
                    />
                  </label>
                  <label className="space-y-0.5">
                    <span className="text-[10px] text-slate-500">Z (m)</span>
                    <input
                      type="number"
                      step={0.5}
                      disabled={!canConfigure}
                      value={selectedNode.position[2]}
                      onChange={(e) =>
                        handleUpdateSelectedNode(
                          { position: [selectedNode.position[0], selectedNode.position[1], Number(e.target.value)] },
                          false
                        )
                      }
                      className="zenno-input text-xs py-1 px-1.5 w-full font-mono"
                    />
                  </label>
                  <label className="space-y-0.5">
                    <span className="text-[10px] text-slate-500">Rot Y°</span>
                    <input
                      type="number"
                      step={15}
                      disabled={!canConfigure}
                      value={Math.round((selectedNode.rotation[1] * 180) / Math.PI)}
                      onChange={(e) =>
                        handleUpdateSelectedNode(
                          { rotation: [0, (Number(e.target.value) * Math.PI) / 180, 0] },
                          false
                        )
                      }
                      className="zenno-input text-xs py-1 px-1.5 w-full font-mono"
                    />
                  </label>
                </div>

                {/* Strict separation: Visual 3D Scale NEVER modifies engineering kW/kWh ratings */}
                <label className="block space-y-1 pt-1 border-t border-slate-200/70 dark:border-slate-800">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] text-slate-500">Visual 3D Scale</span>
                    <span className="font-mono text-[10px]">{selectedNode.scale[0].toFixed(2)}x</span>
                  </div>
                  <input
                    aria-label="Visual 3D Scale"
                    type="range"
                    min={0.5}
                    max={2.0}
                    step={0.1}
                    disabled={!canConfigure}
                    value={selectedNode.scale[0]}
                    onChange={(e) => {
                      const s = Number(e.target.value);
                      handleUpdateSelectedNode({ scale: [s, s, s] }, false);
                    }}
                    className="w-full"
                  />
                  <div className="text-[10px] text-slate-400">
                    Geometry scaling only — electrical kW/kWh ratings remain invariant.
                  </div>
                </label>

                {Object.keys(selectedNode.params || {}).length > 0 && (
                  <div className="space-y-1.5 pt-1 border-t border-slate-200/70 dark:border-slate-800">
                    <div className="text-[11px] font-semibold">Electrical Parameters</div>
                    {Object.entries(selectedNode.params).map(([k, v]) =>
                      typeof v === "number" ? (
                        <label key={k} className="flex items-center justify-between gap-2">
                          <span className="text-[11px] font-mono text-slate-500">{k}</span>
                          <input
                            aria-label={`Param ${k}`}
                            type="number"
                            step="any"
                            disabled={!canConfigure}
                            value={v}
                            onChange={(e) => handleUpdateSelectedParam(k, Number(e.target.value))}
                            className="zenno-input text-xs py-0.5 px-2 w-24 font-mono text-right"
                          />
                        </label>
                      ) : null
                    )}
                  </div>
                )}

                {canConfigure && (
                  <div className="flex gap-1.5 pt-1">
                    <button type="button" onClick={handleDuplicateSelected} className="zenno-btn-secondary text-[11px] px-2 py-1 flex-1">
                      <Copy className="w-3 h-3" /> Duplicate
                    </button>
                    <button
                      type="button"
                      onClick={handleDeleteSelected}
                      className="px-2 py-1 rounded-lg border border-red-500/30 text-red-600 dark:text-red-400 text-[11px] flex items-center gap-1 hover:bg-red-500/10"
                    >
                      <Trash2 className="w-3 h-3" /> Remove
                    </button>
                  </div>
                )}

                {/* Topology Quick Connect */}
                {canConfigure && !DECOR_TYPES.has(selectedNode.type) && (
                  <div className="space-y-1.5 pt-2 border-t border-slate-200/70 dark:border-slate-800">
                    <div className="text-[11px] font-semibold">Connect Electrical Line</div>
                    <div className="flex gap-1.5">
                      <select
                        aria-label="Connect Target Asset"
                        value={connectTargetId}
                        onChange={(e) => setConnectTargetId(e.target.value)}
                        className="zenno-input text-[11px] py-1 px-2 flex-1"
                      >
                        <option value="">Select target asset...</option>
                        {nodes
                          .filter((n) => n.id !== selectedNode.id)
                          .map((n) => (
                            <option key={n.id} value={n.id}>
                              {n.name}
                            </option>
                          ))}
                      </select>
                      <button
                        type="button"
                        onClick={() => handleAddEdge(selectedNode.id, connectTargetId)}
                        className="zenno-btn-secondary text-[11px] px-2 py-1"
                      >
                        Link
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="text-xs text-slate-500 py-4 text-center">Click an asset in the 3D/2D canvas to inspect or edit ratings.</div>
            )}
          </div>
        </div>
      )}

      {/* Analytics View: AC/DC/OPF Power Flow, EV Fleet, VPP, Hosting Capacity, Resilience & Comparison */}
      {activeTab === "analytics" && (
        <div className="space-y-4">
          {/* Power Flow Runner & Bus/Branch Plots */}
          <div className="zenno-card p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-semibold">Nodal Power Flow Solver (AC Newton-Raphson · DC Approx · DC OPF)</h3>
                <p className="text-xs text-slate-500">
                  Full polar Newton-Raphson nodal balance vs linearized DC angle approx (explicitly reports neglected reactive/loss gap).
                </p>
              </div>
              <div className="flex items-center gap-2">
                <select
                  aria-label="Power Flow Method"
                  value={pfMethod}
                  onChange={(e) => setPfMethod(e.target.value as any)}
                  className="zenno-input text-xs py-1.5 px-2.5"
                >
                  <option value="ac_newton">AC Newton-Raphson (Full)</option>
                  <option value="dc_approx">DC Linear Approx (Angles only)</option>
                  <option value="dc_opf">DC OPF (HiGHS Min-Cost)</option>
                </select>
                <button
                  type="button"
                  onClick={handleRunPowerflow}
                  disabled={!canPowerflow || busy !== null}
                  className="zenno-btn-primary text-xs px-3 py-1.5"
                >
                  <Zap className="w-3.5 h-3.5" /> Solve Power Flow
                </button>
              </div>
            </div>

            {powerflowResult ? (
              <div className="space-y-3">
                <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5">
                  {[
                    { k: "Min Bus Voltage", v: `${powerflowResult.summary?.min_v_pu ?? "—"} pu` },
                    { k: "Max Bus Voltage", v: `${powerflowResult.summary?.max_v_pu ?? "—"} pu` },
                    { k: "Max Line Loading", v: `${powerflowResult.summary?.max_branch_loading_pct ?? "—"}%` },
                    { k: "Total AC Losses", v: `${powerflowResult.summary?.total_loss_kw ?? "—"} kW` },
                    { k: "Slack Grid Import", v: `${powerflowResult.summary?.slack_import_kw ?? "—"} kW` },
                  ].map((m) => (
                    <div key={m.k} className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200/70 dark:border-slate-800">
                      <div className="text-[11px] text-slate-500">{m.k}</div>
                      <div className="text-sm font-mono font-semibold mt-0.5">{m.v}</div>
                    </div>
                  ))}
                </div>

                {powerflowResult.limitations?.length > 0 && (
                  <div className="text-[11px] text-amber-700 dark:text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-2">
                    {powerflowResult.limitations.join(" · ")}
                  </div>
                )}

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                  <PlotlyChart
                    height={250}
                    dark={dark}
                    data={[
                      {
                        type: "bar",
                        name: "Bus Voltage (pu)",
                        x: (powerflowResult.buses || []).map((b: any) => b.name),
                        y: (powerflowResult.buses || []).map((b: any) => b.v_pu),
                        marker: { color: "#10B981" },
                      },
                    ]}
                    layout={{ title: { text: "Nodal Voltage Magnitude Profile (pu)" }, yaxis: { range: [0.9, 1.08] } }}
                  />
                  <PlotlyChart
                    height={250}
                    dark={dark}
                    data={[
                      {
                        type: "bar",
                        name: "Branch Thermal Loading (%)",
                        x: (powerflowResult.branches || []).map((b: any) => `${b.from}→${b.to}`),
                        y: (powerflowResult.branches || []).map((b: any) => b.loading_pct),
                        marker: { color: "#0EA5E9" },
                      },
                    ]}
                    layout={{ title: { text: "Branch Thermal Loading (%)" } }}
                  />
                </div>
              </div>
            ) : (
              <div className="text-xs text-slate-500 py-2">Click Solve Power Flow to compute nodal voltages, phase angles, and thermal line loading.</div>
            )}
          </div>

          {/* 4 Smart Grid Intelligence Labs Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* EV Energy Intelligence */}
            <div className="zenno-card p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold flex items-center gap-1.5">
                  <BatteryCharging className="w-4 h-4 text-emerald-500" />
                  EV Fleet & V2G Intelligence
                </h4>
                <button
                  type="button"
                  disabled={!canEv || busy !== null}
                  onClick={handleRunEv}
                  className="zenno-btn-secondary text-xs px-2.5 py-1"
                >
                  {busy === "ev" ? "Running..." : "Simulate Fleet"}
                </button>
              </div>
              <div className="grid grid-cols-3 gap-2 text-xs">
                <label className="space-y-1">
                  <span className="text-[11px] text-slate-500">Chargers</span>
                  <input type="number" min={1} max={100} value={evChargers} onChange={(e) => setEvChargers(Number(e.target.value))} className="zenno-input text-xs py-1 px-2 w-full" />
                </label>
                <label className="space-y-1">
                  <span className="text-[11px] text-slate-500">kW / Charger</span>
                  <input type="number" min={3} max={350} value={evKw} onChange={(e) => setEvKw(Number(e.target.value))} className="zenno-input text-xs py-1 px-2 w-full" />
                </label>
                <label className="flex items-center gap-1.5 pt-5">
                  <input type="checkbox" checked={v2gEnabled} onChange={(e) => setV2gEnabled(e.target.checked)} />
                  <span className="text-[11px]">Enable V2G</span>
                </label>
              </div>
              {evResult && (
                <>
                  <div className="text-xs font-mono text-emerald-700 dark:text-emerald-300">
                    Peak Shaved: {evResult.summary?.peak_shaved_pct}% · Uncoord {evResult.summary?.peak_uncoordinated_kw} kW → Smart {evResult.summary?.peak_smart_kw} kW
                    {v2gEnabled ? ` (V2G ${evResult.summary?.peak_v2g_kw} kW)` : ""}
                  </div>
                  <PlotlyChart
                    height={210}
                    dark={dark}
                    data={[
                      { type: "scatter", mode: "lines", name: "Uncoordinated (kW)", x: evResult.hours, y: evResult.uncoordinated_kw, line: { color: "#EF4444" } },
                      { type: "scatter", mode: "lines", name: "Smart Charging (kW)", x: evResult.hours, y: evResult.smart_scheduled_kw, line: { color: "#10B981" } },
                      { type: "scatter", mode: "lines", name: "V2G Net (kW)", x: evResult.hours, y: evResult.v2g_net_kw, line: { color: "#06B6D4", dash: "dot" } },
                    ]}
                    layout={{ title: { text: "Uncoordinated vs Smart & V2G Fleet Profile" } }}
                  />
                </>
              )}
            </div>

            {/* VPP & Microgrid Islanding */}
            <div className="zenno-card p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold flex items-center gap-1.5">
                  <Sparkles className="w-4 h-4 text-cyan-500" />
                  VPP & Microgrid Coordinator
                </h4>
                <button
                  type="button"
                  disabled={!canVpp || busy !== null}
                  onClick={handleRunVpp}
                  className="zenno-btn-secondary text-xs px-2.5 py-1"
                >
                  {busy === "vpp" ? "Coordinating..." : "Run VPP"}
                </button>
              </div>
              <div className="flex flex-wrap items-center gap-3 text-xs">
                <label className="flex items-center gap-1.5">
                  <input type="checkbox" checked={vppIslanded} onChange={(e) => setVppIslanded(e.target.checked)} />
                  <span>Islanded Mode (Zero Grid Import)</span>
                </label>
                {siteDatasets.length > 0 && (
                  <select value={vppDatasetId} onChange={(e) => setVppDatasetId(e.target.value)} className="zenno-input text-xs py-1 px-2">
                    <option value="">Weather/Benchmark Synthetic Day</option>
                    {siteDatasets.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                )}
              </div>
              {vppResult && (
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/60">
                    <div className="text-[11px] text-slate-500">Mode &amp; Coordinated Cost</div>
                    <div className="font-mono font-semibold">
                      {vppResult.mode} · ₹{vppResult.coordinated_vpp_s3?.total_cost ?? "N/A"}
                    </div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-900/60">
                    <div className="text-[11px] text-slate-500">Aggregated Fleet Assets</div>
                    <div className="font-mono font-semibold">
                      PV {vppResult.aggregated_pv_kwp} kWp · BESS {vppResult.aggregated_bess_kwh} kWh · Peak {vppResult.coordinated_vpp_s3?.peak_kw ?? "—"} kW
                    </div>
                  </div>
                </div>
              )}
            </div>

            {/* Grid Hosting Capacity */}
            <div className="zenno-card p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold flex items-center gap-1.5">
                  <Activity className="w-4 h-4 text-amber-500" />
                  Grid Hosting Capacity Sweep
                </h4>
                <button
                  type="button"
                  disabled={!canHosting || busy !== null}
                  onClick={handleRunHosting}
                  className="zenno-btn-secondary text-xs px-2.5 py-1"
                >
                  {busy === "hc" ? "Sweeping..." : "Run Sweep"}
                </button>
              </div>
              <div className="grid grid-cols-3 gap-2 text-xs">
                <select value={hcResource} onChange={(e) => setHcResource(e.target.value as any)} className="zenno-input text-xs py-1 px-2">
                  <option value="solar_pv">Add Solar PV</option>
                  <option value="ev_station">Add EV Fast Chargers</option>
                </select>
                <input type="number" min={5} max={200} value={hcStepKw} onChange={(e) => setHcStepKw(Number(e.target.value))} className="zenno-input text-xs py-1 px-2" aria-label="Step kW" />
                <input type="number" min={50} max={2000} value={hcMaxKw} onChange={(e) => setHcMaxKw(Number(e.target.value))} className="zenno-input text-xs py-1 px-2" aria-label="Max kW" />
              </div>
              {hcResult && (
                <>
                  <div className="text-xs font-mono">
                    Safe Limit: <strong>+{hcResult.max_hosted_kw} kW</strong> · {hcResult.limiting_factor}
                  </div>
                  <PlotlyChart
                    height={210}
                    dark={dark}
                    data={[
                      {
                        type: "scatter",
                        mode: "lines+markers",
                        name: "Max Branch Loading (%)",
                        x: (hcResult.sweep || []).map((s: any) => s.added_kw),
                        y: (hcResult.sweep || []).map((s: any) => s.max_branch_loading_pct),
                        line: { color: "#F59E0B" },
                      },
                    ]}
                    layout={{ title: { text: "Hosting Capacity Loading Sweep" } }}
                  />
                </>
              )}
            </div>

            {/* N-1 Resilience Lab */}
            <div className="zenno-card p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold flex items-center gap-1.5">
                  <ShieldAlert className="w-4 h-4 text-red-500" />
                  Grid Resilience & N-1 Contingency Lab
                </h4>
                <button
                  type="button"
                  disabled={!canResilience || busy !== null}
                  onClick={handleRunResilience}
                  className="zenno-btn-secondary text-xs px-2.5 py-1"
                >
                  {busy === "res" ? "Testing..." : "Run N-1 Audit"}
                </button>
              </div>
              {resilienceResult ? (
                <div className="space-y-2 text-xs">
                  <div className="font-mono">
                    Passed Contingencies: <strong>{(resilienceResult.scenarios || []).filter((s: any) => s.feasible_bounds).length}/{(resilienceResult.scenarios || []).length}</strong>
                  </div>
                  <div className="max-h-40 overflow-y-auto space-y-1">
                    {(resilienceResult.scenarios || []).map((c: any) => (
                      <div key={c.scenario} className="p-2 rounded bg-slate-50 dark:bg-slate-900/60 flex justify-between font-mono text-[11px]">
                        <span>{c.scenario}</span>
                        <span>
                          {c.feasible_bounds ? "Secure" : "Exposed"} · Load {c.max_branch_loading_pct ?? "N/A"}% · ENS {c.energy_not_served_kw} kW
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="text-xs text-slate-500">Outage each in-service line sequentially and test whether voltage &amp; thermal limits hold.</div>
              )}
            </div>
          </div>

          {/* Scenario & Saved World Power Flow Comparison */}
          {pastPowerflows.length > 0 && (
            <div className="zenno-card p-4 space-y-2">
              <h4 className="text-xs font-semibold">Saved Power Flow Comparison</h4>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-slate-500 border-b border-slate-200 dark:border-slate-800">
                      <th className="py-1.5 pr-3">Run Title</th>
                      <th className="py-1.5 pr-3">Status</th>
                      <th className="py-1.5 pr-3">Min V (pu)</th>
                      <th className="py-1.5 pr-3">Max Load (%)</th>
                      <th className="py-1.5 pr-3">Losses (kW)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {pastPowerflows.map((a) => (
                      <tr key={a.id} className="border-b border-slate-100 dark:border-slate-900 font-mono text-[11px]">
                        <td className="py-1.5 pr-3 font-sans">{a.title}</td>
                        <td className="py-1.5 pr-3">{a.status}</td>
                        <td className="py-1.5 pr-3">{a.result?.summary?.min_v_pu ?? "—"}</td>
                        <td className="py-1.5 pr-3">{a.result?.summary?.max_branch_loading_pct ?? "—"}</td>
                        <td className="py-1.5 pr-3">{a.result?.summary?.total_loss_kw ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Physics Verification Tab */}
      {activeTab === "physics" && (
        <div className="zenno-card p-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-emerald-500" />
                Shared Physics Verification Engine
              </h3>
              <p className="text-xs text-slate-500">
                Audits energy conservation, SOC bounds, nameplate ratings, bus voltage [0.95–1.05 pu], and line thermal capacity.
              </p>
            </div>
            {canFutureLab && (
              <button type="button" onClick={() => onNavigate("research")} className="zenno-btn-primary text-xs px-3 py-1.5">
                Open Future Lab →
              </button>
            )}
          </div>

          {pvVerification ? (
            <div className="space-y-3">
              <div className="flex items-center gap-2 text-xs font-semibold">
                <span className={pvVerification.overall_status === "Passed" ? "text-emerald-600 dark:text-emerald-400" : "text-amber-600"}>
                  {pvVerification.passed_count} / {(pvVerification.checks || []).length} Physical Invariants Verified ({pvVerification.overall_status})
                </span>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
                {(pvVerification.checks || []).map((chk: any, idx: number) => (
                  <div key={`${chk.module}-${idx}`} className="p-3 rounded-xl border border-slate-200 dark:border-slate-800 space-y-1 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">{chk.module}</span>
                      <span
                        className={`px-2 py-0.5 rounded-full text-[10px] font-mono ${
                          chk.status === "Passed"
                            ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300"
                            : "bg-amber-500/15 text-amber-600 dark:text-amber-300"
                        }`}
                      >
                        {chk.status}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500">{chk.invariant}</div>
                    <div className="text-[11px] font-mono text-slate-700 dark:text-slate-300">{chk.measured_value}</div>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="text-xs text-slate-500">Run Power Flow first to inspect per-bus voltage and thermal physics verification invariants.</div>
          )}
        </div>
      )}

      <TechnicalOutputPanel
        title="ZENNO World · Spatial & Solver Technical Evidence"
        summaryContent={
          <div className="text-xs text-slate-600 dark:text-slate-300 space-y-1">
            <div>World: <strong>{worldName}</strong> ({nodes.length} nodes, {edges.length} branches) · Graphics: <strong>{graphicsQuality.toUpperCase()}</strong></div>
            <div>Method: Newton-Raphson AC nodal solver + Linearized DC angle solver + HiGHS DC OPF. Visual 3D scale never mutates electrical parameters.</div>
          </div>
        }
        rawPayload={{ world: { id: activeWorldId, name: worldName, nodes, edges, weather }, powerflowResult, evResult, vppResult, hcResult, resilienceResult }}
        limitations={powerflowResult?.limitations || ["Power flow operates on balanced single-phase per-unit bus-branch equivalents; transient EMT switching is out of scope."]}
        downloadFilename={`zenno-world-${project.id}.json`}
      />
    </div>
  );
};
