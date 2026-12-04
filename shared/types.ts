export type ProviderKind =
  | "claude-code"
  | "codex"
  | "cursor"
  | "antigravity";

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

interface ProviderCapabilities {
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
  /**
   * Agent / permission mode for the harness CLI (provider-specific values).
   * Absent = harness adapter default. Codex has no mode flag — leave unset.
   */
  mode?: string;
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
  /** Last-picked agent mode per harness (applied on switch / new chat). */
  harnessModes?: Partial<Record<ProviderKind, string>>;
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
  /** True when options came from the on-disk daily cache. */
  cached?: boolean;
  /** ISO timestamp when the catalog was last fetched (live or cached). */
  fetchedAt?: string | null;
  cacheTtlSeconds?: number;
}

/** Fired after Settings “Refresh models” so the chat picker reloads. */
export const HARNESS_MODELS_REFRESHED_EVENT = "harness-models-refreshed";

/**
 * Offline fallback catalogs. The UI prefers `/api/harness-models/{provider}`
 * (live CLI/API discovery) and only uses these when the request fails.
 */
/** Keep in sync with ``agent_cowork.models.HARNESS_MODELS``. */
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
};

export function normalizeHarnessModelId(model?: string | null): string {
  const value = (model ?? "").trim();
  return value || "default";
}

export interface HarnessModeOption {
  id: string;
  label: string;
}

export interface HarnessModeCliMeta {
  flag: string | null;
  wired: boolean;
  reason?: string | null;
}

/**
 * Official CLI mode options only. Keep in sync with ``agent_cowork.modes``.
 * Codex has no headless agent-mode flag — empty list + unwired meta.
 */
export const HARNESS_MODES: Record<ProviderKind, HarnessModeOption[]> = {
  "claude-code": [
    { id: "adapter", label: "Adapter default" },
    { id: "default", label: "Manual" },
    { id: "acceptEdits", label: "Accept edits" },
    { id: "plan", label: "Plan" },
    { id: "auto", label: "Auto" },
    { id: "dontAsk", label: "Don't ask" },
    { id: "bypassPermissions", label: "Bypass permissions" },
  ],
  codex: [],
  cursor: [
    { id: "agent", label: "Agent" },
    { id: "plan", label: "Plan" },
    { id: "ask", label: "Ask" },
  ],
  antigravity: [
    { id: "default", label: "Default" },
    { id: "accept-edits", label: "Accept edits" },
    { id: "auto", label: "Auto" },
    { id: "plan", label: "Plan" },
  ],
};

export const HARNESS_MODE_CLI: Record<ProviderKind, HarnessModeCliMeta> = {
  "claude-code": { flag: "--permission-mode", wired: true },
  codex: {
    flag: null,
    wired: false,
    reason:
      "Codex has no agent/plan mode flag for `codex exec`. Interactive `/plan` is TUI-only; headless runs use sandbox / approval flags instead.",
  },
  cursor: { flag: "--mode", wired: true },
  antigravity: { flag: "--mode", wired: true },
};

export function normalizeHarnessModeId(
  provider: ProviderKind,
  mode?: string | null,
): string {
  const value = (mode ?? "").trim();
  if (provider === "claude-code") return value || "adapter";
  if (provider === "cursor") {
    if (!value || value === "default" || value === "agent") return "agent";
    return value;
  }
  if (provider === "antigravity") return value || "default";
  if (provider === "codex") return "n/a";
  return value || "default";
}

export function harnessModeLabel(
  provider: ProviderKind,
  mode?: string | null,
): string {
  const id = normalizeHarnessModeId(provider, mode);
  if (provider === "codex" || !HARNESS_MODE_CLI[provider]?.wired) {
    return "N/A";
  }
  const hit = HARNESS_MODES[provider]?.find((m) => m.id === id);
  return hit?.label ?? id;
}

export function modeForStorage(
  provider: ProviderKind,
  mode?: string | null,
): string | null {
  if (!HARNESS_MODE_CLI[provider]?.wired) return null;
  const value = (mode ?? "").trim();
  if (!value) return null;
  if (provider === "claude-code" && value === "adapter") return null;
  if (provider === "cursor" && (value === "agent" || value === "default")) {
    return null;
  }
  if (provider === "antigravity" && value === "default") return null;
  return value;
}

export interface ActiveWorkspace {
  path: string | null;
}

export interface AppState {
  meta: AppMeta;
  configurations: AgentConfiguration[];
}

export type UsageSource =
  | "vendor_admin"
  | "session_stream"
  | "deep_link_only"
  | "stub";

export type UsageConfidence = "high" | "low";

/** One harness's share of usage inside a single chat session. */
export interface SessionHarnessUsage {
  provider: ProviderKind;
  label: string;
  tokensIn?: number;
  tokensOut?: number;
  sessionSpent?: number;
  sessionPercent?: number;
  currency?: string;
  source: UsageSource;
  confidence: UsageConfidence;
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
  source: UsageSource;
  confidence: UsageConfidence;
  vendorLabel?: string;
  message: string;
  /**
   * Present when this chat used more than one harness — header shows a
   * per-harness breakdown instead of the single session meter.
   */
  byHarness?: SessionHarnessUsage[];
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

export type UsageAnalyticsWindow = "cycle" | "7d" | "30d";

/** One day in a trend series (host-local date). */
export interface UsageDayBucket {
  date: string;
  tokensIn?: number;
  tokensOut?: number;
  spent?: number;
  currency?: string;
  byProvider?: Partial<
    Record<
      ProviderKind,
      {
        tokensIn?: number;
        tokensOut?: number;
        spent?: number;
        currency?: string;
      }
    >
  >;
}

export interface UsageAnalyticsRow extends HarnessBudgetRow {
  spent?: number;
  tokensIn?: number;
  tokensOut?: number;
  currency?: string;
  confidence: UsageSnapshot["confidence"];
  resetAt?: string;
  deepLinkUrl?: string;
  message: string;
}

export interface UsageAnalyticsOverview {
  asOf: string;
  window: UsageAnalyticsWindow;
  rows: UsageAnalyticsRow[];
  series: UsageDayBucket[];
}

export interface UsageAnalyticsDetail {
  provider: ProviderKind;
  snapshot: UsageSnapshot;
  window: UsageAnalyticsWindow;
  series: UsageDayBucket[];
  sessions: Array<{
    sessionId: string;
    title: string;
    updatedAt: string;
    sessionPercent?: number;
    sessionSpent?: number;
    tokensIn?: number;
    tokensOut?: number;
  }>;
  deepLinkUrl?: string;
  capabilities: {
    officialReadable: boolean;
    sessionReadable: boolean;
    deepLinkOnly: boolean;
  };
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
    "Install the Cursor agent CLI yourself (Agent Cowork does not install it): `curl https://cursor.com/install -fsS | bash`.",
    "Ensure `agent` or `cursor-agent` is on your PATH (often add `~/.local/bin`), then verify with `agent --version`.",
    "The Cursor desktop app’s bundled agent-cli is not enough — a standalone user install is required.",
    "Authenticate: run `agent login` (or `cursor-agent login`), or set `CURSOR_API_KEY` before starting Agent Cowork.",
    "Return here once the CLI is on PATH (or set settings.agentPath to that binary) to finish the profile.",
  ],
  antigravity: [
    "Install the Google Antigravity CLI (`agy`).",
    "Sign in via the CLI if prompted (see antigravity.google docs).",
    "Return here to finish the Agent Cowork profile.",
  ],
};

export interface HarnessOverview {
  firstRunCompleted: boolean;
  rows: HarnessOverviewRow[];
}

export type ChatRole = "user" | "assistant" | "system";

/** `model_switch` is recognized only to ignore legacy/noise notes — never inject. */
export type ChatMessageKind = "chat" | "harness_switch" | "model_switch";

export interface ChatMessage {
  id: string;
  role: ChatRole;
  content: string;
  createdAt: string;
  provider?: ProviderKind | string | null;
  kind?: ChatMessageKind | string;
  /** Model thinking/reasoning text when the harness exposed it. */
  thinking?: string;
  /** Per-turn token totals from stream adapters when present. */
  tokensIn?: number;
  tokensOut?: number;
  spent?: number;
  currency?: string;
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

/** Core harnesses for first-run / picker defaults. */
const CORE_HARNESSES: ProviderKind[] = [
  "claude-code",
  "codex",
  "cursor",
];

/** Full provider order (settings / detection / budgets). */
export const PROVIDER_ORDER: ProviderKind[] = [
  ...CORE_HARNESSES,
  "antigravity",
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
