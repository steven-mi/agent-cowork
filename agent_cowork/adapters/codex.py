"""OpenAI Codex harness — `codex exec` non-interactive mode."""

from __future__ import annotations

import json
import re
from pathlib import Path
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

DEFAULT_BINARY = "codex"
_THREAD_ID_RE = re.compile(r'"thread_id"\s*:\s*"([^"]+)"')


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
    json_stream: bool = False,
) -> list[str]:
    cfg = config or {}
    settings = cfg.get("settings") or {}
    binary = resolve_binary_for(cfg) or str(settings.get("cliPath") or DEFAULT_BINARY)
    if is_conversation_only(cfg):
        # Read-only against an empty temp cwd — no project writes.
        sandbox = "read-only"
    else:
        sandbox = (
            str(settings.get("sandbox") or "workspace-write").strip() or "workspace-write"
        )
    # Sandbox / cwd overrides must come before ``resume`` when continuing.
    cmd: list[str] = [binary, "exec", "--sandbox", sandbox]
    # JSONL event stream (reasoning + agent_message items) for live chat.
    want_json = json_stream or bool(settings.get("jsonStream")) or str(
        settings.get("outputFormat") or ""
    ).strip().lower() in {"json", "stream-json", "jsonl"}
    if want_json:
        cmd.append("--json")
    cmd = append_model_flag(cmd, cfg)
    cwd = resolve_run_cwd(cfg)
    # Outside a git repo Codex refuses unless this flag is set.
    if not (Path(cwd) / ".git").exists():
        cmd.append("--skip-git-repo-check")

    # No stdin multi-turn API — resume a saved thread between oneshot spawns.
    conversation_id = conversation_id_from_config(cfg)
    if conversation_id:
        cmd.extend(["resume", conversation_id])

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
            "provider": "codex",
            "available": True,
            "binary": binary,
            "commandExample": example,
            "message": (
                "Codex CLI found. Headless runs use `codex exec --sandbox …`."
            ),
        }
    return {
        "provider": "codex",
        "available": False,
        "binary": None,
        "commandExample": example,
        "message": (
            "codex not on PATH. Install the OpenAI Codex CLI and sign in, "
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
    # Codex writes the final answer to stdout; progress goes to stderr.
    stdout = str(result.get("stdout") or result.get("text") or "")
    text = extract_text_payload(stdout)
    ok = result.get("returncode") == 0 and bool(text)
    conversation_id = None
    match = _THREAD_ID_RE.search(stdout)
    if match:
        conversation_id = match.group(1)
    else:
        for line in stdout.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                conversation_id = extract_conversation_id(payload)
                if conversation_id:
                    break
    out = {
        **result,
        "ok": ok,
        "text": text,
        "error": None if ok else (result.get("error") or "codex returned no text"),
        "provider": "codex",
    }
    if conversation_id:
        out["conversationId"] = conversation_id
    return out


class CodexHarness(Harness):
    """Harness plugin entry for OpenAI Codex."""

    id = "codex"
    # No long-lived stdin API — ``codex exec resume <thread_id>`` between turns.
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
        return build_command(prompt, config=config, json_stream=stream)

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
        from agent_cowork.model_discovery import discover_codex

        return discover_codex(config)

    def display_mode_id(self, mode: str | None) -> str:
        _ = mode
        return "n/a"

    def normalize_mode_for_storage(self, mode: str | None) -> str | None:
        _ = mode
        return None

    def sync_mode_settings(self, config: dict[str, Any]) -> dict[str, Any]:
        next_cfg = dict(config)
        settings = dict(next_cfg.get("settings") or {})
        settings.pop("mode", None)
        next_cfg.pop("mode", None)
        next_cfg["settings"] = settings
        return next_cfg
