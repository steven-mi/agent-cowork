import { api } from "../lib/api";
import type { AgentConfiguration, ProviderKind } from "../../../shared/types";
import { PROVIDER_LABELS } from "../../../shared/types";

interface Props {
  configs: AgentConfiguration[];
  selectedId: string | null;
  dataDir?: string;
  onSelect: (id: string) => void;
  onCreated: (config: AgentConfiguration) => void;
  onEdit: (id: string) => void;
}

export function ConfigSidebar({
  configs,
  selectedId,
  dataDir,
  onSelect,
  onCreated,
  onEdit,
}: Props) {
  async function create(provider: ProviderKind) {
    const config = await api.createConfiguration(provider);
    onCreated(config);
    onSelect(config.id);
    onEdit(config.id);
  }

  return (
    <aside className="panel">
      <div className="panel-header">
        <div className="brand">Agent Cowork</div>
        <h1>Configurations</h1>
        <p>Local CLI · Claude Code · Codex · Cursor</p>
      </div>
      <div className="panel-body">
        <div className="bridge-card">
          <div className="label">Local CLI</div>
          <span className="badge ok">serving UI + APIs</span>
          {dataDir ? (
            <p className="hint paths" style={{ marginTop: 8 }}>
              {dataDir}
            </p>
          ) : null}
        </div>

        <div className="toolbar">
          <button className="btn" onClick={() => void create("claude-code")}>
            + Claude
          </button>
          <button className="btn" onClick={() => void create("codex")}>
            + Codex
          </button>
          <button className="btn" onClick={() => void create("cursor")}>
            + Cursor
          </button>
        </div>

        {configs.length === 0 ? (
          <p className="empty">No configurations yet. Create one above.</p>
        ) : (
          <div className="config-list">
            {configs.map((c) => (
              <button
                key={c.id}
                className={`config-item ${selectedId === c.id ? "active" : ""}`}
                onClick={() => onSelect(c.id)}
                onDoubleClick={() => onEdit(c.id)}
              >
                <div className="name">{c.name}</div>
                <div className="meta">
                  {PROVIDER_LABELS[c.provider]} · {c.executionBackend}
                  {c.importedFrom ? " · imported" : ""}
                </div>
              </button>
            ))}
          </div>
        )}

        <p className="muted" style={{ marginTop: 16 }}>
          Double-click to edit. State lives on disk via the CLI.
        </p>
      </div>
    </aside>
  );
}
