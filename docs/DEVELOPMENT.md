# Development

Contributor guide for **Agent Cowork** (CLI: `uad` / `agent-cowork`, Python package: `agent-cowork`, import: `agent_cowork`).

For install/run as a user, see the [README](../README.md).  
For the always-on host + Tailscale layout, see [RECOMMENDED_SETUP.md](RECOMMENDED_SETUP.md).

## Prerequisites

- [uv](https://docs.astral.sh/uv/) (Python env + packaging)
- Node.js + npm (React / Vite UI)
- Python ≥ 3.11 (pulled in by uv)

## Local setup

```bash
git clone https://github.com/steven-mi/agent-cowork.git
cd agent-cowork
uv sync --extra test --extra lint   # package + pytest + unused-code linters
npm install                         # Vite UI + knip
```

### Hot reload (`uad dev`)

One command starts the FastAPI backend and the Vite UI (proxies `/api`):

```bash
uv run uad dev                  # UI http://127.0.0.1:5173  ·  API :8787
```

Useful flags: `--port`, `--ui-port`, `--no-open`, `--replace`, `--reuse`. `uad stop` ends our listener on `--host`/`--port`. Ports must be in `1..65535`; if the API or UI port is already bound, the CLI exits before opening a browser (avoids a stale first-run tab from a prior instance).

### Production mode from a checkout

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

### Data locations

- App data & encrypted secrets: `~/.agent-cowork/` (override with `UAD_DATA_DIR`)
- Chat transcripts: `~/.agent-cowork/sessions/*.json` (same override)
- Model catalogs (per harness, ~24h TTL): `~/.agent-cowork/model-cache/*.json`
- If the checkout is not discoverable automatically, set `UAD_REPO_ROOT` to the repo path

## Repo layout

| Path | Role |
| --- | --- |
| `agent_cowork/` | Python package (CLI, FastAPI, adapters, packaged static UI) |
| `web/` | Vite + React frontend source |
| `shared/` | Shared TypeScript contracts used by the UI |
| `tests/` | Python tests (outside the installable package) |
| `docs/` | Contributor / setup docs |
| `scripts/` | Install helper + screenshot utilities |

## Frontend (Vite / React)

| Path | Role |
| --- | --- |
| `web/` | Vite + React app |
| `web/vite.config.ts` | Dev server (proxies `/api` → `:8787`); build output → `agent_cowork/static` |
| `shared/types.ts` | Shared types between UI and backend contracts |
| `package.json` | `npm run dev` / `npm run build` / `npm run typecheck` / `npm run lint:unused` |

Typical loop:

```bash
# terminal 1 — API only (optional if you prefer splitting from `uad dev`)
uv run uad serve --no-open --port 8787
# terminal 2
npm install
npm run dev                     # http://127.0.0.1:5173
```

Prefer `uv run uad dev` when you want both processes from one command.

## Packaging (`hatch_build`)

The wheel must embed the built UI so customers never need npm:

```bash
uv sync
uv run uad serve --build        # ensure static UI is in the wheel tree
uv build                        # dist/*.whl and dist/*.tar.gz
uv publish --publish-url https://test.pypi.org/legacy/   # TestPyPI
uv publish                                                   # PyPI (needs token)
```

`hatch_build.py` is a Hatch custom build hook:

- If `agent_cowork/static/index.html` + JS assets exist → no-op
- Else, when Node/npm are available → runs `npm install && npm run build`
- Else → fails the wheel build with a clear error

Commit `agent_cowork/static/**` so `uvx --refresh --from git+…` customers never need npm.

Do **not** commit `.pypirc` or tokens. Create an API token at  
https://pypi.org/manage/account/token/ (or TestPyPI). Use username `__token__`.

### Package identity

| | |
| --- | --- |
| **PyPI** | `agent-cowork` |
| **Import** | `agent_cowork` |
| **Console scripts** | `uad`, `agent-cowork` |

## Architecture overview

```
uad dev    →  Vite (hot reload) + FastAPI API
uad serve  →  FastAPI (local APIs + packaged static UI)
                ├── detect Claude / Codex / Cursor / Antigravity paths
                ├── app-local configs + secrets
                ├── chat sessions on disk (~/.agent-cowork/sessions)
                └── spawn Antigravity via `agy -p` (other harnesses next)
```

Useful entry points:

| Path | Role |
| --- | --- |
| `agent_cowork/cli.py` | `uad` / `agent-cowork` entrypoint (`serve` / `dev`) |
| `agent_cowork/server.py` | FastAPI app + static UI |
| `agent_cowork/store.py` | Config / secrets persistence |
| `agent_cowork/sessions.py` | Chat history + search |
| `agent_cowork/adapters/` | Harness plugin boundary (`protocol.Harness`) + adapters |
| `shared/harness-registry.json` | Shared harness metadata (ids, labels, modes, capabilities) |
| `agent_cowork/vendor_detect.py` | First-run vendor path detection |
| `web/src/components/` | Chat shell, sidebar, search, budgets, settings |

### Adding a harness

Harnesses are plugins behind `agent_cowork.adapters.protocol.Harness`. To add one:

1. **Metadata** — add an entry to [`shared/harness-registry.json`](../shared/harness-registry.json) (`order`, optional `core`, and a `harnesses.<id>` block: label, CLI names, capabilities, setup instructions, default settings, model/mode CLI meta, modes). That file is the single source of truth for backend + UI; hatch force-includes it into wheels at `agent_cowork/adapters/harness-registry.json` (do not commit a package-tree copy).
2. **Adapter module** — create `agent_cowork/adapters/<name>.py` with CLI helpers (`status`, `build_command`, `run_oneshot`, …) and a `Harness` subclass that delegates to them. Implement only what the existing harnesses use (discovery, models, modes, turn/stream, optional `stream_env` / `format_error`).
3. **Register** — import and `register(YourHarness())` inside `_ensure_booted()` in `agent_cowork/adapters/registry.py`.
4. **Fallback models** — add an offline catalog key in `agent_cowork/models.py` `HARNESS_MODELS` (and the matching list in `shared/types.ts` until that catalog is also registry-driven).
5. **Vendor detect** (optional) — teach `vendor_detect.py` how to find config/CLI paths on first run.
6. **Tests** — extend `tests/test_harness_protocol.py` / adapter tests; use a `FakeHarness` for isolation. Run `uv run pytest tests/test_harness_protocol.py tests/test_adapters.py`.

Runtime entrypoints (`get_adapter_status`, `run_adapter`, `stream_adapter`, store labels, modes) all read the registry — no second hard-coded provider list.

### Current product surface (for contributors)

- First-run vendor config detect + explicit reuse prompt (no silent sync)
- Config CRUD for Claude Code, Codex, Cursor, Antigravity
- Bottom harness picker (New + recent history sidebar)
- Local chat persistence (`/api/sessions…`)
- Harness switch continuity (same transcript across harnesses)
- Message search over past chats
- Secrets encrypted on disk by the CLI
- Stub budget panel (official Admin/Analytics later)
- Claude Code / Codex / Cursor / Antigravity adapters behind the shared `Harness` interface

## Testing

Python session / search / CLI tests:

```bash
uv sync --extra test --extra lint
uv run pytest
```

Frontend typecheck + routes smoke test:

```bash
npm install
npm run typecheck
npm run test:routes
```

Playwright is available as a devDependency for manual screenshot scripts under `scripts/`.

## Unused / dead-code lint

CI runs these on every PR (see `.github/workflows/ci.yml`). Locally:

```bash
# Python — unused imports/args (ruff) + dead symbols (vulture)
uv sync --extra lint
uv run ruff check agent_cowork hatch_build.py tests
uv run vulture

# Frontend — unused files/exports/deps (knip); tsc already has noUnusedLocals
npm install
npm run lint:unused
```

`knip` treats `web/src/**/*.test.ts` as entries so smoke tests are not flagged as unused files.

## Contributing / PRs

1. Branch from latest `main`.
2. Keep customer-facing docs in `README.md`; put developer detail here.
3. Prefer focused PRs (docs-only vs UI vs adapters).
4. Before opening a PR:
   - run the relevant tests / typecheck / unused-code lint above
   - if you change the UI, rebuild static assets (`uv run uad serve --build` or `npm run build`) and commit `agent_cowork/static/**` when customers need the update
5. Open a ready-for-review PR against `main` with a short summary of user-visible vs contributor-only changes.

Issues: https://github.com/steven-mi/agent-cowork/issues

## License

MIT — see [`LICENSE`](../LICENSE).
