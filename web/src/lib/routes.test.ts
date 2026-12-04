import {
  parsePath,
  pathFor,
  settingsPath,
  chatPath,
  usagePath,
} from "./routes";

function assert(cond: unknown, msg: string): void {
  if (!cond) throw new Error(msg);
}

assert(parsePath("/").name === "chat", "/ → chat");
assert(parsePath("/chat").name === "chat", "/chat");

const chat = parsePath("/chat/abc-123");
assert(chat.name === "chat" && chat.configurationId === "abc-123", "/chat/:id");

const settingsHome = parsePath("/settings");
assert(
  settingsHome.name === "settings" &&
    settingsHome.panel === "home" &&
    settingsHome.provider === null,
  "/settings",
);

const settings = parsePath("/settings/claude-code");
assert(
  settings.name === "settings" &&
    settings.panel === "harness" &&
    settings.provider === "claude-code",
  "/settings/:provider",
);

const invalid = parsePath("/settings/not-real");
assert(
  invalid.name === "settings" &&
    invalid.panel === "home" &&
    invalid.provider === null,
  "invalid provider → settings home",
);

const usage = parsePath("/usage");
assert(
  usage.name === "usage" && usage.provider === null,
  "/usage",
);

const usageDetail = parsePath("/usage/cursor");
assert(
  usageDetail.name === "usage" && usageDetail.provider === "cursor",
  "/usage/:provider",
);

const usageBad = parsePath("/usage/not-real");
assert(
  usageBad.name === "usage" && usageBad.provider === null,
  "invalid usage provider → usage overview",
);

// Legacy Settings deep-links canonicalize via pathFor → /usage…
const legacyUsage = parsePath("/settings/usage");
assert(
  legacyUsage.name === "usage" && legacyUsage.provider === null,
  "/settings/usage → usage",
);
assert(pathFor(legacyUsage) === "/usage", "legacy usage pathFor");

const legacyDetail = parsePath("/settings/usage/codex");
assert(
  legacyDetail.name === "usage" && legacyDetail.provider === "codex",
  "/settings/usage/:provider → usage",
);
assert(
  pathFor(legacyDetail) === "/usage/codex",
  "legacy usage detail pathFor",
);

assert(pathFor({ name: "chat", configurationId: null }) === "/chat", "path chat");
assert(
  pathFor({ name: "chat", configurationId: "x y" }) === "/chat/x%20y",
  "encode chat id",
);
assert(settingsPath("antigravity") === "/settings/antigravity", "settingsPath");
assert(settingsPath() === "/settings", "settingsPath home");
assert(usagePath() === "/usage", "usagePath");
assert(usagePath("codex") === "/usage/codex", "usagePath provider");
assert(chatPath() === "/chat", "chatPath default");

console.log("routes.test.ts: ok");
