# Unified Agent Desktop

Local **CLI** (`uad`) that serves a **browser UI** and bridges **Claude Code**, **OpenAI Codex**, **Cursor**, and **Google Antigravity** on your machine.

Not Electron. Not a remote-only web app for v1.

## Package name

| | |
| --- | --- |
| **PyPI** | `agent-cowork` |
| **Import** | `unified_agent_desktop` |
| **Console scripts** | `uad`, `agent-cowork` |

## Quick start (uv)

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

### Production (packaged static UI)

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
If the checkout is not discoverable automatically, set `UAD_REPO_ROOT` to the repo path.

## What works now

- First-run vendor config detect + explicit reuse prompt (no silent sync)
- Config CRUD for Claude Code, Codex, Cursor, Antigravity
- Bottom harness picker (New + recent history sidebar)
- Secrets stored encrypted on disk by the CLI
- Stub budget panel (official Admin/Analytics later)
- Antigravity adapter: real `agy -p` command builder + optional oneshot spawn
  (`GET /api/adapters/antigravity`, `POST /api/adapters/antigravity/run`)
- Chat UI chrome for other harnesses (adapters not fully wired yet)

## Architecture

```
uad dev    →  Vite (hot reload) + FastAPI API
uad serve  →  FastAPI (local APIs + packaged static UI)
                ├── detect Claude / Codex / Cursor / Antigravity paths
                ├── app-local configs + secrets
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

Do **not** commit `.pypirc` or tokens. Create an API token at  
https://pypi.org/manage/account/token/ (or TestPyPI). Use username `__token__`.

## License

MIT — see `LICENSE`.
