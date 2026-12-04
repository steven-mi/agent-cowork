# Unified Agent Desktop

Local **CLI** (`uad`) that serves a **browser UI** and bridges **Claude Code**, **OpenAI Codex**, and **Cursor** on your machine.

Not Electron. Not a remote-only web app for v1.

## Package name

**PyPI:** `agent-cowork`  \n**Import module:** `unified_agent_desktop`  
**Console script:** `uad`  
**Python module:** `unified_agent_desktop`

## Quick start (from source)

```bash
cd /agent/unified-agent-desktop   # or your clone path
npm install
npm run build                     # React UI → src/unified_agent_desktop/static
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
uad serve                         # http://127.0.0.1:8787
```

Dev UI with hot reload (API still from Python CLI):

```bash
# terminal 1
uad serve --no-open --port 8787
# terminal 2
npm run dev                       # http://127.0.0.1:5173 proxies /api → :8787
```

Data & encrypted secrets: `~/.agent-cowork/` (override with `UAD_DATA_DIR`).

## What works now

- First-run vendor config detect + explicit reuse prompt (no silent sync)
- Config CRUD for Claude Code, Codex, Cursor
- Secrets stored encrypted on disk by the CLI
- Stub budget panel (official Admin/Analytics later)
- Chat UI chrome (adapters not wired yet)

## Architecture

```
uad serve  →  FastAPI (local APIs + static UI)
                ├── detect Claude Code / Codex / Cursor paths
                ├── app-local configs + secrets
                └── later: spawn harness CLIs / stream chat
```

## Build the Python package (no upload)

```bash
npm install && npm run build
pip install build twine
python -m build                   # creates dist/*.whl and dist/*.tar.gz
twine check dist/*
```

### Publish to PyPI (when you have credentials)

Do **not** commit `.pypirc` or tokens.

```bash
# Test PyPI first (recommended)
twine upload --repository testpypi dist/*

# Production PyPI
twine upload dist/*
```

With `uv` (if installed):

```bash
uv build
uv publish --publish-url https://test.pypi.org/legacy/   # test
uv publish                                               # prod (needs token)
```

Create an API token at https://pypi.org/manage/account/token/ (or TestPyPI).  
Use username `__token__` and the token as the password.

## Git remote

```bash
git remote add origin https://github.com/steven-mi/agent-cowork.git
git push -u origin main
```

## License

MIT — see `LICENSE`.
