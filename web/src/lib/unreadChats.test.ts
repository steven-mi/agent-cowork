import {
  forgetUnreadChat,
  loadUnreadChats,
  markChatRead,
  markChatUnread,
} from "./unreadChats";

function assert(cond: unknown, msg: string): void {
  if (!cond) throw new Error(msg);
}

const KEY = "uad.unreadChats";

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

store.clear();

assert(loadUnreadChats().size === 0, "default empty");

let unread = markChatUnread("a");
assert(unread.has("a"), "marks a unread");
assert(store.get(KEY) === '["a"]', "persists a");

unread = markChatUnread("b");
assert(unread.has("a") && unread.has("b"), "marks b unread");

unread = markChatRead("a");
assert(!unread.has("a") && unread.has("b"), "clears a on read");

unread = forgetUnreadChat("b");
assert(unread.size === 0, "forget clears remaining");
assert(!store.has(KEY), "removes storage when empty");

console.log("unreadChats.test.ts: ok");
