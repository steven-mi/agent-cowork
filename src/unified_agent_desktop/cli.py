from __future__ import annotations

import argparse
import errno
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import Sequence

import uvicorn

from . import __version__
from .paths import data_root
from .runtime import (
    clear_pid_file,
    inspect_port_occupant,
    probe_uad_health,
    stop_occupant,
    wait_until_bindable,
    write_pid_file,
)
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


def _port_in_use_message(
    host: str,
    port: int,
    *,
    flag: str = "--port",
    ours: bool = False,
) -> str:
    url = f"http://{host}:{port}"
    alt = 8788 if port == 8787 else (port + 1 if port < 65535 else 8788)
    if ours:
        return (
            f"Port {port} is already serving Agent Cowork on {host}.\n"
            "\n"
            "Reuse the running instance, or replace it with a fresh process:\n"
            f"  uad serve --reuse {flag} {port}\n"
            f"  uad serve --replace {flag} {port}\n"
            "\n"
            "Update (refresh uv cache + replace the listener):\n"
            "  uvx --refresh --from git+https://github.com/steven-mi/agent-cowork "
            "uad serve --replace\n"
            "\n"
            f"(Attempted URL was {url}.)"
        )
    return (
        f"Port {port} is already in use on {host}.\n"
        "\n"
        "Another process is still bound there (not identified as Agent Cowork). "
        "Stop that process, or start on a free port:\n"
        f"  uad serve {flag} {alt}\n"
        f"Then open http://{host}:{alt}\n"
        "\n"
        f"(Attempted URL was {url}.)"
    )


def _tcp_accepting(host: str, port: int) -> bool:
    host_bind = host
    if host.startswith("[") and host.endswith("]"):
        host_bind = host[1:-1]
    probe_host = "127.0.0.1" if host_bind in {"0.0.0.0", "::", ""} else host_bind
    try:
        with socket.create_connection((probe_host, port), timeout=0.35):
            return True
    except OSError:
        return False


def _bind_available(host: str, port: int) -> bool:
    if host.startswith("[") and host.endswith("]"):
        host_bind = host[1:-1]
        family = socket.AF_INET6
    elif ":" in host and host.count(":") >= 2:
        host_bind = host
        family = socket.AF_INET6
    else:
        host_bind = host
        family = socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.bind((host_bind, port))
        return True
    except OSError as exc:
        if _is_addr_in_use(exc):
            return False
        raise


def _prompt_replace(host: str, port: int, pid: int | None) -> bool:
    if not sys.stdin.isatty():
        return False
    who = f"pid {pid}" if pid else "an Agent Cowork process"
    try:
        answer = input(
            f"Port {port} on {host} is held by {who}. Replace it and continue? [Y/n] "
        )
    except EOFError:
        return False
    return answer.strip().lower() not in {"n", "no"}


def _prepare_listen_port(
    host: str,
    port: int,
    *,
    flag: str = "--port",
    replace: bool = False,
    reuse: bool = False,
    auto_replace_ours: bool = True,
) -> str | None:
    """Ensure ``host:port`` can be bound.

    Returns a reuse URL when ``--reuse`` keeps an existing healthy instance
    (caller should exit 0). Otherwise returns None and the port is free/claimed.
    """
    accepting = _tcp_accepting(host, port)
    bind_ok = False
    try:
        bind_ok = _bind_available(host, port)
    except OSError as exc:
        raise SystemExit(
            f"Cannot bind {host}:{port} ({exc}). Try a different {flag} or host."
        ) from None

    if bind_ok and not accepting:
        return None

    occupant = inspect_port_occupant(host, port)
    ours = bool(occupant and occupant.ours) or (
        probe_uad_health(host, port) is not None
    )

    if reuse and ours:
        url = f"http://{host}:{port}"
        version = ""
        if occupant and occupant.health and occupant.health.get("version"):
            version = f" (v{occupant.health['version']})"
        print(f"Agent Cowork already running at {url}{version}.")
        print("Leaving the existing process in place (--reuse).")
        return url

    should_replace = False
    if ours:
        if replace or auto_replace_ours:
            should_replace = True
        elif _prompt_replace(host, port, occupant.pid if occupant else None):
            should_replace = True
        else:
            raise SystemExit(_port_in_use_message(host, port, flag=flag, ours=True))
    elif replace:
        # --replace never kills unidentified foreign listeners.
        raise SystemExit(
            _port_in_use_message(host, port, flag=flag, ours=False)
            + "\n\n--replace only stops a detected Agent Cowork / uad listener."
        )
    else:
        raise SystemExit(_port_in_use_message(host, port, flag=flag, ours=False))

    if should_replace:
        if occupant is None:
            # Health said ours but we could not resolve a PID — still try waiting.
            raise SystemExit(
                _port_in_use_message(host, port, flag=flag, ours=True)
                + "\n\nCould not resolve the listener PID to stop it. "
                "Stop it manually, then retry."
            )
        label = f"pid {occupant.pid}" if occupant.pid else "prior instance"
        print(f"Stopping existing Agent Cowork ({label}) on {host}:{port}…")
        try:
            stop_occupant(occupant, host, port)
        except RuntimeError as exc:
            raise SystemExit(str(exc)) from None
        if not wait_until_bindable(host, port, timeout=8.0):
            raise SystemExit(
                f"Port {port} is still busy after stopping the previous process. "
                "Wait a few seconds for TIME_WAIT, then retry with --replace."
            )
        print("Port free — starting a new instance.")
    return None


def _ensure_listen_available(host: str, port: int, *, flag: str = "--port") -> None:
    """Fail fast with a clear message if host:port cannot be bound (no replace)."""
    _prepare_listen_port(
        host,
        port,
        flag=flag,
        replace=False,
        reuse=False,
        auto_replace_ours=False,
    )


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

    stop = sub.add_parser(
        "stop",
        help="Stop the Agent Cowork listener on --host/--port (if it is ours)",
    )
    stop.add_argument("--host", default="127.0.0.1")
    stop.add_argument(
        "--port",
        type=_port_type,
        default=8787,
        help="Listener port to stop (default: 8787)",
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
    parser.add_argument(
        "--replace",
        action="store_true",
        help="Stop an existing Agent Cowork listener on this port, then start",
    )
    parser.add_argument(
        "--reuse",
        action="store_true",
        help="If Agent Cowork is already serving this port, print its URL and exit",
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


def _run_stop(args: argparse.Namespace) -> int:
    host = args.host
    port = args.port
    occupant = inspect_port_occupant(host, port)
    if occupant is None or not occupant.ours:
        print(f"No Agent Cowork listener found on {host}:{port}.")
        return 0
    label = f"pid {occupant.pid}" if occupant.pid else "listener"
    print(f"Stopping Agent Cowork ({label}) on {host}:{port}…")
    try:
        stop_occupant(occupant, host, port)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
    print("Stopped.")
    return 0


def _run_serve(args: argparse.Namespace) -> int:
    if getattr(args, "replace", False) and getattr(args, "reuse", False):
        raise SystemExit("Use only one of --replace or --reuse.")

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
    reused = _prepare_listen_port(
        host,
        port,
        flag="--port",
        replace=bool(getattr(args, "replace", False)),
        reuse=bool(getattr(args, "reuse", False)),
        # Auto-replace our own stale listener so `uvx --refresh … uad serve`
        # reliably updates without a manual kill.
        auto_replace_ours=not bool(getattr(args, "reuse", False)),
    )
    if reused is not None:
        if args.open_browser:
            _open_browser(reused)
        return 0

    url = f"http://{host}:{port}"
    _print_banner(mode="prod", url=url)

    config = uvicorn.Config(create_app(), host=host, port=port, log_level="info")
    server = uvicorn.Server(config)
    write_pid_file(host, port)
    cleaned = False

    def _cleanup(*_sig: object) -> None:
        nonlocal cleaned
        server.should_exit = True
        if not cleaned:
            clear_pid_file(host, port, pid=os.getpid())
            cleaned = True

    prev_int = signal.signal(signal.SIGINT, _cleanup)
    prev_term = signal.signal(signal.SIGTERM, _cleanup)

    if args.open_browser:
        def _open_when_ready() -> None:
            for _ in range(100):
                if server.started:
                    _open_browser(url)
                    return
                if server.should_exit:
                    return
                time.sleep(0.05)

        threading.Thread(
            target=_open_when_ready, name="uad-open-browser", daemon=True
        ).start()

    try:
        server.run()
    except OSError as exc:
        if _is_addr_in_use(exc):
            raise SystemExit(
                _port_in_use_message(host, port, flag="--port", ours=False)
            ) from None
        raise
    finally:
        _cleanup()
        signal.signal(signal.SIGINT, prev_int)
        signal.signal(signal.SIGTERM, prev_term)
    return 0


def _run_dev(args: argparse.Namespace) -> int:
    if getattr(args, "replace", False) and getattr(args, "reuse", False):
        raise SystemExit("Use only one of --replace or --reuse.")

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

    reused = _prepare_listen_port(
        api_host,
        api_port,
        flag="--port",
        replace=bool(getattr(args, "replace", False)),
        reuse=bool(getattr(args, "reuse", False)),
        auto_replace_ours=not bool(getattr(args, "reuse", False)),
    )
    if reused is not None:
        print(
            "API port already served by Agent Cowork. "
            "Refusing to start a second `uad dev` (--reuse). "
            "Stop it first or use --replace."
        )
        return 0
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
    write_pid_file(api_host, api_port)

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
        clear_pid_file(api_host, api_port, pid=os.getpid())
        exc = api_error[0]
        if _is_addr_in_use(exc):
            raise SystemExit(
                _port_in_use_message(api_host, api_port, flag="--port")
            ) from None
        raise SystemExit(f"API server failed to start: {exc}") from None
    if stop.is_set() and not server.started:
        clear_pid_file(api_host, api_port, pid=os.getpid())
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
        clear_pid_file(api_host, api_port, pid=os.getpid())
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
        clear_pid_file(api_host, api_port, pid=os.getpid())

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
    if command == "stop":
        return _run_stop(args)
    if command == "dev":
        return _run_dev(args)

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
