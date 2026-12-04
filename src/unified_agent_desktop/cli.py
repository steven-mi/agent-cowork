from __future__ import annotations

import argparse
import webbrowser
from typing import Sequence

import uvicorn

from . import __version__
from .paths import data_root
from .server import create_app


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

    serve = sub.add_parser("serve", help="Serve the web UI and local APIs")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8787)
    serve.add_argument(
        "--open",
        dest="open_browser",
        action="store_true",
        default=True,
        help="Open the UI in a browser (default)",
    )
    serve.add_argument(
        "--no-open",
        dest="open_browser",
        action="store_false",
        help="Do not open a browser",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    command = args.command or "serve"
    if command != "serve":
        parser.print_help()
        return 1

    host = getattr(args, "host", "127.0.0.1")
    port = getattr(args, "port", 8787)
    open_browser = getattr(args, "open_browser", True)

    root = data_root()
    root.mkdir(parents=True, exist_ok=True)
    url = f"http://{host}:{port}"
    print(f"Unified Agent Desktop CLI v{__version__}")
    print(f"Listening on {url}")
    print(f"Data directory: {root}")
    print(f"API: {url}/api/health")

    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            print("Open the UI manually in your browser.")

    uvicorn.run(create_app(), host=host, port=port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
