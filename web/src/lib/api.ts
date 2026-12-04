import type {
  AgentConfiguration,
  AppState,
  CliStatus,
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
    throw new Error(text || `Request failed: ${res.status}`);
  }
  return (await res.json()) as T;
}

export const api = {
  health: () => request<CliStatus & { dataDir?: string }>("/api/health"),
  detectVendors: () => request<VendorDetectionHit[]>("/api/vendors/detect"),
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
  createConfiguration: (provider: ProviderKind, name?: string) =>
    request<AgentConfiguration>("/api/configurations/new", {
      method: "POST",
      body: JSON.stringify({ provider, name }),
    }),
  deleteConfiguration: (id: string) =>
    request<{ ok: boolean }>(`/api/configurations/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),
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
};
