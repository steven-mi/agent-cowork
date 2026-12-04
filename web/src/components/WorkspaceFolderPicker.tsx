import { useEffect, useState } from "react";
import { api } from "../lib/api";
import {
  formatWorkspacePath,
  workspaceFolderName,
} from "../lib/workspace";

interface Props {
  /** Path shown in the control (session or active default). */
  path?: string | null;
  disabled?: boolean;
  /** Compact strip for the composer dock. */
  variant?: "composer" | "sidebar";
  onApplied: (path: string | null) => void;
}

export function WorkspaceFolderPicker({
  path = null,
  disabled = false,
  variant = "composer",
  onApplied,
}: Props) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(path ?? "");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!editing) {
      setDraft(path ?? "");
      setError(null);
    }
  }, [path, editing]);

  const label = path
    ? workspaceFolderName(path) || path
    : "Select project folder";
  const display = formatWorkspacePath(path);

  async function apply(next: string | null) {
    setBusy(true);
    setError(null);
    try {
      const result = await api.setWorkspace(next);
      setDraft(result.path ?? "");
      setEditing(false);
      onApplied(result.path);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function browse() {
    setBusy(true);
    setError(null);
    try {
      const result = await api.browseWorkspace(draft || path || null);
      if (result.cancelled || !result.path) {
        setError("Folder picker unavailable — paste a path and press Enter.");
        setEditing(true);
        return;
      }
      setDraft(result.path);
      setEditing(false);
      onApplied(result.path);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setEditing(true);
    } finally {
      setBusy(false);
    }
  }

  const rootClass =
    variant === "composer" ? "composer-workspace" : "sidebar-workspace";

  return (
    <div className={rootClass}>
      {variant === "sidebar" ? (
        <div className="sidebar-workspace-label">Project folder</div>
      ) : null}

      {editing ? (
        <div
          className={
            variant === "composer"
              ? "composer-workspace-edit"
              : "sidebar-workspace-edit"
          }
        >
          <input
            className={
              variant === "composer"
                ? "composer-workspace-input"
                : "sidebar-workspace-input"
            }
            type="text"
            value={draft}
            placeholder="/path/to/project"
            disabled={disabled || busy}
            autoFocus
            aria-label="Project folder path"
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                e.preventDefault();
                void apply(draft.trim() || null);
              }
              if (e.key === "Escape") {
                e.preventDefault();
                setEditing(false);
                setDraft(path ?? "");
                setError(null);
              }
            }}
          />
          <div
            className={
              variant === "composer"
                ? "composer-workspace-edit-actions"
                : "sidebar-workspace-edit-actions"
            }
          >
            <button
              type="button"
              className={`btn ghost ${
                variant === "composer"
                  ? "composer-workspace-action"
                  : "sidebar-workspace-action"
              }`}
              disabled={disabled || busy}
              onClick={() => void browse()}
            >
              Browse
            </button>
            <button
              type="button"
              className={`btn primary ${
                variant === "composer"
                  ? "composer-workspace-action"
                  : "sidebar-workspace-action"
              }`}
              disabled={disabled || busy}
              onClick={() => void apply(draft.trim() || null)}
            >
              Set
            </button>
          </div>
        </div>
      ) : (
        <div
          className={
            variant === "composer"
              ? "composer-workspace-row"
              : "sidebar-workspace-row"
          }
        >
          <button
            type="button"
            className={
              variant === "composer"
                ? "composer-workspace-main"
                : "sidebar-workspace-main"
            }
            title={path || "Choose a project folder"}
            disabled={disabled || busy}
            onClick={() => setEditing(true)}
          >
            <span
              className={
                variant === "composer"
                  ? "composer-workspace-icon"
                  : "sidebar-workspace-icon"
              }
              aria-hidden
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
              >
                <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z" />
              </svg>
            </span>
            <span
              className={
                variant === "composer"
                  ? "composer-workspace-copy"
                  : "sidebar-workspace-copy"
              }
            >
              <span
                className={
                  variant === "composer"
                    ? "composer-workspace-name"
                    : "sidebar-workspace-name"
                }
              >
                {label}
              </span>
              {variant === "sidebar" ? (
                <span className="sidebar-workspace-path">
                  {display || "Used for new chats"}
                </span>
              ) : (
                <span className="composer-workspace-path">
                  {display || "Project for this chat"}
                </span>
              )}
            </span>
          </button>
          <button
            type="button"
            className="icon-btn"
            aria-label="Browse for project folder"
            title="Browse"
            disabled={disabled || busy}
            onClick={() => void browse()}
          >
            <svg
              width="15"
              height="15"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.6"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden
            >
              <path d="M9 3H5a2 2 0 0 0-2 2v4" />
              <path d="M15 3h4a2 2 0 0 1 2 2v4" />
              <path d="M9 21H5a2 2 0 0 1-2-2v-4" />
              <path d="M15 21h4a2 2 0 0 0 2-2v-4" />
            </svg>
          </button>
        </div>
      )}
      {error ? (
        <p
          className={
            variant === "composer"
              ? "composer-workspace-error"
              : "sidebar-workspace-error"
          }
        >
          {error}
        </p>
      ) : null}
    </div>
  );
}
