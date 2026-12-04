import { useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import {
  HARNESS_MODELS_REFRESHED_EVENT,
  HARNESS_SETUP_INSTRUCTIONS,
  PROVIDER_LABELS,
  type AgentConfiguration,
  type HarnessOverviewRow,
  type HostIdentity,
  type ProviderKind,
} from "../../../shared/types";
import {
  loadNotifyOnChatComplete,
  saveNotifyOnChatComplete,
} from "../lib/localPrefs";
import {
  ensureNotificationPermission,
  notificationPermission,
} from "../lib/notifications";
import { ConfigEditor } from "./ConfigEditor";
import { HarnessLogo } from "./HarnessLogo";

interface Props {
  configs: AgentConfiguration[];
  dataDir: string;
  identity: HostIdentity | null;
  /** Provider segment from `/settings/:provider`, or null on `/settings`. */
  activeProvider: ProviderKind | null;
  editingConfig: AgentConfiguration | null;
  onOpenProvider: (provider: ProviderKind) => void;
  onCloseProvider: () => void;
  onEditConfig: (id: string) => void;
  onDeleted: (id: string) => void;
  onStateRefresh: () => void;
  /** Done — leave Settings entirely (restore prior chat route). */
  onClose: () => void;
}

export function SettingsPage({
  configs,
  dataDir,
  identity,
  activeProvider,
  editingConfig,
  onOpenProvider,
  onCloseProvider,
  onEditConfig,
  onDeleted,
  onStateRefresh,
  onClose,
}: Props) {
  const [harnesses, setHarnesses] = useState<HarnessOverviewRow[] | null>(null);
  const [harnessBusy, setHarnessBusy] = useState<ProviderKind | null>(null);
  const [harnessNote, setHarnessNote] = useState<string | null>(null);
  const [modelsRefreshing, setModelsRefreshing] = useState(false);
  const [modelsNote, setModelsNote] = useState<string | null>(null);
  const [notifyOnComplete, setNotifyOnComplete] = useState(() =>
    loadNotifyOnChatComplete(),
  );
  const [notifyNote, setNotifyNote] = useState<string | null>(null);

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
  }, []);

  const activeRow = useMemo(() => {
    if (!activeProvider || !harnesses) return null;
    return harnesses.find((r) => r.provider === activeProvider) ?? null;
  }, [activeProvider, harnesses]);

  // Deep-link `/settings/:provider` when detected: ensure a profile exists for the editor.
  useEffect(() => {
    if (!activeProvider || !activeRow) return;
    if (!activeRow.detected) return;
    if (editingConfig?.provider === activeProvider) return;
    if (activeRow.configId) {
      onEditConfig(activeRow.configId);
      return;
    }
    let cancelled = false;
    void api
      .createConfiguration(activeProvider, undefined, { enabled: false })
      .then((config) => {
        if (cancelled) return;
        onStateRefresh();
        onEditConfig(config.id);
        refreshOverview();
      })
      .catch((err) => {
        if (!cancelled) {
          setHarnessNote(err instanceof Error ? err.message : String(err));
        }
      });
    return () => {
      cancelled = true;
    };
  }, [activeProvider, activeRow?.detected, activeRow?.configId]);

  async function toggleEnabled(row: HarnessOverviewRow) {
    if (!row.configId) return;
    setHarnessBusy(row.provider);
    setHarnessNote(null);
    try {
      // Per-harness Active flag — sync every config for this provider so a
      // later chat delete / re-rank cannot leave Settings looking suddenly
      // Deactivated (or stuck Active after Deactivate).
      const nextEnabled = row.status !== "active";
      await api.setHarnessEnabled(row.provider, nextEnabled);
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
      onOpenProvider(row.provider);
      if (row.detected && (row.status === "not_configured" || !row.configId)) {
        const config = await api.createConfiguration(row.provider, undefined, {
          enabled: false,
        });
        onStateRefresh();
        onEditConfig(config.id);
        refreshOverview();
      } else if (row.detected && row.configId) {
        onEditConfig(row.configId);
      }
    } catch (err) {
      setHarnessNote(err instanceof Error ? err.message : String(err));
    } finally {
      setHarnessBusy(null);
    }
  }

  async function refreshAllModels() {
    setModelsRefreshing(true);
    setModelsNote(null);
    try {
      const catalog = await api.refreshAllHarnessModels();
      const providers = Object.keys(catalog.models ?? {});
      const errors = Object.entries(catalog.discovery ?? {})
        .filter(([, meta]) => Boolean(meta?.error))
        .map(([provider, meta]) => `${provider}: ${meta?.error}`);
      const total = providers.reduce(
        (sum, provider) =>
          sum + (catalog.models?.[provider as ProviderKind]?.length ?? 0),
        0,
      );
      setModelsNote(
        errors.length
          ? `Refreshed ${providers.length} harnesses (${total} models) with fallbacks — ${errors.join("; ")}.`
          : `Refreshed ${providers.length} harnesses (${total} models).`,
      );
      window.dispatchEvent(new CustomEvent(HARNESS_MODELS_REFRESHED_EVENT));
    } catch (err) {
      setModelsNote(err instanceof Error ? err.message : String(err));
    } finally {
      setModelsRefreshing(false);
    }
  }

  if (activeProvider) {
    const label =
      activeRow?.label ?? PROVIDER_LABELS[activeProvider] ?? activeProvider;
    const setup =
      activeRow?.setupInstructions ??
      HARNESS_SETUP_INSTRUCTIONS[activeProvider] ??
      [];
    const detected = activeRow?.detected === true;

    // Undetected → setup instructions only (no config editor).
    if (!detected) {
      return (
        <main className="settings-page">
          <header className="settings-top">
            <div>
              <h2>Settings</h2>
              <p className="support">{label} setup</p>
            </div>
            <button type="button" className="btn ghost" onClick={onCloseProvider}>
              Back
            </button>
          </header>
          <div className="settings-body settings-body-editor">
            <div className="settings-banner warn">
              <strong>
                {activeProvider === "cursor"
                  ? "Cursor agent CLI not configured"
                  : "Not detected on this Mac"}
              </strong>
              <span>
                {activeProvider === "cursor"
                  ? "Install the standalone Cursor agent CLI yourself and put it on PATH (or set agentPath). Login alone is not enough, and the Cursor app’s bundled agent-cli does not count. Agent Cowork does not install the CLI."
                  : `Install and sign in to ${label} first. The profile editor appears here once Agent Cowork can find it.`}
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

    if (!editingConfig || editingConfig.provider !== activeProvider) {
      return (
        <main className="settings-page">
          <header className="settings-top">
            <div>
              <h2>Settings</h2>
              <p className="support">{label} profile</p>
            </div>
            <button type="button" className="btn ghost" onClick={onCloseProvider}>
              Back
            </button>
          </header>
          <div className="settings-body">
            <p className="muted">Opening profile…</p>
          </div>
        </main>
      );
    }

    const deactivated = editingConfig.enabled === false;
    return (
      <main className="settings-page">
        <header className="settings-top">
          <div>
            <h2>Settings</h2>
            <p className="support">
              {activeRow?.label ?? editingConfig.name} profile
            </p>
          </div>
          <button type="button" className="btn ghost" onClick={onCloseProvider}>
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
              onDeleted(id);
              refreshOverview();
            }}
            // Close / Save / Enable → Settings overview (`/settings`), never `/chat`.
            onBack={onCloseProvider}
            onClose={onCloseProvider}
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
            One profile per coding agent. Setup appears when a harness CLI is
            not on PATH; the profile editor appears when a usable install is
            found. Active toggles enable/disable without leaving this list.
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
          <div className="settings-group settings-models-refresh">
            <div className="settings-pref-row">
              <div className="settings-pref-copy">
                <span>Refresh models</span>
                <span className="muted settings-pref-hint">
                  Re-fetch model catalogs for every harness. Bypasses the daily
                  cache used by chat and profile pickers.
                </span>
              </div>
              <button
                type="button"
                className="btn"
                disabled={modelsRefreshing}
                onClick={() => void refreshAllModels()}
              >
                {modelsRefreshing ? "Refreshing…" : "Refresh models"}
              </button>
            </div>
            {modelsNote ? (
              <p className="muted settings-dedupe-note">{modelsNote}</p>
            ) : null}
          </div>
        </section>

        <section className="settings-section">
          <h3>This computer</h3>
          <p className="settings-lede">
            Local identity and browser prefs for Agent Cowork on this machine.
            Nothing is synced remotely.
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
            <div className="settings-pref-row">
              <div className="settings-pref-copy">
                <span>Notify when a chat completes</span>
                <span className="muted settings-pref-hint">
                  Browser notification when a turn finishes (works in a
                  background tab). Off by default.
                </span>
              </div>
              <button
                type="button"
                className="settings-switch"
                role="switch"
                aria-checked={notifyOnComplete}
                aria-label="Notify when a chat completes"
                onClick={() => {
                  void (async () => {
                    const next = !notifyOnComplete;
                    setNotifyNote(null);
                    if (next) {
                      const perm = await ensureNotificationPermission();
                      if (perm === "unsupported") {
                        setNotifyNote(
                          "Notifications are not available in this browser.",
                        );
                        return;
                      }
                      if (perm !== "granted") {
                        setNotifyNote(
                          "Notification permission was denied. Enable it in the browser site settings, then try again.",
                        );
                        return;
                      }
                    }
                    saveNotifyOnChatComplete(next);
                    setNotifyOnComplete(next);
                    if (next && notificationPermission() === "granted") {
                      setNotifyNote(null);
                    }
                  })();
                }}
              >
                <span className="settings-switch-thumb" aria-hidden />
              </button>
            </div>
            {notifyNote ? (
              <p className="muted settings-dedupe-note">{notifyNote}</p>
            ) : null}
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
