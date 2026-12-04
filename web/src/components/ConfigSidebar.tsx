import { useState } from "react";
import { api } from "../lib/api";
import type { AgentConfiguration, ProviderKind } from "../../../shared/types";
import { PROVIDER_LABELS, PROVIDER_ORDER } from "../../../shared/types";

interface Props {
  configs: AgentConfiguration[];
  selectedId: string | null;
  dataDir?: string;
  onSelect: (id: string) => void;
  onCreated: (config: AgentConfiguration) => void;
  onEdit: (id: string) => void;
}

const HARNESS_SHORT: Record<ProviderKind, string> = {
  "claude-code": "Claude",
  codex: "Codex",
  cursor: "Cursor",
  antigravity: "Antigravity",
};

export function ConfigSidebar({
  configs,
  selectedId,
  dataDir,
  onSelect,
  onCreated,
  onEdit,
}: Props) {
  const [harness, setHarness] = useState<ProviderKind>("claude-code");
  const [busy, setBusy] = useState(false);

  async function createNew() {
    if (busy) return;
    setBusy(true);
    try {
      const config = await api.createConfiguration(harness);
      onCreated(config);
      onSelect(config.id);
      onEdit(config.id);
    } finally {
      setBusy(false);
    }
  }

  return (
    <aside className="sidebar">
      <div className="sidebar-top">
        <h1 className="sidebar-brand">Agent Cowork</h1>
        <p className="sidebar-note">New session + recent history</p>
        <button
          className="btn primary new-session"
          disabled={busy}
          onClick={() => void createNew()}
        >
          New · {PROVIDER_LABELS[harness]}
        </button>
      </div>

      <div className="session-list">
        {configs.length === 0 ? (
          <p className="empty">
            No sessions yet. Pick a harness below, then New.
          </p>
        ) : (
          configs.map((c) => (
            <button
              key={c.id}
              className={`session-item ${selectedId === c.id ? "active" : ""}`}
              onClick={() => onSelect(c.id)}
              onDoubleClick={() => onEdit(c.id)}
            >
              <div className="name">{c.name}</div>
              <div className="meta">{PROVIDER_LABELS[c.provider]}</div>
            </button>
          ))
        )}
      </div>

      <div className="sidebar-foot">
        <div className="harness-picker" role="group" aria-label="Harness">
          <div className="harness-label">Harness</div>
          <div className="harness-chips">
            {PROVIDER_ORDER.map((provider) => (
              <button
                key={provider}
                type="button"
                className={`harness-chip ${harness === provider ? "active" : ""}`}
                onClick={() => setHarness(provider)}
                title={PROVIDER_LABELS[provider]}
              >
                {HARNESS_SHORT[provider]}
              </button>
            ))}
          </div>
        </div>
        <p className="sidebar-foot-note">
          Double-click a session to edit
          {dataDir ? (
            <>
              <br />
              {dataDir}
            </>
          ) : null}
        </p>
      </div>
    </aside>
  );
}
