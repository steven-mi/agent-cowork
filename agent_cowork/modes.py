"""Harness agent-mode catalogs + CLI flag helpers.

Only real vendor CLI modes — never invent fake values. Codex has no mode flag
for ``codex exec`` (interactive ``/plan`` only), so it stays unwired.
"""

from __future__ import annotations

from typing import Any

# id → short label. Sentinel / omit ids:
# - claude-code: "adapter" → leave mode unset (dontAsk / bypassPermissions by folder)
# - cursor: "agent" (also "default") → omit --mode
# - antigravity: "default" → omit --mode
# - codex: no options (wired=False)
HARNESS_MODES: dict[str, list[dict[str, str]]] = {
    "claude-code": [
        {"id": "adapter", "label": "Adapter default"},
        {"id": "default", "label": "Manual"},
        {"id": "acceptEdits", "label": "Accept edits"},
        {"id": "plan", "label": "Plan"},
        {"id": "auto", "label": "Auto"},
        {"id": "dontAsk", "label": "Don't ask"},
        {"id": "bypassPermissions", "label": "Bypass permissions"},
    ],
    "codex": [],
    "cursor": [
        {"id": "agent", "label": "Agent"},
        {"id": "plan", "label": "Plan"},
        {"id": "ask", "label": "Ask"},
    ],
    "antigravity": [
        {"id": "default", "label": "Default"},
        {"id": "accept-edits", "label": "Accept edits"},
        {"id": "auto", "label": "Auto"},
        {"id": "plan", "label": "Plan"},
    ],
}

HARNESS_MODE_CLI: dict[str, dict[str, Any]] = {
    "claude-code": {
        "flag": "--permission-mode",
        "wired": True,
        "reason": None,
    },
    "codex": {
        "flag": None,
        "wired": False,
        "reason": (
            "Codex has no agent/plan mode flag for `codex exec`. "
            "Interactive `/plan` is TUI-only; headless runs use sandbox / "
            "approval flags instead."
        ),
    },
    "cursor": {
        "flag": "--mode",
        "wired": True,
        "reason": None,
    },
    "antigravity": {
        "flag": "--mode",
        "wired": True,
        "reason": None,
    },
}


def modes_for_provider(provider: str) -> list[dict[str, str]]:
    return list(HARNESS_MODES.get(provider) or [])


def display_mode_id(provider: str, mode: str | None) -> str:
    """UI selection id for a stored / unset mode."""
    value = (mode or "").strip()
    if provider == "claude-code":
        return value or "adapter"
    if provider == "cursor":
        if not value or value in {"default", "agent"}:
            return "agent"
        return value
    if provider == "antigravity":
        return value or "default"
    if provider == "codex":
        return "n/a"
    return value or "default"


def normalize_mode_for_storage(provider: str, mode: str | None) -> str | None:
    """Return a persisted mode id, or None when the harness default should apply."""
    if provider == "codex":
        return None
    value = (mode or "").strip()
    if not value:
        return None
    if provider == "claude-code":
        if value == "adapter":
            return None
        return value
    if provider == "cursor":
        if value in {"default", "agent"}:
            return None
        return value
    if provider == "antigravity":
        if value == "default":
            return None
        return value
    return value


def resolve_mode(config: dict[str, Any] | None = None) -> str | None:
    """Resolve mode from top-level ``mode``, then legacy settings keys."""
    cfg = config or {}
    provider = str(cfg.get("provider") or "")
    raw = cfg.get("mode")
    if raw is None or str(raw).strip() == "":
        settings = cfg.get("settings") or {}
        if provider == "claude-code":
            raw = settings.get("permissionMode")
        else:
            raw = settings.get("mode")
    return normalize_mode_for_storage(provider, None if raw is None else str(raw))


def sync_mode_settings(config: dict[str, Any]) -> dict[str, Any]:
    """Keep top-level ``mode`` and settings.mode / permissionMode aligned.

    When top-level mode is unset, promote a legacy settings value (e.g.
    Antigravity ``settings.mode = auto``) so existing profiles keep working.
    """
    next_cfg = dict(config)
    provider = str(next_cfg.get("provider") or "")
    settings = dict(next_cfg.get("settings") or {})
    raw = next_cfg.get("mode")
    if raw is None or str(raw).strip() == "":
        if provider == "claude-code":
            raw = settings.get("permissionMode")
        elif provider in {"cursor", "antigravity"}:
            raw = settings.get("mode")
    stored = normalize_mode_for_storage(
        provider, None if raw is None else str(raw)
    )
    if stored is None:
        next_cfg.pop("mode", None)
    else:
        next_cfg["mode"] = stored

    if provider == "claude-code":
        if stored:
            settings["permissionMode"] = stored
        else:
            settings.pop("permissionMode", None)
    elif provider == "cursor":
        settings["mode"] = stored or "agent"
    elif provider == "antigravity":
        settings["mode"] = stored or "default"
    elif provider == "codex":
        settings.pop("mode", None)
        next_cfg.pop("mode", None)

    next_cfg["settings"] = settings
    return next_cfg
