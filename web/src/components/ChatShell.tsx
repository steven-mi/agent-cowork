import {
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { api } from "../lib/api";
import type {
  AgentConfiguration,
  ChatMessage,
  ChatSession,
  ProviderKind,
  UsageSnapshot,
} from "../../../shared/types";
import {
  PROVIDER_LABELS,
  normalizeHarnessModelId,
} from "../../../shared/types";
import { formatWorkspacePath } from "../lib/workspace";
import { HarnessLogo } from "./HarnessLogo";
import { ModelPicker } from "./ModelPicker";
import { WorkspaceFolderPicker } from "./WorkspaceFolderPicker";

interface Props {
  config: AgentConfiguration | null;
  usage: UsageSnapshot | null;
  /** Active harness for new chats; null when none are Active. */
  harness: ProviderKind | null;
  onHarnessChange: (provider: ProviderKind) => void;
  /** Active harnesses only — chips never list Deactivated / Not Configured. */
  enabledProviders: ProviderKind[];
  /** Active project folder used for new sessions (fallback when chat has none). */
  activeWorkspacePath?: string | null;
  /** Last-picked model per harness (from app meta). */
  harnessModels?: Partial<Record<ProviderKind, string>>;
  onOpenSettings?: () => void;
  /** Called after a harness switch so the parent can refresh config list. */
  onSessionUpdated?: () => void;
  /** Called after workspace path changes (active + optional session). */
  onWorkspaceChange?: () => void;
  focusMessageId?: string | null;
}

export function ChatShell({
  config,
  usage,
  harness,
  onHarnessChange,
  enabledProviders,
  activeWorkspacePath = null,
  harnessModels = {},
  onOpenSettings,
  onSessionUpdated,
  onWorkspaceChange,
  focusMessageId,
}: Props) {
  const [session, setSession] = useState<ChatSession | null>(null);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [switching, setSwitching] = useState(false);
  const [modelSaving, setModelSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const transcriptRef = useRef<HTMLDivElement>(null);
  const messageRefs = useRef<Map<string, HTMLDivElement>>(new Map());

  const noActiveHarness = enabledProviders.length === 0;

  useEffect(() => {
    if (!config || noActiveHarness) {
      setSession(null);
      setError(null);
      return;
    }
    let cancelled = false;
    void api
      .getSession(config.id)
      .then((next) => {
        if (!cancelled) {
          setSession(next);
          setError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setSession(null);
          setError(err instanceof Error ? err.message : String(err));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [config?.id, noActiveHarness]);

  useEffect(() => {
    if (!focusMessageId) return;
    const el = messageRefs.current.get(focusMessageId);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [focusMessageId, session?.messages]);

  useEffect(() => {
    const root = transcriptRef.current;
    if (!root || focusMessageId) return;
    root.scrollTop = root.scrollHeight;
  }, [session?.messages.length, focusMessageId]);

  // Chips: Active harnesses only — never invent Claude when none are Active.
  const harnesses: ProviderKind[] = [...enabledProviders];
  const activeProvider: ProviderKind | null = (() => {
    if (harnesses.length === 0) return null;
    if (config && harnesses.includes(config.provider)) return config.provider;
    if (harness && harnesses.includes(harness)) return harness;
    return harnesses[0] ?? null;
  })();
  const activeModel = normalizeHarnessModelId(
    config?.model ??
      (activeProvider ? harnessModels[activeProvider] : undefined),
  );

  async function selectHarness(provider: ProviderKind) {
    if (!config) {
      onHarnessChange(provider);
      return;
    }
    if (!activeProvider || provider === activeProvider || switching) return;
    setSwitching(true);
    setError(null);
    try {
      const next = await api.switchHarness(
        config.id,
        provider,
        activeProvider,
      );
      setSession(next);
      onHarnessChange(provider);
      onSessionUpdated?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSwitching(false);
    }
  }

  async function selectModel(modelId: string) {
    if (!activeProvider || modelSaving) return;
    setModelSaving(true);
    setError(null);
    try {
      await api.setHarnessModel(
        activeProvider,
        modelId === "default" ? null : modelId,
        config?.id,
      );
      onSessionUpdated?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setModelSaving(false);
    }
  }

  async function send() {
    if (!config || !activeProvider || sending) return;
    const content = draft.trim();
    if (!content) return;
    setSending(true);
    setError(null);
    try {
      let next = await api.appendMessage(config.id, {
        role: "user",
        content,
        provider: activeProvider,
      });
      // Local stub until harness adapters stream replies — still persisted.
      next = await api.appendMessage(config.id, {
        role: "assistant",
        content:
          `Saved locally. ${PROVIDER_LABELS[activeProvider]} adapter will reply here once wired ` +
          `(history stays with this chat if you switch harnesses).`,
        provider: activeProvider,
      });
      setSession(next);
      setDraft("");
      onSessionUpdated?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSending(false);
    }
  }

  function onComposerKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void send();
    }
  }

  async function applyWorkspaceToSession(path: string | null) {
    if (config) {
      const next: AgentConfiguration = { ...config };
      if (path) next.workspacePath = path;
      else delete next.workspacePath;
      await api.upsertConfiguration(next);
    }
    onWorkspaceChange?.();
    onSessionUpdated?.();
  }

  const sessionPct = usage?.sessionPercent;
  const sessionSpent = usage?.sessionSpent;
  const currency = usage?.currency ?? "USD";
  const hasSessionBudget =
    config != null && (sessionPct != null || sessionSpent != null);
  const messages: ChatMessage[] = session?.messages ?? [];

  if (noActiveHarness) {
    return (
      <main className="chat-shell">
        <div className="chat-empty-harness" role="status">
          <h2>Configure a harness</h2>
          <p className="support">
            No Active coding agents yet. Add and enable a harness in Settings
            before starting a chat — Agent Cowork will not invent one for you.
          </p>
          <button
            type="button"
            className="btn primary"
            onClick={() => onOpenSettings?.()}
          >
            Open Settings
          </button>
        </div>
      </main>
    );
  }

  return (
    <main className="chat-shell">
      <div className="chat-top">
        <div>
          <h2>{session?.title || (config ? config.name : "New chat")}</h2>
          <p className="support">
            {config && activeProvider
              ? `${PROVIDER_LABELS[activeProvider]} · messages on disk via local CLI`
              : "Press New in the sidebar, or pick a harness below."}
          </p>
          {config?.workspacePath ? (
            <p className="workspace-path" title={config.workspacePath}>
              {formatWorkspacePath(config.workspacePath)}
            </p>
          ) : null}
        </div>
        <div className="session-budget" aria-label="Session budget">
          <div className="label">This session</div>
          {hasSessionBudget ? (
            <>
              <div className="value">
                {sessionSpent != null ? (
                  <span>
                    {currency === "USD" ? "$" : `${currency} `}
                    {sessionSpent.toFixed(2)}
                  </span>
                ) : (
                  <span>—</span>
                )}
                {sessionPct != null ? (
                  <span className="session-pct">{sessionPct}%</span>
                ) : null}
              </div>
              <div className="session-meter" aria-hidden>
                <span style={{ width: `${Math.min(sessionPct ?? 0, 100)}%` }} />
              </div>
              <p className="hint">
                Of harness envelope
                {usage?.vendorLabel ? ` · ${usage.vendorLabel}` : ""}
                {usage?.source === "stub" || usage?.source === "deep_link_only"
                  ? " · stub"
                  : ""}
              </p>
            </>
          ) : (
            <>
              <div className="value">—</div>
              <p className="hint">
                {config
                  ? "Budget appears once usage is available for this chat."
                  : "Select a chat to see session spend."}
              </p>
            </>
          )}
        </div>
      </div>

      <div className="chat-transcript" ref={transcriptRef}>
        {messages.length === 0 ? (
          <div className="bubble system">
            {config ? (
              <>
                Ready for <strong>{config.name}</strong>. Messages persist under{" "}
                <code>sessions/</code> in the local data dir. Switching harness
                keeps this thread.
              </>
            ) : (
              <>Start a chat with New, then write below.</>
            )}
          </div>
        ) : (
          messages.map((m) => (
            <div
              key={m.id}
              ref={(el) => {
                if (el) messageRefs.current.set(m.id, el);
                else messageRefs.current.delete(m.id);
              }}
              className={`bubble ${m.role}${
                focusMessageId === m.id ? " focus-hit" : ""
              }`}
              data-message-id={m.id}
            >
              {m.kind === "harness_switch" ? (
                <span className="switch-note">{m.content}</span>
              ) : (
                m.content
              )}
            </div>
          ))
        )}
        {error ? <div className="bubble system">{error}</div> : null}
      </div>

      <div className="composer-dock">
        <div className="composer-panel">
          <div className="composer-controls">
            <div
              className="harness-bar"
              role="group"
              aria-label="Coding harness"
            >
              {harnesses.map((p) => {
                const active = activeProvider === p;
                return (
                  <button
                    key={p}
                    type="button"
                    className={`harness-chip ${active ? "active" : ""}`}
                    disabled={switching || modelSaving}
                    onClick={() => void selectHarness(p)}
                  >
                    <HarnessLogo
                      provider={p}
                      size={14}
                      className="harness-chip-logo"
                    />
                    <span>{PROVIDER_LABELS[p]}</span>
                  </button>
                );
              })}
            </div>
            {activeProvider ? (
              <ModelPicker
                provider={activeProvider}
                model={activeModel}
                disabled={switching || modelSaving}
                onChange={(id) => void selectModel(id)}
              />
            ) : null}
          </div>

          <WorkspaceFolderPicker
            path={config?.workspacePath ?? activeWorkspacePath}
            disabled={sending}
            onApplied={(path) => {
              void applyWorkspaceToSession(path).catch((err) => {
                setError(err instanceof Error ? err.message : String(err));
              });
            }}
          />

          <div className="chat-composer">
            <textarea
              placeholder={
                config
                  ? "Message your agent… (saved locally; adapters stream later)"
                  : "Select or create a chat first"
              }
              value={draft}
              disabled={!config || sending}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onComposerKeyDown}
            />
            <button
              className="btn primary"
              disabled={!config || sending || !draft.trim()}
              onClick={() => void send()}
            >
              Send
            </button>
          </div>
        </div>
      </div>
    </main>
  );
}
