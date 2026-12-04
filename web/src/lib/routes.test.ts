import { parsePath, pathFor, settingsPath, chatPath } from "./routes";

function assert(cond: unknown, msg: string): void {
  if (!cond) throw new Error(msg);
}

assert(parsePath("/").name === "chat", "/ → chat");
assert(parsePath("/chat").name === "chat", "/chat");

const chat = parsePath("/chat/abc-123");
assert(chat.name === "chat" && chat.configurationId === "abc-123", "/chat/:id");

assert(parsePath("/settings").name === "settings", "/settings");

const settings = parsePath("/settings/claude-code");
assert(
  settings.name === "settings" && settings.provider === "claude-code",
  "/settings/:provider",
);

const invalid = parsePath("/settings/not-real");
assert(
  invalid.name === "settings" && invalid.provider === null,
  "invalid provider → settings home",
);

assert(pathFor({ name: "chat", configurationId: null }) === "/chat", "path chat");
assert(
  pathFor({ name: "chat", configurationId: "x y" }) === "/chat/x%20y",
  "encode chat id",
);
assert(settingsPath("antigravity") === "/settings/antigravity", "settingsPath");
assert(chatPath() === "/chat", "chatPath default");

console.log("routes.test.ts: ok");
