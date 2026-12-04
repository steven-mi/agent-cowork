/** Persist which project folders are hidden from the sidebar Projects list. */

const STORAGE_KEY = "uad.hiddenProjectPaths";
export const HIDDEN_PROJECTS_EVENT = "uad:hidden-projects";

function normalize(path: string): string {
  return path.trim();
}

function notify(): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(HIDDEN_PROJECTS_EVENT));
}

export function loadHiddenProjects(): string[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return [
      ...new Set(
        parsed
          .filter((p): p is string => typeof p === "string")
          .map(normalize)
          .filter(Boolean),
      ),
    ];
  } catch {
    return [];
  }
}

function persist(paths: string[]): string[] {
  const next = [
    ...new Set(paths.map(normalize).filter(Boolean)),
  ];
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    /* ignore quota / private mode */
  }
  notify();
  return next;
}

export function isProjectHidden(
  path: string,
  hidden: Iterable<string> = loadHiddenProjects(),
): boolean {
  const key = normalize(path);
  if (!key) return false;
  for (const p of hidden) {
    if (normalize(p) === key) return true;
  }
  return false;
}

export function hideProject(path: string): string[] {
  const key = normalize(path);
  if (!key) return loadHiddenProjects();
  const current = loadHiddenProjects();
  if (current.includes(key)) return current;
  return persist([...current, key]);
}

export function unhideProject(path: string): string[] {
  const key = normalize(path);
  if (!key) return loadHiddenProjects();
  return persist(loadHiddenProjects().filter((p) => p !== key));
}

/** Unhide if present; returns the next list (unchanged when not hidden). */
export function unhideProjectIfNeeded(path: string | null | undefined): string[] {
  const key = normalize(path || "");
  if (!key) return loadHiddenProjects();
  const current = loadHiddenProjects();
  if (!current.includes(key)) return current;
  return persist(current.filter((p) => p !== key));
}
