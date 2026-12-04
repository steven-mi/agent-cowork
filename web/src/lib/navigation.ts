import { useCallback, useSyncExternalStore } from "react";
import {
  DEFAULT_PATH,
  parsePath,
  pathFor,
  type AppRoute,
} from "./routes";

function currentPathname(): string {
  return window.location.pathname || DEFAULT_PATH;
}

function subscribe(onStoreChange: () => void): () => void {
  window.addEventListener("popstate", onStoreChange);
  return () => window.removeEventListener("popstate", onStoreChange);
}

function getSnapshot(): string {
  return currentPathname();
}

function getServerSnapshot(): string {
  return DEFAULT_PATH;
}

/** Navigate via the History API and notify listeners. */
export function navigate(
  to: string | AppRoute,
  opts?: { replace?: boolean },
): void {
  const path = typeof to === "string" ? to : pathFor(to);
  const normalized = path.startsWith("/") ? path : `/${path}`;
  if (normalized === currentPathname()) {
    // Still notify in case callers expect a sync after a same-path navigate.
    window.dispatchEvent(new PopStateEvent("popstate"));
    return;
  }
  if (opts?.replace) {
    window.history.replaceState(window.history.state, "", normalized);
  } else {
    window.history.pushState(window.history.state, "", normalized);
  }
  window.dispatchEvent(new PopStateEvent("popstate"));
}

/** Live pathname + parsed route, kept in sync with back/forward. */
export function useAppRoute(): {
  pathname: string;
  route: AppRoute;
  navigate: typeof navigate;
} {
  const pathname = useSyncExternalStore(
    subscribe,
    getSnapshot,
    getServerSnapshot,
  );
  const route = parsePath(pathname);
  return { pathname, route, navigate };
}

/** Remember a return path for Settings → Done (Save/Enable stay on `/settings`). */
export function useSettingsReturnPath(): {
  rememberReturnPath: (pathname: string) => void;
  consumeReturnPath: () => string;
} {
  const rememberReturnPath = useCallback((pathname: string) => {
    const route = parsePath(pathname);
    // Never stack settings/usage → settings/usage as the return target.
    const target =
      route.name === "settings" || route.name === "usage"
        ? DEFAULT_PATH
        : pathFor(route);
    try {
      sessionStorage.setItem("uad:settingsReturn", target);
    } catch {
      /* private mode */
    }
  }, []);

  const consumeReturnPath = useCallback(() => {
    try {
      const stored = sessionStorage.getItem("uad:settingsReturn");
      if (stored) return stored;
    } catch {
      /* ignore */
    }
    return DEFAULT_PATH;
  }, []);

  return { rememberReturnPath, consumeReturnPath };
}
