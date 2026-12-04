import { loadNotifyOnChatComplete } from "./localPrefs";

const TITLE = "Agent Cowork";

type NotificationCtor = typeof Notification;

function notificationApi(): NotificationCtor | null {
  const ctor = (globalThis as typeof globalThis & {
    Notification?: NotificationCtor;
  }).Notification;
  return typeof ctor === "function" ? ctor : null;
}

type NotificationPermissionResult = NotificationPermission | "unsupported";

/** Request browser Notification permission when the Settings toggle is enabled. */
export async function ensureNotificationPermission(): Promise<NotificationPermissionResult> {
  const NotificationCtor = notificationApi();
  if (!NotificationCtor) return "unsupported";
  if (NotificationCtor.permission === "granted") return "granted";
  if (NotificationCtor.permission === "denied") return "denied";
  try {
    return await NotificationCtor.requestPermission();
  } catch {
    return NotificationCtor.permission;
  }
}

export function notificationPermission(): NotificationPermissionResult {
  const NotificationCtor = notificationApi();
  if (!NotificationCtor) return "unsupported";
  return NotificationCtor.permission;
}

/**
 * Fire a local browser Notification when a chat turn ends.
 * No-ops when the pref is off, permission is missing, or Notification is unavailable.
 */
export function notifyChatComplete(opts: {
  ok: boolean;
  error?: string | null;
  /** Optional chat/session label for the body. */
  label?: string | null;
}): void {
  if (!loadNotifyOnChatComplete()) return;
  const NotificationCtor = notificationApi();
  if (!NotificationCtor) return;
  if (NotificationCtor.permission !== "granted") return;

  const body = opts.ok
    ? opts.label
      ? `${opts.label} finished`
      : "Chat completed"
    : truncate(
        opts.error?.trim() ||
          (opts.label ? `${opts.label} failed` : "Chat failed"),
        160,
      );

  try {
    const options: NotificationOptions = {
      body,
      tag: "uad-chat-complete",
    };
    // Re-alert when the same tag is reused (not in all TS DOM libs).
    (options as NotificationOptions & { renotify?: boolean }).renotify = true;
    const n = new NotificationCtor(TITLE, options);
    // Auto-close so successive turns don't pile up forever.
    globalThis.setTimeout(() => n.close(), 8000);
  } catch {
    /* ignore — some embedders disallow Notification construction */
  }
}

function truncate(text: string, max: number): string {
  if (text.length <= max) return text;
  return `${text.slice(0, max - 1)}…`;
}
