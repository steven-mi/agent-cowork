/** Persist which chats have an unread completion until the user opens them. */

const STORAGE_KEY = "uad.unreadChats";

function readIds(): string[] {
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

function writeIds(ids: string[]): string[] {
  try {
    if (ids.length === 0) localStorage.removeItem(STORAGE_KEY);
    else localStorage.setItem(STORAGE_KEY, JSON.stringify(ids));
  } catch {
    /* ignore quota / private mode */
  }
  return ids;
}

export function loadUnreadChats(): Set<string> {
  return new Set(readIds());
}

export function markChatUnread(id: string): Set<string> {
  const next = new Set(readIds());
  next.add(id);
  writeIds([...next]);
  return next;
}

export function markChatRead(id: string): Set<string> {
  const next = readIds().filter((x) => x !== id);
  writeIds(next);
  return new Set(next);
}

export function forgetUnreadChat(id: string): Set<string> {
  return markChatRead(id);
}
