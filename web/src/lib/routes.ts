import {
  PROVIDER_ORDER,
  type ProviderKind,
} from "../../../shared/types";

export type ChatRoute = {
  name: "chat";
  configurationId: string | null;
};

export type SettingsRoute = {
  name: "settings";
  /**
   * Settings surface:
   * - home: `/settings`
   * - harness: `/settings/:provider` profile editor
   */
  panel: "home" | "harness";
  provider: ProviderKind | null;
};

export type UsageRoute = {
  name: "usage";
  /** Focused harness from `/usage/:provider`, or null on overview. */
  provider: ProviderKind | null;
};

export type AppRoute = ChatRoute | SettingsRoute | UsageRoute;

const PROVIDER_SET = new Set<string>(PROVIDER_ORDER);

function isProviderKind(value: string): value is ProviderKind {
  return PROVIDER_SET.has(value);
}

/** Normalize and parse the browser pathname into an app route. */
export function parsePath(pathname: string): AppRoute {
  const raw = pathname.split("?")[0]?.split("#")[0] ?? "/";
  const path = raw.replace(/\/+$/, "") || "/";

  // Canonical `/usage` (+ legacy `/settings/usage` deep-links).
  if (path === "/usage" || path === "/settings/usage") {
    return { name: "usage", provider: null };
  }
  if (path.startsWith("/usage/")) {
    const focus = decodeURIComponent(path.slice("/usage/".length).split("/")[0] ?? "");
    return {
      name: "usage",
      provider: isProviderKind(focus) ? focus : null,
    };
  }
  if (path.startsWith("/settings/usage/")) {
    const focus = decodeURIComponent(
      path.slice("/settings/usage/".length).split("/")[0] ?? "",
    );
    return {
      name: "usage",
      provider: isProviderKind(focus) ? focus : null,
    };
  }

  if (path === "/settings") {
    return { name: "settings", panel: "home", provider: null };
  }
  if (path.startsWith("/settings/")) {
    const rest = path.slice("/settings/".length);
    const parts = rest.split("/").filter(Boolean);
    const first = decodeURIComponent(parts[0] ?? "");
    if (isProviderKind(first)) {
      return { name: "settings", panel: "harness", provider: first };
    }
    return { name: "settings", panel: "home", provider: null };
  }

  if (path === "/" || path === "/chat") {
    return { name: "chat", configurationId: null };
  }
  if (path.startsWith("/chat/")) {
    const rest = path.slice("/chat/".length);
    const id = decodeURIComponent(rest.split("/")[0] ?? "").trim();
    return { name: "chat", configurationId: id || null };
  }

  // Unknown paths fall back to chat home.
  return { name: "chat", configurationId: null };
}

export function pathFor(route: AppRoute): string {
  if (route.name === "usage") {
    return route.provider ? `/usage/${route.provider}` : "/usage";
  }
  if (route.name === "settings") {
    if (route.panel === "harness" && route.provider) {
      return `/settings/${route.provider}`;
    }
    return "/settings";
  }
  if (route.configurationId) {
    return `/chat/${encodeURIComponent(route.configurationId)}`;
  }
  return "/chat";
}

export function chatPath(configurationId?: string | null): string {
  return pathFor({ name: "chat", configurationId: configurationId ?? null });
}

export function settingsPath(provider?: ProviderKind | null): string {
  return pathFor({
    name: "settings",
    panel: provider ? "harness" : "home",
    provider: provider ?? null,
  });
}

export function usagePath(provider?: ProviderKind | null): string {
  return pathFor({
    name: "usage",
    provider: provider ?? null,
  });
}

/** Default landing path when opening `/` or an unknown route. */
export const DEFAULT_PATH = "/chat";
