import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BudgetPanel } from "./components/BudgetPanel";
import { ChatShell } from "./components/ChatShell";
import { ConfigSidebar } from "./components/ConfigSidebar";
import { FirstRun } from "./components/FirstRun";
import { LogoMark } from "./components/LogoMark";
import { SettingsPage } from "./components/SettingsPage";
import { UsagePage } from "./components/UsagePage";
import { api } from "./lib/api";
import {
  useAppRoute,
  useSettingsReturnPath,
  navigate as navigateTo,
} from "./lib/navigation";
import {
  DEFAULT_PATH,
  chatPath,
  parsePath,
  pathFor,
  settingsPath,
  usagePath,
} from "./lib/routes";
import {
  forgetUnreadChat,
  loadUnreadChats,
  markChatRead,
  markChatUnread,
} from "./lib/unreadChats";
import type {
  AgentConfiguration,
  AppState,
  HostIdentity,
  ProviderKind,
  UsageSnapshot,
} from "../../shared/types";
import { enabledProvidersFromConfigs } from "../../shared/types";

export default function App() {
  const { pathname, route } = useAppRoute();
  const { rememberReturnPath, consumeReturnPath } = useSettingsReturnPath();

  const [state, setState] = useState<AppState | null>(null);
  const [listedIds, setListedIds] = useState<Set<string>>(() => new Set());
  const [editingId, setEditingId] = useState<string | null>(null);
  const [dataDir, setDataDir] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [usage, setUsage] = useState<UsageSnapshot | null>(null);
  const [usageRefreshKey, setUsageRefreshKey] = useState(0);
  const [harness, setHarness] = useState<ProviderKind>("claude-code");
  const [identity, setIdentity] = useState<HostIdentity | null>(null);
  const [focusMessageId, setFocusMessageId] = useState<string | null>(null);
  /** Chat with an in-flight / streaming turn — drives sidebar progress dot. */
  const [workingChatId, setWorkingChatId] = useState<string | null>(null);
  /** Finished turns not yet opened — static unread dots in the sidebar. */
  const [unreadChatIds, setUnreadChatIds] = useState<Set<string>>(() =>
    loadUnreadChats(),
  );
  /** Session last-activity times for sidebar dates / sort. */
  const [lastUpdatedById, setLastUpdatedById] = useState<Map<string, string>>(
    () => new Map(),
  );
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try {
      return localStorage.getItem("uad.sidebarCollapsed") === "1";
    } catch {
      return false;
    }
  });

  const toggleSidebarCollapsed = useCallback(() => {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem("uad.sidebarCollapsed", next ? "1" : "0");
      } catch {
        /* ignore */
      }
      return next;
    });
  }, []);

  const view = route.name;
  const selectedId =
    route.name === "chat" ? route.configurationId : null;
  const selectedIdRef = useRef(selectedId);
  selectedIdRef.current = selectedId;
  const settingsProvider =
    route.name === "settings" ? route.provider : null;
  const usageProvider =
    route.name === "usage" ? route.provider : null;

  const refresh = useCallback(async () => {
    const [next, dir, sessions] = await Promise.all([
      api.getState(),
      api.dataDir(),
      api.listSessions({ includeEmpty: false }),
    ]);
    setState(next);
    setDataDir(dir.path);
    const withMessages = new Set(sessions.map((s) => s.configurationId));
    setListedIds(withMessages);
    const updated = new Map<string, string>();
    for (const s of sessions) {
      if (s.updatedAt) updated.set(s.configurationId, s.updatedAt);
    }
    setLastUpdatedById(updated);
  }, []);

  useEffect(() => {
    void refresh().catch((err) =>
      setError(err instanceof Error ? err.message : String(err)),
    );
  }, [refresh]);

  useEffect(() => {
    void api.hostIdentity().then(setIdentity).catch(() => setIdentity(null));
  }, []);

  // Canonicalize `/`, unknown paths, legacy `/settings/usage`, and invalid segments.
  useEffect(() => {
    const path = window.location.pathname.replace(/\/+$/, "") || "/";
    const canonical = pathFor(parsePath(path));
    if (path === "/" || path !== canonical) {
      navigateTo(canonical === "/chat" && path === "/" ? DEFAULT_PATH : canonical, {
        replace: true,
      });
    }
  }, [pathname]);

  // When landing on `/chat` with no id, keep selection empty (empty state).
  // Stale `/chat/:id` that no longer exists → fall back to `/chat`.
  useEffect(() => {
    if (!state || route.name !== "chat" || !route.configurationId) return;
    const exists = state.configurations.some((c) => c.id === route.configurationId);
    if (!exists) {
      navigateTo(DEFAULT_PATH, { replace: true });
    }
  }, [state, route]);

  const openSettings = useCallback(() => {
    rememberReturnPath(pathname);
    setEditingId(null);
    navigateTo(settingsPath());
  }, [pathname, rememberReturnPath]);

  const openUsage = useCallback(
    (provider?: ProviderKind | null) => {
      rememberReturnPath(pathname);
      setEditingId(null);
      navigateTo(usagePath(provider ?? null));
    },
    [pathname, rememberReturnPath],
  );

  const leaveSettings = useCallback(() => {
    setEditingId(null);
    navigateTo(consumeReturnPath());
  }, [consumeReturnPath]);

  const leaveUsage = useCallback(() => {
    setEditingId(null);
    navigateTo(consumeReturnPath());
  }, [consumeReturnPath]);

  const goChat = useCallback((configurationId?: string | null) => {
    setEditingId(null);
    navigateTo(chatPath(configurationId));
  }, []);

  const selected = useMemo(
    () => state?.configurations.find((c) => c.id === selectedId) ?? null,
    [state, selectedId],
  );

  // Sidebar hides empty drafts (includeEmpty: false) so Recent stays tidy —
  // but the active new chat must still appear under Recent / Projects.
  const listedConfigs = useMemo(
    () =>
      (state?.configurations ?? []).filter(
        (c) => listedIds.has(c.id) || c.id === selectedId,
      ),
    [state, listedIds, selectedId],
  );

  const editing = useMemo(
    () => state?.configurations.find((c) => c.id === editingId) ?? null,
    [state, editingId],
  );

  const enabledProviders = useMemo(
    () => enabledProvidersFromConfigs(state?.configurations ?? []),
    [state],
  );

  const defaultProvider = useMemo<ProviderKind | null>(() => {
    if (enabledProviders.length === 0) return null;
    if (enabledProviders.includes(harness)) return harness;
    return enabledProviders[0] ?? null;
  }, [enabledProviders, harness]);

  // Only when opening a different chat — do not reset the chip after a
  // mid-thread harness switch (session.provider may differ from home profile).
  useEffect(() => {
    if (selected && selected.enabled !== false) {
      setHarness(selected.provider);
    }
  }, [selected?.id]);

  useEffect(() => {
    if (enabledProviders.length === 0) return;
    if (!enabledProviders.includes(harness)) {
      setHarness(enabledProviders[0]);
    }
  }, [enabledProviders, harness]);

  useEffect(() => {
    if (!focusMessageId) return;
    const t = window.setTimeout(() => setFocusMessageId(null), 3500);
    return () => window.clearTimeout(t);
  }, [focusMessageId]);

  const handleWorkingChange = useCallback(
    (configurationId: string, working: boolean) => {
      setWorkingChatId((prev) => {
        if (working) return configurationId;
        return prev === configurationId ? null : prev;
      });
      if (!working && selectedIdRef.current !== configurationId) {
        // Finished while another chat (or no chat) is open — keep unread.
        setUnreadChatIds(markChatUnread(configurationId));
      }
    },
    [],
  );

  // Opening a chat clears its unread marker.
  useEffect(() => {
    if (!selectedId) return;
    setUnreadChatIds((prev) => {
      if (!prev.has(selectedId)) return prev;
      return markChatRead(selectedId);
    });
  }, [selectedId]);

  // Clear sheet editor when leaving chat routes.
  useEffect(() => {
    if (view !== "chat") setEditingId(null);
  }, [view]);

  if (error) {
    return (
      <div className="first-run">
        <div className="first-run-inner">
          <h1 className="brand-mark">
            <LogoMark size={32} className="brand-mark-icon" />
            <span>Agent Cowork</span>
          </h1>
          <p className="lede">Can’t reach the local CLI API.</p>
          <p className="muted">{error}</p>
          <p className="muted">Start with `uad serve`, then reload.</p>
        </div>
      </div>
    );
  }

  if (!state) {
    return (
      <div className="first-run">
        <div className="first-run-inner">
          <h1 className="brand-mark">
            <LogoMark size={32} className="brand-mark-icon" />
            <span>Agent Cowork</span>
          </h1>
          <p className="lede">Starting…</p>
        </div>
      </div>
    );
  }

  if (!state.meta.firstRunCompleted) {
    return <FirstRun onDone={() => void refresh()} />;
  }

  return (
    <div
      className={`app-shell${sidebarCollapsed ? " sidebar-collapsed" : ""}`}
    >
      <ConfigSidebar
        configs={listedConfigs}
        selectedId={selectedId}
        dataDir={dataDir}
        defaultProvider={defaultProvider}
        settingsOpen={view === "settings"}
        usageOpen={view === "usage"}
        collapsed={sidebarCollapsed}
        onToggleCollapsed={toggleSidebarCollapsed}
        workingChatId={workingChatId}
        unreadChatIds={unreadChatIds}
        lastUpdatedById={lastUpdatedById}
        onSelect={(id) => {
          goChat(id);
        }}
        onCreated={(config: AgentConfiguration) => {
          void refresh().then(() => {
            goChat(config.id);
          });
        }}
        onDeleted={(id) => {
          setEditingId((prev) => (prev === id ? null : prev));
          setWorkingChatId((prev) => (prev === id ? null : prev));
          setUnreadChatIds(forgetUnreadChat(id));
          void refresh().then(() => {
            if (selectedId === id) goChat(null);
          });
        }}
        onOpenSettings={openSettings}
        onOpenUsage={openUsage}
        onNeedHarness={() => {
          setEditingId(null);
          goChat(null);
        }}
        onJumpToMessage={(configurationId, messageId) => {
          goChat(configurationId);
          setFocusMessageId(messageId);
        }}
        onHome={() => {
          goChat(null);
        }}
      />
      <div className="main-column">
        {view === "usage" ? (
          <UsagePage
            provider={usageProvider}
            onOpenProvider={(provider) => {
              navigateTo(usagePath(provider));
            }}
            onBack={() => {
              if (usageProvider) {
                navigateTo(usagePath());
              } else {
                leaveUsage();
              }
            }}
            onOpenSettings={openSettings}
            onEditHarness={(provider) => {
              navigateTo(settingsPath(provider));
            }}
          />
        ) : view === "settings" ? (
          <SettingsPage
            configs={state.configurations}
            dataDir={dataDir}
            identity={identity}
            activeProvider={settingsProvider}
            editingConfig={editing}
            onOpenProvider={(provider) => {
              navigateTo(settingsPath(provider));
            }}
            onCloseProvider={() => {
              setEditingId(null);
              navigateTo(settingsPath());
            }}
            onEditConfig={(id) => {
              // Stay in Settings — never navigate to chat for harness setup.
              setEditingId(id);
            }}
            onDeleted={(id) => {
              setEditingId((prev) => (prev === id ? null : prev));
              void refresh().then(() => {
                navigateTo(settingsPath());
              });
            }}
            onStateRefresh={() => void refresh()}
            onClose={leaveSettings}
          />
        ) : (
          <>
            <ChatShell
              config={selected}
              usage={usage}
              harness={defaultProvider}
              enabledProviders={enabledProviders}
              activeWorkspacePath={state.meta.activeWorkspacePath}
              harnessModels={state.meta.harnessModels}
              harnessModes={state.meta.harnessModes}
              onHarnessChange={setHarness}
              onOpenSettings={openSettings}
              onOpenUsage={(provider) => openUsage(provider)}
              onSessionUpdated={() => {
                setUsageRefreshKey((n) => n + 1);
                void refresh();
              }}
              onWorkspaceChange={() => void refresh()}
              onWorkingChange={(configurationId, working) => {
                handleWorkingChange(configurationId, working);
                // Refresh session usage when a turn finishes.
                if (!working) setUsageRefreshKey((n) => n + 1);
              }}
              onChatCreated={(created) => {
                // Select immediately so the composer stays bound while refresh
                // catches up — create-on-send already has the id in flight.
                setState((prev) => {
                  if (!prev) return prev;
                  const exists = prev.configurations.some(
                    (c) => c.id === created.id,
                  );
                  if (exists) return prev;
                  return {
                    ...prev,
                    configurations: [...prev.configurations, created],
                  };
                });
                goChat(created.id);
                void refresh();
              }}
              focusMessageId={focusMessageId}
            />
            <BudgetPanel
              config={selected}
              refreshKey={usageRefreshKey}
              onUsage={setUsage}
            />
          </>
        )}
      </div>
    </div>
  );
}
