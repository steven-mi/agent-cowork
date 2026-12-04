/** Display helpers for project / workspace paths. */

const TRAILING_SEP = /[\\/]+$/;
const PATH_SEP = /[\\/]/
const HOME_PREFIX = /^\/(?:Users|home)\/[^/]+(\/.*)?$/;

export function workspaceFolderName(path?: string | null): string {
  if (!path) return "";
  const cleaned = path.replace(TRAILING_SEP, "");
  const parts = cleaned.split(PATH_SEP);
  return parts[parts.length - 1] || cleaned;
}

export function formatWorkspacePath(path?: string | null): string {
  if (!path) return "";
  const isWindows =
    typeof navigator !== "undefined" && /Win/i.test(navigator.platform);
  if (isWindows) return path;
  const match = path.match(HOME_PREFIX);
  if (!match) return path;
  const rest = match[1] || "";
  return rest ? `~${rest}` : "~";
}
