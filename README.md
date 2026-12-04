# Agent Cowork

Harnesses are becoming commodities; power users want to optimize for price. **Agent Cowork** bridges that gap — use all your powerful agents, cross-compatible with each other, in a single tool for your project.

A local CLI (`uad` / `agent-cowork`) that serves a browser UI for **Claude Code**, **OpenAI Codex**, **Cursor**, and **Google Antigravity** on your machine.

## Demo

Sidebar, search (Ctrl+K), project folder picker, and harness switching:

https://github.com/steven-mi/agent-cowork/blob/main/docs/demo.mp4

<video src="docs/demo.mp4" controls width="720" title="Agent Cowork UI demo"></video>

[Watch the demo video](docs/demo.mp4)

## Recommended setup

Run Agent Cowork on an always-on machine (e.g. a Mac Mini) and open the UI from every device over Tailscale. See **[docs/RECOMMENDED_SETUP.md](docs/RECOMMENDED_SETUP.md)** for the short walkthrough (localhost vs Tailscale bind included).

## What you get

- **Unified chat** across Claude Code, Codex, Cursor, and Antigravity
- **Budgets** — keep spending visible while you switch harnesses
- **Session history** — chats persist locally; switch harnesses without losing the thread
- **Workspaces & projects** — open folders and keep recent work close at hand
- **Search** — find past messages and jump straight to them

Runs locally (not Electron, not a remote-only web app for v1). Data stays under `~/.agent-cowork/`.

## Install & run

Requires [uv](https://docs.astral.sh/uv/). No separate npm step — the UI ships inside the package.

```bash
uvx --from git+https://github.com/steven-mi/agent-cowork uad serve
```

Opens **http://127.0.0.1:8787**. Useful flags: `--no-open`, `--port 8787`, `--host 127.0.0.1`.

**Install uv first** (macOS / Linux), then the same command:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"
uvx --from git+https://github.com/steven-mi/agent-cowork uad serve
```

**One-liner** (installs uv if needed, then starts the app):

```bash
curl -LsSf https://raw.githubusercontent.com/steven-mi/agent-cowork/main/scripts/install.sh | sh
```

**Windows** (PowerShell):

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
uvx --from git+https://github.com/steven-mi/agent-cowork uad serve
```

### Persist the CLI on your PATH

```bash
uv tool install git+https://github.com/steven-mi/agent-cowork
uad serve
# same entrypoint:
agent-cowork serve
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
