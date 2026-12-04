export type ProviderKind =
  | "claude-code"
  | "codex"
  | "cursor"
  | "antigravity"
  | "pi";

/** Settings harness lifecycle — one profile per provider. */
export type HarnessStatus = "not_configured" | "deactivated" | "active";

export type AuthMode = "subscription_login" | "api_key" | "admin_key";

export type UsagePreferredSource =
  | "vendor_admin"
  | "session_stream"
  | "deep_link";

/**
 * Legacy capability hint for usage APIs. Not shown in Settings anymore —
 * inferred from authMode + Admin key. Kept on disk for older profiles.
 */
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
  /**
   * Project folder for harness cwd. Absent / empty = No folder mode
   * (conversation-only; never inherits the `uad serve` process cwd).
   */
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
  /**
   * Active project folder for new sessions. null/absent = No folder
   * (conversation-only), not the serve process cwd.
   */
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

export interface HarnessModelDiscovery {
  provider: ProviderKind;
  options: HarnessModelOption[];
  cli: { flag: string; wired: boolean };
  selected?: string | null;
  source?: string;
  query?: string;
  live?: boolean;
  error?: string | null;
}

/**
 * Offline fallback catalogs. The UI prefers `/api/harness-models/{provider}`
 * (live CLI/API discovery) and only uses these when the request fails.
 */
/** Keep in sync with ``unified_agent_desktop.models.HARNESS_MODELS``. */
export const HARNESS_MODELS: Record<ProviderKind, HarnessModelOption[]> = {
  "claude-code": [
    { id: "default", label: "Default" },
    { id: "best", label: "Best (alias)" },
    { id: "fable", label: "Fable (alias)" },
    { id: "sonnet", label: "Sonnet (alias)" },
    { id: "opus", label: "Opus (alias)" },
    { id: "haiku", label: "Haiku (alias)" },
    { id: "sonnet[1m]", label: "Sonnet 1M (alias)" },
    { id: "opus[1m]", label: "Opus 1M (alias)" },
    { id: "opusplan", label: "Opus plan (alias)" },
    { id: "claude-fable-5-2", label: "Fable 5.2" },
    { id: "claude-haiku-5-5", label: "Haiku 5.5" },
    { id: "claude-sonnet-5-5", label: "Sonnet 5.5" },
    { id: "claude-opus-5-5", label: "Opus 5.5" },
    { id: "claude-fable-5-1", label: "Fable 5.1" },
    { id: "claude-opus-5", label: "Opus 5" },
    { id: "claude-sonnet-5", label: "Sonnet 5" },
    { id: "claude-fable-5", label: "Fable 5" },
    { id: "claude-opus-4-8", label: "Opus 4.8" },
    { id: "claude-opus-4-7", label: "Opus 4.7" },
    { id: "claude-sonnet-4-6", label: "Sonnet 4.6" },
    { id: "claude-opus-4-6", label: "Opus 4.6" },
    { id: "claude-opus-4-5-20251101", label: "Opus 4.5" },
    { id: "claude-haiku-4-5-20251001", label: "Haiku 4.5" },
    { id: "claude-sonnet-4-5-20250929", label: "Sonnet 4.5" },
  ],
  codex: [
    { id: "default", label: "Default" },
    { id: "gpt-5.4", label: "GPT-5.4" },
    { id: "gpt-5.3-codex", label: "GPT-5.3 Codex" },
    { id: "gpt-5.2-codex", label: "GPT-5.2 Codex" },
    { id: "gpt-5.1-codex", label: "GPT-5.1 Codex" },
    { id: "gpt-5-codex", label: "GPT-5 Codex" },
    { id: "gpt-5", label: "GPT-5" },
    { id: "gpt-4.1", label: "GPT-4.1" },
    { id: "o3", label: "o3" },
    { id: "o4-mini", label: "o4-mini" },
  ],
  cursor: [
    { id: "default", label: "Default" },
    { id: "auto", label: "Auto" },
    { id: "composer-2", label: "Composer 2" },
    { id: "composer-2-fast", label: "Composer 2 Fast" },
    { id: "composer-1", label: "Composer 1" },
    { id: "gpt-5", label: "GPT-5" },
    { id: "gpt-5.3-codex", label: "GPT-5.3 Codex" },
    { id: "claude-4-sonnet", label: "Claude 4 Sonnet" },
    { id: "claude-opus-4-thinking", label: "Claude Opus 4 Thinking" },
  ],
  antigravity: [
    { id: "default", label: "Default" },
    { id: "gemini-4-neon-xhigh", label: "Gemini 4 Neon (XHigh)" },
    { id: "gemini-4-neon-high", label: "Gemini 4 Neon (High)" },
    { id: "gemini-4-neon-medium", label: "Gemini 4 Neon (Medium)" },
    { id: "gemini-4-neon-low", label: "Gemini 4 Neon (Low)" },
    { id: "gemini-4-carbon-high", label: "Gemini 4 Carbon (High)" },
    { id: "gemini-4-carbon-medium", label: "Gemini 4 Carbon (Medium)" },
    { id: "gemini-4-carbon-low", label: "Gemini 4 Carbon (Low)" },
    { id: "gemini-4-hydrogen-xhigh", label: "Gemini 4 Hydrogen (XHigh)" },
    { id: "gemini-4-hydrogen-high", label: "Gemini 4 Hydrogen (High)" },
    { id: "gemini-4-hydrogen-medium", label: "Gemini 4 Hydrogen (Medium)" },
    { id: "gemini-4-hydrogen-low", label: "Gemini 4 Hydrogen (Low)" },
    { id: "gemini-pro-orchestrator-neon", label: "Orchestrator (Neon)" },
    { id: "gemini-pro-orchestrator", label: "Orchestrator (Carbon)" },
    { id: "gemini-4-argon-high", label: "Gemini 4 Argon (High)" },
    { id: "gemini-4-argon-medium", label: "Gemini 4 Argon (Medium)" },
    { id: "gemini-3.8-flash-high", label: "Gemini 3.8 Flash (High)" },
    { id: "gemini-3.8-flash-medium", label: "Gemini 3.8 Flash (Medium)" },
    { id: "gemini-3.7-flash-high", label: "Gemini 3.7 Flash (High)" },
    { id: "gemini-3.7-flash-medium", label: "Gemini 3.7 Flash (Medium)" },
    { id: "gemini-3.6-flash-high", label: "Gemini 3.6 Flash (High)" },
    { id: "gemini-3.6-flash-medium", label: "Gemini 3.6 Flash (Medium)" },
    { id: "gemini-3.1-pro-high", label: "Gemini 3.1 Pro (High)" },
  ],
  pi: [
    { id: "default", label: "Default" },
    { id: "auto", label: "Auto" },
    { id: "anthropic/claude-opus-5-5", label: "anthropic · claude-opus-5-5" },
    { id: "anthropic/claude-sonnet-5-5", label: "anthropic · claude-sonnet-5-5" },
    { id: "openai/gpt-5.4", label: "openai · gpt-5.4" },
    { id: "openai/gpt-5.3-codex", label: "openai · gpt-5.3-codex" },
    { id: "google/gemini-3.1-pro", label: "google · gemini-3.1-pro" },
  ],
};

/** Whether the local adapter already passes `--model` when spawning. */
export const HARNESS_MODEL_CLI: Record<
  ProviderKind,
  { flag: string; wired: boolean }
> = {
  "claude-code": { flag: "--model", wired: true },
  codex: { flag: "--model", wired: true },
  cursor: { flag: "--model", wired: true },
  antigravity: { flag: "--model", wired: true },
  pi: { flag: "--model", wired: true },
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

/** Settings overview row — one entry per supported harness. */
export interface HarnessOverviewRow {
  provider: ProviderKind;
  label: string;
  /** Lifecycle: no profile | present but off | usable in chat. */
  status: HarnessStatus;
  /** Display label for status. */
  statusLabel: string;
  /** True when status is active (usable in chat selector). */
  enabled: boolean;
  /** Single profile id when configured; null when not_configured. */
  configId: string | null;
  configCount: number;
  /** Vendor config / CLI found on this machine. */
  detected: boolean;
  /** Chosen during first-run reuse. */
  reusedOnFirstRun: boolean;
  /** Quiet secondary line under the status. */
  detail: string;
  /** Setup steps shown when the harness is not detected on this machine. */
  setupInstructions: string[];
}

export const HARNESS_STATUS_LABELS: Record<HarnessStatus, string> = {
  not_configured: "Not Configured",
  deactivated: "Deactivated",
  active: "Active",
};

/** Short install / login steps per harness for Settings. */
export const HARNESS_SETUP_INSTRUCTIONS: Record<ProviderKind, string[]> = {
  "claude-code": [
    "Install the Claude Code CLI (`claude`) from Anthropic.",
    "Run `claude` once in a terminal and complete login.",
    "Return here to finish the Agent Cowork profile (binary path, workspace, auth).",
  ],
  codex: [
    "Install the OpenAI Codex CLI (`codex`).",
    "Authenticate with your OpenAI / ChatGPT account in the CLI.",
    "Return here to finish the Agent Cowork profile.",
  ],
  cursor: [
    "Install the Cursor agent CLI (`agent` or `cursor-agent`).",
    "Authenticate: run `agent login` (or `cursor-agent login`) in a terminal.",
    "Or set the `CURSOR_API_KEY` environment variable before starting Agent Cowork.",
    "Return here to finish the Agent Cowork profile (binary path, workspace).",
  ],
  antigravity: [
    "Install the Google Antigravity CLI (`agy`).",
    "Sign in via the CLI if prompted (see antigravity.google docs).",
    "Return here to finish the Agent Cowork profile.",
  ],
  pi: [
    "Install Pi: `curl -fsSL https://pi.dev/install.sh | sh` (or npm `@earendil-works/pi-coding-agent`).",
    "Run `pi` in a project folder and use `/login` to connect a model provider.",
    "Return here to finish the Agent Cowork profile (binary defaults to `pi`).",
  ],
};

export interface HarnessOverview {
  firstRunCompleted: boolean;
  rows: HarnessOverviewRow[];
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
  pi: "Pi",
};

/** Core harnesses for first-run / picker defaults. */
export const CORE_HARNESSES: ProviderKind[] = [
  "claude-code",
  "codex",
  "cursor",
];

/** Full provider order (settings / detection / budgets). */
export const PROVIDER_ORDER: ProviderKind[] = [
  ...CORE_HARNESSES,
  "antigravity",
  "pi",
];

/** Active (enabled) harness profiles — appear in the chat selector. */
export function enabledProvidersFromConfigs(
  configs: readonly AgentConfiguration[],
): ProviderKind[] {
  const out: ProviderKind[] = [];
  for (const provider of PROVIDER_ORDER) {
    if (configs.some((c) => c.provider === provider && c.enabled !== false)) {
      out.push(provider);
    }
  }
  return out;
}

export function harnessStatusFromConfig(
  config: AgentConfiguration | undefined | null,
): HarnessStatus {
  if (!config) return "not_configured";
  return config.enabled === false ? "deactivated" : "active";
}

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
    pi: {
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
