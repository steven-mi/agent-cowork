"""Shared subprocess helpers for harness one-shot runs."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any


def resolve_binary(
    config: dict[str, Any] | None,
    *candidates: str,
    settings_keys: tuple[str, ...] = ("cliPath", "agentPath"),
) -> str | None:
    settings = (config or {}).get("settings") or {}
    names: list[str] = []
    for key in settings_keys:
        custom = str(settings.get(key) or "").strip()
        if custom:
            names.append(custom)
    names.extend(candidates)
    seen: set[str] = set()
    for name in names:
        if not name or name in seen:
            continue
        seen.add(name)
        path = Path(name)
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
        found = shutil.which(name)
        if found:
            return found
    return None


def workspace_cwd(config: dict[str, Any] | None) -> str | None:
    raw = (config or {}).get("workspacePath")
    if not raw:
        return None
    path = Path(str(raw)).expanduser()
    return str(path) if path.is_dir() else None


def run_command(
    cmd: list[str],
    *,
    cwd: str | None = None,
    timeout: float | None = 600.0,
    env: dict[str, str] | None = None,
    input_text: str | None = None,
) -> dict[str, Any]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            env=merged_env,
            input=input_text,
            check=False,
        )
    except FileNotFoundError:
        return {
            "ok": False,
            "error": f"binary not found: {cmd[0] if cmd else '?'}",
            "command": cmd,
            "returncode": 127,
            "stdout": "",
            "stderr": "",
            "text": "",
        }
    except subprocess.TimeoutExpired:
        return {
            "ok": False,
            "error": "timed out",
            "command": cmd,
            "returncode": 124,
            "stdout": "",
            "stderr": "",
            "text": "",
        }
    except OSError as exc:
        return {
            "ok": False,
            "error": str(exc),
            "command": cmd,
            "returncode": 1,
            "stdout": "",
            "stderr": "",
            "text": "",
        }

    stdout = completed.stdout or ""
    stderr = completed.stderr or ""
    text = stdout.strip()
    return {
        "ok": completed.returncode == 0 and bool(text),
        "returncode": completed.returncode,
        "command": cmd,
        "stdout": stdout,
        "stderr": stderr,
        "text": text,
        "error": None
        if completed.returncode == 0 and text
        else (stderr.strip() or stdout.strip() or f"exit {completed.returncode}"),
    }


def extract_text_payload(raw: str) -> str:
    """Best-effort: prefer plain text; unwrap common JSON envelopes."""
    text = (raw or "").strip()
    if not text:
        return ""
    if not (text.startswith("{") or text.startswith("[")):
        return text
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return text
    if isinstance(payload, str):
        return payload.strip()
    if isinstance(payload, dict):
        for key in (
            "result",
            "response",
            "message",
            "text",
            "output",
            "content",
            "final",
            "answer",
        ):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
            if isinstance(value, dict):
                nested = value.get("content") or value.get("text")
                if isinstance(nested, str) and nested.strip():
                    return nested.strip()
        # Cursor JSON often nests under `result`.
        result = payload.get("result")
        if isinstance(result, dict):
            for key in ("text", "content", "message"):
                value = result.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
    return text
