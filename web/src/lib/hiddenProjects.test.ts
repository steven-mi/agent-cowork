/**
 * Node-side unit test for hidden project path helpers.
 * Run: npx tsx web/src/lib/hiddenProjects.test.ts
 */

const store = new Map<string, string>();

(globalThis as { localStorage: Storage }).localStorage = {
  getItem: (key: string) => store.get(key) ?? null,
  setItem: (key: string, value: string) => {
    store.set(key, value);
  },
  removeItem: (key: string) => {
    store.delete(key);
  },
  clear: () => {
    store.clear();
  },
  key: () => null,
  length: 0,
};

const {
  loadHiddenProjects,
  hideProject,
  unhideProject,
  unhideProjectIfNeeded,
  isProjectHidden,
} = await import("./hiddenProjects");

function assert(cond: unknown, msg: string): void {
  if (!cond) throw new Error(msg);
}

store.clear();
assert(loadHiddenProjects().length === 0, "empty start");

hideProject("/Users/me/proj-a");
hideProject("  /Users/me/proj-b  ");
hideProject("/Users/me/proj-a"); // dedupe
assert(
  loadHiddenProjects().join(",") === "/Users/me/proj-a,/Users/me/proj-b",
  "hide + trim + dedupe",
);
assert(isProjectHidden("/Users/me/proj-a"), "is hidden a");
assert(isProjectHidden("  /Users/me/proj-b"), "is hidden b trimmed");
assert(!isProjectHidden("/Users/me/other"), "other not hidden");

unhideProject("/Users/me/proj-a");
assert(
  loadHiddenProjects().join(",") === "/Users/me/proj-b",
  "unhide a",
);

const unchanged = unhideProjectIfNeeded("/Users/me/other");
assert(unchanged.join(",") === "/Users/me/proj-b", "noop unhide");

const after = unhideProjectIfNeeded("  /Users/me/proj-b  ");
assert(after.length === 0, "auto-unhide trimmed path");
assert(loadHiddenProjects().length === 0, "persisted empty");

hideProject("");
hideProject("   ");
assert(loadHiddenProjects().length === 0, "ignore blank paths");

// Regression: hide must stick until an explicit open/select unhides that path.
// ConfigSidebar previously re-ran auto-unhide whenever hiddenPaths changed,
// so Hide immediately reversed while that project's chat was still open.
hideProject("/Users/me/proj-a");
assert(isProjectHidden("/Users/me/proj-a"), "hide sticks without select");
unhideProjectIfNeeded("/Users/me/other");
assert(isProjectHidden("/Users/me/proj-a"), "other path select leaves hide");
unhideProjectIfNeeded("/Users/me/proj-a");
assert(!isProjectHidden("/Users/me/proj-a"), "selecting that path unhides");

console.log("hiddenProjects.test.ts: ok");
