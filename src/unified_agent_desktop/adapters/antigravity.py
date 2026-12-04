"""Google Antigravity harness adapter — documented `agy` headless CLI.

Official surface: https://antigravity.google/docs/cli/headless/
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any


DEFAULT_BINARY = "agy"


def resolve_binary(config: dict[str, Any] | None = None) -> str | None:
    settings = (config or {}).get("settings") or {}
    candidate = str(settings.get("cliPath") or DEFAULT_BINARY).strip() or DEFAULT_BINARY
    path = Path(candidate)
    if path.is_file():
        return str(path)
    return shutil.which(candidate)


def build_command(
    prompt: str,
    *,
    config: dict[str, Any] | None = None,
    output_format: str | None = None,
) -> list[str]:
    """Build `agy -p … --output-format stream-json` (+ optional flags from config)."""
    cfg = config or {}
    settings = cfg.get("settings") or {}
    binary = resolve_binary(cfg) or str(settings.get("cliPath") or DEFAULT_BINARY)
    fmt = output_format or str(settings.get("outputFormat") or "stream-json")
    cmd: list[str] = [binary, "-p", prompt, "--output-format", fmt]

    model = cfg.get("model")
    if model:
        cmd.extend(["--model", str(model)])

    mode = settings.get("mode")
    if mode and str(mode) not in {"", "default"}:
        cmd.extend(["--mode", str(mode)])

    if settings.get("sandbox"):
        cmd.append("--sandbox")

    if settings.get("dangerouslySkipPermissions"):
        cmd.append("--dangerously-skip-permissions")

    return cmd


def adapter_status(config: dict[str, Any] | None = None) -> dict[str, Any]:
    binary = resolve_binary(config)
    example = build_command(
        "In one sentence, what is a git rebase?",
        config=config or {"settings": {"cliPath": binary or DEFAULT_BINARY}},
    )
    if binary:
        return {
            "provider": "antigravity",
            "available": True,
            "binary": binary,
            "commandExample": example,
            "message": (
                "Antigravity CLI found. Headless runs use "
                "`agy -p … --output-format stream-json` (official docs)."
            ),
        }
    return {
        "provider": "antigravity",
        "available": False,
        "binary": None,
        "commandExample": example,
        "message": (
            "agy not on PATH. Install from "
            "https://antigravity.google/docs/ or set settings.cliPath."
        ),
    }


def run_oneshot(
    prompt: str,
    *,
    config: dict[str, Any] | None = None,
    timeout: float | None = 600.0,
) -> dict[str, Any]:
    """Spawn a one-shot headless Antigravity run and return parsed stdout.

    Uses `--output-format json` for a single envelope (easier for callers).
    Requires prior interactive `agy` auth when no credentials are cached.
    """
    status = adapter_status(config)
    if not status["available"]:
        return {
            "ok": False,
            "error": status["message"],
            "command": status["commandExample"],
        }

    cfg = dict(config or {})
    settings = dict(cfg.get("settings") or {})
    settings["outputFormat"] = "json"
    cfg["settings"] = settings
    cmd = build_command(prompt, config=cfg, output_format="json")

    cwd = cfg.get("workspacePath") or None
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd if cwd and Path(str(cwd)).is_dir() else None,
            check=False,
        )
    except FileNotFoundError:
        return {"ok": False, "error": "agy binary disappeared", "command": cmd}
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "agy timed out", "command": cmd}

    stdout = (completed.stdout or "").strip()
    stderr = (completed.stderr or "").strip()
    payload: Any = None
    if stdout:
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError:
            payload = {"raw": stdout}

    return {
        "ok": completed.returncode == 0,
        "returncode": completed.returncode,
        "command": cmd,
        "result": payload,
        "stderr": stderr,
    }
