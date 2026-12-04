# Agent Cowork

Harnesses are becoming commodities; power users want to optimize for price. **Agent Cowork** bridges that gap — use all your powerful agents, cross-compatible with each other, in a single tool for your project.

A local **CLI** (`uad` / `agent-cowork`) that serves a **browser UI** and bridges **Claude Code**, **OpenAI Codex**, **Cursor**, and **Google Antigravity** on your machine.

Not Electron. Not a remote-only web app for v1.

## Run (production — one command)

Requires [uv](https://docs.astral.sh/uv/) (installs Python deps automatically). **No separate npm step** — the UI is built into the package.

**macOS / Linux** (if you already have uv):

```bash
uvx --from git+https://github.com/steven-mi/agent-cowork uad serve
```

Opens **http://127.0.0.1:8787**. Useful flags: `--no-open`, `--port 8787`, `--host 127.0.0.1`.

Install uv first if needed, then the same command:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source "$HOME/.local/bin/env"
uvx --from git+https://github.com/steven-mi/agent-cowork uad serve
```

Or a single curl that installs uv (when missing) and starts the app:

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

## Package name

| | |
| --- | --- |
| **PyPI** | `agent-cowork` |
| **Import** | `unified_agent_desktop` |
| **Console scripts** | `uad`, `agent-cowork` |

## Develop from source (uv)

Requires [uv](https://docs.astral.sh/uv/) and Node.js (for the React UI).

```bash
git clone https://github.com/steven-mi/agent-cowork.git
cd agent-cowork
uv sync                         # create .venv + install the package
```

### Development (hot reload)

One command starts the FastAPI backend and the Vite UI (proxies `/api`):

```bash
uv run uad dev                  # UI http://127.0.0.1:5173  ·  API :8787
```

Useful flags: `--port`, `--ui-port`, `--no-open`.

### Production from a checkout

Builds the frontend if needed, then serves API + static assets:

```bash
uv run uad serve                # http://127.0.0.1:8787
# aliases:
uv run uad prod
uv run uad serve --build        # force npm install + npm run build first
```

After `uv sync`, the console script is also on the venv PATH:

```bash
source .venv/bin/activate
uad dev
uad serve
```

Data & encrypted secrets: `~/.agent-cowork/` (override with `UAD_DATA_DIR`).  
Chat transcripts: `~/.agent-cowork/sessions/*.json` (same override).  
If the checkout is not discoverable automatically, set `UAD_REPO_ROOT` to the repo path.

## What works now

- First-run vendor config detect + explicit reuse prompt (no silent sync)
- Config CRUD for Claude Code, Codex, Cursor, Antigravity
- Bottom harness picker (New + recent history sidebar)
- **Local chat persistence** — messages saved on disk by the CLI (`/api/sessions…`)
- **Harness switch continuity** — changing Claude / Codex / Cursor (or Antigravity) in a chat keeps the same transcript
- **Message search** — sidebar search over past chats; jump to the matching message
- Secrets stored encrypted on disk by the CLI
- Stub budget panel (official Admin/Analytics later)
- Antigravity adapter: real `agy -p` command builder + optional oneshot spawn
  (`GET /api/adapters/antigravity`, `POST /api/adapters/antigravity/run`)
- Chat UI for other harnesses (live adapter replies not fully wired yet; user messages still persist)

## Architecture

```
uad dev    →  Vite (hot reload) + FastAPI API
uad serve  →  FastAPI (local APIs + packaged static UI)
                ├── detect Claude / Codex / Cursor / Antigravity paths
                ├── app-local configs + secrets
                ├── chat sessions on disk (~/.agent-cowork/sessions)
                └── spawn Antigravity via `agy -p` (other harnesses next)
```

## Build / publish the Python package

```bash
uv sync
uv run uad serve --build        # ensure static UI is in the wheel tree
uv build                        # dist/*.whl and dist/*.tar.gz
uv publish --publish-url https://test.pypi.org/legacy/   # TestPyPI
uv publish                                                   # PyPI (needs token)
```

The hatch build hook fails the wheel build if static UI assets are missing (and will run `npm install && npm run build` when Node is available). Commit `src/unified_agent_desktop/static/**` so `uvx --from git+…` customers never need npm.

Do **not** commit `.pypirc` or tokens. Create an API token at  
https://pypi.org/manage/account/token/ (or TestPyPI). Use username `__token__`.

## License

MIT — see `LICENSE`.
