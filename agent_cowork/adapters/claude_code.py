"""Anthropic Claude Code harness — `claude --print` headless mode."""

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

DEFAULT_BINARY = "claude"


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
    output_format: str = "text",
) -> list[str]:
    cfg = config or {}
    settings = cfg.get("settings") or {}
    binary = resolve_binary_for(cfg) or str(settings.get("cliPath") or DEFAULT_BINARY)
    fmt = str(settings.get("outputFormat") or output_format or "text").strip() or "text"
    # `--print` / `-p`: non-interactive; final answer on stdout.
    cmd: list[str] = [binary, "--print", "--output-format", fmt]
    # Claude Code requires --verbose whenever --output-format is stream-json
    # (folder and no-folder); otherwise the CLI exits with that requirement.
    if fmt in {"stream-json", "streaming-json"}:
        cmd.append("--verbose")
        # Token-level text + thinking deltas for live chat rendering.
        cmd.append("--include-partial-messages")
    cmd = append_model_flag(cmd, cfg)

    from agent_cowork.modes import resolve_mode

    # Prefer explicit profile mode; otherwise keep folder-aware defaults.
    permission = resolve_mode({**cfg, "provider": "claude-code"})
    if is_conversation_only(cfg):
        # Official: empty --tools disables built-in tools (conversation-only).
        cmd.extend(["--tools", ""])
        if not permission:
            permission = "dontAsk"
    elif not permission:
        # Avoid interactive permission prompts for local chat turns.
        permission = "bypassPermissions"
    if permission:
        cmd.extend(["--permission-mode", permission])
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
            "provider": "claude-code",
            "available": True,
            "binary": binary,
            "commandExample": example,
            "message": (
                "Claude Code CLI found. Headless runs use "
                "`claude --print … --output-format text`."
            ),
        }
    return {
        "provider": "claude-code",
        "available": False,
        "binary": None,
        "commandExample": example,
        "message": (
            "claude not on PATH. Install Claude Code and sign in, "
            "or set settings.cliPath."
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
        "provider": "claude-code",
    }
