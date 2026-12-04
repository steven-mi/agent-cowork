import {
  loadNotifyOnChatComplete,
  saveNotifyOnChatComplete,
} from "./localPrefs";

function assert(cond: unknown, msg: string): void {
  if (!cond) throw new Error(msg);
}

const KEY = "uad.notifyOnChatComplete";

// Node has no localStorage — provide a minimal stub for this smoke test.
const store = new Map<string, string>();
const g = globalThis as typeof globalThis & { localStorage: Storage };
g.localStorage = {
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

store.delete(KEY);

assert(loadNotifyOnChatComplete() === false, "default off");

saveNotifyOnChatComplete(true);
assert(store.get(KEY) === "1", "stores enabled as 1");
assert(loadNotifyOnChatComplete() === true, "loads enabled");

saveNotifyOnChatComplete(false);
assert(store.has(KEY) === false, "clears key when disabled");
assert(loadNotifyOnChatComplete() === false, "loads disabled");

console.log("localPrefs.test.ts: ok");
