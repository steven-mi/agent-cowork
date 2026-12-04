"""Stream-json parsing for Antigravity / Claude / concatenated envelopes."""

from __future__ import annotations

from unified_agent_desktop.adapters.stream import (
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
