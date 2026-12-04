import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { VendorDetectionHit } from "../../../shared/types";

interface Props {
  onDone: () => void;
}

export function FirstRun({ onDone }: Props) {
  const [hits, setHits] = useState<VendorDetectionHit[] | null>(null);
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [dataDir, setDataDir] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void (async () => {
      try {
        const [detected, dir] = await Promise.all([
          api.detectVendors(),
          api.dataDir(),
        ]);
        setHits(detected);
        setDataDir(dir.path);
        const initial: Record<string, boolean> = {};
        for (const hit of detected) initial[hit.provider] = true;
        setSelected(initial);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
        setHits([]);
      }
    })();
  }, []);

  async function finish(reuse: boolean) {
    setBusy(true);
    setError(null);
    try {
      const reuseProviderIds = reuse
        ? Object.entries(selected)
            .filter(([, on]) => on)
            .map(([id]) => id)
        : [];
      await api.completeFirstRun(reuseProviderIds);
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  }

  if (hits === null) {
    return (
      <div className="first-run">
        <div className="first-run-card">
          <div className="brand">Unified Agent Desktop</div>
          <h1>Scanning this machine…</h1>
          <p className="lede">
            Local CLI is detecting Claude Code, Codex, and Cursor configs.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="first-run">
      <div className="first-run-card">
        <div className="brand">Unified Agent Desktop</div>
        <h1>First-time setup</h1>
        <p className="lede">
          The <strong>local CLI</strong> found configs on this machine (or not).
          Choose what to reuse into app-local profiles. Nothing is synced in the
          background — vendor files stay untouched.
        </p>

        {hits.length === 0 ? (
          <div className="detect-card">
            <div />
            <div>
              <strong>No vendor configs found</strong>
              <p className="muted">
                Continuing with app-local configs under{" "}
                <span className="paths">{dataDir || "~/.agent-cowork"}</span>.
              </p>
            </div>
          </div>
        ) : (
          <div className="detect-list">
            {hits.map((hit) => (
              <label key={hit.provider} className="detect-card">
                <input
                  type="checkbox"
                  checked={Boolean(selected[hit.provider])}
                  onChange={(e) =>
                    setSelected((s) => ({
                      ...s,
                      [hit.provider]: e.target.checked,
                    }))
                  }
                />
                <div>
                  <strong>{hit.label}</strong>
                  <p className="muted">{hit.summary}</p>
                  <div className="paths">{hit.paths.join(" · ")}</div>
                </div>
              </label>
            ))}
          </div>
        )}

        {error ? (
          <p className="muted" style={{ color: "var(--danger)" }}>
            {error}
          </p>
        ) : null}

        <div className="toolbar">
          {hits.length > 0 ? (
            <button
              className="btn primary"
              disabled={busy}
              onClick={() => void finish(true)}
            >
              Reuse selected
            </button>
          ) : null}
          <button className="btn" disabled={busy} onClick={() => void finish(false)}>
            {hits.length > 0 ? "Skip — app-local only" : "Continue with app-local"}
          </button>
        </div>
      </div>
    </div>
  );
}
