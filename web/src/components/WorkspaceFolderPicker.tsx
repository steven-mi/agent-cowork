import { useState } from "react";
import { api } from "../lib/api";
import {
  formatWorkspacePath,
  workspaceFolderName,
} from "../lib/workspace";

interface Props {
  /** Path shown in the control (session or active default). */
  path?: string | null;
  disabled?: boolean;
  onApplied: (path: string | null) => void;
}

export function WorkspaceFolderPicker({
  path = null,
  disabled = false,
  onApplied,
}: Props) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const label = path
    ? workspaceFolderName(path) || path
    : "Select project folder";
  const display = formatWorkspacePath(path);

  async function browse() {
    if (disabled || busy) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api.browseWorkspace(path || null);
      if (result.cancelled) {
        return;
      }
      if (!result.path) {
        setError(
          result.available === false
            ? "Folder picker unavailable on this host."
            : "No folder selected.",
        );
        return;
      }
      onApplied(result.path);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="composer-workspace">
      <button
        type="button"
        className="composer-workspace-main"
        title={path || "Choose a project folder"}
        disabled={disabled || busy}
        onClick={() => void browse()}
      >
        <span className="composer-workspace-icon" aria-hidden>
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
        <span className="composer-workspace-copy">
          <span className="composer-workspace-name">{label}</span>
          <span className="composer-workspace-path">
            {display || "Opens the system folder picker"}
          </span>
        </span>
      </button>
      {error ? <p className="composer-workspace-error">{error}</p> : null}
    </div>
  );
}
