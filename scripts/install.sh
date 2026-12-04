#!/usr/bin/env sh
# Install uv (if needed) and run Agent Cowork in production mode.
# Usage:
#   curl -LsSf https://raw.githubusercontent.com/steven-mi/agent-cowork/main/scripts/install.sh | sh
set -eu

REPO_GIT="git+https://github.com/steven-mi/agent-cowork"
HOST="${UAD_HOST:-127.0.0.1}"
PORT="${UAD_PORT:-8787}"

ensure_uv() {
  if command -v uv >/dev/null 2>&1; then
    return 0
  fi
  echo "uv not found — installing from https://astral.sh/uv …"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  # shellcheck disable=SC1090,SC1091
  if [ -f "$HOME/.local/bin/env" ]; then
    . "$HOME/.local/bin/env"
  fi
  export PATH="$HOME/.local/bin:$PATH"
  if ! command -v uv >/dev/null 2>&1; then
    echo "uv installed but not on PATH. Add \$HOME/.local/bin to PATH and re-run:" >&2
    echo "  uvx --refresh --from ${REPO_GIT} uad serve --replace" >&2
    exit 1
  fi
}

ensure_uv

echo "Starting Agent Cowork (builds/embeds UI; no separate npm step)…"
# --refresh: uvx caches git installs; without it you may keep an old checkout.
# --refresh: pick up new git commits; --replace: stop a stale uad on this port.
exec uvx --refresh --from "${REPO_GIT}" uad serve --replace --host "${HOST}" --port "${PORT}" "$@"
