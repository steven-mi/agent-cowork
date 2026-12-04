import type {
  AgentConfiguration,
  ProviderKind,
  UsageSnapshot,
} from "../../../shared/types";
import { CORE_HARNESSES, PROVIDER_LABELS } from "../../../shared/types";

interface Props {
  config: AgentConfiguration | null;
  usage: UsageSnapshot | null;
  harness: ProviderKind;
  onHarnessChange: (provider: ProviderKind) => void;
  onConfigProviderChange?: (provider: ProviderKind) => void;
}

export function ChatShell({
  config,
  usage,
  harness,
  onHarnessChange,
  onConfigProviderChange,
}: Props) {
  function selectHarness(provider: ProviderKind) {
    onHarnessChange(provider);
    if (config && config.provider !== provider) {
      onConfigProviderChange?.(provider);
    }
  }

  const harnesses: ProviderKind[] =
    config?.provider === "antigravity" || harness === "antigravity"
      ? [...CORE_HARNESSES, "antigravity"]
      : CORE_HARNESSES;

  const sessionPct = usage?.sessionPercent;
  const sessionSpent = usage?.sessionSpent;
  const currency = usage?.currency ?? "USD";
  const hasSessionBudget = config != null && (sessionPct != null || sessionSpent != null);

  return (
    <main className="chat-shell">
      <div className="chat-top">
        <div>
          <h2>{config ? config.name : "New chat"}</h2>
          <p className="support">
            {config
              ? `${PROVIDER_LABELS[config.provider]} · adapter not wired yet`
              : "Press New in the sidebar, or pick a harness below."}
          </p>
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

      <div className="chat-transcript">
        <div className="bubble system">
          {config ? (
            <>
              Ready for <strong>{config.name}</strong>. The local CLI will spawn
              the harness when an adapter is connected (
              <code>{config.executionBackend}</code>).
            </>
          ) : (
            <>Start a chat with New, then write below.</>
          )}
        </div>
        <div className="bubble system">
          Harness choice lives next to the composer — the sidebar stays for New
          and recent history only.
        </div>
      </div>

      <div className="composer-dock">
        <div className="composer-panel">
          <div
            className="harness-bar"
            role="group"
            aria-label="Coding harness"
          >
            {harnesses.map((p) => {
              const active = (config?.provider ?? harness) === p;
              return (
                <button
                  key={p}
                  type="button"
                  className={`harness-chip ${active ? "active" : ""}`}
                  onClick={() => selectHarness(p)}
                >
                  {PROVIDER_LABELS[p]}
                </button>
              );
            })}
          </div>

          <div className="chat-composer">
            <textarea
              placeholder={
                config
                  ? "Message your agent… (send disabled until an adapter is wired)"
                  : "Select or create a chat first"
              }
              disabled
            />
            <button className="btn primary" disabled>
              Send
            </button>
          </div>
        </div>
      </div>
    </main>
  );
}
