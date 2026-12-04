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
  SessionHarnessUsage,
  UsageSnapshot,
} from "../../../shared/types";
import {
  PROVIDER_LABELS,
  modeForStorage,
  normalizeHarnessModeId,
  normalizeHarnessModelId,
} from "../../../shared/types";
import { unhideProjectIfNeeded } from "../lib/hiddenProjects";
import { notifyChatComplete } from "../lib/notifications";
import { HarnessLogo } from "./HarnessLogo";
import { HarnessPicker } from "./HarnessPicker";
import { MarkdownMessage } from "./MarkdownMessage";
import { ModePicker } from "./ModePicker";
import { ModelPicker } from "./ModelPicker";
import { WorkspaceFolderPicker } from "./WorkspaceFolderPicker";

/** Collapsible thinking/reasoning block shared by live stream + persisted messages. */
function ThinkingBlock({
  text,
  open,
  onOpenChange,
  defaultOpen = false,
}: {
  text: string;
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  defaultOpen?: boolean;
}) {
  const [uncontrolledOpen, setUncontrolledOpen] = useState(defaultOpen);
  const isControlled = open !== undefined;
  const shown = isControlled ? open : uncontrolledOpen;
  const trimmed = text.trim();
  if (!trimmed) return null;
  return (
    <details
      className="thinking-block"
      open={shown}
      onToggle={(e) => {
        const next = (e.target as HTMLDetailsElement).open;
        if (isControlled) onOpenChange?.(next);
        else setUncontrolledOpen(next);
      }}
    >
      <summary>Thinking</summary>
      <pre className="thinking-body">{trimmed}</pre>
    </details>
  );
}

interface Props {
  config: AgentConfiguration | null;
  usage: UsageSnapshot | null;
  /** Active harness for new chats; null when none are Active. */
  harness: ProviderKind | null;
  onHarnessChange: (provider: ProviderKind) => void;
  /** Active harnesses only — picker never lists Deactivated / Not Configured. */
  enabledProviders: ProviderKind[];
  /** Active project folder used for new sessions (fallback when chat has none). */
  activeWorkspacePath?: string | null;
  /** Last-picked model per harness (from app meta). */
  harnessModels?: Partial<Record<ProviderKind, string>>;
  /** Last-picked agent mode per harness (from app meta). */
  harnessModes?: Partial<Record<ProviderKind, string>>;
  onOpenSettings?: () => void;
  /** Open Usage analytics for this harness (or overview). */
  onOpenUsage?: (provider?: ProviderKind | null) => void;
  /** Called after a harness switch so the parent can refresh config list. */
  onSessionUpdated?: () => void;
  /** Called after workspace path changes (active + optional session). */
  onWorkspaceChange?: () => void;
  /** Notify parent when this chat starts/stops a streaming turn (sidebar indicator). */
  onWorkingChange?: (configurationId: string, working: boolean) => void;
  /** Called after create-on-send opens a new chat so the parent can select it. */
  onChatCreated?: (config: AgentConfiguration) => void;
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
  harnessModes = {},
  onOpenSettings,
  onOpenUsage,
  onSessionUpdated,
  onWorkspaceChange,
  onWorkingChange,
  onChatCreated,
  focusMessageId,
}: Props) {
  const [session, setSession] = useState<ChatSession | null>(null);
  const [draft, setDraft] = useState("");
  /** Configuration id with an in-flight turn (null when idle). */
  const [sendingId, setSendingId] = useState<string | null>(null);
  const sending = sendingId != null;
  const [switching, setSwitching] = useState(false);
  const [modelSaving, setModelSaving] = useState(false);
  const [modeSaving, setModeSaving] = useState(false);
  const [creatingChat, setCreatingChat] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [streamStatus, setStreamStatus] = useState<string | null>(null);
  const [streamDraft, setStreamDraft] = useState("");
  const [streamThinking, setStreamThinking] = useState("");
  const [thinkingOpen, setThinkingOpen] = useState(true);
  /** User messages queued / in-flight before the server session catches up. */
  const [pendingOutgoing, setPendingOutgoing] = useState<
    { id: string; content: string }[]
  >([]);
  /** Harness chosen while a turn is streaming — applied after the stream ends. */
  const [pendingHarness, setPendingHarness] = useState<ProviderKind | null>(
    null,
  );
  const pendingHarnessRef = useRef<ProviderKind | null>(null);
  const sendQueueRef = useRef<{ id: string; content: string }[]>([]);
  const drainingRef = useRef(false);
  const creatingChatRef = useRef(false);
  /** Active chat for turns — may be set before parent selects create-on-send. */
  const configRef = useRef<AgentConfiguration | null>(config);
  const prevConfigIdRef = useRef<string | null>(config?.id ?? null);
  const transcriptRef = useRef<HTMLDivElement>(null);
  const messageRefs = useRef<Map<string, HTMLDivElement>>(new Map());

  const noActiveHarness = enabledProviders.length === 0;

  useEffect(() => {
    configRef.current = config;
  }, [config]);

  useEffect(() => {
    const prevId = prevConfigIdRef.current;
    const nextId = config?.id ?? null;
    prevConfigIdRef.current = nextId;

    // Keep outbound queue when create-on-send selects the chat we just opened.
    const preserveQueue =
      !prevId &&
      Boolean(nextId) &&
      (sendQueueRef.current.length > 0 || drainingRef.current);

    if (!preserveQueue) {
      pendingHarnessRef.current = null;
      setPendingHarness(null);
      sendQueueRef.current = [];
      setPendingOutgoing([]);
      drainingRef.current = false;
    }

    if (!config || noActiveHarness) {
      setSession(null);
      setError(null);
      return;
    }

    // Create-on-send already owns the turn — don't clobber with an empty fetch.
    if (
      preserveQueue &&
      (drainingRef.current || sendQueueRef.current.length > 0)
    ) {
      return;
    }

    let cancelled = false;
    void api
      .getSession(config.id)
      .then((next) => {
        if (!cancelled) {
          setSession(next);
          setError(null);
          // Drive picker from the session's active harness (may differ from
          // the chat's home profile after a switch).
          const sessionProvider = next.provider as ProviderKind | null | undefined;
          if (sessionProvider && enabledProviders.includes(sessionProvider)) {
            onHarnessChange(sessionProvider);
          }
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
  }, [
    session?.messages.length,
    focusMessageId,
    streamDraft,
    streamThinking,
    streamStatus,
    sending,
  ]);

  // Active harnesses only — never invent Claude when none are Active.
  const harnesses: ProviderKind[] = [...enabledProviders];
  /** Session/home harness that is actually committed (not a mid-stream queue). */
  const committedProvider: ProviderKind | null = (() => {
    if (harnesses.length === 0) return null;
    const sessionProvider = session?.provider as ProviderKind | null | undefined;
    if (sessionProvider && harnesses.includes(sessionProvider)) {
      return sessionProvider;
    }
    if (harness && harnesses.includes(harness)) return harness;
    if (config && harnesses.includes(config.provider)) return config.provider;
    return harnesses[0] ?? null;
  })();
  /** Selected harness — may preview a queued mid-stream switch without claiming it. */
  const activeProvider: ProviderKind | null =
    pendingHarness && harnesses.includes(pendingHarness)
      ? pendingHarness
      : committedProvider;
  const activeModel = normalizeHarnessModelId(
    activeProvider ? harnessModels[activeProvider] : undefined,
  );
  const activeMode = activeProvider
    ? normalizeHarnessModeId(activeProvider, harnessModes[activeProvider])
    : "adapter";

  function clearPendingHarness() {
    pendingHarnessRef.current = null;
    setPendingHarness(null);
  }

  async function applyHarnessSwitch(
    provider: ProviderKind,
    fromProvider: ProviderKind,
  ) {
    if (!config || switching) return;
    if (provider === fromProvider) {
      clearPendingHarness();
      return;
    }
    setSwitching(true);
    setError(null);
    try {
      const next = await api.switchHarness(config.id, provider, fromProvider);
      setSession(next);
      onHarnessChange(provider);
      onSessionUpdated?.();
      clearPendingHarness();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      clearPendingHarness();
    } finally {
      setSwitching(false);
    }
  }

  async function selectHarness(provider: ProviderKind) {
    if (!config) {
      onHarnessChange(provider);
      return;
    }
    const current = committedProvider;
    if (!current || switching) return;

    // Mid-stream: queue until the turn finishes — never post a switch note early.
    if (sending) {
      if (provider === current) {
        clearPendingHarness();
        onHarnessChange(current);
        return;
      }
      pendingHarnessRef.current = provider;
      setPendingHarness(provider);
      onHarnessChange(provider);
      return;
    }

    if (provider === current) return;
    await applyHarnessSwitch(provider, current);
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

  async function selectMode(modeId: string) {
    if (!activeProvider || modeSaving) return;
    setModeSaving(true);
    setError(null);
    try {
      await api.setHarnessMode(
        activeProvider,
        modeForStorage(activeProvider, modeId),
        config?.id,
      );
      onSessionUpdated?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setModeSaving(false);
    }
  }

  function syncPendingOutgoing() {
    setPendingOutgoing([...sendQueueRef.current]);
  }

  async function runTurn(item: { id: string; content: string }) {
    // Always send on the committed harness — ignore a queued mid-stream preview.
    const turnProvider = committedProvider;
    const activeConfig = configRef.current;
    if (!activeConfig || !turnProvider) return;
    const chatId = activeConfig.id;
    const content = item.content;
    const notifyLabel =
      session?.title?.trim() ||
      activeConfig.name?.trim() ||
      (activeProvider ? PROVIDER_LABELS[activeProvider] : null) ||
      null;
    setSendingId(chatId);
    onWorkingChange?.(chatId, true);
    setError(null);
    setStreamStatus("Working…");
    setStreamDraft("");
    setStreamThinking("");
    setThinkingOpen(true);
    let turnOk = true;
    let turnError: string | null = null;
    let popped = false;
    const popOutgoing = () => {
      if (popped) return;
      if (sendQueueRef.current[0]?.id !== item.id) return;
      sendQueueRef.current.shift();
      syncPendingOutgoing();
      popped = true;
    };
    try {
      const finalEvent = await api.sendTurnStream(
        chatId,
        { content, provider: turnProvider },
        (event) => {
          const type = String(event.type || "");
          if (type === "session" && event.session) {
            setSession(event.session as ChatSession);
            // Server persisted this user message — drop the optimistic copy.
            popOutgoing();
            return;
          }
          if (type === "status") {
            const detail = String(event.detail || "").trim();
            const phase = String(event.phase || "");
            if (detail) setStreamStatus(detail);
            else if (phase === "thinking") setStreamStatus("Thinking…");
            else if (phase === "tool") setStreamStatus("Using tools…");
            else setStreamStatus("Working…");
            return;
          }
          if (type === "thinking") {
            const text = String(event.text || "");
            if (!text) return;
            setStreamStatus("Thinking…");
            setStreamThinking((prev) =>
              event.replace ? text : `${prev}${text}`,
            );
            return;
          }
          if (type === "delta") {
            const text = String(event.text || "");
            if (!text) return;
            setStreamStatus(null);
            // Collapse thinking once the visible reply starts streaming.
            setThinkingOpen(false);
            setStreamDraft((prev) =>
              event.replace ? text : `${prev}${text}`,
            );
            return;
          }
          if (type === "done" && event.session) {
            setSession(event.session as ChatSession);
          }
        },
      );
      onSessionUpdated?.();
      if (finalEvent && finalEvent.ok === false && finalEvent.error) {
        const errText = String(finalEvent.error);
        setError(errText);
        turnOk = false;
        turnError = errText;
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setError(message);
      turnOk = false;
      turnError = message;
      // Only fall back when the stream route itself is missing (older servers).
      if (/404|not found|failed:\s*404/i.test(message)) {
        try {
          const result = await api.sendTurn(chatId, {
            content,
            provider: turnProvider,
          });
          setSession(result.session);
          onSessionUpdated?.();
          popOutgoing();
          if (!result.ok && result.error) {
            setError(result.error);
            turnOk = false;
            turnError = result.error;
          } else {
            setError(null);
            turnOk = true;
            turnError = null;
          }
        } catch (fallbackErr) {
          const fallbackMessage =
            fallbackErr instanceof Error
              ? fallbackErr.message
              : String(fallbackErr);
          setError(fallbackMessage);
          turnOk = false;
          turnError = fallbackMessage;
        }
      }
    } finally {
      const queued = pendingHarnessRef.current;
      setSendingId((prev) => (prev === chatId ? null : prev));
      onWorkingChange?.(chatId, false);
      setStreamStatus(null);
      setStreamDraft("");
      setStreamThinking("");
      // Drop optimistic copy if the stream never confirmed it (error paths).
      popOutgoing();
      notifyChatComplete({
        ok: turnOk,
        error: turnError,
        label: notifyLabel,
      });
      // Apply after the turn completes so the switch note matches reality.
      if (queued && queued !== turnProvider) {
        await applyHarnessSwitch(queued, turnProvider);
      } else {
        clearPendingHarness();
      }
    }
  }

  async function drainSendQueue() {
    if (drainingRef.current) return;
    drainingRef.current = true;
    try {
      while (sendQueueRef.current.length > 0) {
        const next = sendQueueRef.current[0];
        if (!next) break;
        await runTurn(next);
      }
    } finally {
      drainingRef.current = false;
      // A send may have arrived after the loop emptied but before we cleared
      // the draining flag — kick again if needed.
      if (sendQueueRef.current.length > 0) {
        void drainSendQueue();
      }
    }
  }

  async function ensureChat(): Promise<AgentConfiguration | null> {
    const existing = configRef.current;
    if (existing) return existing;
    if (!committedProvider || creatingChatRef.current) return null;
    creatingChatRef.current = true;
    setCreatingChat(true);
    setError(null);
    try {
      const created = await api.createConfiguration(committedProvider);
      configRef.current = created;
      onChatCreated?.(created);
      return created;
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      return null;
    } finally {
      creatingChatRef.current = false;
      setCreatingChat(false);
    }
  }

  async function send() {
    if (!committedProvider || creatingChatRef.current) return;
    const content = draft.trim();
    if (!content) return;
    setDraft("");
    const chat = await ensureChat();
    if (!chat) {
      // Restore draft if chat creation failed or is already in flight.
      setDraft((prev) => prev || content);
      return;
    }
    sendQueueRef.current.push({
      id: crypto.randomUUID(),
      content,
    });
    syncPendingOutgoing();
    void drainSendQueue();
  }

  function onComposerKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void send();
    }
  }

  async function applyWorkspaceToSession(path: string | null) {
    // Persist active default + this chat. null = explicit No folder mode.
    await api.setWorkspace(path);
    if (config) {
      const next: AgentConfiguration = { ...config };
      if (path) next.workspacePath = path;
      else delete next.workspacePath;
      await api.upsertConfiguration(next);
    }
    // Selecting a folder again surfaces it in the sidebar Projects list.
    if (path) unhideProjectIfNeeded(path);
    onWorkspaceChange?.();
    onSessionUpdated?.();
  }

  const sessionPct = usage?.sessionPercent;
  const sessionSpent = usage?.sessionSpent;
  const currency = usage?.currency ?? "USD";
  const byHarness = usage?.byHarness ?? [];
  const multiHarness = byHarness.length > 1;
  const hasSessionBudget =
    config != null &&
    (sessionPct != null ||
      sessionSpent != null ||
      usage?.tokensIn != null ||
      usage?.tokensOut != null ||
      multiHarness);
  const messages: ChatMessage[] = session?.messages ?? [];

  function formatSessionTokens(row: {
    tokensIn?: number;
    tokensOut?: number;
  }): string | null {
    const total = (row.tokensIn ?? 0) + (row.tokensOut ?? 0);
    if (!total && row.tokensIn == null && row.tokensOut == null) return null;
    if (total >= 1_000_000) return `${(total / 1_000_000).toFixed(1)}M tok`;
    if (total >= 1_000) return `${(total / 1_000).toFixed(1)}k tok`;
    return `${total} tok`;
  }

  function formatHarnessPrimary(row: SessionHarnessUsage): string {
    if (row.sessionSpent != null) {
      const cur = row.currency ?? "USD";
      return cur === "USD"
        ? `$${row.sessionSpent.toFixed(2)}`
        : `${cur} ${row.sessionSpent.toFixed(2)}`;
    }
    return formatSessionTokens(row) ?? "—";
  }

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
        <div className="chat-top-copy">
          <h2 title={session?.title || (config ? config.name : "New chat")}>
            {session?.title || (config ? config.name : "New chat")}
          </h2>
        </div>
        <div
          className={`session-budget${multiHarness ? " is-multi" : ""}`}
          aria-label={
            multiHarness ? "Session usage by harness" : "Session budget"
          }
        >
          <div className="label">
            {multiHarness ? "This session · by harness" : "This session"}
          </div>
          {multiHarness ? (
            <>
              <ul className="session-harness-list">
                {byHarness.map((row) => {
                  const provider = row.provider as ProviderKind;
                  const tok = formatSessionTokens(row);
                  return (
                    <li key={row.provider} className="session-harness-row">
                      <span className="session-harness-id">
                        <HarnessLogo provider={provider} size={14} />
                        <span className="session-harness-label">
                          {row.label}
                        </span>
                      </span>
                      <span className="session-harness-figures">
                        <span className="session-harness-primary">
                          {formatHarnessPrimary(row)}
                        </span>
                        {row.sessionSpent != null && tok ? (
                          <span className="session-harness-secondary">
                            {tok}
                          </span>
                        ) : row.sessionPercent != null ? (
                          <span className="session-harness-secondary">
                            {row.sessionPercent}%
                          </span>
                        ) : null}
                      </span>
                    </li>
                  );
                })}
              </ul>
              <p className="hint">
                {usage?.source === "stub" || usage?.source === "deep_link_only"
                  ? "Stub until adapters · "
                  : ""}
                {onOpenUsage ? (
                  <button
                    type="button"
                    className="linkish"
                    onClick={() => onOpenUsage(null)}
                  >
                    See usage
                  </button>
                ) : null}
              </p>
            </>
          ) : hasSessionBudget ? (
            <>
              <div className="value">
                {sessionSpent != null ? (
                  <span>
                    {currency === "USD" ? "$" : `${currency} `}
                    {sessionSpent.toFixed(2)}
                  </span>
                ) : formatSessionTokens(usage ?? {}) ? (
                  <span>{formatSessionTokens(usage ?? {})}</span>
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
                {onOpenUsage ? (
                  <>
                    {" · "}
                    <button
                      type="button"
                      className="linkish"
                      onClick={() =>
                        onOpenUsage(activeProvider ?? config?.provider ?? null)
                      }
                    >
                      See usage
                    </button>
                  </>
                ) : null}
              </p>
            </>
          ) : (
            <>
              <div className="value">—</div>
              <p className="hint">
                {config
                  ? "Budget appears once usage is available for this chat."
                  : "Select a chat to see session spend."}
                {config && onOpenUsage ? (
                  <>
                    {" "}
                    <button
                      type="button"
                      className="linkish"
                      onClick={() =>
                        onOpenUsage(activeProvider ?? config.provider)
                      }
                    >
                      See usage
                    </button>
                  </>
                ) : null}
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
              <>Write below to start a new chat.</>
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
              ) : m.role === "assistant" || m.role === "user" ? (
                <>
                  {m.role === "assistant" && m.thinking ? (
                    <ThinkingBlock text={m.thinking} defaultOpen={false} />
                  ) : null}
                  <MarkdownMessage content={m.content} />
                </>
              ) : (
                m.content
              )}
            </div>
          ))
        )}
        {pendingOutgoing.map((item) => (
          <div key={item.id} className="bubble user pending-outgoing">
            <MarkdownMessage content={item.content} />
          </div>
        ))}
        {sendingId && (!config || config.id === sendingId) ? (
          <div className="bubble assistant working" aria-live="polite">
            {streamThinking ? (
              <ThinkingBlock
                text={streamThinking}
                open={thinkingOpen}
                onOpenChange={setThinkingOpen}
              />
            ) : null}
            {streamDraft ? (
              <MarkdownMessage content={streamDraft} className="stream-draft" />
            ) : (
              <div className="working-row">
                <span className="working-dots" aria-hidden>
                  <i />
                  <i />
                  <i />
                </span>
                <span className="working-label">
                  {streamStatus ||
                    (pendingOutgoing.length > 1
                      ? `Working… (${pendingOutgoing.length - 1} queued)`
                      : "Working…")}
                </span>
              </div>
            )}
            {streamDraft && streamStatus ? (
              <div className="working-status">{streamStatus}</div>
            ) : null}
          </div>
        ) : null}
        {error ? (
          <div className="bubble system error" role="alert">
            <div className="chat-error-text">{error}</div>
          </div>
        ) : null}
      </div>

      <div className="composer-dock">
        <div className="composer-panel">
          <div className="composer-controls">
            <HarnessPicker
              providers={harnesses}
              value={activeProvider}
              disabled={switching || modelSaving || modeSaving}
              onChange={(provider) => void selectHarness(provider)}
            />
            {activeProvider ? (
              <div className="composer-pickers">
                <ModePicker
                  provider={activeProvider}
                  mode={activeMode}
                  disabled={switching || modelSaving || modeSaving}
                  onChange={(id) => void selectMode(id)}
                />
                <ModelPicker
                  provider={activeProvider}
                  model={activeModel}
                  disabled={switching || modelSaving || modeSaving}
                  onChange={(id) => void selectModel(id)}
                />
              </div>
            ) : null}
          </div>

          <WorkspaceFolderPicker
            path={config?.workspacePath ?? activeWorkspacePath}
            disabled={false}
            onApplied={(path) => {
              void applyWorkspaceToSession(path).catch((err) => {
                setError(err instanceof Error ? err.message : String(err));
              });
            }}
          />

          <div className="chat-composer">
            <textarea
              placeholder={
                creatingChat
                  ? "Opening chat…"
                  : sending
                    ? "Send another message — it will queue…"
                    : "Message your agent… (local CLI; streams while working)"
              }
              value={draft}
              disabled={creatingChat}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={onComposerKeyDown}
            />
            <button
              className="btn primary"
              disabled={creatingChat || !draft.trim() || !committedProvider}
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
