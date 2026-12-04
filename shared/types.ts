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
  /** Active project folder applied to newly created sessions. */
  activeWorkspacePath?: string | null;
  /** Last-picked model id per harness (applied on switch / new chat). */
  harnessModels?: Partial<Record<ProviderKind, string>>;
  cliBaseUrl?: string;
  createdAt: string;
  updatedAt: string;
}

export interface HarnessModelOption {
  id: string;
  label: string;
}

/** Curated defaults shown in the composer when live vendor lists are unavailable. */
export const HARNESS_MODELS: Record<ProviderKind, HarnessModelOption[]> = {
  "claude-code": [
    { id: "default", label: "Default" },
    { id: "sonnet", label: "Sonnet" },
    { id: "opus", label: "Opus" },
    { id: "haiku", label: "Haiku" },
  ],
  codex: [
    { id: "default", label: "Default" },
    { id: "gpt-5.4", label: "GPT-5.4" },
    { id: "gpt-5.3-codex", label: "GPT-5.3 Codex" },
    { id: "o3", label: "o3" },
  ],
  cursor: [
    { id: "default", label: "Default" },
    { id: "gpt-5", label: "GPT-5" },
    { id: "claude-4-sonnet", label: "Claude 4 Sonnet" },
    { id: "composer-1", label: "Composer" },
  ],
  antigravity: [
    { id: "default", label: "Default" },
    { id: "gemini-4-hydrogen-medium", label: "Hydrogen Medium" },
    { id: "gemini-4-hydrogen-high", label: "Hydrogen High" },
    { id: "gemini-4-neon-medium", label: "Neon Medium" },
    { id: "gemini-4-carbon-medium", label: "Carbon Medium" },
  ],
};

/** Whether the local adapter already passes `--model` when spawning. */
export const HARNESS_MODEL_CLI: Record<
  ProviderKind,
  { flag: string; wired: boolean }
> = {
  "claude-code": { flag: "--model", wired: false },
  codex: { flag: "--model", wired: false },
  cursor: { flag: "--model", wired: false },
  antigravity: { flag: "--model", wired: true },
};

export function normalizeHarnessModelId(model?: string | null): string {
  const value = (model ?? "").trim();
  return value || "default";
}

export function harnessModelLabel(
  provider: ProviderKind,
  model?: string | null,
): string {
  const id = normalizeHarnessModelId(model);
  const hit = HARNESS_MODELS[provider]?.find((m) => m.id === id);
  return hit?.label ?? id;
}

export interface ActiveWorkspace {
  path: string | null;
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
  /** 0–100 share of the account/session envelope used so far. */
  percentUsed?: number;
  /** Currency amount spent in this session (stub until adapters). */
  sessionSpent?: number;
  /** Session share of the harness envelope, 0–100. */
  sessionPercent?: number;
  currency?: string;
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

export interface HostIdentity {
  username: string;
  hostname: string;
  displayName: string;
  initials: string;
  os: string;
  avatarDataUrl?: string | null;
}

export interface HarnessBudgetRow {
  provider: ProviderKind;
  label: string;
  percentUsed: number;
  present: boolean;
  source: UsageSnapshot["source"];
}

export interface HarnessBudgetSummary {
  asOf: string;
  rows: HarnessBudgetRow[];
}

export type ChatRole = "user" | "assistant" | "system";

export type ChatMessageKind = "chat" | "harness_switch";

export interface ChatMessage {
  id: string;
  role: ChatRole;
  content: string;
  createdAt: string;
  provider?: ProviderKind | string | null;
  kind?: ChatMessageKind | string;
}

export interface ChatSession {
  id: string;
  configurationId: string;
  title: string;
  provider?: ProviderKind | string | null;
  createdAt: string;
  updatedAt: string;
  messages: ChatMessage[];
  harnessSwitches: Array<{
    fromProvider?: ProviderKind | string | null;
    toProvider: ProviderKind | string;
    at: string;
  }>;
}

export interface ChatSessionSummary {
  id: string;
  configurationId: string;
  title: string;
  provider?: ProviderKind | string | null;
  messageCount: number;
  updatedAt?: string;
  createdAt?: string;
  preview?: string;
}

export interface ChatSearchHit {
  sessionId: string;
  configurationId: string;
  sessionTitle: string;
  messageId: string;
  role?: ChatRole | string;
  provider?: ProviderKind | string | null;
  workspacePath?: string | null;
  snippet: string;
  createdAt?: string;
}

export interface ChatSearchResult {
  query: string;
  hits: ChatSearchHit[];
}

export const PROVIDER_LABELS: Record<ProviderKind, string> = {
  "claude-code": "Claude Code",
  codex: "OpenAI Codex",
  cursor: "Cursor",
  antigravity: "Antigravity",
};

/** Core harnesses shown in the composer picker; Antigravity appends when present. */
export const CORE_HARNESSES: ProviderKind[] = [
  "claude-code",
  "codex",
  "cursor",
];

/** Full provider order including Antigravity (settings / detection). */
export const PROVIDER_ORDER: ProviderKind[] = [
  ...CORE_HARNESSES,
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
