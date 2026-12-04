import { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import {
  HARNESS_SETUP_INSTRUCTIONS,
  type AgentConfiguration,
  type HarnessOverviewRow,
  type HostIdentity,
  type ProviderKind,
} from "../../../shared/types";
import { ConfigEditor } from "./ConfigEditor";
import { HarnessLogo } from "./HarnessLogo";

interface Props {
  configs: AgentConfiguration[];
  dataDir: string;
  identity: HostIdentity | null;
  editingConfig: AgentConfiguration | null;
  onEditConfig: (id: string) => void;
  onCloseEditor: () => void;
  onDeleted: (id: string) => void;
  onStateRefresh: () => void;
  onClose: () => void;
}

export function SettingsPage({
  configs,
  dataDir,
  identity,
  editingConfig,
  onEditConfig,
  onCloseEditor,
  onDeleted,
  onStateRefresh,
  onClose,
}: Props) {
  const [harnesses, setHarnesses] = useState<HarnessOverviewRow[] | null>(null);
  const [harnessBusy, setHarnessBusy] = useState<ProviderKind | null>(null);
  const [harnessNote, setHarnessNote] = useState<string | null>(null);

  const refreshOverview = () => {
    void api
      .harnessOverview()
      .then((overview) => setHarnesses(overview.rows))
      .catch(() => setHarnesses([]));
  };

  useEffect(() => {
    let cancelled = false;
    void api
      .harnessOverview()
      .then((overview) => {
        if (!cancelled) setHarnesses(overview.rows);
      })
      .catch(() => {
        if (!cancelled) setHarnesses([]);
      });
    return () => {
      cancelled = true;
    };
  }, [configs]);

  useEffect(() => {
    let cancelled = false;
    // Collapse any stacked profiles when Settings opens.
    void api
      .dedupeConfigurations()
      .then((result) => {
        if (!cancelled && result.removedIds.length > 0) onStateRefresh();
      })
      .catch(() => {
        /* ignore */
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once on open
  }, []);

  const editingRow = useMemo(() => {
    if (!editingConfig || !harnesses) return null;
    return harnesses.find((r) => r.provider === editingConfig.provider) ?? null;
  }, [editingConfig, harnesses]);

  async function openHarness(row: HarnessOverviewRow) {
    setHarnessBusy(row.provider);
    setHarnessNote(null);
    try {
      // Click opens setup/edit only — never auto-activates.
      // New profiles start Deactivated; Active requires explicit Enable.
      if (row.status === "not_configured" || !row.configId) {
        const config = await api.createConfiguration(row.provider, undefined, {
          enabled: false,
        });
        onStateRefresh();
        onEditConfig(config.id);
      } else {
        onEditConfig(row.configId);
      }
      refreshOverview();
    } catch (err) {
      setHarnessNote(err instanceof Error ? err.message : String(err));
    } finally {
      setHarnessBusy(null);
    }
  }

  if (editingConfig) {
    const setup =
      editingRow?.setupInstructions ??
      HARNESS_SETUP_INSTRUCTIONS[editingConfig.provider] ??
      [];
    const deactivated = editingConfig.enabled === false;
    return (
      <main className="settings-page">
        <header className="settings-top">
          <div>
            <h2>Settings</h2>
            <p className="support">
              {editingRow?.label ?? editingConfig.name} profile
            </p>
          </div>
          <button type="button" className="btn ghost" onClick={onCloseEditor}>
            Back
          </button>
        </header>
        <div className="settings-body settings-body-editor">
          {deactivated ? (
            <div className="settings-banner warn">
              <strong>Deactivated</strong>
              <span>
                Enable this harness to use it in chat. Your profile stays on
                this Mac.
              </span>
            </div>
          ) : null}
          {setup.length > 0 && editingRow?.status !== "active" ? (
            <div className="settings-setup">
              <h3>Setup</h3>
              <ol>
                {setup.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
            </div>
          ) : null}
          <ConfigEditor
            config={editingConfig}
            variant="settings"
            onSaved={() => {
              onStateRefresh();
              refreshOverview();
            }}
            onDeleted={() => {
              const id = editingConfig.id;
              onCloseEditor();
              onDeleted(id);
              refreshOverview();
            }}
            // Close / successful Save leave Settings (Back stays on the list).
            onClose={onClose}
          />
        </div>
      </main>
    );
  }

  return (
    <main className="settings-page">
      <header className="settings-top">
        <div>
          <h2>Settings</h2>
          <p className="support">App preferences and harness profiles.</p>
        </div>
        <button type="button" className="btn ghost" onClick={onClose}>
          Done
        </button>
      </header>

      <div className="settings-body">
        <section className="settings-section">
          <h3>Harnesses</h3>
          <p className="settings-lede">
            One profile per coding agent. Active harnesses appear in the chat
            selector; Not Configured and Deactivated open setup here — never
            chat.
          </p>
          <div className="settings-group">
            {harnesses === null ? (
              <p className="muted" style={{ padding: "14px 16px", margin: 0 }}>
                Checking this Mac…
              </p>
            ) : (
              <ul className="settings-harness-list">
                {harnesses.map((row) => {
                  const busy = harnessBusy === row.provider;
                  return (
                    <li key={row.provider} className="settings-harness-item">
                      <button
                        type="button"
                        className="settings-harness-row"
                        disabled={busy}
                        onClick={() => void openHarness(row)}
                      >
                        <span className="settings-harness-leading">
                          <span className="settings-harness-logo" aria-hidden>
                            <HarnessLogo provider={row.provider} size={18} />
                          </span>
                          <span className="settings-harness-copy">
                            <span className="name">{row.label}</span>
                            <span className="detail">{row.detail}</span>
                          </span>
                        </span>
                        <span
                          className={`settings-harness-status ${row.status}`}
                        >
                          {busy
                            ? "Opening…"
                            : row.statusLabel}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
          {harnessNote ? (
            <p className="muted settings-dedupe-note">{harnessNote}</p>
          ) : null}
        </section>

        <section className="settings-section">
          <h3>This computer</h3>
          <p className="settings-lede">
            Local identity for Agent Cowork on this machine. Nothing is synced
            remotely.
          </p>
          <div className="settings-group">
            <div className="settings-identity">
              <div className="user-avatar lg" aria-hidden>
                {identity?.avatarDataUrl ? (
                  <img src={identity.avatarDataUrl} alt="" />
                ) : (
                  <span>{identity?.initials ?? "—"}</span>
                )}
              </div>
              <div>
                <div className="settings-identity-name">
                  {identity?.displayName ?? "…"}
                </div>
                <div className="settings-identity-meta">
                  {identity
                    ? `${identity.username}@${identity.hostname} · ${identity.os}`
                    : "Loading host identity…"}
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="settings-section">
          <h3>Data</h3>
          <p className="settings-lede">
            Profiles and secrets stay under the local data directory.
          </p>
          <div className="settings-group">
            <code className="settings-path">{dataDir || "—"}</code>
          </div>
        </section>

        <section className="settings-section">
          <h3>Preferences</h3>
          <p className="settings-lede">
            Harness selection lives next to the composer. Budgets stay quiet
            until Admin APIs or session adapters report live figures.
          </p>
          <div className="settings-group">
            <div className="settings-pref-row">
              <span>Theme</span>
              <span className="muted">System light (fixed)</span>
            </div>
            <div className="settings-pref-row">
              <span>First-run reuse</span>
              <span className="muted">Completed — re-detect from CLI later</span>
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
