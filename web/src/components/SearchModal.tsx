import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { createPortal } from "react-dom";
import { api } from "../lib/api";
import { formatWorkspacePath } from "../lib/workspace";
import type {
  AgentConfiguration,
  ChatSearchHit,
  ProviderKind,
} from "../../../shared/types";
import { PROVIDER_LABELS } from "../../../shared/types";
import { MarkdownMessage } from "./MarkdownMessage";

export type SearchSelect =
  | { kind: "chat"; configurationId: string }
  | { kind: "message"; configurationId: string; messageId: string };

interface Props {
  open: boolean;
  configs: AgentConfiguration[];
  recentlyOpenedIds: string[];
  onClose: () => void;
  onSelect: (selection: SearchSelect) => void;
}

type Row =
  | { key: string; kind: "chat"; config: AgentConfiguration }
  | { key: string; kind: "hit"; hit: ChatSearchHit };

function recentFirst(configs: AgentConfiguration[]): AgentConfiguration[] {
  return [...configs].sort((a, b) => {
    const ta = Date.parse(a.updatedAt || a.createdAt || "") || 0;
    const tb = Date.parse(b.updatedAt || b.createdAt || "") || 0;
    return tb - ta;
  });
}

export function SearchModal({
  open,
  configs,
  recentlyOpenedIds,
  onClose,
  onSelect,
}: Props) {
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<ChatSearchHit[]>([]);
  const [searching, setSearching] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const byId = useMemo(() => {
    const map = new Map<string, AgentConfiguration>();
    for (const c of configs) map.set(c.id, c);
    return map;
  }, [configs]);

  const recentChats = useMemo(() => recentFirst(configs).slice(0, 8), [configs]);
  const recentlyOpened = useMemo(() => {
    const list: AgentConfiguration[] = [];
    for (const id of recentlyOpenedIds) {
      const c = byId.get(id);
      if (c) list.push(c);
      if (list.length >= 6) break;
    }
    return list;
  }, [recentlyOpenedIds, byId]);

  const browsing = query.trim().length === 0;

  const rows: Row[] = useMemo(() => {
    if (!browsing) {
      return hits.map((hit) => ({
        key: `${hit.sessionId}-${hit.messageId}`,
        kind: "hit" as const,
        hit,
      }));
    }
    const out: Row[] = [];
    for (const c of recentlyOpened) {
      out.push({ key: `opened-${c.id}`, kind: "chat", config: c });
    }
    for (const c of recentChats) {
      out.push({ key: `recent-${c.id}`, kind: "chat", config: c });
    }
    return out;
  }, [browsing, hits, recentlyOpened, recentChats]);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setHits([]);
    setSearching(false);
    setActiveIndex(0);
    const t = window.setTimeout(() => inputRef.current?.focus(), 20);
    return () => window.clearTimeout(t);
  }, [open]);

  useEffect(() => {
    if (!open) return;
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
  }, [query, open]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query, hits.length, browsing]);

  useEffect(() => {
    if (!open) return;
    function onKey(e: globalThis.KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  function activate(row: Row) {
    if (row.kind === "chat") {
      onSelect({ kind: "chat", configurationId: row.config.id });
    } else {
      onSelect({
        kind: "message",
        configurationId: row.hit.configurationId,
        messageId: row.hit.messageId,
      });
    }
    onClose();
  }

  function onInputKeyDown(e: KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((i) => Math.min(i + 1, Math.max(rows.length - 1, 0)));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((i) => Math.max(i - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      const row = rows[activeIndex];
      if (row) activate(row);
    }
  }

  if (!open) return null;

  let browseCursor = 0;

  return createPortal(
    <div
      className="search-modal-backdrop"
      role="presentation"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="search-modal"
        role="dialog"
        aria-modal="true"
        aria-label="Search"
      >
        <div className="search-modal-input-row">
          <svg
            className="search-modal-icon"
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
          <input
            ref={inputRef}
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onInputKeyDown}
            placeholder="Search…"
            aria-label="Search"
            autoComplete="off"
            spellCheck={false}
          />
          <kbd className="search-modal-esc">esc</kbd>
        </div>

        <div className="search-modal-body" role="listbox">
          {browsing ? (
            <>
              {recentlyOpened.length > 0 ? (
                <section className="search-modal-section">
                  <h3 className="search-modal-section-label">Recently opened</h3>
                  {recentlyOpened.map((c) => {
                    const index = browseCursor++;
                    return (
                      <ChatRow
                        key={`opened-${c.id}`}
                        config={c}
                        active={index === activeIndex}
                        onHover={() => setActiveIndex(index)}
                        onActivate={() =>
                          activate({
                            key: `opened-${c.id}`,
                            kind: "chat",
                            config: c,
                          })
                        }
                      />
                    );
                  })}
                </section>
              ) : null}

              <section className="search-modal-section">
                <h3 className="search-modal-section-label">Recent chats</h3>
                {recentChats.length === 0 ? (
                  <p className="search-modal-empty">No chats yet.</p>
                ) : (
                  recentChats.map((c) => {
                    const index = browseCursor++;
                    return (
                      <ChatRow
                        key={`recent-${c.id}`}
                        config={c}
                        active={index === activeIndex}
                        onHover={() => setActiveIndex(index)}
                        onActivate={() =>
                          activate({
                            key: `recent-${c.id}`,
                            kind: "chat",
                            config: c,
                          })
                        }
                      />
                    );
                  })
                )}
              </section>
            </>
          ) : searching ? (
            <p className="search-modal-empty">Searching…</p>
          ) : hits.length === 0 ? (
            <p className="search-modal-empty">No matches.</p>
          ) : (
            <section className="search-modal-section">
              <h3 className="search-modal-section-label">Messages</h3>
              {hits.map((hit, index) => (
                <button
                  key={`${hit.sessionId}-${hit.messageId}`}
                  type="button"
                  role="option"
                  aria-selected={index === activeIndex}
                  className={`search-modal-row ${index === activeIndex ? "active" : ""}`}
                  onMouseEnter={() => setActiveIndex(index)}
                  onClick={() =>
                    activate({
                      key: `${hit.sessionId}-${hit.messageId}`,
                      kind: "hit",
                      hit,
                    })
                  }
                >
                  <div className="search-modal-row-title">{hit.sessionTitle}</div>
                  <MarkdownMessage
                    content={hit.snippet}
                    className="search-modal-row-snippet"
                  />
                  <div className="search-modal-row-meta">
                    {hit.role ?? "message"}
                    {hit.provider
                      ? ` · ${PROVIDER_LABELS[hit.provider as ProviderKind] ?? hit.provider}`
                      : ""}
                    {hit.workspacePath
                      ? ` · ${formatWorkspacePath(hit.workspacePath)}`
                      : ""}
                  </div>
                </button>
              ))}
            </section>
          )}
        </div>
      </div>
    </div>,
    document.body,
  );
}

function ChatRow({
  config,
  active,
  onHover,
  onActivate,
}: {
  config: AgentConfiguration;
  active: boolean;
  onHover: () => void;
  onActivate: () => void;
}) {
  const path = formatWorkspacePath(config.workspacePath);
  return (
    <button
      type="button"
      role="option"
      aria-selected={active}
      className={`search-modal-row ${active ? "active" : ""}`}
      onMouseEnter={onHover}
      onClick={onActivate}
    >
      <div className="search-modal-row-title">{config.name}</div>
      <div className="search-modal-row-meta">
        {PROVIDER_LABELS[config.provider]}
        {path ? ` · ${path}` : ""}
      </div>
    </button>
  );
}
