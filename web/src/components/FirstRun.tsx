import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { VendorDetectionHit } from "../../../shared/types";
import { LogoMark } from "./LogoMark";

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
        <div className="first-run-inner">
          <h1 className="brand-mark">
            <LogoMark size={32} className="brand-mark-icon" />
            <span>Agent Cowork</span>
          </h1>
          <p className="lede">
            Looking for Claude Code, Codex, Cursor, Antigravity, and Pi on this
            machine…
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="first-run">
      <div className="first-run-inner">
        <h1 className="brand-mark">
          <LogoMark size={32} className="brand-mark-icon" />
          <span>Agent Cowork</span>
        </h1>
        <p className="lede">
          One calm place for your coding agents. Reuse configs already on this
          machine, or start fresh with app-local profiles. Nothing syncs in the
          background.
        </p>

        <div className="detect-block">
          {hits.length === 0 ? (
            <p className="muted">
              No vendor configs found. We’ll use app-local storage
              {dataDir ? (
                <>
                  {" "}
                  under <span className="paths">{dataDir}</span>
                </>
              ) : null}
              .
            </p>
          ) : (
            hits.map((hit) => (
              <label key={hit.provider} className="detect-row">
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
                  <p className="muted" style={{ margin: "4px 0 0" }}>
                    {hit.summary}
                  </p>
                  <div className="paths">{hit.paths.join(" · ")}</div>
                </div>
              </label>
            ))
          )}
        </div>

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
          <button
            className="btn"
            disabled={busy}
            onClick={() => void finish(false)}
          >
            {hits.length > 0 ? "Skip — app-local only" : "Continue"}
          </button>
        </div>
      </div>
    </div>
  );
}
