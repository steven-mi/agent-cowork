"""OpenAI Codex harness — `codex exec` non-interactive mode."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .cli_model import append_model_flag
from .spawn import (
    extract_text_payload,
    is_conversation_only,
    resolve_binary,
    resolve_run_cwd,
    run_command,
)

DEFAULT_BINARY = "codex"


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
    text = extract_text_payload(result.get("stdout") or result.get("text") or "")
    ok = result.get("returncode") == 0 and bool(text)
    return {
        **result,
        "ok": ok,
        "text": text,
        "error": None if ok else (result.get("error") or "codex returned no text"),
        "provider": "codex",
    }
