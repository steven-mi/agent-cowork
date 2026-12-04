"""Cursor Agent harness — `cursor-agent --print` / `agent -p` headless mode."""

from __future__ import annotations

import os
import subprocess
from functools import lru_cache
from typing import Any

from .cli_model import append_model_flag
from .spawn import (
    extract_text_payload,
    is_conversation_only,
    resolve_binary,
    resolve_run_cwd,
    run_command,
)

# Prefer cursor-agent: bare `agent` collides with unrelated tools.
DEFAULT_BINARIES = ("cursor-agent", "agent")

# Never pass these — some installed builds reject them with
# `error: unknown option '--trust'` even though newer builds list --trust in --help.
_BANNED_FLAGS = frozenset({"--trust"})


def resolve_binary_for(config: dict[str, Any] | None = None) -> str | None:
    return resolve_binary(
        config,
        *DEFAULT_BINARIES,
        settings_keys=("agentPath", "cliPath"),
        accept_basenames=DEFAULT_BINARIES,
    )


@lru_cache(maxsize=8)
def _help_text(binary: str) -> str:
    try:
        completed = subprocess.run(
            [binary, "--help"],
            check=False,
            capture_output=True,
            text=True,
            timeout=4,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return f"{completed.stdout or ''}\n{completed.stderr or ''}"


def _help_mentions(help_text: str, flag: str) -> bool:
    """True when ``flag`` appears as its own token in help text (not a substring)."""
    for raw_line in help_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # Typical: `-f, --force` or `--output-format <format>`
        tokens = line.replace(",", " ").split()
        if flag in tokens:
            return True
    return False


def _supports(binary: str, flag: str) -> bool:
    if flag in _BANNED_FLAGS:
        return False
    help_text = _help_text(binary)
    if not help_text.strip():
        # Unknown binary help — only allow the oldest common flags.
        return flag in {"--print", "-p", "--output-format", "--force", "-f"}
    return _help_mentions(help_text, flag)


def build_command(
    prompt: str,
    *,
    config: dict[str, Any] | None = None,
    output_format: str = "text",
) -> list[str]:
    cfg = config or {}
    settings = cfg.get("settings") or {}
    binary = (
        resolve_binary_for(cfg)
        or str(settings.get("agentPath") or settings.get("cliPath") or DEFAULT_BINARIES[0])
    )
    fmt = str(settings.get("outputFormat") or output_format or "text").strip() or "text"

    # Minimal headless argv. --trust is intentionally never added.
    cmd: list[str] = [binary]
    if _supports(binary, "--print") or _supports(binary, "-p"):
        cmd.append("--print")
    if _supports(binary, "--output-format"):
        cmd.extend(["--output-format", fmt])
    cmd = append_model_flag(cmd, cfg)

    conversation_only = is_conversation_only(cfg)
    if conversation_only:
        # Ask + sandbox against empty temp workspace; never --force.
        if _supports(binary, "--mode"):
            cmd.extend(["--mode", "ask"])
        if _supports(binary, "--sandbox"):
            cmd.extend(["--sandbox", "enabled"])
    elif settings.get("force", True) and (
        _supports(binary, "--force") or _supports(binary, "-f")
    ):
        # Auto-approve tool use when a project folder is selected.
        cmd.append("--force")

    if (
        fmt in {"stream-json", "streaming-json"}
        and settings.get("streamPartial", True)
        and _supports(binary, "--stream-partial-output")
    ):
        cmd.append("--stream-partial-output")

    # Always pass an explicit workspace — project folder or empty no-folder dir.
    if _supports(binary, "--workspace"):
        cmd.extend(["--workspace", resolve_run_cwd(cfg)])

    # Final safety: strip banned flags if anything reintroduced them.
    cmd = [part for part in cmd if part not in _BANNED_FLAGS]
    cmd.append(prompt)
    return cmd


def adapter_status(config: dict[str, Any] | None = None) -> dict[str, Any]:
    binary = resolve_binary_for(config)
    example = build_command(
        "In one sentence, what is a git rebase?",
        config=config
        or {"settings": {"agentPath": binary or DEFAULT_BINARIES[0]}},
    )
    if binary:
        return {
            "provider": "cursor",
            "available": True,
            "binary": binary,
            "commandExample": example,
            "message": (
                "Cursor Agent CLI found. Headless runs use "
                "`cursor-agent --print --output-format text` (never `--trust`)."
            ),
        }
    return {
        "provider": "cursor",
        "available": False,
        "binary": None,
        "commandExample": example,
        "message": (
            "cursor-agent/agent not on PATH. Install the Cursor CLI and sign in, "
            "or set settings.agentPath."
        ),
    }


def _cursor_env(config: dict[str, Any] | None) -> dict[str, str] | None:
    """Pass a stored profile API key as CURSOR_API_KEY when the process env lacks one."""
    if os.environ.get("CURSOR_API_KEY", "").strip():
        return None
    cfg = config or {}
    cid = str(cfg.get("id") or "").strip()
    if not cid:
        return None
    try:
        from unified_agent_desktop.secrets import read_secret
    except ImportError:
        return None
    key = (read_secret(f"{cid}-apiKey") or "").strip()
    if not key:
        return None
    return {"CURSOR_API_KEY": key}


def _auth_binary(config: dict[str, Any] | None = None) -> str | None:
    return resolve_binary_for(config)


def _parse_auth_status(text: str) -> bool:
    lower = (text or "").lower()
    if not lower.strip():
        return False
    if any(
        needle in lower
        for needle in (
            "not authenticated",
            "authentication required",
            "please log in",
            "run agent login",
            "logged out",
        )
    ):
        return False
    if any(
        needle in lower
        for needle in (
            "authenticated",
            "logged in",
            "signed in",
            "email",
            "@",
        )
    ):
        return True
    return False


def auth_status(config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run ``agent status`` / ``whoami`` to report Cursor CLI authentication."""
    binary = _auth_binary(config)
    if not binary:
        return {
            "ok": False,
            "authenticated": False,
            "provider": "cursor",
            "command": ["agent", "status"],
            "message": (
                "cursor-agent/agent not on PATH. Install the Cursor CLI first, "
                "or set settings.agentPath."
            ),
            "stdout": "",
            "stderr": "",
        }
    cmd = [binary, "status"]
    result = run_command(
        cmd,
        cwd=resolve_run_cwd(config),
        timeout=20.0,
        env=_cursor_env(config),
    )
    combined = f"{result.get('stdout') or ''}\n{result.get('stderr') or ''}".strip()
    # Some builds use `whoami` instead of / alongside `status`.
    if result.get("returncode") not in (0, None) and "unknown" in combined.lower():
        cmd = [binary, "whoami"]
        result = run_command(
            cmd,
            cwd=resolve_run_cwd(config),
            timeout=20.0,
            env=_cursor_env(config),
        )
        combined = f"{result.get('stdout') or ''}\n{result.get('stderr') or ''}".strip()
    authenticated = bool(result.get("ok")) and _parse_auth_status(combined)
    if not authenticated and result.get("returncode") == 0:
        authenticated = _parse_auth_status(combined)
    message = combined or (
        "Authenticated." if authenticated else "Not authenticated — run Log in."
    )
    return {
        "ok": True,
        "authenticated": authenticated,
        "provider": "cursor",
        "command": cmd,
        "message": message[:800],
        "stdout": result.get("stdout") or "",
        "stderr": result.get("stderr") or "",
        "returncode": result.get("returncode"),
        "binary": binary,
    }


def run_login(
    config: dict[str, Any] | None = None,
    *,
    timeout: float | None = 300.0,
) -> dict[str, Any]:
    """Run ``agent login`` so the browser auth flow can complete on this Mac.

    Opens the system browser (Cursor CLI default). Complete sign-in there;
    this call waits until the CLI exits or times out.
    """
    binary = _auth_binary(config)
    if not binary:
        return {
            "ok": False,
            "authenticated": False,
            "provider": "cursor",
            "command": ["agent", "login"],
            "error": (
                "cursor-agent/agent not on PATH. Install the Cursor CLI first, "
                "or set settings.agentPath."
            ),
            "message": "Cursor CLI not found.",
            "stdout": "",
            "stderr": "",
        }
    cmd = [binary, "login"]
    # Do not set NO_OPEN_BROWSER — we want the local browser to open.
    result = run_command(cmd, cwd=resolve_run_cwd(config), timeout=timeout)
    combined = f"{result.get('stdout') or ''}\n{result.get('stderr') or ''}".strip()
    status = auth_status(config)
    authenticated = bool(status.get("authenticated"))
    ok = bool(result.get("ok")) or authenticated
    if authenticated:
        message = status.get("message") or "Logged in."
        error = None
    elif result.get("error") == "timed out":
        message = (
            "Login is still waiting. Finish signing in in the browser, then "
            "click Check status."
        )
        error = message
        ok = False
    else:
        message = combined or (
            "Login did not finish. Click Log in again, or set CURSOR_API_KEY / "
            "API key below."
        )
        error = message
        ok = False
    return {
        "ok": ok,
        "authenticated": authenticated,
        "provider": "cursor",
        "command": cmd,
        "message": str(message)[:800],
        "error": error,
        "stdout": result.get("stdout") or "",
        "stderr": result.get("stderr") or "",
        "returncode": result.get("returncode"),
        "binary": binary,
        "status": status,
    }


def run_oneshot(
    prompt: str,
    *,
    config: dict[str, Any] | None = None,
    timeout: float | None = 600.0,
) -> dict[str, Any]:
    status = adapter_status(config)
    if not status["available"]:
        return {
            "ok": False,
            "error": status["message"],
            "command": status["commandExample"],
            "text": "",
        }
    cmd = build_command(prompt, config=config)
    if "--trust" in cmd:
        return {
            "ok": False,
            "error": "internal error: refused to spawn cursor-agent with --trust",
            "command": cmd,
            "text": "",
            "provider": "cursor",
        }
    result = run_command(
        cmd,
        cwd=resolve_run_cwd(config),
        timeout=timeout,
        env=_cursor_env(config),
    )
    text = extract_text_payload(result.get("text") or "")
    return {
        **result,
        "ok": bool(result.get("ok")) and bool(text),
        "text": text,
        "provider": "cursor",
    }
