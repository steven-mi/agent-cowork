import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import {
  forgetOpened,
  loadRecentlyOpened,
  rememberOpened,
} from "../lib/recentOpened";
import {
  HIDDEN_PROJECTS_EVENT,
  hideProject,
  isProjectHidden,
  loadHiddenProjects,
  unhideProject,
  unhideProjectIfNeeded,
} from "../lib/hiddenProjects";
import {
  formatWorkspacePath,
  workspaceFolderName,
} from "../lib/workspace";
import { HarnessLogo } from "./HarnessLogo";
import { LogoMark } from "./LogoMark";
import { SearchModal, type SearchSelect } from "./SearchModal";
import type {
  AgentConfiguration,
  HarnessBudgetRow,
  HostIdentity,
  ProviderKind,
} from "../../../shared/types";
import { PROVIDER_LABELS } from "../../../shared/types";

const EMPTY_UNREAD: ReadonlySet<string> = new Set();

interface Props {
  /** Chats with at least one message — shown in Recent / Projects. */
  configs: AgentConfiguration[];
  selectedId: string | null;
  dataDir?: string;
  /** Active harness used when clicking New; null when none are Active. */
  defaultProvider: ProviderKind | null;
  settingsOpen: boolean;
  usageOpen?: boolean;
  /** Configuration id with an in-flight / streaming turn (sidebar status dot). */
  workingChatId?: string | null;
  /** Chats with a finished turn the user has not opened yet. */
  unreadChatIds?: ReadonlySet<string>;
  /**
   * Last activity timestamps from session summaries (preferred over
   * configuration.updatedAt, which lags assistant replies).
   */
  lastUpdatedById?: ReadonlyMap<string, string>;
  /** When true, render a compact rail instead of the full navbar. */
  collapsed?: boolean;
  onToggleCollapsed?: () => void;
  onSelect: (id: string) => void;
  onCreated: (config: AgentConfiguration) => void;
  onDeleted: (id: string) => void;
  onOpenSettings: () => void;
  /** Open Usage analytics, optionally focused on a harness. */
  onOpenUsage?: (provider?: ProviderKind | null) => void;
  /** Clear selection and show the no-harness empty state (New with none Active). */
  onNeedHarness?: () => void;
  onJumpToMessage?: (configurationId: string, messageId: string) => void;
  /** Navigate to chat home (`/chat`) — logo / brand click. */
  onHome?: () => void;
}

interface ProjectGroup {
  path: string;
  label: string;
  displayPath: string;
  configs: AgentConfiguration[];
  latestAt: number;
}

const PROJECTS_COLLAPSE_KEY = "uad.collapsedProjects";

function activityAt(
  config: AgentConfiguration,
  lastUpdatedById?: ReadonlyMap<string, string>,
): string | undefined {
  return lastUpdatedById?.get(config.id) || config.updatedAt || config.createdAt;
}

function recentFirst(
  configs: AgentConfiguration[],
  lastUpdatedById?: ReadonlyMap<string, string>,
): AgentConfiguration[] {
  return [...configs].sort((a, b) => {
    const ta = Date.parse(activityAt(a, lastUpdatedById) || "") || 0;
    const tb = Date.parse(activityAt(b, lastUpdatedById) || "") || 0;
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

function formatClock(d: Date): string {
  return d.toLocaleTimeString(undefined, {
    hour: "numeric",
    minute: "2-digit",
  });
}

/** Always include clock time; prefix with a relative day when not today. */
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
  const clock = formatClock(d);
  if (dayDiff === 0) return clock;
  if (dayDiff === 1) return `Yesterday ${clock}`;
  if (dayDiff > 1 && dayDiff < 7) {
    const weekday = d.toLocaleDateString(undefined, { weekday: "short" });
    return `${weekday} ${clock}`;
  }
  if (d.getFullYear() === now.getFullYear()) {
    const day = d.toLocaleDateString(undefined, {
      month: "short",
      day: "numeric",
    });
    return `${day} ${clock}`;
  }
  const day = d.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
  return `${day} ${clock}`;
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

function groupByProject(
  configs: AgentConfiguration[],
  lastUpdatedById?: ReadonlyMap<string, string>,
): ProjectGroup[] {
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
    const sorted = recentFirst(items, lastUpdatedById);
    const latestAt = Date.parse(activityAt(sorted[0], lastUpdatedById) || "") || 0;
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
  defaultProvider,
  settingsOpen,
  usageOpen = false,
  workingChatId = null,
  unreadChatIds,
  lastUpdatedById,
  collapsed = false,
  onToggleCollapsed,
  onSelect,
  onCreated,
  onDeleted,
  onOpenSettings,
  onOpenUsage,
  onNeedHarness,
  onJumpToMessage,
  onHome,
}: Props) {
  const unread = unreadChatIds ?? EMPTY_UNREAD;
  const [identity, setIdentity] = useState<HostIdentity | null>(null);
  const [budgets, setBudgets] = useState<HarnessBudgetRow[]>([]);
  const [searchOpen, setSearchOpen] = useState(false);
  const [recentlyOpenedIds, setRecentlyOpenedIds] = useState<string[]>(() =>
    loadRecentlyOpened(),
  );
  const [collapsedProjects, setCollapsedProjects] = useState<Set<string>>(() =>
    loadCollapsedProjects(),
  );
  const [hiddenPaths, setHiddenPaths] = useState<string[]>(() =>
    loadHiddenProjects(),
  );
  const [showHidden, setShowHidden] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  useEffect(() => {
    void api.hostIdentity().then(setIdentity).catch(() => setIdentity(null));
  }, []);

  useEffect(() => {
    void api
      .usageSummary()
      .then((s) => setBudgets(s.rows))
      .catch(() => setBudgets([]));
  }, [configs]);

  // Keep in sync when another surface (composer folder pick) mutates storage.
  useEffect(() => {
    function syncHidden() {
      setHiddenPaths(loadHiddenProjects());
    }
    window.addEventListener(HIDDEN_PROJECTS_EVENT, syncHidden);
    return () => window.removeEventListener(HIDDEN_PROJECTS_EVENT, syncHidden);
  }, []);

  const selectChat = useCallback(
    (id: string) => {
      const config = configs.find((c) => c.id === id);
      const path = (config?.workspacePath || "").trim();
      if (path) {
        unhideProjectIfNeeded(path);
      }
      setRecentlyOpenedIds(rememberOpened(id));
      onSelect(id);
    },
    [configs, onSelect],
  );

  // Opening a chat (URL, search jump, etc.) auto-unhides its project folder.
  // Depend on the selected chat's workspace path — not on hiddenPaths — or
  // Hide would immediately reverse while that project's chat is still open.
  const selectedWorkspacePath = useMemo(() => {
    if (!selectedId) return "";
    const config = configs.find((c) => c.id === selectedId);
    return (config?.workspacePath || "").trim();
  }, [selectedId, configs]);

  useEffect(() => {
    if (!selectedId || !selectedWorkspacePath) return;
    // Read storage directly — do not subscribe to hiddenPaths here.
    if (!isProjectHidden(selectedWorkspacePath)) return;
    unhideProjectIfNeeded(selectedWorkspacePath);
  }, [selectedId, selectedWorkspacePath]);

  const createNew = useCallback(async () => {
    if (!defaultProvider) {
      onNeedHarness?.();
      return;
    }
    // Backend reuses an empty draft, or opens a fresh thread when needed.
    const config = await api.createConfiguration(defaultProvider);
    onCreated(config);
    selectChat(config.id);
  }, [defaultProvider, onCreated, onNeedHarness, selectChat]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const key = e.key.toLowerCase();
      const mod = e.metaKey || e.ctrlKey;
      if (!mod || e.altKey || e.shiftKey) return;
      // Cmd/Ctrl+K — Search.
      if (key === "k") {
        e.preventDefault();
        setSearchOpen(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  async function deleteChat(id: string, name: string) {
    if (!confirm(`Delete “${name}”?`)) return;
    setDeletingId(id);
    try {
      await api.deleteSession(id);
      setRecentlyOpenedIds(forgetOpened(id));
      onDeleted(id);
    } finally {
      setDeletingId(null);
    }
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

  function hideProjectGroup(path: string) {
    hideProject(path);
  }

  function unhideProjectGroup(path: string) {
    unhideProject(path);
  }

  function handleSearchSelect(selection: SearchSelect) {
    if (selection.kind === "chat") {
      selectChat(selection.configurationId);
      return;
    }
    selectChat(selection.configurationId);
    onJumpToMessage?.(selection.configurationId, selection.messageId);
  }

  // Recent = chats without a project folder (Projects section owns the rest).
  const history = useMemo(
    () =>
      recentFirst(
        configs.filter((c) => !(c.workspacePath || "").trim()),
        lastUpdatedById,
      ),
    [configs, lastUpdatedById],
  );
  const projectGroups = useMemo(
    () => groupByProject(configs, lastUpdatedById),
    [configs, lastUpdatedById],
  );
  const hiddenSet = useMemo(() => new Set(hiddenPaths), [hiddenPaths]);
  const visibleProjectGroups = useMemo(
    () => projectGroups.filter((g) => !hiddenSet.has(g.path)),
    [projectGroups, hiddenSet],
  );
  const hiddenProjectGroups = useMemo(
    () => projectGroups.filter((g) => hiddenSet.has(g.path)),
    [projectGroups, hiddenSet],
  );
  // Drop stale hidden paths that no longer have chats (keep storage tidy).
  const hiddenCount = hiddenProjectGroups.length;
  const showProjectsSection =
    visibleProjectGroups.length > 0 || hiddenCount > 0;

  useEffect(() => {
    if (hiddenCount === 0 && showHidden) setShowHidden(false);
  }, [hiddenCount, showHidden]);
  // API already returns only configured/enabled harnesses.
  const visibleBudgets = budgets.filter((row) => row.present);

  const isMac =
    typeof navigator !== "undefined" && /Mac/i.test(navigator.platform);
  const searchShortcut = isMac ? "⌘K" : "Ctrl+K";

  if (collapsed) {
    return (
      <aside className="sidebar sidebar-collapsed-rail" aria-label="Navigation">
        <button
          type="button"
          className="sidebar-rail-btn"
          aria-label="Home"
          title="Home"
          onClick={onHome}
        >
          <LogoMark size={18} className="sidebar-brand-mark" />
        </button>
        {onToggleCollapsed ? (
          <button
            type="button"
            className="sidebar-rail-btn"
            aria-label="Show navigation"
            title="Show navigation"
            onClick={onToggleCollapsed}
          >
            <svg
              width="16"
              height="16"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden
            >
              <path d="M9 6l6 6-6 6" />
            </svg>
          </button>
        ) : null}
        <button
          type="button"
          className="sidebar-rail-btn"
          aria-label="New chat"
          title="New chat"
          onClick={() => void createNew()}
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            aria-hidden
          >
            <path d="M12 5v14M5 12h14" />
          </svg>
        </button>
        <button
          type="button"
          className="sidebar-rail-btn"
          aria-label={`Search (${searchShortcut})`}
          title={`Search (${searchShortcut})`}
          aria-haspopup="dialog"
          aria-expanded={searchOpen}
          onClick={() => setSearchOpen(true)}
        >
          <svg
            width="16"
            height="16"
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
        </button>
        <div className="sidebar-rail-spacer" />
        <button
          type="button"
          className={`sidebar-rail-btn ${usageOpen ? "active" : ""}`}
          aria-label="Usage"
          title="Usage"
          onClick={() => onOpenUsage?.()}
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
            <path d="M4 19V5" />
            <path d="M4 19h16" />
            <path d="M8 16v-5" />
            <path d="M12 16V8" />
            <path d="M16 16v-3" />
          </svg>
        </button>
        <button
          type="button"
          className={`sidebar-rail-btn ${settingsOpen ? "active" : ""}`}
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

  return (
    <aside className="sidebar">
      <div className="sidebar-top">
        <h1 className="sidebar-brand">
          <button
            type="button"
            className="sidebar-brand-btn"
            aria-label="Home"
            title="Home"
            onClick={onHome}
          >
            <LogoMark size={18} className="sidebar-brand-mark" />
            <span>Agent Cowork</span>
          </button>
        </h1>
        {onToggleCollapsed ? (
          <button
            type="button"
            className="sidebar-collapse-btn"
            aria-label="Hide navigation"
            title="Hide navigation"
            onClick={onToggleCollapsed}
          >
            <svg
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden
            >
              <path d="M15 6 9 12l6 6" />
            </svg>
          </button>
        ) : null}
      </div>

      <div className="sidebar-actions">
        <button
          type="button"
          className="btn primary new-chat-btn"
          title="New chat"
          aria-label="New chat"
          onClick={() => void createNew()}
        >
          <span>New</span>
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
          <kbd>{searchShortcut}</kbd>
        </button>
      </div>

      <div className="session-list">
        {showProjectsSection ? (
          <div className="project-sections project-sections-first">
            <div className="session-section-heading">
              <h2 className="session-section-label">Projects</h2>
              {hiddenCount > 0 ? (
                <button
                  type="button"
                  className="session-section-toggle"
                  aria-pressed={showHidden}
                  aria-controls="sidebar-projects-hidden"
                  title={
                    showHidden
                      ? "Hide the hidden-projects list"
                      : `Show ${hiddenCount} hidden project${hiddenCount === 1 ? "" : "s"}`
                  }
                  onClick={() => setShowHidden((v) => !v)}
                >
                  {showHidden
                    ? "Done"
                    : hiddenCount === 1
                      ? "1 hidden"
                      : `${hiddenCount} hidden`}
                </button>
              ) : null}
            </div>
            <div id="sidebar-projects">
              {visibleProjectGroups.length === 0 && !showHidden ? (
                <p className="empty project-empty-hidden">
                  All projects are hidden.
                </p>
              ) : null}
              {visibleProjectGroups.map((group) => {
                const collapsed = collapsedProjects.has(group.path);
                return (
                  <div key={group.path} className="project-section">
                    <div className="project-section-header">
                      <button
                        type="button"
                        className="project-section-toggle"
                        aria-expanded={!collapsed}
                        title={group.path}
                        onClick={() => toggleProject(group.path)}
                      >
                        <span
                          className={`project-caret ${collapsed ? "" : "open"}`}
                          aria-hidden
                        >
                          ▸
                        </span>
                        <span className="project-section-copy">
                          <span className="project-section-name">
                            {group.label}
                          </span>
                          <span className="project-section-path">
                            {group.displayPath}
                          </span>
                        </span>
                        <span className="project-section-count">
                          {group.configs.length}
                        </span>
                      </button>
                      <button
                        type="button"
                        className="project-section-hide"
                        aria-label={`Hide project ${group.label}`}
                        title="Hide project"
                        onClick={(e) => {
                          e.stopPropagation();
                          hideProjectGroup(group.path);
                        }}
                      >
                        Hide
                      </button>
                    </div>
                    {!collapsed
                      ? group.configs.map((c) => (
                          <SessionRow
                            key={`project-${group.path}-${c.id}`}
                            config={c}
                            active={
                              selectedId === c.id &&
                              !settingsOpen &&
                              !usageOpen
                            }
                            working={workingChatId === c.id}
                            unread={unread.has(c.id)}
                            lastUpdatedAt={activityAt(c, lastUpdatedById)}
                            deleting={deletingId === c.id}
                            onSelect={() => selectChat(c.id)}
                            onDelete={() => void deleteChat(c.id, c.name)}
                            nested
                          />
                        ))
                      : null}
                  </div>
                );
              })}
            </div>
            {showHidden && hiddenCount > 0 ? (
              <div
                id="sidebar-projects-hidden"
                className="project-hidden-list"
              >
                <h3 className="project-hidden-label">Hidden</h3>
                {hiddenProjectGroups.map((group) => (
                  <div
                    key={`hidden-${group.path}`}
                    className="project-section project-section-hidden"
                  >
                    <div className="project-section-header">
                      <div
                        className="project-section-toggle static"
                        title={group.path}
                      >
                        <span className="project-section-copy">
                          <span className="project-section-name">
                            {group.label}
                          </span>
                          <span className="project-section-path">
                            {group.displayPath}
                          </span>
                        </span>
                        <span className="project-section-count">
                          {group.configs.length}
                        </span>
                      </div>
                      <button
                        type="button"
                        className="project-section-unhide"
                        aria-label={`Show project ${group.label}`}
                        title="Show project"
                        onClick={() => unhideProjectGroup(group.path)}
                      >
                        Show
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}

        <div
          className={`recent-section${showProjectsSection ? " recent-section-after-projects" : ""}`}
        >
          <h2 className="session-section-label">Recent</h2>
          {history.length === 0 ? (
            <p className="empty">
              {configs.length === 0
                ? "No chats yet. Press New to start."
                : "No folder-free chats yet."}
            </p>
          ) : (
            history.map((c) => (
              <SessionRow
                key={`recent-${c.id}`}
                config={c}
                active={
                  selectedId === c.id && !settingsOpen && !usageOpen
                }
                working={workingChatId === c.id}
                unread={unread.has(c.id)}
                lastUpdatedAt={activityAt(c, lastUpdatedById)}
                deleting={deletingId === c.id}
                onSelect={() => selectChat(c.id)}
                onDelete={() => void deleteChat(c.id, c.name)}
              />
            ))
          )}
        </div>
      </div>

      <div className="sidebar-foot">
        {visibleBudgets.length > 0 ? (
          <div className="harness-budget-list" aria-label="Harness budget usage">
            {visibleBudgets.map((row) => (
              <button
                key={row.provider}
                type="button"
                className={`harness-budget-row ${row.present ? "" : "dim"}`}
                onClick={() => onOpenUsage?.(row.provider)}
                title={`Open ${shortLabel(row.provider)} usage`}
              >
                <span className="hb-label">
                  <HarnessLogo
                    provider={row.provider}
                    size={12}
                    className="hb-logo"
                  />
                  <span>{shortLabel(row.provider)}</span>
                </span>
                <span className="hb-track" aria-hidden>
                  <span
                    className="hb-fill"
                    style={{ width: `${row.present ? row.percentUsed : 0}%` }}
                  />
                </span>
                <span className="hb-pct">
                  {row.present ? `${row.percentUsed}%` : "—"}
                </span>
              </button>
            ))}
          </div>
        ) : null}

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
            className={`icon-btn ${usageOpen ? "active" : ""}`}
            aria-label="Usage"
            title="Usage"
            onClick={() => onOpenUsage?.()}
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
              <path d="M4 19V5" />
              <path d="M4 19h16" />
              <path d="M8 16v-5" />
              <path d="M12 16V8" />
              <path d="M16 16v-3" />
            </svg>
          </button>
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
  working = false,
  unread = false,
  lastUpdatedAt,
  deleting,
  onSelect,
  onDelete,
  nested = false,
}: {
  config: AgentConfiguration;
  active: boolean;
  working?: boolean;
  unread?: boolean;
  lastUpdatedAt?: string;
  deleting?: boolean;
  onSelect: () => void;
  onDelete: () => void;
  nested?: boolean;
}) {
  const when = lastUpdatedAt || config.updatedAt || config.createdAt;
  const dateLabel = formatChatDate(when);
  const showUnread = unread && !working;
  const statusTitle = working
    ? `${config.name} (working)`
    : showUnread
      ? `${config.name} (unread)`
      : config.name;
  return (
    <div
      className={`session-item ${nested ? "nested" : ""} ${active ? "active" : ""} ${working ? "working" : ""} ${showUnread ? "unread" : ""} ${deleting ? "deleting" : ""}`}
      aria-busy={working || undefined}
    >
      <button
        type="button"
        className="session-item-main"
        onClick={onSelect}
        title={statusTitle}
      >
        <div className="session-item-row">
          <div className="session-item-title">
            {working ? (
              <span
                className="session-working-dot"
                aria-label="Working"
                title="Working"
              />
            ) : showUnread ? (
              <span
                className="session-unread-dot"
                aria-label="Unread"
                title="Unread"
              />
            ) : null}
            <div className="name">{config.name}</div>
          </div>
          {dateLabel ? (
            <time className="date" dateTime={when}>
              {dateLabel}
            </time>
          ) : null}
        </div>
      </button>
      <button
        type="button"
        className="session-item-delete"
        aria-label={`Delete ${config.name}`}
        title="Delete"
        disabled={deleting}
        onClick={(e) => {
          e.stopPropagation();
          onDelete();
        }}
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
          <path d="M3 6h18" />
          <path d="M8 6V4h8v2" />
          <path d="M19 6l-1 14H6L5 6" />
          <path d="M10 11v6" />
          <path d="M14 11v6" />
        </svg>
      </button>
    </div>
  );
}
