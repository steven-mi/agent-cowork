"""Stream-json parsing for Antigravity / Claude / concatenated envelopes."""

from __future__ import annotations

from agent_cowork.adapters.stream import (
    extract_final_text_from_stream,
    parse_stream_line,
)


def test_antigravity_step_update_text_deltas() -> None:
    line = (
        '{"event":"init","init":{"model":"gemini-4-neon-medium"}}'
        '{"event":"step_update","step_update":{"step_type":"agent_response","state":"ACTIVE","text_delta":"Hello "}}'
        '{"event":"step_update","step_update":{"step_type":"agent_response","state":"ACTIVE","text_delta":"**world**"}}'
        '{"event":"result","result":{"status":"SUCCESS","response":"Hello **world**\\n"}}'
    )
    events = parse_stream_line(line)
    deltas = [e for e in events if e.get("type") == "delta"]
    assert any(e.get("text") == "Hello " for e in deltas)
    assert any(e.get("text") == "**world**" for e in deltas)
    assert any(e.get("replace") and "Hello **world**" in str(e.get("text")) for e in deltas)
    final = extract_final_text_from_stream(line)
    assert final.startswith("Hello **world**")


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

