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
    <aside className="sidebar">
      <div className="sidebar-top">
        <h1 className="sidebar-brand">Agent Cowork</h1>
        <p className="sidebar-note">Sessions on this machine</p>
      </div>

      <div className="sidebar-actions">
        <button className="btn ghost" onClick={() => void create("claude-code")}>
          Claude
        </button>
        <button className="btn ghost" onClick={() => void create("codex")}>
          Codex
        </button>
        <button className="btn ghost" onClick={() => void create("cursor")}>
          Cursor
        </button>
      </div>

      <div className="session-list">
        {configs.length === 0 ? (
          <p className="empty">No sessions yet. Add a provider above.</p>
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
        Double-click to edit
        {dataDir ? (
          <>
            <br />
            {dataDir}
          </>
        ) : null}
      </div>
    </aside>
  );
}
