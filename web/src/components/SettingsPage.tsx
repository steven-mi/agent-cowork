import { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import {
  HARNESS_SETUP_INSTRUCTIONS,
  PROVIDER_LABELS,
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
  /** Leave Settings and restore the page that was open before. */
  onReturnPrevious: () => void;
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
  onReturnPrevious,
  onDeleted,
  onStateRefresh,
  onClose,
}: Props) {
  const [harnesses, setHarnesses] = useState<HarnessOverviewRow[] | null>(null);
  const [harnessBusy, setHarnessBusy] = useState<ProviderKind | null>(null);
  const [harnessNote, setHarnessNote] = useState<string | null>(null);
  /** Setup-only panel when the harness CLI/config is not detected on this Mac. */
  const [setupProvider, setSetupProvider] = useState<ProviderKind | null>(null);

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

  const setupRow = useMemo(() => {
    if (!setupProvider || !harnesses) return null;
    return harnesses.find((r) => r.provider === setupProvider) ?? null;
  }, [setupProvider, harnesses]);

  async function toggleEnabled(row: HarnessOverviewRow) {
    if (!row.configId) return;
    setHarnessBusy(row.provider);
    setHarnessNote(null);
    try {
      const config = configs.find((c) => c.id === row.configId);
      if (!config) {
        setHarnessNote("Profile not found — refresh and try again.");
        return;
      }
      const nextEnabled = row.status !== "active";
      await api.upsertConfiguration({
        ...config,
        enabled: nextEnabled,
        updatedAt: new Date().toISOString(),
      });
      onStateRefresh();
      refreshOverview();
    } catch (err) {
      setHarnessNote(err instanceof Error ? err.message : String(err));
    } finally {
      setHarnessBusy(null);
    }
  }

  async function openHarness(row: HarnessOverviewRow) {
    setHarnessBusy(row.provider);
    setHarnessNote(null);
    try {
      // Undetected: setup instructions only — never open the config editor.
      if (!row.detected) {
        setSetupProvider(row.provider);
        onCloseEditor();
        return;
      }

      // Detected: open / create the profile editor (no setup block).
      setSetupProvider(null);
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

  if (setupProvider) {
    const label =
      setupRow?.label ?? PROVIDER_LABELS[setupProvider] ?? setupProvider;
    const setup =
      setupRow?.setupInstructions ??
      HARNESS_SETUP_INSTRUCTIONS[setupProvider] ??
      [];
    return (
      <main className="settings-page">
        <header className="settings-top">
          <div>
            <h2>Settings</h2>
            <p className="support">{label} setup</p>
          </div>
          <button
            type="button"
            className="btn ghost"
            onClick={() => setSetupProvider(null)}
          >
            Back
          </button>
        </header>
        <div className="settings-body settings-body-editor">
          <div className="settings-banner warn">
            <strong>Not detected on this Mac</strong>
            <span>
              Install and sign in to {label} first. The profile editor appears
              here once Agent Cowork can find it.
            </span>
          </div>
          {setup.length > 0 ? (
            <div className="settings-setup">
              <h3>Setup</h3>
              <ol>
                {setup.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
            </div>
          ) : null}
        </div>
      </main>
    );
  }

  if (editingConfig) {
    const detected = editingRow?.detected === true;
    const setup =
      editingRow?.setupInstructions ??
      HARNESS_SETUP_INSTRUCTIONS[editingConfig.provider] ??
      [];
    const deactivated = editingConfig.enabled === false;

    // Safety: if detection flipped off while editing, show setup only.
    if (!detected) {
      return (
        <main className="settings-page">
          <header className="settings-top">
            <div>
              <h2>Settings</h2>
              <p className="support">
                {editingRow?.label ?? editingConfig.name} setup
              </p>
            </div>
            <button type="button" className="btn ghost" onClick={onCloseEditor}>
              Back
            </button>
          </header>
          <div className="settings-body settings-body-editor">
            <div className="settings-banner warn">
              <strong>Not detected on this Mac</strong>
              <span>
                Finish installing this harness, then return here to edit the
                profile.
              </span>
            </div>
            {setup.length > 0 ? (
              <div className="settings-setup">
                <h3>Setup</h3>
                <ol>
                  {setup.map((step) => (
                    <li key={step}>{step}</li>
                  ))}
                </ol>
              </div>
            ) : null}
          </div>
        </main>
      );
    }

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
            // Close returns to the Settings overview (not chat).
            onBack={onCloseEditor}
            // Save / Enable leave Settings and restore the prior page.
            onClose={onReturnPrevious}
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
            One profile per coding agent. Setup appears when a harness is not
            detected; the profile editor appears when it is. Active toggles
            enable/disable without leaving this list.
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
                  const configured = Boolean(row.configId);
                  const canToggle =
                    configured &&
                    (row.status === "active" || row.status === "deactivated");
                  return (
                    <li key={row.provider} className="settings-harness-item">
                      <div className="settings-harness-row">
                        <button
                          type="button"
                          className="settings-harness-main"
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
                        </button>
                        {canToggle ? (
                          <button
                            type="button"
                            className={`settings-harness-status ${row.status}`}
                            disabled={busy}
                            title={
                              row.status === "active"
                                ? "Click to deactivate"
                                : "Click to enable"
                            }
                            onClick={(e) => {
                              e.preventDefault();
                              e.stopPropagation();
                              void toggleEnabled(row);
                            }}
                          >
                            {busy ? "Updating…" : row.statusLabel}
                          </button>
                        ) : (
                          <button
                            type="button"
                            className={`settings-harness-status ${row.status}`}
                            disabled={busy}
                            onClick={() => void openHarness(row)}
                          >
                            {busy ? "Opening…" : row.statusLabel}
                          </button>
                        )}
                      </div>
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
