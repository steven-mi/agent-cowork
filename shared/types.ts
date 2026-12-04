export type ProviderKind =
  | "claude-code"
  | "codex"
  | "cursor"
  | "antigravity";

export type AuthMode = "subscription_login" | "api_key" | "admin_key";

export type UsagePreferredSource =
  | "vendor_admin"
  | "session_stream"
  | "deep_link";

export type VendorAccountKind =
  | "console_org"
  | "api_platform"
  | "chatgpt_enterprise"
  | "cursor_team"
  | "gemini_enterprise"
  | "personal_subscription"
  | "unknown";

export type ExecutionBackend = "local_cli" | "cloud_runner" | "none";

export interface ProviderCapabilities {
  interactiveChat: boolean;
  configReadWrite: boolean;
  usageReadOfficial: boolean;
  usageReadSession: boolean;
  launchExternal: boolean;
  /** Chat runs through the local CLI process (or later cloud runner). */
  requiresLocalCli: boolean;
}

export interface AgentConfiguration {
  id: string;
  name: string;
  provider: ProviderKind;
  enabled: boolean;
  workspacePath?: string;
  model?: string;
  authMode: AuthMode;
  executionBackend: ExecutionBackend;
  settings: Record<string, unknown>;
  /** Opaque refs only — values live in SecretStore. */
  secretRefs?: {
    apiKey?: boolean;
    adminKey?: boolean;
  };
  usage: {
    preferredSource: UsagePreferredSource;
    vendorAccountKind: VendorAccountKind;
  };
  importedFrom?: {
    provider: ProviderKind;
    path: string;
    importedAt: string;
    via: "local_cli" | "manual";
  };
  createdAt: string;
  updatedAt: string;
}

export interface VendorDetectionHit {
  provider: ProviderKind;
  label: string;
  paths: string[];
  summary: string;
  suggestedName: string;
  previewSettings: Record<string, unknown>;
}

export interface CliStatus {
  available: boolean;
  url: string;
  version?: string;
  message: string;
}

export interface AppMeta {
  firstRunCompleted: boolean;
  reusedProviders: ProviderKind[];
  cliBaseUrl?: string;
  createdAt: string;
  updatedAt: string;
}

export interface AppState {
  meta: AppMeta;
  configurations: AgentConfiguration[];
}

export interface UsageSnapshot {
  asOf: string;
  spent?: number;
  tokensIn?: number;
  tokensOut?: number;
  source: "vendor_admin" | "session_stream" | "deep_link_only" | "stub";
  confidence: "high" | "low";
  vendorLabel?: string;
  message: string;
}

export interface AdapterStatus {
  provider: ProviderKind;
  available: boolean;
  binary?: string | null;
  commandExample: string[];
  message: string;
}

export const PROVIDER_LABELS: Record<ProviderKind, string> = {
  "claude-code": "Claude Code",
  codex: "OpenAI Codex",
  cursor: "Cursor",
  antigravity: "Antigravity",
};

export const PROVIDER_ORDER: ProviderKind[] = [
  "claude-code",
  "codex",
  "cursor",
  "antigravity",
];

export const PROVIDER_CAPABILITIES: Record<ProviderKind, ProviderCapabilities> =
  {
    "claude-code": {
      interactiveChat: true,
      configReadWrite: true,
      usageReadOfficial: true,
      usageReadSession: true,
      launchExternal: true,
      requiresLocalCli: true,
    },
    codex: {
      interactiveChat: true,
      configReadWrite: true,
      usageReadOfficial: true,
      usageReadSession: true,
      launchExternal: true,
      requiresLocalCli: true,
    },
    cursor: {
      interactiveChat: true,
      configReadWrite: true,
      usageReadOfficial: true,
      usageReadSession: true,
      launchExternal: true,
      requiresLocalCli: true,
    },
    antigravity: {
      interactiveChat: true,
      configReadWrite: true,
      usageReadOfficial: false,
      usageReadSession: true,
      launchExternal: true,
      requiresLocalCli: true,
    },
  };

export const DEFAULT_CLI_URL = "http://127.0.0.1:8787";
export const CLI_VERSION = "0.1.0";
