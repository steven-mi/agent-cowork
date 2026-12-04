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

const usage = parsePath("/settings/usage");
assert(
  usage.name === "settings" &&
    usage.panel === "usage" &&
    usage.provider === null,
  "/settings/usage",
);

const usageDetail = parsePath("/settings/usage/cursor");
assert(
  usageDetail.name === "settings" &&
    usageDetail.panel === "usage" &&
    usageDetail.provider === "cursor",
  "/settings/usage/:provider",
);

const usageBad = parsePath("/settings/usage/not-real");
assert(
  usageBad.name === "settings" &&
    usageBad.panel === "usage" &&
    usageBad.provider === null,
  "invalid usage provider → usage overview",
);

assert(pathFor({ name: "chat", configurationId: null }) === "/chat", "path chat");
assert(
  pathFor({ name: "chat", configurationId: "x y" }) === "/chat/x%20y",
  "encode chat id",
);
assert(settingsPath("antigravity") === "/settings/antigravity", "settingsPath");
assert(settingsPath() === "/settings", "settingsPath home");
assert(usagePath() === "/settings/usage", "usagePath");
assert(usagePath("codex") === "/settings/usage/codex", "usagePath provider");
assert(chatPath() === "/chat", "chatPath default");

console.log("routes.test.ts: ok");
