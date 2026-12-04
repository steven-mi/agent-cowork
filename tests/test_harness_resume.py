"""Native resume / live-stdin command shapes for every harness."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_cowork.adapters import claude_code, codex, cursor
from agent_cowork.adapters.antigravity import (
    build_live_command as agy_live,
    format_live_user_message as agy_user,
)
from agent_cowork.adapters.claude_code import (
    build_live_command as claude_live,
    format_live_user_message as claude_user,
)
from agent_cowork.adapters.protocol import Harness
from agent_cowork.adapters.registry import get_harness
from agent_cowork.adapters.stream import parse_stream_line


def test_harness_resume_capabilities() -> None:
    assert get_harness("antigravity").supports_live_stdin is True
    assert get_harness("claude-code").supports_live_stdin is True
    assert get_harness("cursor").supports_live_stdin is False
    assert get_harness("codex").supports_live_stdin is False
    for provider in ("antigravity", "claude-code", "cursor", "codex"):
        harness = get_harness(provider)
        assert isinstance(harness, Harness)
        assert harness.supports_oneshot_resume is True


def test_claude_oneshot_resume_flag() -> None:
    cmd = claude_code.build_command(
        "next",
        config={"conversationId": "sess-1", "settings": {"cliPath": "claude"}},
    )
    assert "--resume" in cmd
    assert cmd[cmd.index("--resume") + 1] == "sess-1"
    assert cmd[-1] == "next"


def test_claude_live_command_and_message() -> None:
    cmd = claude_live(config={"settings": {"cliPath": "claude"}})
    assert "--input-format" in cmd and "--output-format" in cmd
    assert "stream-json" in cmd
    assert cmd.count("stream-json") >= 2
    line = claude_user("hello")
    assert '"type": "user"' in line or '"type":"user"' in line
    assert "hello" in line


def test_cursor_oneshot_resume_flag(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    binary = tmp_path / "cursor-agent"
    binary.write_text(
        "#!/bin/sh\necho '  --print\\n  --output-format\\n  --resume\\n  --force\\n'",
        encoding="utf-8",
    )
    binary.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    cursor._help_text.cache_clear()
    cmd = cursor.build_command(
        "follow up",
        config={
            "conversationId": "chat-abc",
            "settings": {"agentPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
    )
    assert "--resume" in cmd
    assert cmd[cmd.index("--resume") + 1] == "chat-abc"


def test_codex_oneshot_resume_subcommand() -> None:
    cmd = codex.build_command(
        "again",
        config={
            "conversationId": "thread-9",
            "settings": {"cliPath": "codex"},
        },
        json_stream=True,
    )
    assert "resume" in cmd
    assert cmd[cmd.index("resume") + 1] == "thread-9"
    assert cmd[-1] == "again"
    # sandbox comes before resume per Codex docs
    assert cmd.index("--sandbox") < cmd.index("resume")


def test_agy_live_user_message_shape() -> None:
    line = agy_user("ping")
    assert '"event": "user"' in line or '"event":"user"' in line
    assert "ping" in line
    cmd = agy_live(config={"settings": {"cliPath": "agy"}})
    assert "--input-format" in cmd


def test_stream_emits_turn_complete_and_session_ids() -> None:
    claude = parse_stream_line(
        '{"type":"result","subtype":"success","result":"ok","session_id":"s1"}'
    )
    assert any(e.get("type") == "turn_complete" for e in claude)
    assert any(e.get("conversationId") == "s1" for e in claude)

    cursor_init = parse_stream_line(
        '{"type":"system","subtype":"init","session_id":"c1","model":"gpt"}'
    )
    assert any(e.get("detail") == "gpt" for e in cursor_init)
    assert any(e.get("conversationId") == "c1" for e in cursor_init)

    codex_thread = parse_stream_line(
        '{"type":"thread.started","thread_id":"t1"}'
    )
    assert any(e.get("conversationId") == "t1" for e in codex_thread)
    assert any(e.get("detail") == "Codex" for e in codex_thread)
