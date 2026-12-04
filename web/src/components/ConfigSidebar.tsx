import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type {
  AgentConfiguration,
  ChatSearchHit,
  HarnessBudgetRow,
  HostIdentity,
  ProviderKind,
} from "../../../shared/types";
import { PROVIDER_LABELS } from "../../../shared/types";

interface Props {
  configs: AgentConfiguration[];
  selectedId: string | null;
  dataDir?: string;
  /** Default harness used when clicking New (from composer selector). */
  defaultProvider: ProviderKind;
  settingsOpen: boolean;
  onSelect: (id: string) => void;
  onCreated: (config: AgentConfiguration) => void;
  onEdit: (id: string) => void;
  onOpenSettings: () => void;
  onJumpToMessage?: (configurationId: string, messageId: string) => void;
}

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

export function ConfigSidebar({
  configs,
  selectedId,
  dataDir,
  defaultProvider,
  settingsOpen,
  onSelect,
  onCreated,
  onEdit,
  onOpenSettings,
  onJumpToMessage,
}: Props) {
  const [identity, setIdentity] = useState<HostIdentity | null>(null);
  const [budgets, setBudgets] = useState<HarnessBudgetRow[]>([]);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<ChatSearchHit[]>([]);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    void api.hostIdentity().then(setIdentity).catch(() => setIdentity(null));
  }, []);

  useEffect(() => {
    void api
      .usageSummary()
      .then((s) => setBudgets(s.rows))
      .catch(() => setBudgets([]));
  }, [configs]);

  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setHits([]);
      setSearching(false);
      return;
    }
    setSearching(true);
    const handle = window.setTimeout(() => {
      void api
        .searchSessions(q)
        .then((result) => setHits(result.hits))
        .catch(() => setHits([]))
        .finally(() => setSearching(false));
    }, 180);
    return () => window.clearTimeout(handle);
  }, [query]);

  async function createNew() {
    const config = await api.createConfiguration(defaultProvider);
    onCreated(config);
    onSelect(config.id);
  }

  const history = recentFirst(configs);
  const visibleBudgets = budgets.filter(
    (row) => row.provider !== "antigravity" || row.present,
  );
  const showSearch = query.trim().length > 0;

  return (
    <aside className="sidebar">
      <div className="sidebar-top">
        <h1 className="sidebar-brand">Agent Cowork</h1>
      </div>

      <div className="sidebar-actions">
        <button className="btn primary new-chat-btn" onClick={() => void createNew()}>
          New
        </button>
      </div>

      <div className="sidebar-search">
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search past messages…"
          aria-label="Search past messages"
        />
      </div>

      {showSearch ? (
        <div className="search-results" role="listbox" aria-label="Search results">
          {searching ? (
            <p className="empty">Searching…</p>
          ) : hits.length === 0 ? (
            <p className="empty">No matches.</p>
          ) : (
            hits.map((hit) => (
              <button
                key={`${hit.sessionId}-${hit.messageId}`}
                type="button"
                className="search-hit"
                role="option"
                onClick={() => {
                  onSelect(hit.configurationId);
                  onJumpToMessage?.(hit.configurationId, hit.messageId);
                }}
              >
                <div className="name">{hit.sessionTitle}</div>
                <div className="snippet">{hit.snippet}</div>
                <div className="meta">
                  {hit.role ?? "message"}
                  {hit.provider
                    ? ` · ${PROVIDER_LABELS[hit.provider as ProviderKind] ?? hit.provider}`
                    : ""}
                </div>
              </button>
            ))
          )}
        </div>
      ) : (
        <div className="session-list">
          <h2 className="session-section-label">Recent</h2>
          {history.length === 0 ? (
            <p className="empty">No chats yet. Press New to start.</p>
          ) : (
            history.map((c) => {
              const when = c.updatedAt || c.createdAt;
              const dateLabel = formatChatDate(when);
              return (
                <button
                  key={c.id}
                  className={`session-item ${selectedId === c.id && !settingsOpen ? "active" : ""}`}
                  onClick={() => onSelect(c.id)}
                  onDoubleClick={() => onEdit(c.id)}
                >
                  <div className="session-item-row">
                    <div className="name">{c.name}</div>
                    {dateLabel ? (
                      <time className="date" dateTime={when}>
                        {dateLabel}
                      </time>
                    ) : null}
                  </div>
                  <div className="meta">{PROVIDER_LABELS[c.provider]}</div>
                </button>
              );
            })
          )}
        </div>
      )}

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
    </aside>
  );
}
