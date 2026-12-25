import React, { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { Archive, Check, Copy, FolderOpen, Plus, Save, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { EditionId, Project } from "../types/zenno";

interface ProjectsProps {
  projects: Project[];
  activeProject: Project | null;
  currentEdition: EditionId;
  onSelectProject: (id: string) => void;
  onRefreshProjects: (selectId?: string) => Promise<void>;
  onAfterCreate?: () => void;
}

export const ProjectsWorkspace: React.FC<ProjectsProps> = ({
  projects,
  activeProject,
  currentEdition,
  onSelectProject,
  onRefreshProjects,
  onAfterCreate,
}) => {
  const [name, setName] = useState("");
  const [objective, setObjective] = useState("");
  const [siteName, setSiteName] = useState("");
  const [location, setLocation] = useState("");
  const [researcher, setResearcher] = useState("");
  const [analysisType, setAnalysisType] = useState("Site Energy & Storage Evaluation");
  const [analysisPeriod, setAnalysisPeriod] = useState("");
  const [dataSource, setDataSource] = useState("User Project Input (Pending Import)");
  const [description, setDescription] = useState("");
  const [notes, setNotes] = useState("");

  const [editDraft, setEditDraft] = useState<Partial<Project>>({});
  const [draftDirty, setDraftDirty] = useState(false);
  const [autosaveStatus, setAutosaveStatus] = useState<"Saved" | "Unsaved" | "Saving...">("Saved");
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const resetDraftFromProject = (proj: Project) => {
    setEditDraft({
      name: proj.name,
      objective: proj.objective,
      site_name: proj.site_name,
      location: proj.location,
      researcher: proj.researcher,
      analysis_type: proj.analysis_type,
      analysis_period: proj.analysis_period,
      data_source: proj.data_source,
      description: proj.description,
      notes: proj.notes,
    });
    setDraftDirty(false);
    setAutosaveStatus("Saved");
  };

  useEffect(() => {
    if (activeProject) {
      resetDraftFromProject(activeProject);
    }
  }, [activeProject?.id]);

  // Safe debounced autosave when metadata draft is valid & modified
  useEffect(() => {
    if (!activeProject || !draftDirty || !(editDraft.name || "").trim()) return;
    setAutosaveStatus("Unsaved");
    const timer = window.setTimeout(async () => {
      setAutosaveStatus("Saving...");
      try {
        await api.updateProject(activeProject.id, editDraft);
        setDraftDirty(false);
        setAutosaveStatus("Saved");
      } catch {
        setAutosaveStatus("Unsaved");
      }
    }, 1800);
    return () => window.clearTimeout(timer);
  }, [editDraft, draftDirty, activeProject?.id]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    setBusy(true);
    try {
      const res = await api.createProject({
        name,
        objective,
        site_name: siteName,
        location,
        researcher,
        analysis_type: analysisType,
        analysis_period: analysisPeriod,
        data_source: dataSource,
        description,
        notes,
        edition: currentEdition,
      });
      setName("");
      setObjective("");
      setSiteName("");
      setLocation("");
      setDescription("");
      setNotes("");
      await onRefreshProjects(res.project.id);
      setMsg(`Project "${res.project.name}" created with an empty dataset state.`);
      onAfterCreate?.();
    } catch (e2: any) {
      setErr(e2.message || "Failed to create project.");
    } finally {
      setBusy(false);
    }
  };

  const handleSaveMetadata = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeProject) return;
    setErr(null);
    setMsg(null);
    setBusy(true);
    try {
      await api.updateProject(activeProject.id, editDraft);
      await onRefreshProjects(activeProject.id);
      setMsg("Project metadata saved to SQLite.");
    } catch (e2: any) {
      setErr(e2.message || "Failed to save metadata.");
    } finally {
      setBusy(false);
    }
  };

  const handleDuplicate = async (id: string) => {
    setBusy(true);
    setErr(null);
    try {
      const res = await api.duplicateProject(id);
      await onRefreshProjects(res.project.id);
      setMsg(`Duplicated into "${res.project.name}".`);
    } catch (e2: any) {
      setErr(e2.message || "Duplicate failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleArchive = async (id: string) => {
    setBusy(true);
    setErr(null);
    try {
      await api.updateProject(id, { archived: true });
      await onRefreshProjects();
      setMsg("Project archived.");
    } catch (e2: any) {
      setErr(e2.message || "Archive failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmDelete = async () => {
    if (!confirmDeleteId) return;
    setBusy(true);
    setErr(null);
    try {
      await api.deleteProject(confirmDeleteId);
      setConfirmDeleteId(null);
      await onRefreshProjects();
      setMsg("Project permanently deleted.");
    } catch (e2: any) {
      setErr(e2.message || "Delete failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-semibold">Projects Workspace</h1>
          <p className="text-xs text-slate-500">
            Create, open, rename, duplicate, archive, or inspect persistent engineering projects.
          </p>
        </div>
      </div>

      {err && (
        <div className="rounded-xl bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-800/60 p-3 text-xs text-red-800 dark:text-red-200">
          {err}
        </div>
      )}
      {msg && (
        <div className="rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800/60 p-3 text-xs text-emerald-900 dark:text-emerald-100 flex items-center gap-2">
          <Check className="w-4 h-4 text-[#087F5B] dark:text-[#41E6AE]" />
          {msg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Create New Project */}
        <form
          onSubmit={handleCreate}
          className="lg:col-span-5 rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-3"
        >
          <div className="flex items-center gap-2 text-sm font-semibold">
            <Plus className="w-4 h-4 text-[#087F5B]" />
            Create New Project
          </div>
          <p className="text-[11px] text-slate-500">
            Begins with an empty state (no auto-loaded synthetic data).
          </p>

          <div>
            <label className="block text-xs font-medium mb-1">Project Name *</label>
            <input
              type="text"
              required
              placeholder="e.g., Pune Industrial Plant Storage Study"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2 text-sm"
            />
          </div>
          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="block text-xs font-medium mb-1">Site Name</label>
              <input
                type="text"
                placeholder="Plant A"
                value={siteName}
                onChange={(e) => setSiteName(e.target.value)}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Location</label>
              <input
                type="text"
                placeholder="Maharashtra, India"
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2 text-xs"
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className="block text-xs font-medium mb-1">Engineer / Researcher</label>
              <input
                type="text"
                placeholder="Prince Kumar"
                value={researcher}
                onChange={(e) => setResearcher(e.target.value)}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-medium mb-1">Analysis Period</label>
              <input
                type="text"
                placeholder="e.g., Dec 2026 24h"
                value={analysisPeriod}
                onChange={(e) => setAnalysisPeriod(e.target.value)}
                className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2 text-xs"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-medium mb-1">Engineering Objective</label>
            <textarea
              rows={2}
              placeholder="Assess peak shaving feasibility, INR tariff benefit, and battery wear..."
              value={objective}
              onChange={(e) => setObjective(e.target.value)}
              className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2 text-xs"
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="w-full rounded-xl bg-[#087F5B] hover:bg-[#066548] text-white font-semibold py-2.5 text-sm transition"
          >
            Create Project
          </button>
        </form>

        {/* Project List & Active Metadata Editor */}
        <div className="lg:col-span-7 space-y-5">
          <div className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5">
            <h2 className="text-sm font-semibold mb-3">Saved Projects ({projects.length})</h2>
            {projects.length === 0 ? (
              <p className="text-xs text-slate-500">No projects saved in your profile yet.</p>
            ) : (
              <div className="space-y-2">
                {projects.map((p) => (
                  <div
                    key={p.id}
                    className={`flex flex-wrap items-center justify-between gap-2 p-3 rounded-xl border ${
                      activeProject?.id === p.id
                        ? "border-[#087F5B] bg-emerald-50/40 dark:bg-emerald-950/30"
                        : "border-slate-200/80 dark:border-[#193B40]"
                    }`}
                  >
                    <div>
                      <div className="text-sm font-semibold">{p.name}</div>
                      <div className="text-[11px] text-slate-500">
                        {p.site_name} · {p.location || "No location"} · Updated {p.updated_at.slice(0, 16).replace("T", " ")}
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => onSelectProject(p.id)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-[#081F23] text-white text-xs font-medium"
                      >
                        <FolderOpen className="w-3.5 h-3.5" />
                        Open
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDuplicate(p.id)}
                        title="Duplicate project"
                        className="p-1.5 rounded-lg border border-slate-200 dark:border-[#193B40] hover:bg-slate-100"
                      >
                        <Copy className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleArchive(p.id)}
                        title="Archive project"
                        className="p-1.5 rounded-lg border border-slate-200 dark:border-[#193B40] hover:bg-slate-100"
                      >
                        <Archive className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(p.id)}
                        title="Delete project"
                        className="p-1.5 rounded-lg border border-red-200 text-red-600 hover:bg-red-50"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {activeProject && (
            <form
              onSubmit={handleSaveMetadata}
              className="rounded-2xl bg-white dark:bg-[#0C2428] border border-slate-200/80 dark:border-[#193B40] p-5 space-y-3"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold">Edit Active Project Metadata</h2>
                <div className="flex items-center gap-2">
                  <span className={`text-[10px] font-mono px-2 py-0.5 rounded-full ${
                    autosaveStatus === "Saved"
                      ? "bg-emerald-500/12 text-[#0B6E52]"
                      : autosaveStatus === "Saving..."
                        ? "bg-amber-500/15 text-amber-700"
                        : "bg-slate-200 text-slate-700"
                  }`}>
                    {autosaveStatus}
                  </span>
                  <span className="text-[11px] text-[#087F5B] font-medium">ID: {activeProject.id}</span>
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="block font-medium mb-1">Project Name</label>
                  <input
                    type="text"
                    required
                    value={editDraft.name || ""}
                    onChange={(e) => { setEditDraft({ ...editDraft, name: e.target.value }); setDraftDirty(true); }}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">Site Name</label>
                  <input
                    type="text"
                    value={editDraft.site_name || ""}
                    onChange={(e) => { setEditDraft({ ...editDraft, site_name: e.target.value }); setDraftDirty(true); }}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">Location</label>
                  <input
                    type="text"
                    value={editDraft.location || ""}
                    onChange={(e) => { setEditDraft({ ...editDraft, location: e.target.value }); setDraftDirty(true); }}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
                <div>
                  <label className="block font-medium mb-1">Engineer / Researcher</label>
                  <input
                    type="text"
                    value={editDraft.researcher || ""}
                    onChange={(e) => { setEditDraft({ ...editDraft, researcher: e.target.value }); setDraftDirty(true); }}
                    className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                  />
                </div>
              </div>
              <div className="text-xs">
                <label className="block font-medium mb-1">Engineering Objective</label>
                <textarea
                  rows={2}
                  value={editDraft.objective || ""}
                  onChange={(e) => { setEditDraft({ ...editDraft, objective: e.target.value }); setDraftDirty(true); }}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
              <div className="text-xs">
                <label className="block font-medium mb-1">Project Notes</label>
                <textarea
                  rows={2}
                  value={editDraft.notes || ""}
                  onChange={(e) => { setEditDraft({ ...editDraft, notes: e.target.value }); setDraftDirty(true); }}
                  className="w-full rounded-xl border border-slate-300 dark:border-[#193B40] bg-transparent px-3 py-2"
                />
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="submit"
                  disabled={busy}
                  className="inline-flex items-center gap-2 rounded-xl bg-[#081F23] hover:bg-[#102D2C] text-white px-4 py-2 text-xs font-semibold cursor-pointer"
                >
                  <Save className="w-3.5 h-3.5" />
                  Save Changes
                </button>
                {draftDirty && (
                  <button
                    type="button"
                    onClick={() => resetDraftFromProject(activeProject)}
                    className="zenno-btn-secondary px-3 py-2 text-xs"
                  >
                    Undo Unsaved Edits
                  </button>
                )}
              </div>
            </form>
          )}
        </div>
      </div>

      {/* Animated Confirmation Modal for Destructive Delete */}
      <AnimatePresence>
        {confirmDeleteId && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.16 }}
            className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.96, y: 8 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: 8 }}
              transition={{ duration: 0.18 }}
              className="max-w-md w-full rounded-2xl bg-white dark:bg-[#0C2428] p-6 space-y-4 shadow-2xl border border-slate-200 dark:border-[#193B40]"
            >
              <h3 className="text-base font-semibold text-red-700 dark:text-red-400">Confirm Project Deletion</h3>
              <p className="text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
                Deleting this project permanently removes its datasets, saved analyses, and reports from SQLite. This cannot be undone.
              </p>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setConfirmDeleteId(null)}
                  className="px-3.5 py-2 rounded-xl border border-slate-300 dark:border-[#193B40] text-xs font-medium hover:bg-slate-50 dark:hover:bg-white/5 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleConfirmDelete}
                  className="px-3.5 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white text-xs font-semibold cursor-pointer"
                >
                  Delete Permanently
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
