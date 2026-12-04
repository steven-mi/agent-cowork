import { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import {
  loadRecentlyOpened,
  rememberOpened,
} from "../lib/recentOpened";
import {
  formatWorkspacePath,
  workspaceFolderName,
} from "../lib/workspace";
import { LogoMark } from "./LogoMark";
import { SearchModal, type SearchSelect } from "./SearchModal";
import type {
  AgentConfiguration,
  HarnessBudgetRow,
  HostIdentity,
  ProviderKind,
} from "../../../shared/types";
import { PROVIDER_LABELS } from "../../../shared/types";

interface Props {
  configs: AgentConfiguration[];
  selectedId: string | null;
  dataDir?: string;
  /** Persisted active project folder from app state. */
  activeWorkspacePath?: string | null;
  /** Default harness used when clicking New (from composer selector). */
  defaultProvider: ProviderKind;
  settingsOpen: boolean;
  onSelect: (id: string) => void;
  onCreated: (config: AgentConfiguration) => void;
  onEdit: (id: string) => void;
  onOpenSettings: () => void;
  onJumpToMessage?: (configurationId: string, messageId: string) => void;
  onWorkspaceChange?: (path: string | null) => void;
}

interface ProjectGroup {
  path: string;
  label: string;
  displayPath: string;
  configs: AgentConfiguration[];
  latestAt: number;
}

const PROJECTS_COLLAPSE_KEY = "uad.collapsedProjects";

function recentFirst(configs: AgentConfiguration[]): AgentConfiguration[] {
  return [...configs].sort((a, b) => {
    const ta = Date.parse(a.updatedAt || a.createdAt || "") || 0;
    const tb = Date.parse(b.updatedAt || b.createdAt || "") || 0;
    return tb - ta;
  });
}

function shortLabel(provider: ProviderKind): string {
  switch (provider) {
    case "claude-code":
      return "Claude";
    case "codex":
      return "Codex";
    case "cursor":
      return "Cursor";
    case "antigravity":
      return "Antigravity";
    default:
      return PROVIDER_LABELS[provider];
  }
}

function formatChatDate(iso: string | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startOfThat = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const dayDiff = Math.round(
    (startOfToday.getTime() - startOfThat.getTime()) / 86_400_000,
  );
  if (dayDiff === 0) {
    return d.toLocaleTimeString(undefined, {
      hour: "numeric",
      minute: "2-digit",
    });
  }
  if (dayDiff === 1) return "Yesterday";
  if (dayDiff > 1 && dayDiff < 7) {
    return d.toLocaleDateString(undefined, { weekday: "short" });
  }
  if (d.getFullYear() === now.getFullYear()) {
    return d.toLocaleDateString(undefined, {
      month: "short",
      day: "numeric",
    });
  }
  return d.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function loadCollapsedProjects(): Set<string> {
  try {
    const raw = localStorage.getItem(PROJECTS_COLLAPSE_KEY);
    if (!raw) return new Set();
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return new Set();
    return new Set(parsed.filter((p): p is string => typeof p === "string"));
  } catch {
    return new Set();
  }
}

function groupByProject(configs: AgentConfiguration[]): ProjectGroup[] {
  const map = new Map<string, AgentConfiguration[]>();
  for (const c of configs) {
    const path = (c.workspacePath || "").trim();
    if (!path) continue;
    const list = map.get(path) ?? [];
    list.push(c);
    map.set(path, list);
  }
  const groups: ProjectGroup[] = [];
  for (const [path, items] of map) {
    const sorted = recentFirst(items);
    const latestAt =
      Date.parse(sorted[0]?.updatedAt || sorted[0]?.createdAt || "") || 0;
    groups.push({
      path,
      label: workspaceFolderName(path) || path,
      displayPath: formatWorkspacePath(path),
      configs: sorted,
      latestAt,
    });
  }
  groups.sort((a, b) => b.latestAt - a.latestAt);
  return groups;
}

export function ConfigSidebar({
  configs,
  selectedId,
  dataDir,
  activeWorkspacePath = null,
  defaultProvider,
  settingsOpen,
  onSelect,
  onCreated,
  onEdit,
  onOpenSettings,
  onJumpToMessage,
  onWorkspaceChange,
}: Props) {
  const [identity, setIdentity] = useState<HostIdentity | null>(null);
  const [budgets, setBudgets] = useState<HarnessBudgetRow[]>([]);
  const [searchOpen, setSearchOpen] = useState(false);
  const [recentlyOpenedIds, setRecentlyOpenedIds] = useState<string[]>(() =>
    loadRecentlyOpened(),
  );
  const [collapsedProjects, setCollapsedProjects] = useState<Set<string>>(() =>
    loadCollapsedProjects(),
  );
  const [workspaceEditing, setWorkspaceEditing] = useState(false);
  const [workspaceDraft, setWorkspaceDraft] = useState(
    activeWorkspacePath ?? "",
  );
  const [workspaceError, setWorkspaceError] = useState<string | null>(null);
  const [workspaceBusy, setWorkspaceBusy] = useState(false);

  useEffect(() => {
    void api.hostIdentity().then(setIdentity).catch(() => setIdentity(null));
  }, []);

  useEffect(() => {
    if (!workspaceEditing) {
      setWorkspaceDraft(activeWorkspacePath ?? "");
      setWorkspaceError(null);
    }
  }, [activeWorkspacePath, workspaceEditing]);

  useEffect(() => {
    void api
      .usageSummary()
      .then((s) => setBudgets(s.rows))
      .catch(() => setBudgets([]));
  }, [configs]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  async function createNew() {
    const config = await api.createConfiguration(defaultProvider);
    onCreated(config);
    selectChat(config.id);
  }

  function selectChat(id: string) {
    setRecentlyOpenedIds(rememberOpened(id));
    onSelect(id);
  }

  function toggleProject(path: string) {
    setCollapsedProjects((prev) => {
      const next = new Set(prev);
      if (next.has(path)) next.delete(path);
      else next.add(path);
      try {
        localStorage.setItem(
          PROJECTS_COLLAPSE_KEY,
          JSON.stringify([...next]),
        );
      } catch {
        /* ignore */
      }
      return next;
    });
  }

  function handleSearchSelect(selection: SearchSelect) {
    if (selection.kind === "chat") {
      selectChat(selection.configurationId);
      return;
    }
    setRecentlyOpenedIds(rememberOpened(selection.configurationId));
    onSelect(selection.configurationId);
    onJumpToMessage?.(selection.configurationId, selection.messageId);
  }

  async function saveWorkspace(path: string | null) {
    setWorkspaceBusy(true);
    setWorkspaceError(null);
    try {
      const next = await api.setWorkspace(path);
      setWorkspaceDraft(next.path ?? "");
      setWorkspaceEditing(false);
      onWorkspaceChange?.(next.path);
    } catch (err) {
      setWorkspaceError(err instanceof Error ? err.message : String(err));
    } finally {
      setWorkspaceBusy(false);
    }
  }

  async function browseWorkspace() {
    setWorkspaceBusy(true);
    setWorkspaceError(null);
    try {
      const result = await api.browseWorkspace(
        workspaceDraft || activeWorkspacePath || null,
      );
      if (result.cancelled || !result.path) {
        setWorkspaceError(
          "Folder picker unavailable — paste a path and press Enter.",
        );
        setWorkspaceEditing(true);
        return;
      }
      setWorkspaceDraft(result.path);
      setWorkspaceEditing(false);
      onWorkspaceChange?.(result.path);
    } catch (err) {
      setWorkspaceError(err instanceof Error ? err.message : String(err));
      setWorkspaceEditing(true);
    } finally {
      setWorkspaceBusy(false);
    }
  }

  const history = useMemo(() => recentFirst(configs), [configs]);
  const projectGroups = useMemo(() => groupByProject(configs), [configs]);
  const visibleBudgets = budgets.filter(
    (row) => row.provider !== "antigravity" || row.present,
  );
  const workspaceLabel = activeWorkspacePath
    ? workspaceFolderName(activeWorkspacePath) || activeWorkspacePath
    : "Select project folder";
  const workspaceDisplay = formatWorkspacePath(activeWorkspacePath);

  return (
    <aside className="sidebar">
      <div className="sidebar-top">
        <h1 className="sidebar-brand">
          <LogoMark size={18} className="sidebar-brand-mark" />
          <span>Agent Cowork</span>
        </h1>
      </div>

      <div className="sidebar-actions">
        <button className="btn primary new-chat-btn" onClick={() => void createNew()}>
          New
        </button>
      </div>

      <div className="sidebar-search">
        <button
          type="button"
          className="sidebar-search-trigger"
          onClick={() => setSearchOpen(true)}
          aria-haspopup="dialog"
          aria-expanded={searchOpen}
        >
          <svg
            width="14"
            height="14"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.75"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden
          >
            <circle cx="11" cy="11" r="7" />
            <path d="m20 20-3.5-3.5" />
          </svg>
          <span>Search…</span>
          <kbd>{typeof navigator !== "undefined" && /Mac/i.test(navigator.platform) ? "⌘K" : "Ctrl+K"}</kbd>
        </button>
      </div>

      <div className="session-list">
        <h2 className="session-section-label">Recent</h2>
        {history.length === 0 ? (
          <p className="empty">No chats yet. Press New to start.</p>
        ) : (
          history.map((c) => (
            <SessionRow
              key={`recent-${c.id}`}
              config={c}
              active={selectedId === c.id && !settingsOpen}
              onSelect={() => selectChat(c.id)}
              onEdit={() => onEdit(c.id)}
            />
          ))
        )}

        {projectGroups.length > 0 ? (
          <div className="project-sections">
            <h2 className="session-section-label project-sections-heading">
              Projects
            </h2>
            {projectGroups.map((group) => {
              const collapsed = collapsedProjects.has(group.path);
              return (
                <div key={group.path} className="project-section">
                  <button
                    type="button"
                    className="project-section-toggle"
                    aria-expanded={!collapsed}
                    title={group.path}
                    onClick={() => toggleProject(group.path)}
                  >
                    <span className={`project-caret ${collapsed ? "" : "open"}`} aria-hidden>
                      ▸
                    </span>
                    <span className="project-section-copy">
                      <span className="project-section-name">{group.label}</span>
                      <span className="project-section-path">
                        {group.displayPath}
                      </span>
                    </span>
                    <span className="project-section-count">
                      {group.configs.length}
                    </span>
                  </button>
                  {!collapsed
                    ? group.configs.map((c) => (
                        <SessionRow
                          key={`project-${group.path}-${c.id}`}
                          config={c}
                          active={selectedId === c.id && !settingsOpen}
                          onSelect={() => selectChat(c.id)}
                          onEdit={() => onEdit(c.id)}
                          nested
                        />
                      ))
                    : null}
                </div>
              );
            })}
          </div>
        ) : null}
      </div>

      <div className="sidebar-foot">
        {visibleBudgets.length > 0 ? (
          <div className="harness-budget-list" aria-label="Harness budget usage">
            {visibleBudgets.map((row) => (
              <div
                key={row.provider}
                className={`harness-budget-row ${row.present ? "" : "dim"}`}
              >
                <span className="hb-label">{shortLabel(row.provider)}</span>
                <span className="hb-track" aria-hidden>
                  <span
                    className="hb-fill"
                    style={{ width: `${row.present ? row.percentUsed : 0}%` }}
                  />
                </span>
                <span className="hb-pct">
                  {row.present ? `${row.percentUsed}%` : "—"}
                </span>
              </div>
            ))}
          </div>
        ) : null}

        <div className="sidebar-workspace">
          <div className="sidebar-workspace-label">Project folder</div>
          {workspaceEditing ? (
            <div className="sidebar-workspace-edit">
              <input
                className="sidebar-workspace-input"
                type="text"
                value={workspaceDraft}
                placeholder="/path/to/project"
                disabled={workspaceBusy}
                autoFocus
                aria-label="Project folder path"
                onChange={(e) => setWorkspaceDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    void saveWorkspace(workspaceDraft.trim() || null);
                  }
                  if (e.key === "Escape") {
                    e.preventDefault();
                    setWorkspaceEditing(false);
                    setWorkspaceDraft(activeWorkspacePath ?? "");
                    setWorkspaceError(null);
                  }
                }}
              />
              <div className="sidebar-workspace-edit-actions">
                <button
                  type="button"
                  className="btn ghost sidebar-workspace-action"
                  disabled={workspaceBusy}
                  onClick={() => void browseWorkspace()}
                >
                  Browse
                </button>
                <button
                  type="button"
                  className="btn primary sidebar-workspace-action"
                  disabled={workspaceBusy}
                  onClick={() =>
                    void saveWorkspace(workspaceDraft.trim() || null)
                  }
                >
                  Set
                </button>
              </div>
            </div>
          ) : (
            <div className="sidebar-workspace-row">
              <button
                type="button"
                className="sidebar-workspace-main"
                title={activeWorkspacePath || "Choose a project folder"}
                onClick={() => setWorkspaceEditing(true)}
              >
                <span className="sidebar-workspace-icon" aria-hidden>
                  <svg
                    width="14"
                    height="14"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.75"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  >
                    <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z" />
                  </svg>
                </span>
                <span className="sidebar-workspace-copy">
                  <span className="sidebar-workspace-name">{workspaceLabel}</span>
                  <span className="sidebar-workspace-path">
                    {workspaceDisplay || "Used for new chats"}
                  </span>
                </span>
              </button>
              <button
                type="button"
                className="icon-btn"
                aria-label="Browse for project folder"
                title="Browse"
                disabled={workspaceBusy}
                onClick={() => void browseWorkspace()}
              >
                <svg
                  width="15"
                  height="15"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden
                >
                  <path d="M9 3H5a2 2 0 0 0-2 2v4" />
                  <path d="M15 3h4a2 2 0 0 1 2 2v4" />
                  <path d="M9 21H5a2 2 0 0 1-2-2v-4" />
                  <path d="M15 21h4a2 2 0 0 0 2-2v-4" />
                </svg>
              </button>
            </div>
          )}
          {workspaceError ? (
            <p className="sidebar-workspace-error">{workspaceError}</p>
          ) : null}
        </div>

        <div className="sidebar-identity-row">
          <div className="sidebar-identity" title={dataDir || undefined}>
            <div className="user-avatar" aria-hidden>
              {identity?.avatarDataUrl ? (
                <img src={identity.avatarDataUrl} alt="" />
              ) : (
                <span>{identity?.initials ?? "·"}</span>
              )}
            </div>
            <div className="sidebar-identity-text">
              <div className="sidebar-identity-name">
                {identity?.displayName || identity?.username || "Local user"}
              </div>
              <div className="sidebar-identity-host">
                {identity ? `${identity.hostname}` : "…"}
              </div>
            </div>
          </div>
          <button
            type="button"
            className={`icon-btn ${settingsOpen ? "active" : ""}`}
            aria-label="Settings"
            title="Settings"
            onClick={onOpenSettings}
          >
            <svg
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.5"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden
            >
              <path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z" />
              <circle cx="12" cy="12" r="3" />
            </svg>
          </button>
        </div>
      </div>

      <SearchModal
        open={searchOpen}
        configs={configs}
        recentlyOpenedIds={recentlyOpenedIds}
        onClose={() => setSearchOpen(false)}
        onSelect={handleSearchSelect}
      />
    </aside>
  );
}

function SessionRow({
  config,
  active,
  onSelect,
  onEdit,
  nested = false,
}: {
  config: AgentConfiguration;
  active: boolean;
  onSelect: () => void;
  onEdit: () => void;
  nested?: boolean;
}) {
  const when = config.updatedAt || config.createdAt;
  const dateLabel = formatChatDate(when);
  const path = formatWorkspacePath(config.workspacePath);
  return (
    <button
      className={`session-item ${nested ? "nested" : ""} ${active ? "active" : ""}`}
      onClick={onSelect}
      onDoubleClick={onEdit}
    >
      <div className="session-item-row">
        <div className="name">{config.name}</div>
        {dateLabel ? (
          <time className="date" dateTime={when}>
            {dateLabel}
          </time>
        ) : null}
      </div>
      <div className="meta">
        {PROVIDER_LABELS[config.provider]}
        {path ? ` · ${path}` : ""}
      </div>
    </button>
  );
}
