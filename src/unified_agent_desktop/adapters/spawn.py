"""Shared subprocess helpers for harness one-shot runs."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

# Stable empty directory for conversation-only runs. Harnesses that require a
# cwd must not inherit the `uad serve` process directory.
_NO_FOLDER_DIRNAME = "agent-cowork-nofolder"


def _basename_ok(name: str, accept_basenames: tuple[str, ...] | None) -> bool:
    if not accept_basenames:
        return True
    base = Path(name).name.lower()
    allowed = {item.lower() for item in accept_basenames}
    if base in allowed:
        return True
    # Allow versioned installs like cursor-agent-2026.12.02
    return any(base.startswith(f"{item.lower()}-") for item in accept_basenames)


def resolve_binary(
    config: dict[str, Any] | None,
    *candidates: str,
    settings_keys: tuple[str, ...] = ("cliPath", "agentPath"),
    accept_basenames: tuple[str, ...] | None = None,
) -> str | None:
    """Resolve a harness binary, ignoring stale paths from another provider.

    ``accept_basenames`` (e.g. ``("agy",)``) drops custom ``cliPath`` values
    that clearly belong to a different CLI — the bug that made Antigravity
    spawn ``claude`` after a harness switch.
    """
    allowed = accept_basenames or candidates
    settings = (config or {}).get("settings") or {}
    names: list[str] = []
    for key in settings_keys:
        custom = str(settings.get(key) or "").strip()
        if custom and _basename_ok(custom, allowed):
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


def is_conversation_only(config: dict[str, Any] | None) -> bool:
    """True when no project folder is set (explicit no-folder / chat-only mode)."""
    raw = (config or {}).get("workspacePath")
    return not (raw and str(raw).strip())


def conversation_only_cwd() -> str:
    """Disposable empty directory used when no project folder is selected."""
    root = Path(tempfile.gettempdir()) / _NO_FOLDER_DIRNAME
    root.mkdir(parents=True, exist_ok=True)
    return str(root)


def workspace_cwd(config: dict[str, Any] | None) -> str | None:
    """Return the configured project folder, or None for no-folder mode.

    None means conversation-only — callers must not treat this as "inherit
    process cwd". Use ``resolve_run_cwd`` when spawning a harness.
    """
    raw = (config or {}).get("workspacePath")
    if not raw or not str(raw).strip():
        return None
    path = Path(str(raw)).expanduser()
    return str(path) if path.is_dir() else None


def resolve_run_cwd(config: dict[str, Any] | None) -> str:
    """Cwd for a harness spawn: project folder, else empty no-folder temp dir."""
    cwd = workspace_cwd(config)
    if cwd:
        return cwd
    return conversation_only_cwd()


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


def run_command_streaming(
    cmd: list[str],
    *,
    cwd: str | None = None,
    timeout: float | None = 600.0,
    env: dict[str, str] | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield stdout/stderr lines, then a final exit event."""
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=cwd,
            env=merged_env,
            bufsize=1,
        )
    except FileNotFoundError:
        yield {
            "type": "exit",
            "ok": False,
            "error": f"binary not found: {cmd[0] if cmd else '?'}",
            "command": cmd,
            "returncode": 127,
            "stdout": "",
            "stderr": "",
            "text": "",
        }
        return
    except OSError as exc:
        yield {
            "type": "exit",
            "ok": False,
            "error": str(exc),
            "command": cmd,
            "returncode": 1,
            "stdout": "",
            "stderr": "",
            "text": "",
        }
        return

    stdout_chunks: list[str] = []
    stderr_chunks: list[str] = []
    deadline = (time.monotonic() + timeout) if timeout else None

    assert proc.stdout is not None
    assert proc.stderr is not None

    # Read stdout line-by-line for stream-json / partial text; drain stderr after.
    try:
        while True:
            if deadline is not None and time.monotonic() > deadline:
                proc.kill()
                yield {
                    "type": "exit",
                    "ok": False,
                    "error": "timed out",
                    "command": cmd,
                    "returncode": 124,
                    "stdout": "".join(stdout_chunks),
                    "stderr": "".join(stderr_chunks),
                    "text": "".join(stdout_chunks).strip(),
                }
                return
            line = proc.stdout.readline()
            if line:
                stdout_chunks.append(line)
                yield {"type": "line", "stream": "stdout", "text": line.rstrip("\n")}
                continue
            if proc.poll() is not None:
                break
            time.sleep(0.02)

        err = proc.stderr.read() or ""
        if err:
            stderr_chunks.append(err)
            for part in err.splitlines():
                yield {"type": "line", "stream": "stderr", "text": part}
        returncode = proc.wait()
    except Exception as exc:  # noqa: BLE001 — surface to chat as harness error
        try:
            proc.kill()
        except OSError:
            pass
        yield {
            "type": "exit",
            "ok": False,
            "error": str(exc),
            "command": cmd,
            "returncode": 1,
            "stdout": "".join(stdout_chunks),
            "stderr": "".join(stderr_chunks),
            "text": "".join(stdout_chunks).strip(),
        }
        return

    stdout = "".join(stdout_chunks)
    stderr = "".join(stderr_chunks)
    text = stdout.strip()
    yield {
        "type": "exit",
        "ok": returncode == 0 and bool(text),
        "returncode": returncode,
        "command": cmd,
        "stdout": stdout,
        "stderr": stderr,
        "text": text,
        "error": None
        if returncode == 0 and text
        else (stderr.strip() or stdout.strip() or f"exit {returncode}"),
    }


def extract_text_payload(raw: str) -> str:
    """Best-effort: prefer plain text; unwrap common JSON envelopes."""
    text = (raw or "").strip()
    if not text:
        return ""
    if not (text.startswith("{") or text.startswith("[")):
        return text
    # Concatenated / NDJSON stream transcripts (Antigravity, Claude, …).
    try:
        from .stream import extract_final_text_from_stream

        streamed = extract_final_text_from_stream(text)
        if streamed:
            return streamed
    except Exception:  # noqa: BLE001 — fall through to single-envelope parse
        pass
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
                nested = (
                    value.get("response")
                    or value.get("content")
                    or value.get("text")
                )
                if isinstance(nested, str) and nested.strip():
                    return nested.strip()
        # Cursor JSON often nests under `result`.
        result = payload.get("result")
        if isinstance(result, dict):
            for key in ("response", "text", "content", "message"):
                value = result.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
    return text
