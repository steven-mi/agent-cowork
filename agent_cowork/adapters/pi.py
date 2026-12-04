"""Pi coding agent — `pi --print` one-shot mode."""

from __future__ import annotations

from typing import Any

from .cli_model import append_model_flag
from .spawn import (
    extract_text_payload,
    is_conversation_only,
    resolve_binary,
    resolve_run_cwd,
    run_command,
)

DEFAULT_BINARY = "pi"


def resolve_binary_for(config: dict[str, Any] | None = None) -> str | None:
    return resolve_binary(
        config,
        DEFAULT_BINARY,
        accept_basenames=(DEFAULT_BINARY,),
    )


def build_command(
    prompt: str,
    *,
    config: dict[str, Any] | None = None,
) -> list[str]:
    cfg = config or {}
    settings = cfg.get("settings") or {}
    binary = resolve_binary_for(cfg) or str(settings.get("cliPath") or DEFAULT_BINARY)
    cmd: list[str] = [binary, "--print"]
    cmd = append_model_flag(cmd, cfg)
    if is_conversation_only(cfg):
        cmd.append("--no-tools")
    cmd.append(prompt)
    return cmd


def adapter_status(config: dict[str, Any] | None = None) -> dict[str, Any]:
    binary = resolve_binary_for(config)
    example = build_command(
        "In one sentence, what is a git rebase?",
        config=config or {"settings": {"cliPath": binary or DEFAULT_BINARY}},
    )
    if binary:
        return {
            "provider": "pi",
            "available": True,
            "binary": binary,
            "commandExample": example,
            "message": "Pi CLI found. Headless runs use `pi --print …`.",
        }
    return {
        "provider": "pi",
        "available": False,
        "binary": None,
        "commandExample": example,
        "message": (
            "pi not on PATH. Install Pi (`curl -fsSL https://pi.dev/install.sh | sh`) "
            "and run `/login`, or set settings.cliPath."
        ),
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
    result = run_command(cmd, cwd=resolve_run_cwd(config), timeout=timeout)
    text = extract_text_payload(result.get("text") or "")
    return {
        **result,
        "ok": bool(result.get("ok")) and bool(text),
        "text": text,
        "provider": "pi",
    }
