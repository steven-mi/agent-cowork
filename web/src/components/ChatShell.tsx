import type { AgentConfiguration, UsageSnapshot } from "../../../shared/types";
import { PROVIDER_LABELS } from "../../../shared/types";

interface Props {
  config: AgentConfiguration | null;
  usage: UsageSnapshot | null;
}

export function ChatShell({ config, usage }: Props) {
  return (
    <main className="chat-shell">
      <div className="chat-top">
        <div>
          <h2>
            {config ? config.name : "New session"}
          </h2>
          <p className="support">
            {config
              ? `${PROVIDER_LABELS[config.provider]} · adapter not wired yet`
              : "Choose a session, or create one from the sidebar."}
          </p>
        </div>
        <div className="budget-quiet">
          <div className="label">Usage</div>
          <div className="value">—</div>
          <p className="hint">
            {usage?.message ??
              (config
                ? "Budget stays quiet until Admin APIs or session metrics plug in."
                : "Select a session to see budget context.")}
          </p>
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
            <>Pick a configuration to start a calm working session.</>
          )}
        </div>
        <div className="bubble system">
          Planned runtimes stay on your machine: Claude Code, Codex, Cursor, or
          Antigravity (<code>agy -p</code>) — served by <code>uad</code>, not
          the browser alone.
        </div>
      </div>

      <div className="chat-composer">
        <textarea
          placeholder={
            config
              ? "Message your agent… (send disabled until an adapter is wired)"
              : "Select a session first"
          }
          disabled
        />
        <button className="btn primary" disabled>
          Send
        </button>
      </div>
    </main>
  );
}
