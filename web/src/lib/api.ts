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
  HarnessModelDiscovery,
  HarnessOverview,
  HostIdentity,
  ProviderKind,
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
};
