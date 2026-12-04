"""Google Antigravity harness adapter — documented `agy` headless CLI.

Official surface: https://antigravity.google/docs/cli/headless/
"""

from __future__ import annotations

import json
from typing import Any

from .cli_model import append_model_flag
from .spawn import (
    extract_text_payload,
    is_conversation_only,
    resolve_binary as resolve_bin,
    resolve_run_cwd,
    run_command,
)

DEFAULT_BINARY = "agy"


def resolve_binary(config: dict[str, Any] | None = None) -> str | None:
    return resolve_bin(
        config,
        DEFAULT_BINARY,
        accept_basenames=(DEFAULT_BINARY,),
    )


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
    cmd = append_model_flag(cmd, cfg)

    from agent_cowork.modes import resolve_mode

    # Official: --mode accept-edits|auto|plan; omit for default mode.
    mode = resolve_mode({**cfg, "provider": "antigravity"})
    if mode:
        cmd.extend(["--mode", mode])

    conversation_only = is_conversation_only(cfg)
    if conversation_only or settings.get("sandbox"):
        cmd.append("--sandbox")

    # Never skip permissions in no-folder mode — headless soft-denies tools
    # that would need approval, which is what we want for chat-only.
    if settings.get("dangerouslySkipPermissions") and not conversation_only:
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

    spawned = run_command(cmd, cwd=resolve_run_cwd(cfg), timeout=timeout)
    stdout = (spawned.get("stdout") or "").strip()
    stderr = (spawned.get("stderr") or "").strip()
    payload: Any = None
    text = ""
    if stdout:
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError:
            payload = {"raw": stdout}
            text = extract_text_payload(stdout)
        else:
            text = extract_text_payload(stdout)
            if not text and isinstance(payload, dict):
                for key in ("result", "response", "message", "text", "output"):
                    value = payload.get(key)
                    if isinstance(value, str) and value.strip():
                        text = value.strip()
                        break
    ok = spawned.get("returncode") == 0 and bool(text)
    return {
        "ok": ok,
        "returncode": spawned.get("returncode"),
        "command": cmd,
        "result": payload,
        "stderr": stderr,
        "stdout": stdout,
        "text": text,
        "error": None if ok else (spawned.get("error") or stderr or "agy returned no text"),
        "provider": "antigravity",
    }
