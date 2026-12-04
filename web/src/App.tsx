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

export default function App() {
  const [state, setState] = useState<AppState | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [dataDir, setDataDir] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [usage, setUsage] = useState<UsageSnapshot | null>(null);
  const [harness, setHarness] = useState<ProviderKind>("claude-code");
  const [view, setView] = useState<"chat" | "settings">("chat");
  const [identity, setIdentity] = useState<HostIdentity | null>(null);
  const [focusMessageId, setFocusMessageId] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const [next, dir] = await Promise.all([api.getState(), api.dataDir()]);
    setState(next);
    setDataDir(dir.path);
    setSelectedId((prev) => {
      if (prev && next.configurations.some((c) => c.id === prev)) return prev;
      return next.configurations[0]?.id ?? null;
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

  const editing = useMemo(
    () => state?.configurations.find((c) => c.id === editingId) ?? null,
    [state, editingId],
  );

  useEffect(() => {
    if (selected) setHarness(selected.provider);
  }, [selected]);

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
        configs={state.configurations}
        selectedId={selectedId}
        dataDir={dataDir}
        activeWorkspacePath={state.meta.activeWorkspacePath}
        defaultProvider={harness === "antigravity" ? "claude-code" : harness}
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
        onEdit={(id) => {
          setView("chat");
          setEditingId(id);
        }}
        onOpenSettings={() => {
          setEditingId(null);
          setView("settings");
        }}
        onJumpToMessage={(configurationId, messageId) => {
          setView("chat");
          setSelectedId(configurationId);
          setFocusMessageId(messageId);
        }}
        onWorkspaceChange={() => {
          void refresh();
        }}
      />
      <div className="main-column">
        {view === "settings" ? (
          <SettingsPage
            configs={state.configurations}
            dataDir={dataDir}
            identity={identity}
            onEditConfig={(id) => {
              setView("chat");
              setEditingId(id);
              setSelectedId(id);
            }}
            onClose={() => setView("chat")}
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
              harness={harness}
              activeWorkspacePath={state.meta.activeWorkspacePath}
              onHarnessChange={setHarness}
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
