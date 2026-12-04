from __future__ import annotations

import argparse
import errno
import os
import shutil
import signal
import socket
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


def _port_type(value: str) -> int:
    """argparse type: TCP port in 1..65535."""
    try:
        port = int(value, 10)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid port: {value!r}") from exc
    if port < 1 or port > 65535:
        raise argparse.ArgumentTypeError(
            f"port must be between 1 and 65535 (got {port})"
        )
    return port


def _is_addr_in_use(exc: BaseException) -> bool:
    if isinstance(exc, OSError):
        if exc.errno == errno.EADDRINUSE:
            return True
        wsa = getattr(errno, "WSAEADDRINUSE", None)
        if wsa is not None and exc.errno == wsa:
            return True
    return "address already in use" in str(exc).lower()


def _port_in_use_message(host: str, port: int, *, flag: str = "--port") -> str:
    url = f"http://{host}:{port}"
    alt = 8788 if port == 8787 else (port + 1 if port < 65535 else 8788)
    return (
        f"Port {port} is already in use on {host}.\n"
        "\n"
        "Another Agent Cowork / uad process (or something else) is still bound "
        "there. The browser may show a stale first-run / loading screen from "
        "that older instance.\n"
        "\n"
        "Stop the process using that port, or start on a free port:\n"
        f"  uad serve {flag} {alt}\n"
        f"Then open http://{host}:{alt}\n"
        "\n"
        f"(Attempted URL was {url}.)"
    )


def _ensure_listen_available(host: str, port: int, *, flag: str = "--port") -> None:
    """Fail fast with a clear message if host:port cannot be bound.

    Probe with a plain bind (no ``SO_REUSEADDR``) so macOS does not report a
    busy listen address as free. Also treat an already-accepting TCP peer as
    busy — that is the stale-browser / prior ``uad serve`` case.
    """
    if host.startswith("[") and host.endswith("]"):
        host_bind = host[1:-1]
        family = socket.AF_INET6
    elif ":" in host and host.count(":") >= 2:
        host_bind = host
        family = socket.AF_INET6
    else:
        host_bind = host
        family = socket.AF_INET

    # Something already answering on this port (prior uad, etc.).
    probe_host = "127.0.0.1" if host_bind in {"0.0.0.0", "::", ""} else host_bind
    try:
        with socket.create_connection((probe_host, port), timeout=0.35):
            raise SystemExit(_port_in_use_message(host, port, flag=flag))
    except OSError:
        pass

    try:
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.bind((host_bind, port))
    except OSError as exc:
        if _is_addr_in_use(exc):
            raise SystemExit(_port_in_use_message(host, port, flag=flag)) from None
        raise SystemExit(
            f"Cannot bind {host}:{port} ({exc}). "
            f"Try a different {flag} or host."
        ) from None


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
        type=_port_type,
        default=5173,
        help="Vite dev server port (default: 5173)",
    )
    return parser


def _add_server_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--port",
        type=_port_type,
        default=8787,
        help="API / prod UI listen port (default: 8787)",
    )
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
    # Check before banner / browser open so a busy port does not leave the
    # user on a stale first-run screen from a prior instance.
    _ensure_listen_available(host, port, flag="--port")
    url = f"http://{host}:{port}"
    _print_banner(mode="prod", url=url)

    if args.open_browser:
        _open_browser(url)

    try:
        uvicorn.run(create_app(), host=host, port=port, log_level="info")
    except OSError as exc:
        if _is_addr_in_use(exc):
            raise SystemExit(_port_in_use_message(host, port, flag="--port")) from None
        raise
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

    _ensure_listen_available(api_host, api_port, flag="--port")
    _ensure_listen_available("127.0.0.1", ui_port, flag="--ui-port")

    _print_banner(mode="dev", url=ui_url, api_url=api_url)
    print("Vite proxies /api → API. Edit web/ for hot reload.")

    stop = threading.Event()
    api_error: list[BaseException] = []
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
        except BaseException as exc:  # noqa: BLE001 — surface bind failures to main
            api_error.append(exc)
        finally:
            stop.set()

    api_thread = threading.Thread(target=_serve_api, name="uad-api", daemon=True)
    api_thread.start()

    # Wait briefly for the API to bind before starting Vite / opening the browser.
    for _ in range(50):
        if stop.is_set() or server.started:
            break
        time.sleep(0.05)

    if api_error:
        exc = api_error[0]
        if _is_addr_in_use(exc):
            raise SystemExit(
                _port_in_use_message(api_host, api_port, flag="--port")
            ) from None
        raise SystemExit(f"API server failed to start: {exc}") from None
    if stop.is_set() and not server.started:
        raise SystemExit(
            _port_in_use_message(api_host, api_port, flag="--port")
            if not api_error
            else f"API server failed to start on {api_host}:{api_port}."
        )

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
