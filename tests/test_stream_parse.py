"""Stream-json parsing for Antigravity / Claude / concatenated envelopes."""

from __future__ import annotations

from agent_cowork.adapters.stream import (
    extract_final_text_from_stream,
    parse_stream_line,
)


def test_antigravity_step_update_text_deltas() -> None:
    line = (
        '{"event":"init","conversation_id":"conv-abc","init":{"model":"gemini-4-neon-medium"}}'
        '{"event":"step_update","step_update":{"step_type":"agent_response","state":"ACTIVE","text_delta":"Hello "}}'
        '{"event":"step_update","step_update":{"step_type":"agent_response","state":"ACTIVE","text_delta":"**world**"}}'
        '{"event":"result","result":{"conversation_id":"conv-abc","status":"SUCCESS","response":"Hello **world**\\n"}}'
    )
    events = parse_stream_line(line)
    statuses = [e for e in events if e.get("type") == "status"]
    assert statuses and statuses[0]["detail"] == "gemini-4-neon-medium"
    assert "Starting" not in statuses[0]["detail"]
    conversations = [e for e in events if e.get("type") == "conversation"]
    assert any(e.get("conversationId") == "conv-abc" for e in conversations)
    deltas = [e for e in events if e.get("type") == "delta"]
    assert any(e.get("text") == "Hello " for e in deltas)
    assert any(e.get("text") == "**world**" for e in deltas)
    assert any(e.get("replace") and "Hello **world**" in str(e.get("text")) for e in deltas)
    final = extract_final_text_from_stream(line)
    assert final.startswith("Hello **world**")


def test_antigravity_init_without_model_avoids_starting_copy() -> None:
    events = parse_stream_line('{"event":"init","init":{"cwd":"/tmp"}}')
    assert events == [
        {"type": "status", "phase": "starting", "detail": "Antigravity"}
    ]


def test_claude_thinking_and_text_deltas() -> None:
    thinking = parse_stream_line(
        '{"type":"stream_event","event":{"type":"content_block_delta","delta":{"type":"thinking_delta","thinking":"Hmm"}}}'
    )
    assert thinking == [{"type": "thinking", "text": "Hmm"}]
    text = parse_stream_line(
        '{"type":"stream_event","event":{"type":"content_block_delta","delta":{"type":"text_delta","text":"Hi"}}}'
    )
    assert text == [{"type": "delta", "text": "Hi"}]


def test_claude_result_emits_usage() -> None:
    events = parse_stream_line(
        '{"type":"result","subtype":"success","result":"ok",'
        '"usage":{"input_tokens":11,"output_tokens":22,'
        '"cache_read_input_tokens":4},"total_cost_usd":0.003}'
    )
    usage = [e for e in events if e.get("type") == "usage"]
    assert len(usage) == 1
    assert usage[0]["tokensIn"] == 15
    assert usage[0]["tokensOut"] == 22
    assert usage[0]["spent"] == 0.003


def test_antigravity_result_usage() -> None:
    events = parse_stream_line(
        '{"event":"result","result":{"status":"SUCCESS","response":"Hi",'
        '"usage":{"input_tokens":3,"output_tokens":7}}}'
    )
    usage = [e for e in events if e.get("type") == "usage"]
    assert usage and usage[0]["tokensIn"] == 3 and usage[0]["tokensOut"] == 7


def test_antigravity_thinking_step_deltas() -> None:
    events = parse_stream_line(
        '{"event":"step_update","step_update":{"step_type":"thinking",'
        '"state":"ACTIVE","text_delta":"Plan…"}}'
    )
    assert events == [{"type": "thinking", "text": "Plan…"}]


def test_cursor_thinking_deltas_skip_empty() -> None:
    filled = parse_stream_line(
        '{"type":"thinking","subtype":"delta","text":"Consider options"}'
    )
    assert filled == [{"type": "thinking", "text": "Consider options"}]
    empty = parse_stream_line(
        '{"type":"thinking","subtype":"delta","text":""}'
    )
    assert empty == []
    done = parse_stream_line('{"type":"thinking","subtype":"completed"}')
    assert done == [
        {"type": "status", "phase": "thinking", "detail": "Thinking…"}
    ]


def test_codex_reasoning_and_agent_message_items() -> None:
    line = (
        '{"type":"thread.started","thread_id":"thr-1"}'
        '{"type":"turn.started"}'
        '{"type":"item.completed","item":{"id":"item_0","type":"reasoning",'
        '"text":"Plan the answer"}}'
        '{"type":"item.completed","item":{"id":"item_1","type":"agent_message",'
        '"text":"Hello world"}}'
        '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":4,'
        '"reasoning_output_tokens":2}}'
    )
    events = parse_stream_line(line)
    thinking = [e for e in events if e.get("type") == "thinking"]
    deltas = [e for e in events if e.get("type") == "delta"]
    usage = [e for e in events if e.get("type") == "usage"]
    assert any(e.get("conversationId") == "thr-1" for e in events)
    assert any(e.get("type") == "turn_complete" for e in events)
    assert thinking == [
        {"type": "thinking", "text": "Plan the answer", "block": True}
    ]
    assert any(e.get("replace") and e.get("text") == "Hello world" for e in deltas)
    assert usage and usage[0]["tokensIn"] == 10 and usage[0]["tokensOut"] == 4
    assert extract_final_text_from_stream(line) == "Hello world"


def test_codex_item_type_alias() -> None:
    """Older Codex builds used item_type instead of type."""
    events = parse_stream_line(
        '{"type":"item.completed","item":{"id":"i","item_type":"reasoning",'
        '"text":"Why"}}'
    )
    assert events == [{"type": "thinking", "text": "Why", "block": True}]

