from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

from .paths import home


def _exists(path: Path) -> bool:
    try:
        return path.exists()
    except OSError:
        return False


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _sanitize(preview: dict[str, Any]) -> dict[str, Any]:
    blocked = {
        "apiKey",
        "api_key",
        "token",
        "accessToken",
        "refreshToken",
        "password",
        "secret",
        "authorization",
    }
    out: dict[str, Any] = {}
    for key, value in preview.items():
        if key in blocked:
            continue
        if isinstance(value, (str, int, float, bool)):
            out[key] = value
        elif isinstance(value, list) and all(isinstance(v, str) for v in value):
            out[key] = value[:20]
    return out


def _which(bin_name: str) -> str | None:
    return shutil.which(bin_name)


def detect_vendor_configs() -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []

    claude_paths = [
        home(".claude", "settings.json"),
        home(".claude.json"),
        home(".config", "claude", "settings.json"),
    ]
    claude_found: list[str] = []
    claude_preview: dict[str, Any] = {}
    for path in claude_paths:
        if _exists(path):
            claude_found.append(str(path))
            claude_preview.update(_sanitize(_read_json(path)))
    claude_cli = _which("claude")
    if claude_cli:
        claude_found.append(claude_cli)
        claude_preview["cliPath"] = claude_cli
    if claude_found:
        hits.append(
            {
                "provider": "claude-code",
                "label": "Claude Code",
                "paths": claude_found,
                "summary": "Found on this machine. Reuse copies non-secret hints into an app-local profile — vendor files stay untouched.",
                "suggestedName": "Claude Code (imported)",
                "previewSettings": claude_preview,
            }
        )

    codex_paths = [
        home(".codex", "config.toml"),
        home(".codex", "config.json"),
        home(".config", "codex", "config.toml"),
    ]
    codex_found: list[str] = []
    codex_preview: dict[str, Any] = {"sandbox": "workspace-write"}
    for path in codex_paths:
        if _exists(path):
            codex_found.append(str(path))
    codex_cli = _which("codex")
    if codex_cli:
        codex_found.append(codex_cli)
        codex_preview["cliPath"] = codex_cli
    if codex_found:
        hits.append(
            {
                "provider": "codex",
                "label": "OpenAI Codex",
                "paths": codex_found,
                "summary": "Found on this machine. Import is a snapshot into app-local config — no silent sync.",
                "suggestedName": "Codex (imported)",
                "previewSettings": codex_preview,
            }
        )

    cursor_paths = [
        home(".cursor", "cli-config.json"),
        home(".cursor", "mcp.json"),
        home(".cursor", "argv.json"),
    ]
    cursor_found: list[str] = []
    cursor_preview: dict[str, Any] = {}
    for path in cursor_paths:
        if _exists(path):
            cursor_found.append(str(path))
            if path.suffix == ".json":
                cursor_preview.update(_sanitize(_read_json(path)))
    # Prefer cursor-agent — bare `agent` often collides with unrelated tools.
    agent_path = _which("cursor-agent") or _which("agent")
    if agent_path:
        cursor_found.append(agent_path)
        cursor_preview["agentPath"] = agent_path
        cursor_preview.pop("cliPath", None)
    if cursor_found:
        hits.append(
            {
                "provider": "cursor",
                "label": "Cursor",
                "paths": cursor_found,
                "summary": "Found on this machine. Reuse snapshots CLI/MCP hints into an app-local profile.",
                "suggestedName": "Cursor (imported)",
                "previewSettings": cursor_preview,
            }
        )

    antigravity_paths = [
        home(".gemini", "antigravity-cli", "settings.json"),
        home(".gemini", "antigravity-cli", "keybindings.json"),
        home(".gemini", "config", "mcp_config.json"),
        home(".gemini", "config", "hooks.json"),
    ]
    antigravity_found: list[str] = []
    antigravity_preview: dict[str, Any] = {
        "cliPath": "agy",
        "mode": "auto",
        "outputFormat": "stream-json",
    }
    for path in antigravity_paths:
        if _exists(path):
            antigravity_found.append(str(path))
            if path.name == "settings.json":
                settings = _sanitize(_read_json(path))
                if "agentMode" in settings:
                    antigravity_preview["mode"] = settings["agentMode"] or "default"
                # Vendor settings must never overwrite the Antigravity binary with
                # another CLI (e.g. a mistaken `claude` path from shared Gemini config).
                settings.pop("cliPath", None)
                settings.pop("agentPath", None)
                antigravity_preview.update(settings)
    agy_cli = _which("agy")
    if agy_cli:
        antigravity_found.append(agy_cli)
        antigravity_preview["cliPath"] = agy_cli
    else:
        antigravity_preview["cliPath"] = "agy"
    if antigravity_found:
        hits.append(
            {
                "provider": "antigravity",
                "label": "Antigravity",
                "paths": antigravity_found,
                "summary": "Found on this machine. Reuse snapshots CLI settings into an app-local profile — vendor files stay untouched.",
                "suggestedName": "Antigravity (imported)",
                "previewSettings": antigravity_preview,
            }
        )

    pi_paths = [
        home(".pi", "agent"),
        home(".pi", "agent", "AGENTS.md"),
        home(".config", "pi"),
    ]
    pi_found: list[str] = []
    pi_preview: dict[str, Any] = {"cliPath": "pi", "printMode": True}
    for path in pi_paths:
        if _exists(path):
            pi_found.append(str(path))
    pi_cli = _which("pi")
    if pi_cli:
        pi_found.append(pi_cli)
        pi_preview["cliPath"] = pi_cli
    if pi_found:
        hits.append(
            {
                "provider": "pi",
                "label": "Pi",
                "paths": pi_found,
                "summary": "Found on this machine. Reuse snapshots the Pi CLI path into an app-local profile.",
                "suggestedName": "Pi (imported)",
                "previewSettings": pi_preview,
            }
        )

    return hits
