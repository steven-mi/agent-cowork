import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../lib/api";
import {
  PROVIDER_LABELS,
  type ProviderKind,
  type UsageAnalyticsDetail,
  type UsageAnalyticsOverview,
  type UsageAnalyticsRow,
  type UsageAnalyticsWindow,
  type UsageDayBucket,
  type UsageSnapshot,
} from "../../../shared/types";
import { HarnessLogo } from "./HarnessLogo";

interface Props {
  /** Focused harness from `/usage/:provider`, or null on overview. */
  provider: ProviderKind | null;
  onOpenProvider: (provider: ProviderKind) => void;
  /** Detail → overview, or overview → leave Usage. */
  onBack: () => void;
  /** Empty-state CTA → Settings harnesses. */
  onOpenSettings?: () => void;
  onEditHarness: (provider: ProviderKind) => void;
}

const WINDOWS: Array<{ id: UsageAnalyticsWindow; label: string }> = [
  { id: "cycle", label: "This cycle" },
  { id: "7d", label: "Last 7 days" },
  { id: "30d", label: "Last 30 days" },
];

function sourceChip(source: UsageSnapshot["source"]): string {
  switch (source) {
    case "vendor_admin":
      return "Admin";
    case "session_stream":
      return "Session";
    case "deep_link_only":
      return "Vendor link";
    case "stub":
    default:
      return "Stub";
  }
}

function formatTokens(n?: number): string {
  if (n == null) return "—";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M tok`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k tok`;
  return `${n} tok`;
}

function formatSpend(amount?: number, currency = "USD"): string {
  if (amount == null) return "—";
  if (currency === "USD") return `$${amount.toFixed(2)}`;
  return `${currency} ${amount.toFixed(2)}`;
}

function absoluteSecondary(row: UsageAnalyticsRow): string {
  if (row.spent != null) return formatSpend(row.spent, row.currency);
  const total =
    (row.tokensIn ?? 0) + (row.tokensOut ?? 0) ||
    (row.tokensIn ?? row.tokensOut);
  if (total != null && total > 0) return formatTokens(total);
  return "—";
}

function seriesTotals(series: UsageDayBucket[]): {
  tokens: number;
  spent: number;
  hasSpend: boolean;
} {
  let tokens = 0;
  let spent = 0;
  let hasSpend = false;
  for (const day of series) {
    tokens += (day.tokensIn ?? 0) + (day.tokensOut ?? 0);
    if (day.spent != null) {
      hasSpend = true;
      spent += day.spent;
    }
  }
  return { tokens, spent, hasSpend };
}

function formatAsOf(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}

function TrendChart({
  series,
  metric,
}: {
  series: UsageDayBucket[];
  metric: "tokens" | "spend";
}) {
  const values = series.map((d) =>
    metric === "spend"
      ? d.spent ?? 0
      : (d.tokensIn ?? 0) + (d.tokensOut ?? 0),
  );
  const max = Math.max(...values, 1);
  const summary =
    metric === "spend"
      ? `Spend over ${series.length} days; peak ${formatSpend(max)}.`
      : `Tokens over ${series.length} days; peak ${formatTokens(max)}.`;

  return (
    <div className="usage-trend">
      <div
        className="usage-trend-chart"
        role="img"
        aria-label={summary}
      >
        {series.map((day, i) => {
          const v = values[i] ?? 0;
          const h = Math.max(2, Math.round((v / max) * 100));
          return (
            <div key={day.date} className="usage-trend-col" title={`${day.date}: ${v}`}>
              <span
                className="usage-trend-bar"
                style={{ height: `${h}%` }}
              />
            </div>
          );
        })}
      </div>
      <p className="usage-trend-summary muted">{summary}</p>
    </div>
  );
}

export function UsagePage({
  provider,
  onOpenProvider,
  onBack,
  onOpenSettings,
  onEditHarness,
}: Props) {
  const [windowId, setWindowId] = useState<UsageAnalyticsWindow>("cycle");
  const [overview, setOverview] = useState<UsageAnalyticsOverview | null>(null);
  const [detail, setDetail] = useState<UsageAnalyticsDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [metric, setMetric] = useState<"tokens" | "spend">("tokens");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      if (provider) {
        const next = await api.usageAnalyticsDetail(provider, windowId);
        setDetail(next);
        setOverview(null);
        const totals = seriesTotals(next.series);
        if (!totals.hasSpend && metric === "spend") setMetric("tokens");
      } else {
        const next = await api.usageAnalytics(windowId);
        setOverview(next);
        setDetail(null);
        const totals = seriesTotals(next.series);
        if (!totals.hasSpend && metric === "spend") setMetric("tokens");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, [provider, windowId, metric]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // Light poll while Usage is open (~60s).
  useEffect(() => {
    const id = window.setInterval(() => {
      void refresh();
    }, 60_000);
    return () => window.clearInterval(id);
  }, [refresh]);

  const gapRows = useMemo(() => {
    const rows = overview?.rows ?? [];
    return rows.filter(
      (r) => r.source === "stub" || r.source === "deep_link_only",
    );
  }, [overview]);

  const spendAvailable = useMemo(() => {
    const series = provider ? detail?.series : overview?.series;
    return series ? seriesTotals(series).hasSpend : false;
  }, [provider, detail, overview]);

  if (provider) {
    const label = PROVIDER_LABELS[provider] ?? provider;
    if (!detail) {
      return (
        <main className="settings-page usage-page">
          <header className="settings-top">
            <div>
              <h2>Usage</h2>
              <p className="support">
                <span className="usage-detail-brand">
                  <HarnessLogo provider={provider} size={18} />
                  {label}
                </span>
              </p>
            </div>
            <button type="button" className="btn ghost" onClick={onBack}>
              Back to Usage
            </button>
          </header>
          <div className="settings-body">
            {error ? <p className="muted">{error}</p> : <p className="muted">Loading…</p>}
          </div>
        </main>
      );
    }
    const snap = detail.snapshot;
    const pct = snap.percentUsed;
    return (
      <main className="settings-page usage-page">
        <header className="settings-top">
          <div>
            <h2>Usage</h2>
            <p className="support">
              <span className="usage-detail-brand">
                <HarnessLogo provider={provider} size={18} />
                {label}
              </span>
            </p>
          </div>
          <button type="button" className="btn ghost" onClick={onBack}>
            Back to Usage
          </button>
        </header>

        <div className="settings-body">
          <WindowControl value={windowId} onChange={setWindowId} />
          {error ? <p className="muted">{error}</p> : null}

          <section className="settings-section">
            <h3>Utilisation</h3>
            <p className="settings-lede">
              {snap.message ||
                "Cycle utilisation for this harness. Figures follow the preferred source."}
            </p>
            <div className="usage-util-block">
              <div className="usage-util-pct">
                {pct != null ? `${pct}%` : "—"}
              </div>
              <div
                className="usage-meter"
                role="meter"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={pct ?? 0}
                aria-valuetext={pct != null ? `${pct}% used` : "Unknown"}
              >
                <span style={{ width: `${Math.min(pct ?? 0, 100)}%` }} />
              </div>
              <div className="usage-util-meta">
                <span>
                  {formatTokens(
                    (snap.tokensIn ?? 0) + (snap.tokensOut ?? 0) ||
                      snap.tokensIn ||
                      snap.tokensOut,
                  )}
                  {snap.tokensIn != null || snap.tokensOut != null
                    ? ` · ${snap.tokensIn ?? 0} in / ${snap.tokensOut ?? 0} out`
                    : ""}
                </span>
                <span>
                  {sourceChip(snap.source)} · {snap.confidence} confidence
                </span>
                <span className="muted">as of {formatAsOf(snap.asOf)}</span>
              </div>
            </div>
          </section>

          <section className="settings-section">
            <div className="usage-section-head">
              <h3>Trend</h3>
              <div className="usage-segment" role="group" aria-label="Trend metric">
                <button
                  type="button"
                  className={metric === "tokens" ? "active" : ""}
                  onClick={() => setMetric("tokens")}
                >
                  Tokens
                </button>
                <button
                  type="button"
                  className={metric === "spend" ? "active" : ""}
                  disabled={!spendAvailable}
                  title={
                    spendAvailable
                      ? undefined
                      : "Spend unavailable until Admin APIs report USD"
                  }
                  onClick={() => setMetric("spend")}
                >
                  Spend
                </button>
              </div>
            </div>
            <TrendChart series={detail.series} metric={metric} />
          </section>

          <section className="settings-section">
            <h3>This app’s sessions</h3>
            <p className="settings-lede">
              Recent chats on this harness from local history — no new vendor
              call.
            </p>
            {detail.sessions.length === 0 ? (
              <p className="muted">No sessions with this harness yet.</p>
            ) : (
              <table className="usage-sessions">
                <thead>
                  <tr>
                    <th>Title</th>
                    <th>When</th>
                    <th>Tokens</th>
                    <th>Spend</th>
                  </tr>
                </thead>
                <tbody>
                  {detail.sessions.map((s) => (
                    <tr key={s.sessionId}>
                      <td title={s.title}>{s.title}</td>
                      <td>{formatAsOf(s.updatedAt)}</td>
                      <td>
                        {s.tokensIn != null || s.tokensOut != null
                          ? formatTokens(
                              (s.tokensIn ?? 0) + (s.tokensOut ?? 0),
                            )
                          : "—"}
                      </td>
                      <td>
                        {s.sessionSpent != null
                          ? formatSpend(s.sessionSpent)
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>

          <section className="settings-section">
            <h3>Source &amp; actions</h3>
            <div className="usage-actions">
              <p className="settings-lede" style={{ margin: 0 }}>
                Preferred source is set on the harness profile.{" "}
                <button
                  type="button"
                  className="linkish"
                  onClick={() => onEditHarness(provider)}
                >
                  Edit in profile
                </button>
              </p>
              <div className="toolbar">
                {detail.deepLinkUrl ? (
                  <a
                    className="btn primary"
                    href={detail.deepLinkUrl}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Open vendor usage
                  </a>
                ) : null}
                <button
                  type="button"
                  className="btn ghost"
                  disabled={loading}
                  onClick={() => void refresh()}
                >
                  Refresh
                </button>
              </div>
              <p className="muted">
                Admin readable:{" "}
                {detail.capabilities.officialReadable ? "key stored" : "missing"}
                {" · "}
                Session readable:{" "}
                {detail.capabilities.sessionReadable ? "yes" : "no"}
                {detail.capabilities.deepLinkOnly
                  ? " · deep-link only for personal plans"
                  : ""}
              </p>
            </div>
          </section>
        </div>
      </main>
    );
  }

  return (
    <main className="settings-page usage-page">
      <header className="settings-top">
        <div>
          <h2>Usage</h2>
          <p className="support">
            Cycle utilisation across Active harnesses. Figures follow each
            profile’s preferred source.
          </p>
        </div>
        <button type="button" className="btn ghost" onClick={onBack}>
          Done
        </button>
      </header>

      <div className="settings-body">
        <WindowControl value={windowId} onChange={setWindowId} />

        {error ? <p className="muted">{error}</p> : null}

        <section className="settings-section">
          <div className="usage-section-head">
            <h3>Utilisation</h3>
            <button
              type="button"
              className="btn ghost"
              disabled={loading}
              onClick={() => void refresh()}
            >
              Refresh
            </button>
          </div>
          {loading && !overview ? (
            <p className="muted">Loading…</p>
          ) : !overview || overview.rows.length === 0 ? (
            <div className="usage-empty">
              <p>
                Configure a harness before usage can appear.
              </p>
              <button
                type="button"
                className="btn primary"
                onClick={() => onOpenSettings?.()}
              >
                Open Harnesses
              </button>
            </div>
          ) : (
            <ul className="usage-stack">
              {overview.rows.map((row) => (
                <li key={row.provider}>
                  <button
                    type="button"
                    className="usage-stack-row"
                    onClick={() => onOpenProvider(row.provider)}
                  >
                    <span className="usage-stack-leading">
                      <HarnessLogo provider={row.provider} size={18} />
                      <span className="name">{row.label}</span>
                    </span>
                    <span
                      className="usage-meter"
                      role="meter"
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={row.percentUsed}
                      aria-valuetext={`${row.percentUsed}% used`}
                    >
                      <span
                        style={{ width: `${Math.min(row.percentUsed, 100)}%` }}
                      />
                    </span>
                    <span className="usage-stack-pct">{row.percentUsed}%</span>
                    <span className="usage-stack-abs">
                      {absoluteSecondary(row)}
                    </span>
                    <span className={`usage-chip source-${row.source}`}>
                      {sourceChip(row.source)}
                    </span>
                    <span className="usage-chevron" aria-hidden>
                      ›
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          {overview ? (
            <p className="muted usage-asof">as of {formatAsOf(overview.asOf)}</p>
          ) : null}
        </section>

        {overview && overview.rows.length > 0 ? (
          <section className="settings-section">
            <div className="usage-section-head">
              <h3>Combined trend</h3>
              <div
                className="usage-segment"
                role="group"
                aria-label="Trend metric"
              >
                <button
                  type="button"
                  className={metric === "tokens" ? "active" : ""}
                  onClick={() => setMetric("tokens")}
                >
                  Tokens
                </button>
                <button
                  type="button"
                  className={metric === "spend" ? "active" : ""}
                  disabled={!spendAvailable}
                  title={
                    spendAvailable
                      ? undefined
                      : "Spend unavailable until Admin APIs report USD"
                  }
                  onClick={() => setMetric("spend")}
                >
                  Spend
                </button>
              </div>
            </div>
            <p className="settings-lede">
              Session-estimated tokens across Active harnesses for the selected
              window.
            </p>
            <TrendChart series={overview.series} metric={metric} />
          </section>
        ) : null}

        {gapRows.length > 0 ? (
          <section className="settings-section">
            <h3>Gaps &amp; honesty</h3>
            <p className="settings-lede">
              These harnesses are deep-link-only or stub — not Admin-backed.
              Personal plans rarely expose live spend APIs.
            </p>
            <ul className="usage-gaps">
              {gapRows.map((row) => (
                <li key={row.provider}>
                  <span className="usage-stack-leading">
                    <HarnessLogo provider={row.provider} size={16} />
                    <span>{row.label}</span>
                    <span className={`usage-chip source-${row.source}`}>
                      {sourceChip(row.source)}
                    </span>
                  </span>
                  {row.deepLinkUrl ? (
                    <a
                      className="btn ghost"
                      href={row.deepLinkUrl}
                      target="_blank"
                      rel="noreferrer"
                    >
                      Open vendor usage
                    </a>
                  ) : null}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
      </div>
    </main>
  );
}

function WindowControl({
  value,
  onChange,
}: {
  value: UsageAnalyticsWindow;
  onChange: (w: UsageAnalyticsWindow) => void;
}) {
  return (
    <div className="usage-segment usage-window" role="group" aria-label="Time window">
      {WINDOWS.map((w) => (
        <button
          key={w.id}
          type="button"
          className={value === w.id ? "active" : ""}
          onClick={() => onChange(w.id)}
        >
          {w.label}
        </button>
      ))}
    </div>
  );
}
