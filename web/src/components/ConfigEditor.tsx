import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type {
  AgentConfiguration,
  AuthMode,
  ExecutionBackend,
  UsagePreferredSource,
  VendorAccountKind,
} from "../../../shared/types";
import {
  HARNESS_MODELS,
  PROVIDER_CAPABILITIES,
  PROVIDER_LABELS,
  normalizeHarnessModelId,
  type HarnessModelOption,
} from "../../../shared/types";

interface Props {
  config: AgentConfiguration;
  /** Settings embeds the full profile editor (chat no longer hosts config). */
  variant?: "sheet" | "settings";
  onSaved: () => void;
  onDeleted: () => void;
  /** After Save / successful Enable — leave the editor (Settings → prior page). */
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
  const [modelOptions, setModelOptions] = useState<HarnessModelOption[]>(
    HARNESS_MODELS[config.provider] ?? HARNESS_MODELS["claude-code"],
  );

  useEffect(() => {
    setDraft(config);
    setApiKey("");
    setAdminKey("");
    setMessage(null);
    void api.hasSecret(config.id, "apiKey").then(setHasApi);
    void api.hasSecret(config.id, "adminKey").then(setHasAdmin);
  }, [config]);

  useEffect(() => {
    let cancelled = false;
    const fallback =
      HARNESS_MODELS[draft.provider] ?? HARNESS_MODELS["claude-code"];
    setModelOptions(fallback);
    void api
      .harnessModels(draft.provider)
      .then((result) => {
        if (!cancelled && result.options?.length) {
          setModelOptions(result.options);
        }
      })
      .catch(() => {
        if (!cancelled) setModelOptions(fallback);
      });
    return () => {
      cancelled = true;
    };
  }, [draft.provider]);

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
      // Leave Settings / close the sheet — do not open a chat for this harness.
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
  const isAntigravity = draft.provider === "antigravity";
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
      // Enable matches Save: return to the prior page (never open a chat).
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
            placeholder="/path/to/project"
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
          <label>Vendor account kind</label>
          <select
            value={draft.usage.vendorAccountKind}
            onChange={(e) =>
              setDraft({
                ...draft,
                usage: {
                  ...draft.usage,
                  vendorAccountKind: e.target.value as VendorAccountKind,
                },
              })
            }
          >
            <option value="unknown">Unknown</option>
            <option value="personal_subscription">Personal subscription</option>
            <option value="console_org">Anthropic Console org</option>
            <option value="api_platform">OpenAI API platform</option>
            <option value="chatgpt_enterprise">ChatGPT Enterprise</option>
            <option value="cursor_team">Cursor Team / Enterprise</option>
            <option value="gemini_enterprise">
              Gemini Enterprise / Cloud PAYG
            </option>
          </select>
        </div>
        {isAntigravity ? (
          <div>
            <label>Agent mode</label>
            <select
              value={String(draft.settings.mode ?? "auto")}
              onChange={(e) => setSetting("mode", e.target.value)}
            >
              <option value="default">default</option>
              <option value="accept-edits">accept-edits</option>
              <option value="auto">auto</option>
              <option value="plan">plan</option>
            </select>
          </div>
        ) : null}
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
