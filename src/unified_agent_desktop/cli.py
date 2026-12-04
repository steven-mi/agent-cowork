from __future__ import annotations

import argparse
import os
import shutil
import signal
import subprocess
import threading
import time
import webbrowser
from pathlib import Path
from typing import Sequence

import uvicorn

from . import __version__
from .paths import data_root
from .server import create_app, static_dir


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="uad",
        description=(
            "Unified Agent Desktop — local CLI that serves the browser UI "
            "and bridges Claude Code, Codex, and Cursor on this machine."
        ),
    )
    parser.add_argument("--version", action="version", version=f"uad {__version__}")
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser(
        "serve",
        aliases=["prod"],
        help="Build (optional) and serve the packaged static UI + local APIs",
    )
    _add_server_flags(serve)
    serve.add_argument(
        "--build",
        action="store_true",
        help="Run npm install && npm run build before serving",
    )

    dev = sub.add_parser(
        "dev",
        help="Hot-reload UI (Vite) + local API in one command",
    )
    _add_server_flags(dev)
    dev.add_argument(
        "--ui-port",
        type=int,
        default=5173,
        help="Vite dev server port (default: 5173)",
    )
    return parser


def _add_server_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument(
        "--open",
        dest="open_browser",
        action="store_true",
        default=True,
        help="Open the UI in a browser (default)",
    )
    parser.add_argument(
        "--no-open",
        dest="open_browser",
        action="store_false",
        help="Do not open a browser",
    )


def _find_repo_root() -> Path | None:
    """Locate the source checkout (package.json + web/)."""
    candidates: list[Path] = []
    env = os.environ.get("UAD_REPO_ROOT", "").strip()
    if env:
        candidates.append(Path(env).expanduser().resolve())
    candidates.append(Path.cwd().resolve())
    # Editable install: .../src/unified_agent_desktop/cli.py → repo root
    candidates.append(Path(__file__).resolve().parents[2])

    seen: set[Path] = set()
    for start in candidates:
        if start in seen:
            continue
        seen.add(start)
        for path in (start, *start.parents):
            if (path / "package.json").is_file() and (path / "web").is_dir():
                return path
    return None


def _ensure_npm(repo_root: Path) -> str:
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit(
            "npm not found on PATH. Install Node.js, then retry "
            "(needed for the React UI)."
        )
    if not (repo_root / "node_modules").is_dir():
        print("Installing frontend dependencies (npm install)…")
        subprocess.run([npm, "install"], cwd=repo_root, check=True)
    return npm


def _build_frontend(repo_root: Path) -> None:
    npm = _ensure_npm(repo_root)
    print("Building frontend (npm run build)…")
    subprocess.run([npm, "run", "build"], cwd=repo_root, check=True)


def _print_banner(*, mode: str, url: str, api_url: str | None = None) -> None:
    root = data_root()
    root.mkdir(parents=True, exist_ok=True)
    print(f"Unified Agent Desktop CLI v{__version__} ({mode})")
    print(f"UI:  {url}")
    if api_url:
        print(f"API: {api_url}")
        print(f"     {api_url}/api/health")
    else:
        print(f"API: {url}/api/health")
    print(f"Data directory: {root}")


def _open_browser(url: str) -> None:
    try:
        webbrowser.open(url)
    except Exception:
        print("Open the UI manually in your browser.")


def _run_serve(args: argparse.Namespace) -> int:
    if args.build:
        repo = _find_repo_root()
        if repo is None:
            raise SystemExit(
                "Could not find the source checkout (package.json + web/). "
                "Set UAD_REPO_ROOT or run from the repo root."
            )
        _build_frontend(repo)
    elif not (static_dir() / "index.html").is_file():
        repo = _find_repo_root()
        if repo is not None:
            print("Static UI missing — building once…")
            _build_frontend(repo)
        else:
            print(
                "Warning: static UI not built. Run `uad serve --build` from the "
                "repo, or `npm run build`, then restart."
            )

    host = args.host
    port = args.port
    url = f"http://{host}:{port}"
    _print_banner(mode="prod", url=url)

    if args.open_browser:
        _open_browser(url)

    uvicorn.run(create_app(), host=host, port=port, log_level="info")
    return 0


def _run_dev(args: argparse.Namespace) -> int:
    repo = _find_repo_root()
    if repo is None:
        raise SystemExit(
            "Could not find the source checkout (package.json + web/). "
            "Set UAD_REPO_ROOT or run `uv run uad dev` from the repo root."
        )

    npm = _ensure_npm(repo)
    api_host = args.host
    api_port = args.port
    ui_port = args.ui_port
    api_url = f"http://{api_host}:{api_port}"
    ui_url = f"http://127.0.0.1:{ui_port}"

    _print_banner(mode="dev", url=ui_url, api_url=api_url)
    print("Vite proxies /api → API. Edit web/ for hot reload.")

    stop = threading.Event()
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(),
            host=api_host,
            port=api_port,
            log_level="info",
        )
    )

    def _serve_api() -> None:
        try:
            server.run()
        finally:
            stop.set()

    api_thread = threading.Thread(target=_serve_api, name="uad-api", daemon=True)
    api_thread.start()

    # Wait briefly for the API to bind before starting Vite / opening the browser.
    for _ in range(50):
        if stop.is_set():
            break
        time.sleep(0.05)

    env = os.environ.copy()
    # Keep Vite on a fixed host/port so the proxy target stays predictable.
    env.setdefault("BROWSER", "none")

    vite = subprocess.Popen(
        [
            npm,
            "run",
            "dev",
            "--",
            "--host",
            "127.0.0.1",
            "--port",
            str(ui_port),
            "--strictPort",
        ],
        cwd=repo,
        env=env,
    )

    def _shutdown(*_sig: object) -> None:
        stop.set()
        server.should_exit = True
        if vite.poll() is None:
            vite.send_signal(signal.SIGTERM)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    if args.open_browser:
        # Give Vite a moment to print its ready URL.
        time.sleep(0.8)
        _open_browser(ui_url)

    try:
        while not stop.is_set() and vite.poll() is None:
            time.sleep(0.2)
    finally:
        _shutdown()
        if vite.poll() is None:
            try:
                vite.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vite.kill()
        server.should_exit = True
        api_thread.join(timeout=5)

    code = vite.returncode
    return 0 if code in (0, None, -signal.SIGTERM, -signal.SIGINT) else int(code)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    command = args.command
    if command is None:
        parser.print_help()
        print("\nHint: use `uad dev` for hot reload, or `uad serve` for production.")
        return 1

    if command in {"serve", "prod"}:
        return _run_serve(args)
    if command == "dev":
        return _run_dev(args)

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
