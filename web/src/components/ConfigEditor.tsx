import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type {
  AgentConfiguration,
  AuthMode,
  ExecutionBackend,
  UsagePreferredSource,
} from "../../../shared/types";
import {
  HARNESS_MODE_CLI,
  HARNESS_MODES,
  HARNESS_MODELS,
  HARNESS_MODELS_REFRESHED_EVENT,
  PROVIDER_CAPABILITIES,
  PROVIDER_LABELS,
  modeForStorage,
  normalizeHarnessModeId,
  normalizeHarnessModelId,
  type HarnessModelOption,
} from "../../../shared/types";

interface Props {
  config: AgentConfiguration;
  /** Settings embeds the full profile editor (chat no longer hosts config). */
  variant?: "sheet" | "settings";
  onSaved: () => void;
  onDeleted: () => void;
  /** After Save / successful Enable — leave the editor (Settings → `/settings`). */
  onClose: () => void;
  /** Settings Close / cancel — return to overview without leaving Settings. */
  onBack?: () => void;
}

export function ConfigEditor({
  config,
  variant = "sheet",
  onSaved,
  onDeleted,
  onClose,
  onBack,
}: Props) {
  const [draft, setDraft] = useState(config);
  const [apiKey, setApiKey] = useState("");
  const [adminKey, setAdminKey] = useState("");
  const [hasApi, setHasApi] = useState(false);
  const [hasAdmin, setHasAdmin] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [authBusy, setAuthBusy] = useState(false);
  const [authNote, setAuthNote] = useState<string | null>(null);
  const [authOk, setAuthOk] = useState<boolean | null>(null);
  const [cliAvailable, setCliAvailable] = useState<boolean | null>(null);
  const [modelOptions, setModelOptions] = useState<HarnessModelOption[]>(
    HARNESS_MODELS[config.provider] ?? HARNESS_MODELS["claude-code"],
  );
  const [modelRefreshing, setModelRefreshing] = useState(false);
  const [modelNote, setModelNote] = useState<string | null>(null);

  useEffect(() => {
    setDraft(config);
    setApiKey("");
    setAdminKey("");
    setMessage(null);
    setAuthNote(null);
    setAuthOk(null);
    setCliAvailable(null);
    void api.hasSecret(config.id, "apiKey").then(setHasApi);
    void api.hasSecret(config.id, "adminKey").then(setHasAdmin);
  }, [config]);

  useEffect(() => {
    if (config.provider !== "cursor") return;
    let cancelled = false;
    void api
      .cursorAuthStatus(config.id)
      .then((status) => {
        if (cancelled) return;
        setAuthOk(status.authenticated);
        setCliAvailable(status.cliAvailable !== false);
        setAuthNote(status.message);
      })
      .catch((err) => {
        if (cancelled) return;
        setAuthOk(false);
        setCliAvailable(false);
        setAuthNote(err instanceof Error ? err.message : String(err));
      });
    return () => {
      cancelled = true;
    };
  }, [config.id, config.provider]);

  async function refreshCursorAuth() {
    setAuthBusy(true);
    try {
      const status = await api.cursorAuthStatus(draft.id);
      setAuthOk(status.authenticated);
      setCliAvailable(status.cliAvailable !== false);
      setAuthNote(status.message);
    } catch (err) {
      setAuthOk(false);
      setCliAvailable(false);
      setAuthNote(err instanceof Error ? err.message : String(err));
    } finally {
      setAuthBusy(false);
    }
  }

  async function runCursorLogin() {
    setAuthBusy(true);
    setAuthNote("Opening browser login… finish signing in there.");
    try {
      const result = await api.cursorLogin(draft.id);
      setAuthOk(result.authenticated);
      setCliAvailable(result.cliAvailable !== false);
      setAuthNote(result.message || (result.authenticated ? "Logged in." : "Login incomplete."));
    } catch (err) {
      setAuthOk(false);
      setAuthNote(err instanceof Error ? err.message : String(err));
    } finally {
      setAuthBusy(false);
    }
  }

  useEffect(() => {
    let cancelled = false;
    const fallback =
      HARNESS_MODELS[draft.provider] ?? HARNESS_MODELS["claude-code"];
    setModelOptions(fallback);
    setModelNote(null);
    void api
      .harnessModels(draft.provider)
      .then((result) => {
        if (!cancelled && result.options?.length) {
          setModelOptions(result.options);
          if (result.cached && result.fetchedAt) {
            setModelNote("Cached model list (refreshes daily).");
          }
        }
      })
      .catch(() => {
        if (!cancelled) setModelOptions(fallback);
      });
    return () => {
      cancelled = true;
    };
  }, [draft.provider]);

  async function refreshModels() {
    setModelRefreshing(true);
    setModelNote(null);
    const fallback =
      HARNESS_MODELS[draft.provider] ?? HARNESS_MODELS["claude-code"];
    try {
      const result = await api.refreshHarnessModels(draft.provider);
      if (result.options?.length) {
        setModelOptions(result.options);
      } else {
        setModelOptions(fallback);
      }
      const count = result.options?.length ?? 0;
      setModelNote(
        result.error
          ? `Refreshed with fallback (${result.error}).`
          : `Refreshed ${count} models.`,
      );
      window.dispatchEvent(
        new CustomEvent(HARNESS_MODELS_REFRESHED_EVENT, {
          detail: { provider: draft.provider },
        }),
      );
    } catch (err) {
      setModelNote(err instanceof Error ? err.message : String(err));
    } finally {
      setModelRefreshing(false);
    }
  }

  function setSetting(key: string, value: string) {
    setDraft((d) => ({
      ...d,
      settings: { ...d.settings, [key]: value },
    }));
  }

  async function save() {
    setSaving(true);
    setMessage(null);
    try {
      let next: AgentConfiguration = {
        ...draft,
        updatedAt: new Date().toISOString(),
      };
      next = await api.upsertConfiguration(next);
      const modelResult = await api.setHarnessModel(
        next.provider,
        next.model ?? null,
        next.id,
      );
      if (modelResult.configuration) next = modelResult.configuration;
      const modeResult = await api.setHarnessMode(
        next.provider,
        modeForStorage(next.provider, next.mode ?? null),
        next.id,
      );
      if (modeResult.configuration) next = modeResult.configuration;
      if (apiKey.trim()) {
        next = await api.setSecret(draft.id, "apiKey", apiKey.trim());
        setApiKey("");
        setHasApi(true);
      }
      if (adminKey.trim()) {
        next = await api.setSecret(draft.id, "adminKey", adminKey.trim());
        setAdminKey("");
        setHasAdmin(true);
      }
      setDraft(next);
      setMessage("Saved.");
      onSaved();
      // Settings: return to `/settings` overview — never navigate to `/chat`.
      onClose();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  const caps = PROVIDER_CAPABILITIES[draft.provider];
  const binaryKey =
    draft.provider === "cursor"
      ? "agentPath"
      : "cliPath";
  const deactivated = draft.enabled === false;

  async function setEnabled(enabled: boolean) {
    setSaving(true);
    setMessage(null);
    try {
      const next = await api.upsertConfiguration({
        ...draft,
        enabled,
        updatedAt: new Date().toISOString(),
      });
      setDraft(next);
      setMessage(enabled ? "Enabled for chat." : "Deactivated.");
      onSaved();
      // Enable matches Save: return to Settings overview (never `/chat`).
      if (enabled) onClose();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className={variant === "settings" ? "editor-settings" : "editor-sheet"}>
      <div className="sheet-head">
        <strong>{PROVIDER_LABELS[draft.provider]}</strong>
        <button
          className="btn ghost"
          onClick={() => (variant === "settings" && onBack ? onBack() : onClose())}
        >
          Close
        </button>
      </div>

      <div className="cap-row">
        <span>Chat via local CLI</span>
        <span>Usage APIs gated by account</span>
        {caps.configReadWrite ? <span>Saved on disk</span> : null}
      </div>

      {draft.provider === "cursor" ? (
        <div className="settings-banner warn" style={{ marginBottom: 12 }}>
          <strong>
            {cliAvailable === false
              ? "Cursor agent CLI required"
              : "Cursor authentication"}
          </strong>
          <span>
            {cliAvailable === false
              ? "Install the standalone Cursor agent CLI yourself and put it on PATH (or set agentPath below). Agent Cowork does not install it, and the Cursor app’s bundled agent-cli does not count."
              : authOk === true
                ? "CLI reports authenticated on this Mac."
                : authOk === false
                  ? "CLI found, but not authenticated yet. Run login below (opens your browser), or set CURSOR_API_KEY / API key. Login does not install the CLI."
                  : "Checking CLI auth status…"}
          </span>
          {authNote ? (
            <code className="settings-auth-note">{authNote}</code>
          ) : null}
          <div className="settings-auth-actions">
            {cliAvailable !== false ? (
              <button
                type="button"
                className="btn primary"
                disabled={authBusy}
                onClick={() => void runCursorLogin()}
              >
                {authBusy ? "Working…" : "Run agent login"}
              </button>
            ) : null}
            <button
              type="button"
              className="btn"
              disabled={authBusy}
              onClick={() => void refreshCursorAuth()}
            >
              Check status
            </button>
          </div>
        </div>
      ) : null}

      <div className="form-grid">
        <div>
          <label>Name</label>
          <input
            value={draft.name}
            onChange={(e) => setDraft({ ...draft, name: e.target.value })}
          />
        </div>
        <div>
          <label>Workspace path</label>
          <input
            value={draft.workspacePath ?? ""}
            onChange={(e) =>
              setDraft({
                ...draft,
                workspacePath: e.target.value || undefined,
              })
            }
            placeholder="Empty = No folder (conversation only)"
          />
        </div>
        <div>
          <label>Model</label>
          <select
            value={normalizeHarnessModelId(draft.model)}
            onChange={(e) => {
              const value = e.target.value;
              setDraft({
                ...draft,
                model:
                  !value || value === "default" ? undefined : value,
              });
            }}
          >
            {modelOptions.map((opt) => (
              <option key={opt.id} value={opt.id}>
                {opt.label}
              </option>
            ))}
            {draft.model &&
            normalizeHarnessModelId(draft.model) !== "default" &&
            !modelOptions.some((o) => o.id === draft.model) ? (
              <option value={draft.model}>{draft.model}</option>
            ) : null}
          </select>
          <div className="settings-model-actions">
            <button
              type="button"
              className="btn"
              disabled={modelRefreshing}
              onClick={() => void refreshModels()}
            >
              {modelRefreshing ? "Refreshing…" : "Refresh models"}
            </button>
            {modelNote ? (
              <span className="muted settings-model-note">{modelNote}</span>
            ) : null}
          </div>
        </div>
        <div>
          <label>Agent mode</label>
          {HARNESS_MODE_CLI[draft.provider]?.wired ? (
            <select
              value={normalizeHarnessModeId(
                draft.provider,
                draft.mode ??
                  (draft.provider === "claude-code"
                    ? (draft.settings.permissionMode as string | undefined)
                    : (draft.settings.mode as string | undefined)),
              )}
              onChange={(e) => {
                const stored = modeForStorage(draft.provider, e.target.value);
                setDraft({
                  ...draft,
                  mode: stored ?? undefined,
                });
              }}
            >
              {(HARNESS_MODES[draft.provider] ?? []).map((opt) => (
                <option key={opt.id} value={opt.id}>
                  {opt.label}
                </option>
              ))}
            </select>
          ) : (
            <>
              <select value="n/a" disabled>
                <option value="n/a">N/A</option>
              </select>
              <p className="field-hint">
                {HARNESS_MODE_CLI[draft.provider]?.reason ||
                  "This harness has no agent mode CLI flag."}
              </p>
            </>
          )}
        </div>
        <div>
          <label>Binary / CLI</label>
          <input
            value={String(draft.settings[binaryKey] ?? "")}
            onChange={(e) => setSetting(binaryKey, e.target.value)}
          />
        </div>
        <div>
          <label>Execution backend</label>
          <select
            value={draft.executionBackend}
            onChange={(e) =>
              setDraft({
                ...draft,
                executionBackend: e.target.value as ExecutionBackend,
              })
            }
          >
            <option value="local_cli">Local CLI</option>
            <option value="cloud_runner">Cloud runner</option>
            <option value="none">None yet</option>
          </select>
        </div>
        <div>
          <label>Auth mode</label>
          <select
            value={draft.authMode}
            onChange={(e) =>
              setDraft({ ...draft, authMode: e.target.value as AuthMode })
            }
          >
            <option value="subscription_login">Subscription login (CLI)</option>
            <option value="api_key">API key</option>
            <option value="admin_key">Admin / Analytics key</option>
          </select>
        </div>
        <div>
          <label>Preferred usage source</label>
          <select
            value={draft.usage.preferredSource}
            onChange={(e) =>
              setDraft({
                ...draft,
                usage: {
                  ...draft.usage,
                  preferredSource: e.target.value as UsagePreferredSource,
                },
              })
            }
          >
            <option value="vendor_admin">Vendor Admin / Analytics API</option>
            <option value="session_stream">Session stream estimates</option>
            <option value="deep_link">Deep-link to dashboard</option>
          </select>
        </div>
        <div>
          <label>API key {hasApi ? "(stored)" : ""}</label>
          <input
            type="password"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder={hasApi ? "Enter to replace" : "Optional"}
            autoComplete="off"
          />
        </div>
        <div>
          <label>Admin / Analytics key {hasAdmin ? "(stored)" : ""}</label>
          <input
            type="password"
            value={adminKey}
            onChange={(e) => setAdminKey(e.target.value)}
            placeholder={hasAdmin ? "Enter to replace" : "For live usage APIs"}
            autoComplete="off"
          />
        </div>
        {draft.importedFrom ? (
          <p className="muted">
            Imported via {draft.importedFrom.via} from {draft.importedFrom.path}
          </p>
        ) : null}
      </div>

      <div className="toolbar" style={{ marginTop: 12 }}>
        <button className="btn primary" disabled={saving} onClick={() => void save()}>
          Save
        </button>
        {deactivated ? (
          <button
            className="btn primary"
            disabled={saving}
            onClick={() => void setEnabled(true)}
          >
            Enable
          </button>
        ) : (
          <button
            className="btn"
            disabled={saving}
            onClick={() => void setEnabled(false)}
          >
            Deactivate
          </button>
        )}
        {hasApi ? (
          <button
            className="btn"
            onClick={() =>
              void api.clearSecret(draft.id, "apiKey").then(() => {
                setHasApi(false);
                onSaved();
              })
            }
          >
            Clear API key
          </button>
        ) : null}
        {hasAdmin ? (
          <button
            className="btn"
            onClick={() =>
              void api.clearSecret(draft.id, "adminKey").then(() => {
                setHasAdmin(false);
                onSaved();
              })
            }
          >
            Clear admin key
          </button>
        ) : null}
        <button
          className="btn danger"
          onClick={() => {
            if (confirm(`Delete “${draft.name}”?`)) {
              void api.deleteConfiguration(draft.id).then(onDeleted);
            }
          }}
        >
          Delete
        </button>
      </div>
      {message ? <p className="muted">{message}</p> : null}
    </div>
  );
}
