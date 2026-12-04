import {
  ensureNotificationPermission,
  notificationPermission,
  notifyChatComplete,
} from "./notifications";
import { saveNotifyOnChatComplete } from "./localPrefs";

function assert(cond: unknown, msg: string): void {
  if (!cond) throw new Error(msg);
}

// Node has no localStorage — stub before pref writes.
const store = new Map<string, string>();
(globalThis as Record<string, unknown>).localStorage = {
  getItem(key: string) {
    return store.has(key) ? store.get(key)! : null;
  },
  setItem(key: string, value: string) {
    store.set(key, String(value));
  },
  removeItem(key: string) {
    store.delete(key);
  },
  clear() {
    store.clear();
  },
  key() {
    return null;
  },
  get length() {
    return store.size;
  },
};

type FakeNotificationInstance = {
  close: () => void;
  body?: string;
  title: string;
};

const constructed: FakeNotificationInstance[] = [];
let permission: NotificationPermission = "default";
let requestCalls = 0;

class FakeNotification {
  title: string;
  body?: string;

  static get permission() {
    return permission;
  }

  static async requestPermission(): Promise<NotificationPermission> {
    requestCalls += 1;
    permission = "granted";
    return permission;
  }

  constructor(
    title: string,
    options?: { body?: string; tag?: string; renotify?: boolean },
  ) {
    this.title = title;
    this.body = options?.body;
    constructed.push(this);
  }

  close() {
    /* no-op for tests */
  }
}

const g = globalThis as Record<string, unknown>;
const prev = g.Notification;
g.Notification = FakeNotification;

saveNotifyOnChatComplete(false);
constructed.length = 0;
notifyChatComplete({ ok: true });
assert(constructed.length === 0, "no notify when pref off");

saveNotifyOnChatComplete(true);
permission = "default";
notifyChatComplete({ ok: true });
assert(constructed.length === 0, "no notify without permission");

permission = "granted";
notifyChatComplete({ ok: true, label: "Demo chat" });
assert(constructed.length === 1, "notifies on success");
assert(constructed[0].title === "Agent Cowork", "title");
assert(constructed[0].body === "Demo chat finished", "success body");

notifyChatComplete({ ok: false, error: "boom" });
assert(constructed.length === 2, "notifies on error");
assert(constructed[1].body === "boom", "error body");

permission = "default";
requestCalls = 0;
const result = await ensureNotificationPermission();
assert(result === "granted", "requests permission");
assert(requestCalls === 1, "requestPermission called");
assert(notificationPermission() === "granted", "permission helper");

if (prev === undefined) delete g.Notification;
else g.Notification = prev;
saveNotifyOnChatComplete(false);

console.log("notifications.test.ts: ok");
