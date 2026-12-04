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
  /** When set, open that harness’s setup (undetected) or profile editor (detected). */
  provider: ProviderKind | null;
};

export type AppRoute = ChatRoute | SettingsRoute;

const PROVIDER_SET = new Set<string>(PROVIDER_ORDER);

export function isProviderKind(value: string): value is ProviderKind {
  return PROVIDER_SET.has(value);
}

/** Normalize and parse the browser pathname into an app route. */
export function parsePath(pathname: string): AppRoute {
  const raw = pathname.split("?")[0]?.split("#")[0] ?? "/";
  const path = raw.replace(/\/+$/, "") || "/";

  if (path === "/settings") {
    return { name: "settings", provider: null };
  }
  if (path.startsWith("/settings/")) {
    const segment = decodeURIComponent(path.slice("/settings/".length).split("/")[0] ?? "");
    if (isProviderKind(segment)) {
      return { name: "settings", provider: segment };
    }
    return { name: "settings", provider: null };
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
  if (route.name === "settings") {
    return route.provider ? `/settings/${route.provider}` : "/settings";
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
  return pathFor({ name: "settings", provider: provider ?? null });
}

/** Default landing path when opening `/` or an unknown route. */
export const DEFAULT_PATH = "/chat";
