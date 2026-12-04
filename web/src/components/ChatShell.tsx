import type { AgentConfiguration } from "../../../shared/types";
import { PROVIDER_LABELS } from "../../../shared/types";

interface Props {
  config: AgentConfiguration | null;
}

export function ChatShell({ config }: Props) {
  return (
    <main className="panel chat-shell">
      <div className="panel-header">
        <h2>
          {config ? `Chat · ${PROVIDER_LABELS[config.provider]}` : "Chat"}
        </h2>
        <p>
          UI chrome only — harness sessions will be spawned by the local CLI.
          Pick which adapter to wire first later.
        </p>
      </div>
      <div className="chat-transcript">
        <div className="bubble system">
          {config ? (
            <>
              Session placeholder for <strong>{config.name}</strong>. Backend:{" "}
              <code>{config.executionBackend}</code>.
            </>
          ) : (
            <>Select or create a configuration to prepare a session.</>
          )}
        </div>
        <div className="bubble system">
          This page is served by the <strong>local CLI</strong>. Planned
          runtimes: Claude Code Agent SDK / <code>claude -p</code>, Codex SDK /{" "}
          <code>codex exec</code>, Cursor <code>agent -p</code>.
        </div>
      </div>
      <div className="chat-composer">
        <textarea
          placeholder={
            config
              ? "Composer ready — chat adapter not wired yet"
              : "Select a configuration first"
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
