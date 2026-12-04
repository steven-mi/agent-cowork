"""Parse harness stream-json / stderr into chat-friendly progress events."""

from __future__ import annotations

import json
from typing import Any


def _text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                if item.get("type") in {"text", "output_text", "input_text"}:
                    text = item.get("text") or item.get("content")
                    if isinstance(text, str):
                        parts.append(text)
                elif isinstance(item.get("text"), str):
                    parts.append(item["text"])
        return "".join(parts)
    return ""


def parse_stream_line(line: str) -> list[dict[str, Any]]:
    """Turn one stdout/stderr line into zero or more UI events."""
    text = (line or "").strip()
    if not text:
        return []

    if not (text.startswith("{") or text.startswith("[")):
        lower = text.lower()
        if any(
            tip in lower
            for tip in (
                "thinking",
                "tool",
                "running",
                "calling",
                "searching",
                "reading",
                "writing",
                "executing",
            )
        ):
            phase = "tool" if "tool" in lower or "calling" in lower else "thinking"
            return [{"type": "status", "phase": phase, "detail": text[:240]}]
        return []

    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return []

    if isinstance(payload, list):
        events: list[dict[str, Any]] = []
        for item in payload:
            if isinstance(item, dict):
                events.extend(parse_stream_payload(item))
        return events
    if isinstance(payload, dict):
        return parse_stream_payload(payload)
    return []


def parse_stream_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    kind = str(
        payload.get("type")
        or payload.get("event")
        or payload.get("kind")
        or ""
    ).lower()

    # Cursor / Claude-style content deltas
    delta = payload.get("delta")
    if isinstance(delta, dict):
        dtext = delta.get("text") or delta.get("content")
        if isinstance(dtext, str) and dtext:
            events.append({"type": "delta", "text": dtext})
        dtype = str(delta.get("type") or "").lower()
        if "thinking" in dtype:
            events.append(
                {
                    "type": "status",
                    "phase": "thinking",
                    "detail": str(delta.get("thinking") or delta.get("text") or "Thinking…")[
                        :240
                    ],
                }
            )
    elif isinstance(delta, str) and delta:
        events.append({"type": "delta", "text": delta})

    partial = payload.get("partial_output") or payload.get("partialOutput")
    if isinstance(partial, str) and partial:
        events.append({"type": "delta", "text": partial})

    if kind in {"content_block_delta", "assistant_delta", "message_delta", "text_delta"}:
        pass  # handled via delta above
    elif kind in {"assistant", "message", "agent_message", "response"}:
        message = payload.get("message") if isinstance(payload.get("message"), dict) else payload
        content = message.get("content") if isinstance(message, dict) else None
        text = _text_from_content(content) or (
            str(message.get("text") or "") if isinstance(message, dict) else ""
        )
        if text:
            events.append({"type": "delta", "text": text, "replace": False})
    elif kind in {"result", "final", "completed", "done"}:
        result = payload.get("result")
        if isinstance(result, str) and result.strip():
            events.append({"type": "delta", "text": result.strip(), "replace": True})
        elif isinstance(result, dict):
            text = (
                result.get("text")
                or result.get("content")
                or result.get("result")
                or ""
            )
            if isinstance(text, str) and text.strip():
                events.append({"type": "delta", "text": text.strip(), "replace": True})
    elif "thinking" in kind or kind in {"reasoning", "thought"}:
        detail = (
            payload.get("thinking")
            or payload.get("text")
            or payload.get("content")
            or "Thinking…"
        )
        events.append(
            {"type": "status", "phase": "thinking", "detail": str(detail)[:240]}
        )
    elif "tool" in kind or kind in {"tool_use", "tool_call", "function_call"}:
        tool_use = payload.get("toolUse")
        tool_name = (
            tool_use.get("name") if isinstance(tool_use, dict) else None
        )
        name = payload.get("name") or payload.get("tool") or tool_name
        detail = str(name or payload.get("text") or "Using a tool…")[:240]
        events.append({"type": "status", "phase": "tool", "detail": detail})
    elif kind in {"status", "progress", "system"}:
        detail = str(
            payload.get("message")
            or payload.get("status")
            or payload.get("text")
            or "Working…"
        )[:240]
        phase = "tool" if "tool" in detail.lower() else "thinking"
        events.append({"type": "status", "phase": phase, "detail": detail})

    # Generic nested text fields when nothing else matched
    if not events:
        for key in ("text", "content", "output", "response", "message"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip() and len(value) < 8000:
                # Avoid dumping huge JSON blobs as chat text mid-stream.
                if value.lstrip().startswith("{"):
                    continue
                events.append({"type": "delta", "text": value})
                break
            if isinstance(value, dict):
                nested = value.get("text") or value.get("content")
                if isinstance(nested, str) and nested.strip():
                    events.append({"type": "delta", "text": nested})
                    break

    return events
