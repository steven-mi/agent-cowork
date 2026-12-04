<p align="center">
  <img src="docs/demo.gif" alt="Agent Cowork — one desk for every harness" width="720" />
</p>

# <img src="docs/logo.svg" alt="" width="40" height="40" align="absmiddle"> Agent Cowork&emsp;<small>One desk for every harness — switch for price and power without leaving the thread.</small>

Harnesses are becoming commodities; power users want to optimize for price. **Agent Cowork** bridges that gap — use all your powerful agents, cross-compatible with each other, in a single tool for your project.

A CLI (`uad` / `agent-cowork`) that serves a browser UI for **Claude Code**, **OpenAI Codex**, **Cursor**, and **Google Antigravity** on the host where you install it.

## Recommended setup

Run Agent Cowork on an always-on machine (e.g. a Mac Mini) and open the UI from every device over Tailscale. See **[docs/RECOMMENDED_SETUP.md](docs/RECOMMENDED_SETUP.md)** for the short walkthrough (localhost vs Tailscale bind included).

## What you get

- **Unified chat** across Claude Code, Codex, Cursor, and Antigravity
- **Budgets** — keep spending visible while you switch harnesses
- **Session history** — chats persist on the host; switch harnesses without losing the thread
- **Delete chats** — remove a thread from Recent/Projects; empty drafts stay out of those lists
- **Workspaces & projects** — open folders and keep recent work close at hand
- **Search** — find past messages and jump straight to them

## Install & run

Requires [uv](https://docs.astral.sh/uv/). No separate npm step — the UI ships inside the package.

```bash
uvx --refresh --from git+https://github.com/steven-mi/agent-cowork uad serve
```

`--refresh` forces uv to re-fetch the git checkout. Without it, `uvx` may reuse a cached install and skip new commits on `main`.

Opens **http://127.0.0.1:8787** on the host (localhost-only by default). Useful flags: `--no-open`, `--port 8787`, `--host …`. If the port is already taken, `uad` exits with a clear error (try `--port 8788`); a prior instance may still be what the browser shows. For other devices, use Tailscale as in the [recommended setup](docs/RECOMMENDED_SETUP.md).

**Install uv first** (macOS / Linux), then the same command:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"
uvx --refresh --from git+https://github.com/steven-mi/agent-cowork uad serve
```

**One-liner** (installs uv if needed, then starts the app):

```bash
curl -LsSf https://raw.githubusercontent.com/steven-mi/agent-cowork/main/scripts/install.sh | sh
```

**Windows** (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
uvx --refresh --from git+https://github.com/steven-mi/agent-cowork uad serve
```

### Persist the CLI on your PATH

```bash
uv tool install --refresh git+https://github.com/steven-mi/agent-cowork
uad serve
# same entrypoint:
agent-cowork serve
# later, pick up new commits:
uv tool upgrade agent-cowork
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
