"""Anthropic Claude Code harness — `claude --print` headless mode."""

from __future__ import annotations

import json
from typing import Any

from .cli_model import append_model_flag
from .protocol import Harness
from .session_ids import conversation_id_from_config, extract_conversation_id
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


def _append_mode_flags(cmd: list[str], cfg: dict[str, Any]) -> list[str]:
    from agent_cowork.modes import resolve_mode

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
    return cmd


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
    cmd = _append_mode_flags(cmd, cfg)

    # Oneshot resume fallback when a live stdin process is unavailable.
    conversation_id = conversation_id_from_config(cfg)
    if conversation_id:
        cmd.extend(["--resume", conversation_id])

    cmd.append(prompt)
    return cmd


def build_live_command(*, config: dict[str, Any] | None = None) -> list[str]:
    """Long-lived ``claude -p --input-format stream-json --output-format stream-json``."""
    cfg = config or {}
    settings = cfg.get("settings") or {}
    binary = resolve_binary_for(cfg) or str(settings.get("cliPath") or DEFAULT_BINARY)
    cmd: list[str] = [
        binary,
        "--print",
        "--output-format",
        "stream-json",
        "--input-format",
        "stream-json",
        "--verbose",
        "--include-partial-messages",
    ]
    cmd = append_model_flag(cmd, cfg)
    return _append_mode_flags(cmd, cfg)


def format_live_user_message(prompt: str) -> str:
    return json.dumps(
        {
            "type": "user",
            "message": {"role": "user", "content": prompt},
            "parent_tool_use_id": None,
        },
        ensure_ascii=False,
    )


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
    conversation_id = None
    stdout = str(result.get("stdout") or result.get("text") or "")
    if stdout.strip().startswith("{"):
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict):
            conversation_id = extract_conversation_id(payload)
    out = {
        **result,
        "ok": bool(result.get("ok")) and bool(text),
        "text": text,
        "provider": "claude-code",
    }
    if conversation_id:
        out["conversationId"] = conversation_id
    return out


class ClaudeCodeHarness(Harness):
    """Harness plugin entry for Claude Code."""

    id = "claude-code"
    supports_live_stdin = True
    supports_oneshot_resume = True

    def status(self, config: dict[str, Any] | None = None) -> dict[str, Any]:
        return adapter_status(config)

    def build_command(
        self,
        prompt: str,
        *,
        config: dict[str, Any] | None = None,
        stream: bool = False,
    ) -> list[str]:
        cfg = dict(config or {})
        if stream:
            settings = dict(cfg.get("settings") or {})
            settings["outputFormat"] = "stream-json"
            cfg["settings"] = settings
            return build_command(prompt, config=cfg, output_format="stream-json")
        return build_command(prompt, config=cfg)

    def build_live_command(
        self, *, config: dict[str, Any] | None = None
    ) -> list[str]:
        return build_live_command(config=config)

    def format_live_user_message(
        self, prompt: str, *, config: dict[str, Any] | None = None
    ) -> str:
        _ = config
        return format_live_user_message(prompt)

    def is_live_turn_complete(self, payload: dict[str, Any]) -> bool:
        return str(payload.get("type") or "").lower() == "result"

    def run_oneshot(
        self,
        prompt: str,
        *,
        config: dict[str, Any] | None = None,
        timeout: float | None = 600.0,
    ) -> dict[str, Any]:
        return run_oneshot(prompt, config=config, timeout=timeout)

    def discover_models(
        self, config: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        from agent_cowork.model_discovery import discover_claude_code

        return discover_claude_code(config)

    def display_mode_id(self, mode: str | None) -> str:
        value = (mode or "").strip()
        return value or "adapter"

    def normalize_mode_for_storage(self, mode: str | None) -> str | None:
        value = (mode or "").strip()
        if not value or value == "adapter":
            return None
        return value

    def sync_mode_settings(self, config: dict[str, Any]) -> dict[str, Any]:
        next_cfg = dict(config)
        settings = dict(next_cfg.get("settings") or {})
        raw = next_cfg.get("mode")
        if raw is None or str(raw).strip() == "":
            raw = settings.get("permissionMode")
        stored = self.normalize_mode_for_storage(
            None if raw is None else str(raw)
        )
        if stored is None:
            next_cfg.pop("mode", None)
            settings.pop("permissionMode", None)
        else:
            next_cfg["mode"] = stored
            settings["permissionMode"] = stored
        next_cfg["settings"] = settings
        return next_cfg
