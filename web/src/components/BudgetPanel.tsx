import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { AgentConfiguration, UsageSnapshot } from "../../../shared/types";
import { PROVIDER_LABELS } from "../../../shared/types";

interface Props {
  config: AgentConfiguration | null;
}

export function BudgetPanel({ config }: Props) {
  const [usage, setUsage] = useState<UsageSnapshot | null>(null);

  useEffect(() => {
    if (!config) {
      setUsage(null);
      return;
    }
    void api.getUsage(config.id).then(setUsage).catch(() => setUsage(null));
  }, [config]);

  return (
    <aside className="panel budget">
      <div className="panel-header">
        <h2>Budget</h2>
        <p>Official Admin/Analytics via local CLI — no scraping.</p>
      </div>
      <div className="panel-body">
        {!config ? (
          <p className="empty">Select a configuration to see usage.</p>
        ) : (
          <>
            <div className="budget-card">
              <div className="label">Active configuration</div>
              <div className="value" style={{ fontSize: 16 }}>
                {config.name}
              </div>
              <p className="hint">
                {PROVIDER_LABELS[config.provider]} · {config.usage.preferredSource}{" "}
                · {config.executionBackend}
              </p>
            </div>

            <div className="budget-card">
              <div className="label">Live usage</div>
              <div className="value">—</div>
              {usage ? (
                <>
                  <span
                    className={`badge ${usage.confidence === "high" ? "ok" : "warn"}`}
                  >
                    {usage.source}
                  </span>
                  {usage.vendorLabel ? (
                    <span className="badge">{usage.vendorLabel}</span>
                  ) : null}
                  <p className="hint">{usage.message}</p>
                </>
              ) : (
                <p className="hint">Loading…</p>
              )}
            </div>

            <div className="budget-card">
              <div className="label">Secrets</div>
              <p className="hint">
                API key: {config.secretRefs?.apiKey ? "stored" : "none"}
                <br />
                Admin key: {config.secretRefs?.adminKey ? "stored" : "none"}
              </p>
              <p className="hint">
                Secrets are encrypted on disk by the local CLI under
                ~/.agent-cowork/secrets.
              </p>
            </div>
          </>
        )}
      </div>
    </aside>
  );
}
