import type {
  ActiveWorkspace,
  AdapterStatus,
  AgentConfiguration,
  AppState,
  ChatRole,
  ChatSearchResult,
  ChatSession,
  ChatSessionSummary,
  CliStatus,
  HarnessBudgetSummary,
  HarnessModeCliMeta,
  HarnessModeOption,
  HarnessModelDiscovery,
  HarnessOverview,
  HostIdentity,
  ProviderKind,
  UsageAnalyticsDetail,
  UsageAnalyticsOverview,
  UsageAnalyticsWindow,
  UsageSnapshot,
  VendorDetectionHit,
} from "../../../shared/types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: {
      "content-type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    const text = await res.text();
    let message = text || `Request failed: ${res.status}`;
    try {
      const parsed = JSON.parse(text) as { detail?: unknown };
      if (typeof parsed.detail === "string" && parsed.detail.trim()) {
        message = parsed.detail;
      }
    } catch {
      /* keep raw text */
    }
    throw new Error(message);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => request<CliStatus & { dataDir?: string }>("/api/health"),
  detectVendors: () => request<VendorDetectionHit[]>("/api/vendors/detect"),
  harnessOverview: () => request<HarnessOverview>("/api/harnesses"),
  getState: () => request<AppState>("/api/state"),
  dataDir: () => request<{ path: string }>("/api/data-dir"),
  completeFirstRun: (reuseProviderIds: string[]) =>
    request<AppState>("/api/first-run", {
      method: "POST",
      body: JSON.stringify({ reuseProviderIds }),
    }),
  upsertConfiguration: (config: AgentConfiguration) =>
    request<AgentConfiguration>("/api/configurations", {
      method: "PUT",
      body: JSON.stringify(config),
    }),
  createConfiguration: (
    provider: ProviderKind,
    name?: string,
    opts?: { enabled?: boolean },
  ) =>
    request<AgentConfiguration>("/api/configurations/new", {
      method: "POST",
      body: JSON.stringify({
        provider,
        name,
        ...(opts?.enabled === undefined ? {} : { enabled: opts.enabled }),
      }),
    }),
  deleteConfiguration: (id: string) =>
    request<{ ok: boolean }>(`/api/configurations/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),
  dedupeConfigurations: () =>
    request<{ ok: boolean; removedIds: string[]; state: AppState }>(
      "/api/configurations/dedupe",
      { method: "POST" },
    ),
  setSecret: (
    configurationId: string,
    kind: "apiKey" | "adminKey",
    value: string,
  ) =>
    request<AgentConfiguration>("/api/secrets", {
      method: "POST",
      body: JSON.stringify({ configurationId, kind, value }),
    }),
  clearSecret: (configurationId: string, kind: "apiKey" | "adminKey") =>
    request<AgentConfiguration>("/api/secrets", {
      method: "DELETE",
      body: JSON.stringify({ configurationId, kind }),
    }),
  hasSecret: (configurationId: string, kind: "apiKey" | "adminKey") =>
    request<{ present: boolean }>("/api/secrets/has", {
      method: "POST",
      body: JSON.stringify({ configurationId, kind }),
    }).then((r) => r.present),
  getUsage: (configurationId: string) =>
    request<UsageSnapshot>(`/api/usage/${encodeURIComponent(configurationId)}`),
  usageSummary: () => request<HarnessBudgetSummary>("/api/usage/summary"),
  usageAnalytics: (window: UsageAnalyticsWindow = "cycle") =>
    request<UsageAnalyticsOverview>(
      `/api/usage/analytics?window=${encodeURIComponent(window)}`,
    ),
  usageAnalyticsDetail: (
    provider: ProviderKind,
    window: UsageAnalyticsWindow = "cycle",
  ) =>
    request<UsageAnalyticsDetail>(
      `/api/usage/analytics/${encodeURIComponent(provider)}?window=${encodeURIComponent(window)}`,
    ),
  hostIdentity: () => request<HostIdentity>("/api/host-identity"),
  getWorkspace: () => request<ActiveWorkspace>("/api/workspace"),
  setWorkspace: (path: string | null) =>
    request<ActiveWorkspace>("/api/workspace", {
      method: "PUT",
      body: JSON.stringify({ path }),
    }),
  browseWorkspace: (start?: string | null) =>
    request<ActiveWorkspace & { cancelled?: boolean; available?: boolean }>(
      "/api/workspace/browse",
      {
        method: "POST",
        body: JSON.stringify({ start: start ?? null }),
      },
    ),
  adapterStatus: (provider: ProviderKind, configurationId?: string) => {
    const q = configurationId
      ? `?configurationId=${encodeURIComponent(configurationId)}`
      : "";
    return request<AdapterStatus>(
      `/api/adapters/${encodeURIComponent(provider)}${q}`,
    );
  },
  cursorAuthStatus: (configurationId?: string) => {
    const q = configurationId
      ? `?configurationId=${encodeURIComponent(configurationId)}`
      : "";
    return request<{
      ok: boolean;
      authenticated: boolean;
      cliAvailable?: boolean;
      message: string;
      command?: string[];
      error?: string | null;
    }>(`/api/adapters/cursor/auth${q}`);
  },
  cursorLogin: (configurationId?: string) =>
    request<{
      ok: boolean;
      authenticated: boolean;
      cliAvailable?: boolean;
      message: string;
      error?: string | null;
      command?: string[];
    }>("/api/adapters/cursor/login", {
      method: "POST",
      body: JSON.stringify({ configurationId: configurationId ?? null }),
    }),
  antigravityDryRun: (prompt: string, configurationId?: string) =>
    request<{
      ok: boolean;
      dryRun: boolean;
      available: boolean;
      command: string[];
      message: string;
    }>("/api/adapters/antigravity/run", {
      method: "POST",
      body: JSON.stringify({
        prompt,
        configurationId,
        dryRun: true,
      }),
    }),
  listSessions: (opts?: { includeEmpty?: boolean }) => {
    const includeEmpty = opts?.includeEmpty ?? true;
    const q = includeEmpty ? "" : "?includeEmpty=false";
    return request<ChatSessionSummary[]>(`/api/sessions${q}`);
  },
  getSession: (configurationId: string) =>
    request<ChatSession>(
      `/api/sessions/${encodeURIComponent(configurationId)}`,
    ),
  deleteSession: (configurationId: string) =>
    request<{ ok: boolean }>(
      `/api/sessions/${encodeURIComponent(configurationId)}`,
      { method: "DELETE" },
    ),
  searchSessions: (q: string, limit = 40) =>
    request<ChatSearchResult>(
      `/api/sessions/search?q=${encodeURIComponent(q)}&limit=${limit}`,
    ),
  appendMessage: (
    configurationId: string,
    body: {
      role?: ChatRole;
      content: string;
      provider?: ProviderKind;
      kind?: string;
    },
  ) =>
    request<ChatSession>(
      `/api/sessions/${encodeURIComponent(configurationId)}/messages`,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
    ),
  sendTurn: (
    configurationId: string,
    body: { content: string; provider?: ProviderKind },
  ) =>
    request<{
      ok: boolean;
      session: ChatSession;
      adapter?: Record<string, unknown>;
      error?: string | null;
    }>(`/api/sessions/${encodeURIComponent(configurationId)}/turn`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  sendTurnStream: async (
    configurationId: string,
    body: { content: string; provider?: ProviderKind },
    onEvent: (event: Record<string, unknown>) => void,
  ) => {
    const res = await fetch(
      `/api/sessions/${encodeURIComponent(configurationId)}/turn/stream`,
      {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify(body),
      },
    );
    if (!res.ok) {
      const text = await res.text();
      let message = text || `Request failed: ${res.status}`;
      try {
        const parsed = JSON.parse(text) as { detail?: unknown };
        if (typeof parsed.detail === "string" && parsed.detail.trim()) {
          message = parsed.detail;
        }
      } catch {
        /* keep raw */
      }
      throw new Error(message);
    }
    if (!res.body) {
      throw new Error("Streaming response body missing");
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let finalEvent: Record<string, unknown> | null = null;
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const chunks = buffer.split("\n\n");
      buffer = chunks.pop() ?? "";
      for (const chunk of chunks) {
        const line = chunk
          .split("\n")
          .map((l) => l.trim())
          .find((l) => l.startsWith("data:"));
        if (!line) continue;
        const raw = line.slice("data:".length).trim();
        if (!raw) continue;
        try {
          const parsed = JSON.parse(raw) as Record<string, unknown>;
          onEvent(parsed);
          if (parsed.type === "done") finalEvent = parsed;
        } catch {
          /* ignore malformed SSE chunks */
        }
      }
    }
    return finalEvent;
  },
  switchHarness: (
    configurationId: string,
    provider: ProviderKind,
    fromProvider?: ProviderKind,
  ) =>
    request<ChatSession>(
      `/api/sessions/${encodeURIComponent(configurationId)}/switch-harness`,
      {
        method: "POST",
        body: JSON.stringify({ provider, fromProvider }),
      },
    ),
  setHarnessModel: (
    provider: ProviderKind,
    model: string | null,
    configurationId?: string,
  ) =>
    request<{
      ok: boolean;
      provider: ProviderKind;
      model: string | null;
      harnessModels: Partial<Record<ProviderKind, string>>;
      configuration?: AgentConfiguration | null;
    }>("/api/harness-models", {
      method: "PUT",
      body: JSON.stringify({
        provider,
        model,
        configurationId: configurationId ?? null,
      }),
    }),
  harnessModels: (provider: ProviderKind) =>
    request<HarnessModelDiscovery>(
      `/api/harness-models/${encodeURIComponent(provider)}`,
    ),
  refreshHarnessModels: (provider: ProviderKind) =>
    request<HarnessModelDiscovery>(
      `/api/harness-models/${encodeURIComponent(provider)}/refresh`,
      { method: "POST" },
    ),
  setHarnessMode: (
    provider: ProviderKind,
    mode: string | null,
    configurationId?: string,
  ) =>
    request<{
      ok: boolean;
      provider: ProviderKind;
      mode: string | null;
      harnessModes: Partial<Record<ProviderKind, string>>;
      configuration?: AgentConfiguration | null;
      cli?: HarnessModeCliMeta;
    }>("/api/harness-modes", {
      method: "PUT",
      body: JSON.stringify({
        provider,
        mode,
        configurationId: configurationId ?? null,
      }),
    }),
  harnessModes: (provider: ProviderKind) =>
    request<{
      provider: ProviderKind;
      options: HarnessModeOption[];
      cli: HarnessModeCliMeta;
      selected?: string | null;
    }>(`/api/harness-modes/${encodeURIComponent(provider)}`),
};
