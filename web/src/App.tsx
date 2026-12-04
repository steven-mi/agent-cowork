import { useCallback, useEffect, useMemo, useState } from "react";
import { BudgetPanel } from "./components/BudgetPanel";
import { ChatShell } from "./components/ChatShell";
import { ConfigEditor } from "./components/ConfigEditor";
import { ConfigSidebar } from "./components/ConfigSidebar";
import { FirstRun } from "./components/FirstRun";
import { LogoMark } from "./components/LogoMark";
import { SettingsPage } from "./components/SettingsPage";
import { api } from "./lib/api";
import type {
  AgentConfiguration,
  AppState,
  HostIdentity,
  ProviderKind,
  UsageSnapshot,
} from "../../shared/types";
import { enabledProvidersFromConfigs } from "../../shared/types";

export default function App() {
  const [state, setState] = useState<AppState | null>(null);
  const [listedIds, setListedIds] = useState<Set<string>>(() => new Set());
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [dataDir, setDataDir] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [usage, setUsage] = useState<UsageSnapshot | null>(null);
  const [harness, setHarness] = useState<ProviderKind>("claude-code");
  const [view, setView] = useState<"chat" | "settings">("chat");
  /** Page to restore when leaving Settings (Save / Enable / Done). */
  const [settingsReturnView, setSettingsReturnView] = useState<"chat">("chat");
  const [identity, setIdentity] = useState<HostIdentity | null>(null);
  const [focusMessageId, setFocusMessageId] = useState<string | null>(null);

  const openSettings = useCallback(() => {
    setSettingsReturnView(view === "settings" ? "chat" : view);
    setEditingId(null);
    setView("settings");
  }, [view]);

  const leaveSettings = useCallback(() => {
    setEditingId(null);
    // Restore whatever was open before Settings — do not select/open a chat.
    setView(settingsReturnView);
  }, [settingsReturnView]);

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
    setSelectedId((prev) => {
      if (prev && next.configurations.some((c) => c.id === prev)) return prev;
      const firstListed = next.configurations.find((c) => withMessages.has(c.id));
      return firstListed?.id ?? null;
    });
  }, []);

  useEffect(() => {
    void refresh().catch((err) =>
      setError(err instanceof Error ? err.message : String(err)),
    );
  }, [refresh]);

  useEffect(() => {
    void api.hostIdentity().then(setIdentity).catch(() => setIdentity(null));
  }, []);

  const selected = useMemo(
    () => state?.configurations.find((c) => c.id === selectedId) ?? null,
    [state, selectedId],
  );

  const listedConfigs = useMemo(
    () =>
      (state?.configurations ?? []).filter((c) => listedIds.has(c.id)),
    [state, listedIds],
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

  useEffect(() => {
    if (selected && selected.enabled !== false) {
      setHarness(selected.provider);
    }
  }, [selected]);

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
    <div className="app-shell">
      <ConfigSidebar
        configs={listedConfigs}
        selectedId={selectedId}
        dataDir={dataDir}
        defaultProvider={defaultProvider}
        settingsOpen={view === "settings"}
        onSelect={(id) => {
          setView("chat");
          setSelectedId(id);
        }}
        onCreated={(config: AgentConfiguration) => {
          void refresh().then(() => {
            setView("chat");
            setSelectedId(config.id);
          });
        }}
        onDeleted={(id) => {
          setEditingId((prev) => (prev === id ? null : prev));
          void refresh();
        }}
        onEdit={(id) => {
          setView("chat");
          setEditingId(id);
        }}
        onOpenSettings={openSettings}
        onNeedHarness={() => {
          setEditingId(null);
          setSelectedId(null);
          setView("chat");
        }}
        onJumpToMessage={(configurationId, messageId) => {
          setView("chat");
          setSelectedId(configurationId);
          setFocusMessageId(messageId);
        }}
      />
      <div className="main-column">
        {view === "settings" ? (
          <SettingsPage
            configs={state.configurations}
            dataDir={dataDir}
            identity={identity}
            editingConfig={editing}
            onEditConfig={(id) => {
              // Stay in Settings — never navigate to chat for harness setup.
              setEditingId(id);
            }}
            onCloseEditor={() => setEditingId(null)}
            onReturnPrevious={leaveSettings}
            onDeleted={(id) => {
              setEditingId((prev) => (prev === id ? null : prev));
              setSelectedId((prev) => (prev === id ? null : prev));
              void refresh();
            }}
            onStateRefresh={() => void refresh()}
            onClose={leaveSettings}
          />
        ) : (
          <>
            {editing ? (
              <ConfigEditor
                config={editing}
                onSaved={() => void refresh()}
                onDeleted={() => {
                  setEditingId(null);
                  void refresh();
                }}
                onClose={() => setEditingId(null)}
              />
            ) : null}
            <ChatShell
              config={selected}
              usage={usage}
              harness={defaultProvider}
              enabledProviders={enabledProviders}
              activeWorkspacePath={state.meta.activeWorkspacePath}
              harnessModels={state.meta.harnessModels}
              onHarnessChange={setHarness}
              onOpenSettings={openSettings}
              onSessionUpdated={() => void refresh()}
              onWorkspaceChange={() => void refresh()}
              focusMessageId={focusMessageId}
            />
            <BudgetPanel config={selected} onUsage={setUsage} />
          </>
        )}
      </div>
    </div>
  );
}
