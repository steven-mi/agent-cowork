import { useCallback, useEffect, useMemo, useState } from "react";
import { BudgetPanel } from "./components/BudgetPanel";
import { ChatShell } from "./components/ChatShell";
import { ConfigEditor } from "./components/ConfigEditor";
import { ConfigSidebar } from "./components/ConfigSidebar";
import { FirstRun } from "./components/FirstRun";
import { api } from "./lib/api";
import type {
  AgentConfiguration,
  AppState,
  UsageSnapshot,
} from "../../shared/types";

export default function App() {
  const [state, setState] = useState<AppState | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [dataDir, setDataDir] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [usage, setUsage] = useState<UsageSnapshot | null>(null);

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

  const selected = useMemo(
    () => state?.configurations.find((c) => c.id === selectedId) ?? null,
    [state, selectedId],
  );

  const editing = useMemo(
    () => state?.configurations.find((c) => c.id === editingId) ?? null,
    [state, editingId],
  );

  if (error) {
    return (
      <div className="first-run">
        <div className="first-run-inner">
          <h1 className="brand-mark">Agent Cowork</h1>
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
          <h1 className="brand-mark">Agent Cowork</h1>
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
        onSelect={setSelectedId}
        onCreated={(config: AgentConfiguration) => {
          void refresh().then(() => setSelectedId(config.id));
        }}
        onEdit={setEditingId}
      />
      <div className="main-column">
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
        <ChatShell config={selected} usage={usage} />
        <BudgetPanel config={selected} onUsage={setUsage} />
      </div>
    </div>
  );
}
