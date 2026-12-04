"""Shared helpers for native CLI conversation / session ids."""

from __future__ import annotations

from typing import Any


def conversation_id_from_config(config: dict[str, Any] | None) -> str | None:
    """Return ``conversationId`` from config or settings, if present."""
    cfg = config or {}
    settings = cfg.get("settings") or {}
    for raw in (cfg.get("conversationId"), settings.get("conversationId")):
        value = str(raw or "").strip()
        if value:
            return value
    return None


def with_conversation_id(
    config: dict[str, Any] | None, conversation_id: str | None
) -> dict[str, Any]:
    """Return a shallow config copy with ``conversationId`` set or cleared."""
    next_cfg = dict(config or {})
    value = str(conversation_id or "").strip()
    if value:
        next_cfg["conversationId"] = value
    else:
        next_cfg.pop("conversationId", None)
    return next_cfg


def extract_conversation_id(payload: dict[str, Any] | None) -> str | None:
    """Pull a vendor session id from a stream/json envelope."""
    if not isinstance(payload, dict):
        return None
    for key in (
        "conversation_id",
        "conversationId",
        "session_id",
        "sessionId",
        "thread_id",
        "threadId",
    ):
        value = str(payload.get(key) or "").strip()
        if value:
            return value
    for nested_key in ("init", "result", "message"):
        nested = payload.get(nested_key)
        if isinstance(nested, dict):
            found = extract_conversation_id(nested)
            if found:
                return found
    return None
