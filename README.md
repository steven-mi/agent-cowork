<p align="center">
  <img src="docs/demo.gif" alt="Agent Cowork — one desk for every harness" width="720" />
</p>

# <img src="docs/logo.svg" alt="" width="40" height="40" align="absmiddle"> Agent Cowork&emsp;

Harnesses are becoming commodities; power users want to optimize for price. **Agent Cowork** bridges that gap — use all your powerful agents, cross-compatible with each other, in a single tool for your project.

A CLI (`uad` / `agent-cowork`) that serves a browser UI for **Claude Code**, **OpenAI Codex**, **Cursor**, **Google Antigravity**, and **Pi** on the host where you install it.

## Recommended setup

Run Agent Cowork on an always-on machine (e.g. a Mac Mini) and open the UI from every device over Tailscale. See **[docs/RECOMMENDED_SETUP.md](docs/RECOMMENDED_SETUP.md)** for the short walkthrough (localhost vs Tailscale bind included).

## What you get

- **Unified chat** across Claude Code, Codex, Cursor, Antigravity, and Pi
- **Budgets** — keep spending visible while you switch harnesses
- **Session history** — chats persist on the host; switch harnesses without losing the thread
- **Delete chats** — remove a thread from Recent/Projects; empty drafts stay out of those lists
- **Workspaces & projects** — open folders and keep recent work close at hand
- **Search** — find past messages and jump straight to them

## Install & run

Requires [uv](https://docs.astral.sh/uv/). No separate npm step — the UI ships inside the package.

```bash
uvx --refresh --from git+https://github.com/steven-mi/agent-cowork uad serve --replace
```

`--refresh` forces uv to re-fetch the git checkout. Without it, `uvx` may reuse a cached install and skip new commits on `main`. `--replace` stops a prior Agent Cowork listener on the same port so the new process actually binds (plain `uad serve` also auto-replaces its own stale instance when it can detect one).

Opens **http://127.0.0.1:8787** on the host (localhost-only by default). Useful flags: `--no-open`, `--port 8787`, `--host …`, `--reuse` (keep the running instance), `--replace`, `uad stop`. If something else holds the port, `uad` exits with a clear error (try `--port 8788`). For other devices, use Tailscale as in the [recommended setup](docs/RECOMMENDED_SETUP.md).

### Update a running instance

```bash
uvx --refresh --from git+https://github.com/steven-mi/agent-cowork uad serve --replace
# or, if `uad` is already on PATH:
uad stop && uvx --refresh --from git+https://github.com/steven-mi/agent-cowork uad serve
```

**Install uv first** (macOS / Linux), then the same command:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"
uvx --refresh --from git+https://github.com/steven-mi/agent-cowork uad serve --replace
```

**One-liner** (installs uv if needed, then starts the app):

```bash
curl -LsSf https://raw.githubusercontent.com/steven-mi/agent-cowork/main/scripts/install.sh | sh
```

**Windows** (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
uvx --refresh --from git+https://github.com/steven-mi/agent-cowork uad serve --replace
```

### Persist the CLI on your PATH

```bash
uv tool install --refresh git+https://github.com/steven-mi/agent-cowork
uad serve --replace
# same entrypoint:
agent-cowork serve --replace
# later, pick up new commits:
uv tool upgrade agent-cowork
uad serve --replace
# or: uv tool uninstall agent-cowork && uv tool install --refresh git+https://github.com/steven-mi/agent-cowork
```

### After PyPI publish

```bash
uvx --from agent-cowork uad serve
# or
uvx agent-cowork serve
```

## Package names

| | |
| --- | --- |
| **PyPI** | `agent-cowork` |
| **Import** | `unified_agent_desktop` |
| **Console scripts** | `uad`, `agent-cowork` |

## Contributing

Developer setup, architecture, packaging, and PR guidance live in **[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)**.

## License

MIT — see [`LICENSE`](LICENSE).
