"""Parse harness stream-json / stderr into chat-friendly progress events."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any


def iter_json_values(text: str) -> Iterator[Any]:
    """Yield JSON values from a string that may contain concatenated objects."""
    decoder = json.JSONDecoder()
    idx = 0
    n = len(text or "")
    while idx < n:
        while idx < n and text[idx].isspace():
            idx += 1
        if idx >= n:
            break
        try:
            obj, end = decoder.raw_decode(text, idx)
        except json.JSONDecodeError:
            break
        yield obj
        idx = end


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


def _thinking_from_content(content: Any) -> str:
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if not isinstance(item, dict):
                continue
            if str(item.get("type") or "").lower() in {"thinking", "reasoning", "thought"}:
                text = item.get("thinking") or item.get("text") or item.get("content")
                if isinstance(text, str) and text:
                    parts.append(text)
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

    events: list[dict[str, Any]] = []
    parsed_any = False
    for payload in iter_json_values(text):
        parsed_any = True
        if isinstance(payload, list):
            for item in payload:
                if isinstance(item, dict):
                    events.extend(parse_stream_payload(item))
        elif isinstance(payload, dict):
            events.extend(parse_stream_payload(payload))
    if parsed_any:
        return events
    return []



def _usage_event_from_mapping(raw: Any) -> dict[str, Any] | None:
    """Build a UI ``usage`` event from Claude / Cursor / Antigravity usage maps."""
    if not isinstance(raw, dict):
        return None
    nested = raw.get("usage") if isinstance(raw.get("usage"), dict) else raw

    def _int(key_variants: tuple[str, ...]) -> int | None:
        for key in key_variants:
            value = nested.get(key)
            if value is None or isinstance(value, bool):
                continue
            try:
                n = int(value)
            except (TypeError, ValueError):
                continue
            if n >= 0:
                return n
        return None

    def _float(key_variants: tuple[str, ...]) -> float | None:
        for key in key_variants:
            value = nested.get(key)
            if value is None or isinstance(value, bool):
                continue
            try:
                return float(value)
            except (TypeError, ValueError):
                continue
        return None

    tokens_in = _int(("tokensIn", "input_tokens", "inputTokens", "prompt_tokens"))
    tokens_out = _int(
        ("tokensOut", "output_tokens", "outputTokens", "completion_tokens")
    )
    cache_read = _int(
        ("cache_read_input_tokens", "cacheReadInputTokens", "cache_read_tokens")
    )
    cache_create = _int(
        ("cache_creation_input_tokens", "cacheCreationInputTokens")
    )
    if tokens_in is not None:
        tokens_in = tokens_in + (cache_read or 0) + (cache_create or 0)
    elif cache_read is not None or cache_create is not None:
        tokens_in = (cache_read or 0) + (cache_create or 0)

    def _float_any(key_variants: tuple[str, ...]) -> float | None:
        for mapping in (nested, raw):
            if not isinstance(mapping, dict):
                continue
            for key in key_variants:
                value = mapping.get(key)
                if value is None or isinstance(value, bool):
                    continue
                try:
                    return float(value)
                except (TypeError, ValueError):
                    continue
        return None

    spent = _float_any(("spent", "total_cost_usd", "totalCostUsd", "cost_usd"))
    currency = nested.get("currency") or raw.get("currency")
    if spent is not None and not (isinstance(currency, str) and currency.strip()):
        currency = "USD"
    if tokens_in is None and tokens_out is None and spent is None:
        return None
    event: dict[str, Any] = {"type": "usage"}
    if tokens_in is not None:
        event["tokensIn"] = tokens_in
    if tokens_out is not None:
        event["tokensOut"] = tokens_out
    if spent is not None:
        event["spent"] = spent
    if isinstance(currency, str) and currency.strip():
        event["currency"] = currency.strip()
    return event


def parse_stream_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []

    # Claude Code wraps Anthropic SSE as {"type":"stream_event","event":{...}}.
    kind = str(
        payload.get("type")
        or payload.get("event")
        or payload.get("kind")
        or ""
    ).lower()
    if kind == "stream_event" and isinstance(payload.get("event"), dict):
        return parse_stream_payload(payload["event"])

    # Antigravity headless: {"event":"step_update","step_update":{...}}
    event_name = str(payload.get("event") or "").lower()
    if event_name == "init":
        init = payload.get("init") if isinstance(payload.get("init"), dict) else {}
        model = str(init.get("model") or "").strip()
        # Avoid "Starting …" — headless turns often resume an existing
        # conversation; cold-start wording made every turn look brand new.
        detail = model if model else "Antigravity"
        events = [{"type": "status", "phase": "starting", "detail": detail}]
        conversation_id = str(
            payload.get("conversation_id")
            or init.get("conversation_id")
            or ""
        ).strip()
        if conversation_id:
            events.append(
                {"type": "conversation", "conversationId": conversation_id}
            )
        return events
    if event_name == "step_update" and isinstance(payload.get("step_update"), dict):
        step = payload["step_update"]
        step_type = str(step.get("step_type") or "").lower()
        state = str(step.get("state") or "").upper()
        text_delta = step.get("text_delta")
        conversation_id = str(step.get("conversation_id") or "").strip()
        if conversation_id:
            events.append(
                {"type": "conversation", "conversationId": conversation_id}
            )
        if isinstance(text_delta, str) and text_delta:
            if any(tok in step_type for tok in ("thinking", "reason", "thought")):
                events.append({"type": "thinking", "text": text_delta})
            else:
                events.append({"type": "delta", "text": text_delta})
        elif state == "ACTIVE":
            phase = "tool" if "tool" in step_type else "thinking"
            label = step_type.replace("_", " ").strip() or "Working…"
            events.append({"type": "status", "phase": phase, "detail": label[:240]})
        return events
    if event_name == "result" and isinstance(payload.get("result"), dict):
        result = payload["result"]
        conversation_id = str(
            result.get("conversation_id") or payload.get("conversation_id") or ""
        ).strip()
        if conversation_id:
            events.append(
                {"type": "conversation", "conversationId": conversation_id}
            )
        response = result.get("response") or result.get("text") or result.get("content")
        if isinstance(response, str) and response.strip():
            events.append(
                {"type": "delta", "text": response.strip(), "replace": True}
            )
        usage_evt = _usage_event_from_mapping(result) or _usage_event_from_mapping(
            payload
        )
        if usage_evt:
            events.append(usage_evt)
        events.append(
            {
                "type": "turn_complete",
                **({"conversationId": conversation_id} if conversation_id else {}),
            }
        )
        return events

    # Codex exec --json: item.*/turn.*/thread.* JSONL events.
    if kind.startswith("item.") and isinstance(payload.get("item"), dict):
        item = payload["item"]
        item_type = str(item.get("type") or item.get("item_type") or "").lower()
        text = item.get("text") or item.get("content")
        if item_type in {"reasoning", "thinking", "thought"}:
            if isinstance(text, str) and text:
                # Discrete reasoning summaries — join with newlines in the accumulator.
                events.append({"type": "thinking", "text": text, "block": True})
            elif kind.endswith(".started") or kind.endswith(".updated"):
                events.append(
                    {"type": "status", "phase": "thinking", "detail": "Thinking…"}
                )
            return events
        if item_type in {"agent_message", "assistant_message", "message"}:
            if isinstance(text, str) and text.strip():
                events.append(
                    {"type": "delta", "text": text.strip(), "replace": True}
                )
            return events
        if item_type in {
            "command_execution",
            "mcp_tool_call",
            "file_change",
            "web_search",
            "todo_list",
        }:
            label = (
                item.get("command")
                or item.get("tool")
                or item.get("server")
                or item_type.replace("_", " ")
            )
            events.append(
                {
                    "type": "status",
                    "phase": "tool",
                    "detail": str(label)[:240],
                }
            )
            return events
        return events
    if kind == "thread.started":
        thread_id = str(
            payload.get("thread_id") or payload.get("session_id") or ""
        ).strip()
        out = [
            {
                "type": "status",
                "phase": "starting",
                "detail": "Codex",
            }
        ]
        if thread_id:
            out.append({"type": "conversation", "conversationId": thread_id})
        return out
    if kind == "turn.started":
        return [
            {
                "type": "status",
                "phase": "starting",
                "detail": "Codex",
            }
        ]
    if kind in {"turn.completed", "turn.failed"}:
        usage_evt = _usage_event_from_mapping(payload)
        if usage_evt:
            events.append(usage_evt)
        if kind == "turn.failed":
            err = payload.get("error")
            detail = ""
            if isinstance(err, dict):
                detail = str(err.get("message") or err.get("error") or "")
            elif isinstance(err, str):
                detail = err
            if detail:
                events.append(
                    {"type": "status", "phase": "tool", "detail": detail[:240]}
                )
        else:
            events.append({"type": "turn_complete"})
        return events

    # Cursor / Claude-style content deltas
    delta = payload.get("delta")
    if isinstance(delta, dict):
        dtype = str(delta.get("type") or "").lower()
        if "thinking" in dtype:
            thinking = delta.get("thinking") or delta.get("text")
            if isinstance(thinking, str) and thinking:
                events.append({"type": "thinking", "text": thinking})
        else:
            dtext = delta.get("text") or delta.get("content")
            if isinstance(dtext, str) and dtext:
                events.append({"type": "delta", "text": dtext})
    elif isinstance(delta, str) and delta:
        events.append({"type": "delta", "text": delta})

    partial = payload.get("partial_output") or payload.get("partialOutput")
    if isinstance(partial, str) and partial:
        events.append({"type": "delta", "text": partial})

    if kind in {"content_block_delta", "assistant_delta", "message_delta", "text_delta"}:
        pass  # handled via delta above
    elif kind in {"content_block_start"}:
        block = payload.get("content_block") or payload.get("contentBlock") or {}
        if isinstance(block, dict) and str(block.get("type") or "").lower() in {
            "thinking",
            "reasoning",
        }:
            events.append(
                {"type": "status", "phase": "thinking", "detail": "Thinking…"}
            )
    elif kind in {"assistant", "message", "agent_message", "response"}:
        message = payload.get("message") if isinstance(payload.get("message"), dict) else payload
        content = message.get("content") if isinstance(message, dict) else None
        thinking = _thinking_from_content(content)
        if thinking:
            events.append({"type": "thinking", "text": thinking, "replace": True})
        text = _text_from_content(content) or (
            str(message.get("text") or "") if isinstance(message, dict) else ""
        )
        if text:
            events.append({"type": "delta", "text": text, "replace": False})
    elif kind in {"result", "final", "completed", "done"}:
        conversation_id = str(
            payload.get("session_id")
            or payload.get("conversation_id")
            or payload.get("thread_id")
            or ""
        ).strip()
        if conversation_id:
            events.append(
                {"type": "conversation", "conversationId": conversation_id}
            )
        result = payload.get("result")
        if isinstance(result, str) and result.strip():
            events.append({"type": "delta", "text": result.strip(), "replace": True})
        elif isinstance(result, dict):
            nested_id = str(
                result.get("session_id")
                or result.get("conversation_id")
                or result.get("thread_id")
                or ""
            ).strip()
            if nested_id:
                events.append(
                    {"type": "conversation", "conversationId": nested_id}
                )
                conversation_id = nested_id
            text = (
                result.get("response")
                or result.get("text")
                or result.get("content")
                or result.get("result")
                or ""
            )
            if isinstance(text, str) and text.strip():
                events.append({"type": "delta", "text": text.strip(), "replace": True})
        usage_evt = (
            _usage_event_from_mapping(payload)
            or _usage_event_from_mapping(result if isinstance(result, dict) else None)
        )
        if usage_evt:
            events.append(usage_evt)
        events.append(
            {
                "type": "turn_complete",
                **({"conversationId": conversation_id} if conversation_id else {}),
            }
        )
    elif kind == "system" and str(payload.get("subtype") or "").lower() == "init":
        # Cursor stream-json init carries session_id for --resume.
        conversation_id = str(payload.get("session_id") or "").strip()
        model = str(payload.get("model") or "").strip()
        detail = model or "Cursor"
        events.append({"type": "status", "phase": "starting", "detail": detail})
        if conversation_id:
            events.append(
                {"type": "conversation", "conversationId": conversation_id}
            )
    elif kind in {"message_delta"} and isinstance(payload.get("usage"), dict):
        usage_evt = _usage_event_from_mapping(payload)
        if usage_evt:
            events.append(usage_evt)
    elif "thinking" in kind or kind in {"reasoning", "thought"}:
        # Cursor: {"type":"thinking","subtype":"delta"|"completed","text":"…"}
        subtype = str(payload.get("subtype") or "").lower()
        detail = payload.get("thinking")
        if detail is None:
            detail = payload.get("text")
        if detail is None:
            detail = payload.get("content")
        if isinstance(detail, str) and detail:
            events.append({"type": "thinking", "text": detail})
        elif subtype in {"", "completed"} and detail is None:
            events.append(
                {"type": "status", "phase": "thinking", "detail": "Thinking…"}
            )
        # Skip empty-string thinking deltas (some Cursor models emit them).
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
                nested = value.get("text") or value.get("content") or value.get("response")
                if isinstance(nested, str) and nested.strip():
                    events.append({"type": "delta", "text": nested})
                    break

    return events


def extract_final_text_from_stream(raw: str) -> str:
    """Best-effort final assistant text from a full stream-json transcript."""
    text = (raw or "").strip()
    if not text:
        return ""
    # Prefer Antigravity / Claude final envelopes when present.
    last_replace = ""
    assembled = ""
    for payload in iter_json_values(text):
        if not isinstance(payload, dict):
            continue
        for event in parse_stream_payload(payload):
            if event.get("type") != "delta":
                continue
            chunk = str(event.get("text") or "")
            if not chunk:
                continue
            if event.get("replace"):
                last_replace = chunk
                assembled = chunk
            else:
                assembled += chunk
    if last_replace:
        return last_replace.strip()
    if assembled.strip():
        return assembled.strip()
    return ""
