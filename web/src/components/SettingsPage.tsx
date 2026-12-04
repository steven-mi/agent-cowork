import { useEffect, useState } from "react";
import { api } from "../lib/api";
import {
  PROVIDER_LABELS,
  type AgentConfiguration,
  type HarnessOverviewRow,
  type HostIdentity,
  type ProviderKind,
} from "../../../shared/types";

interface Props {
  configs: AgentConfiguration[];
  dataDir: string;
  identity: HostIdentity | null;
  onEditConfig: (id: string) => void;
  onDeleted: (id: string) => void;
  onStateRefresh: () => void;
  onClose: () => void;
}

export function SettingsPage({
  configs,
  dataDir,
  identity,
  onEditConfig,
  onDeleted,
  onStateRefresh,
  onClose,
}: Props) {
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [deduping, setDeduping] = useState(false);
  const [dedupeNote, setDedupeNote] = useState<string | null>(null);
  const [harnesses, setHarnesses] = useState<HarnessOverviewRow[] | null>(null);
  const [harnessBusy, setHarnessBusy] = useState<ProviderKind | null>(null);
  const [harnessNote, setHarnessNote] = useState<string | null>(null);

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

  async function deleteConfig(id: string, name: string) {
    if (!confirm(`Delete “${name}”?`)) return;
    setDeletingId(id);
    setDedupeNote(null);
    try {
      await api.deleteConfiguration(id);
      onDeleted(id);
    } finally {
      setDeletingId(null);
    }
  }

  async function dedupe() {
    setDeduping(true);
    setDedupeNote(null);
    try {
      const result = await api.dedupeConfigurations();
      const n = result.removedIds.length;
      setDedupeNote(
        n === 0
          ? "No empty duplicates to remove."
          : `Removed ${n} empty duplicate${n === 1 ? "" : "s"}.`,
      );
      onStateRefresh();
    } catch (err) {
      setDedupeNote(err instanceof Error ? err.message : String(err));
    } finally {
      setDeduping(false);
    }
  }

  async function setupHarness(provider: ProviderKind) {
    setHarnessBusy(provider);
    setHarnessNote(null);
    try {
      const config = await api.createConfiguration(provider);
      onStateRefresh();
      onEditConfig(config.id);
    } catch (err) {
      setHarnessNote(err instanceof Error ? err.message : String(err));
    } finally {
      setHarnessBusy(null);
    }
  }

  function openHarness(provider: ProviderKind) {
    const match = configs.find((c) => c.provider === provider);
    if (match) onEditConfig(match.id);
  }

  return (
    <main className="settings-page">
      <header className="settings-top">
        <div>
          <h2>Settings</h2>
          <p className="support">App preferences and configuration entry points.</p>
        </div>
        <button type="button" className="btn ghost" onClick={onClose}>
          Done
        </button>
      </header>

      <div className="settings-body">
        <section className="settings-section">
          <h3>Harnesses</h3>
          <p className="settings-lede">
            Coding agents available in Agent Cowork. Enabled ones appear in the
            chat harness selector.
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
                        onClick={() => {
                          if (row.enabled) openHarness(row.provider);
                          else void setupHarness(row.provider);
                        }}
                      >
                        <span className="settings-harness-copy">
                          <span className="name">{row.label}</span>
                          <span className="detail">{row.detail}</span>
                        </span>
                        <span
                          className={`settings-harness-status ${
                            row.enabled ? "on" : "off"
                          }`}
                        >
                          {busy
                            ? "Setting up…"
                            : row.enabled
                              ? "Enabled"
                              : "Not enabled"}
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
            Local identity for Agent Cowork on this machine. Nothing is synced remotely.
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
          <h3>Configurations</h3>
          <p className="settings-lede">
            Open a harness profile to edit auth, binary path, workspace, and usage
            preferences. New chat reuses one empty draft per harness.
          </p>
          <div className="settings-group">
            {configs.length === 0 ? (
              <p className="muted" style={{ padding: "14px 16px", margin: 0 }}>
                No configurations yet. Enable a harness above, or use New in the
                sidebar.
              </p>
            ) : (
              <ul className="settings-config-list">
                {configs.map((c) => (
                  <li
                    key={c.id}
                    className={`settings-config-item ${deletingId === c.id ? "deleting" : ""}`}
                  >
                    <button
                      type="button"
                      className="settings-config-row"
                      onClick={() => onEditConfig(c.id)}
                    >
                      <span className="name">{c.name}</span>
                      <span className="meta">{PROVIDER_LABELS[c.provider]}</span>
                    </button>
                    <button
                      type="button"
                      className="settings-config-delete"
                      aria-label={`Delete ${c.name}`}
                      title="Delete"
                      disabled={deletingId === c.id}
                      onClick={(e) => {
                        e.stopPropagation();
                        void deleteConfig(c.id, c.name);
                      }}
                    >
                      <svg
                        width="14"
                        height="14"
                        viewBox="0 0 24 24"
                        fill="none"
                        stroke="currentColor"
                        strokeWidth="1.75"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        aria-hidden
                      >
                        <path d="M3 6h18" />
                        <path d="M8 6V4h8v2" />
                        <path d="M19 6l-1 14H6L5 6" />
                        <path d="M10 11v6" />
                        <path d="M14 11v6" />
                      </svg>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
          {configs.length > 1 ? (
            <div className="settings-config-actions">
              <button
                type="button"
                className="btn"
                disabled={deduping}
                onClick={() => void dedupe()}
              >
                {deduping ? "Cleaning…" : "Remove empty duplicates"}
              </button>
              {dedupeNote ? <p className="muted settings-dedupe-note">{dedupeNote}</p> : null}
            </div>
          ) : null}
        </section>

        <section className="settings-section">
          <h3>Preferences</h3>
          <p className="settings-lede">
            Harness selection lives next to the composer. Budgets stay quiet until
            Admin APIs or session adapters report live figures.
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
