import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { AgentConfiguration, UsageSnapshot } from "../../../shared/types";

interface Props {
  config: AgentConfiguration | null;
  /** Bump after session turns / harness switches so the header refreshes. */
  refreshKey?: number | string;
  onUsage?: (usage: UsageSnapshot | null) => void;
}

/** Quiet usage fetcher — visual surface lives in ChatShell header. */
export function BudgetPanel({ config, refreshKey = 0, onUsage }: Props) {
  const [usage, setUsage] = useState<UsageSnapshot | null>(null);

  useEffect(() => {
    if (!config) {
      setUsage(null);
      onUsage?.(null);
      return;
    }
    void api
      .getUsage(config.id)
      .then((u) => {
        setUsage(u);
        onUsage?.(u);
      })
      .catch(() => {
        setUsage(null);
        onUsage?.(null);
      });
  }, [config, refreshKey, onUsage]);

  // Kept mounted for data only; no separate card column.
  return (
    <span className="sr-only" aria-live="polite">
      {usage?.message ?? ""}
    </span>
  );
}
