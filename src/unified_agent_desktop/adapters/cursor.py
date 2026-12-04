"""Cursor Agent harness — `cursor-agent --print` / `agent -p` headless mode."""

from __future__ import annotations

from typing import Any

from .cli_model import append_model_flag
from .spawn import extract_text_payload, resolve_binary, run_command, workspace_cwd

# Prefer cursor-agent: bare `agent` collides with unrelated tools.
DEFAULT_BINARIES = ("cursor-agent", "agent")


def resolve_binary_for(config: dict[str, Any] | None = None) -> str | None:
    return resolve_binary(
        config,
        *DEFAULT_BINARIES,
        settings_keys=("agentPath", "cliPath"),
        accept_basenames=DEFAULT_BINARIES,
    )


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
    # Current cursor-agent rejects unknown flags (e.g. older builds without --trust).
    # Stick to --print / --force / --workspace which are widely supported.
    fmt = str(settings.get("outputFormat") or output_format or "text").strip() or "text"
    cmd: list[str] = [
        binary,
        "--print",
        "--output-format",
        fmt,
    ]
    cmd = append_model_flag(cmd, cfg)
    # Auto-approve tool use for local chat unless the profile opts out.
    if settings.get("force", True):
        cmd.append("--force")
    if fmt in {"stream-json", "streaming-json"} and settings.get("streamPartial", True):
        cmd.append("--stream-partial-output")
    workspace = workspace_cwd(cfg)
    if workspace:
        cmd.extend(["--workspace", workspace])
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
                "`cursor-agent --print --output-format text`."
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
    result = run_command(cmd, cwd=workspace_cwd(config), timeout=timeout)
    text = extract_text_payload(result.get("text") or "")
    return {
        **result,
        "ok": bool(result.get("ok")) and bool(text),
        "text": text,
        "provider": "cursor",
    }
