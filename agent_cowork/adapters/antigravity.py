"""Google Antigravity harness adapter — documented `agy` headless CLI.

Official surface: https://antigravity.google/docs/cli/headless/
"""

from __future__ import annotations

import json
from typing import Any

from .cli_model import append_model_flag
from .protocol import Harness
from .session_ids import conversation_id_from_config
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
    """Build `agy -p … --output-format stream-json` (+ optional flags from config).

    When ``config.conversationId`` (or ``settings.conversationId``) is set, append
    ``--conversation <id>`` so later turns resume the same Antigravity session
    instead of cold-starting. Callers should then pass only the latest user
    message as ``prompt`` (not a history-injected transcript).
    """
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

    # Fallback oneshot resume when a live stdin process is unavailable.
    conversation_id = conversation_id_from_config(cfg)
    if conversation_id:
        cmd.extend(["--conversation", conversation_id])

    return cmd


def build_live_command(*, config: dict[str, Any] | None = None) -> list[str]:
    """Long-lived ``agy --input-format stream-json --output-format stream-json``."""
    cfg = config or {}
    settings = cfg.get("settings") or {}
    binary = resolve_binary(cfg) or str(settings.get("cliPath") or DEFAULT_BINARY)
    cmd: list[str] = [
        binary,
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
    ]
    cmd = append_model_flag(cmd, cfg)
    from agent_cowork.modes import resolve_mode

    mode = resolve_mode({**cfg, "provider": "antigravity"})
    if mode:
        cmd.extend(["--mode", mode])
    conversation_only = is_conversation_only(cfg)
    if conversation_only or settings.get("sandbox"):
        cmd.append("--sandbox")
    if settings.get("dangerouslySkipPermissions") and not conversation_only:
        cmd.append("--dangerously-skip-permissions")
    return cmd


def format_live_user_message(prompt: str) -> str:
    return json.dumps(
        {"event": "user", "message": {"content": prompt}},
        ensure_ascii=False,
    )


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
    conversation_id = None
    if isinstance(payload, dict):
        conversation_id = str(payload.get("conversation_id") or "").strip() or None
    out: dict[str, Any] = {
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
    if conversation_id:
        out["conversationId"] = conversation_id
    return out


class AntigravityHarness(Harness):
    """Harness plugin entry for Google Antigravity."""

    id = "antigravity"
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
        return str(payload.get("event") or "").lower() == "result"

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
        from agent_cowork.model_discovery import discover_antigravity

        return discover_antigravity(config)

    def display_mode_id(self, mode: str | None) -> str:
        value = (mode or "").strip()
        return value or "default"

    def normalize_mode_for_storage(self, mode: str | None) -> str | None:
        value = (mode or "").strip()
        if not value or value == "default":
            return None
        return value

    def sync_mode_settings(self, config: dict[str, Any]) -> dict[str, Any]:
        next_cfg = dict(config)
        settings = dict(next_cfg.get("settings") or {})
        raw = next_cfg.get("mode")
        if raw is None or str(raw).strip() == "":
            raw = settings.get("mode")
        stored = self.normalize_mode_for_storage(
            None if raw is None else str(raw)
        )
        if stored is None:
            next_cfg.pop("mode", None)
        else:
            next_cfg["mode"] = stored
        settings["mode"] = stored or "default"
        next_cfg["settings"] = settings
        return next_cfg
