const STORAGE_KEY = "uad.recentlyOpened";
const MAX = 12;

export function loadRecentlyOpened(): string[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((id): id is string => typeof id === "string");
  } catch {
    return [];
  }
}

export function rememberOpened(id: string): string[] {
  const next = [id, ...loadRecentlyOpened().filter((x) => x !== id)].slice(
    0,
    MAX,
  );
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    /* ignore quota / private mode */
  }
  return next;
}

export function forgetOpened(id: string): string[] {
  const next = loadRecentlyOpened().filter((x) => x !== id);
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    /* ignore quota / private mode */
  }
  return next;
}
