"""Unit tests for durable sessions + harness transfer + search."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_cowork import sessions, store


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("UAD_DATA_DIR", str(tmp_path))
    return tmp_path


def _make_config(provider: str = "claude-code") -> dict:
    cfg = store.create_blank_configuration(provider, "Test chat")
    return store.upsert_configuration(cfg)


def test_append_and_persist(data_dir: Path) -> None:
    cfg = _make_config()
    session = sessions.append_message(
        cfg["id"], role="user", content="hello persistence", provider="claude-code"
    )
    assert len(session["messages"]) == 1
    path = data_dir / "sessions" / f"{cfg['id']}.json"
    assert path.is_file()
    reloaded = sessions.load_session(cfg["id"])
    assert reloaded is not None
    assert reloaded["messages"][0]["content"] == "hello persistence"


def test_title_always_follows_latest_user_message(data_dir: Path) -> None:
    """Sidebar/header title is the latest human message, not a one-shot first prompt."""
    cfg = _make_config()
    first = sessions.append_message(
        cfg["id"], role="user", content="first question", provider="claude-code"
    )
    assert first["title"] == "first question"
    sessions.append_message(
        cfg["id"],
        role="assistant",
        content="answer",
        provider="claude-code",
    )
    second = sessions.append_message(
        cfg["id"],
        role="user",
        content="follow-up that should retitle",
        provider="claude-code",
    )
    assert second["title"] == "follow-up that should retitle"
    long = "x" * 80
    third = sessions.append_message(
        cfg["id"], role="user", content=long, provider="claude-code"
    )
    assert third["title"] == ("x" * 56) + "…"
    # Assistant replies must not change the title.
    after_assistant = sessions.append_message(
        cfg["id"],
        role="assistant",
        content="still titled from the user",
        provider="claude-code",
    )
    assert after_assistant["title"] == third["title"]


def test_append_persists_thinking(data_dir: Path) -> None:
    cfg = _make_config()
    sessions.append_message(
        cfg["id"], role="user", content="why?", provider="claude-code"
    )
    session = sessions.append_message(
        cfg["id"],
        role="assistant",
        content="Because.",
        provider="claude-code",
        thinking="  Consider the premise…  ",
    )
    msg = session["messages"][-1]
    assert msg["thinking"] == "Consider the premise…"
    reloaded = sessions.load_session(cfg["id"])
    assert reloaded is not None
    assert reloaded["messages"][-1]["thinking"] == "Consider the premise…"
    # Empty/whitespace thinking is omitted.
    session2 = sessions.append_message(
        cfg["id"],
        role="assistant",
        content="No thoughts.",
        provider="claude-code",
        thinking="   ",
    )
    assert "thinking" not in session2["messages"][-1]


def test_harness_switch_keeps_history(data_dir: Path) -> None:
    cfg = _make_config("claude-code")
    sessions.append_message(
        cfg["id"], role="user", content="before switch", provider="claude-code"
    )
    sessions.append_message(
        cfg["id"],
        role="assistant",
        content="ack",
        provider="claude-code",
    )
    next_session = sessions.switch_harness(
        cfg["id"], to_provider="codex", from_provider="claude-code"
    )
    assert next_session["provider"] == "codex"
    contents = [m["content"] for m in next_session["messages"]]
    assert "before switch" in contents
    assert "ack" in contents
    assert any(m.get("kind") == "harness_switch" for m in next_session["messages"])
    assert len(next_session["harnessSwitches"]) == 1


def test_harness_switch_on_empty_thread_is_silent(data_dir: Path) -> None:
    cfg = _make_config("claude-code")
    sessions.ensure_session(cfg["id"])
    next_session = sessions.switch_harness(
        cfg["id"], to_provider="codex", from_provider="claude-code"
    )
    assert next_session["provider"] == "codex"
    assert next_session["messages"] == []
    assert len(next_session["harnessSwitches"]) == 1
    assert sessions.session_message_count(cfg["id"]) == 0
    assert not sessions.session_has_user_message(next_session)


def test_harness_switch_strips_prior_switch_notes_when_still_empty(
    data_dir: Path,
) -> None:
    """Legacy switch-only threads become empty again on the next silent switch."""
    cfg = _make_config("claude-code")
    session = sessions.ensure_session(cfg["id"])
    session["messages"].append(
        {
            "id": "legacy-note",
            "role": "system",
            "content": "Switched harness from Claude Code to Codex.",
            "createdAt": "2026-01-01T00:00:00Z",
            "provider": "codex",
            "kind": "harness_switch",
        }
    )
    sessions.save_session(session)
    assert sessions.session_message_count(cfg["id"]) == 0

    next_session = sessions.switch_harness(
        cfg["id"], to_provider="cursor", from_provider="codex"
    )
    assert next_session["provider"] == "cursor"
    assert next_session["messages"] == []
    assert sessions.session_message_count(cfg["id"]) == 0


def test_assistant_append_does_not_clobber_mid_turn_harness_switch(
    data_dir: Path,
) -> None:
    """In-flight assistant replies must not undo a mid-stream harness switch."""
    cfg = _make_config("claude-code")
    sessions.append_message(
        cfg["id"], role="user", content="hi", provider="claude-code"
    )
    switched = sessions.switch_harness(
        cfg["id"], to_provider="codex", from_provider="claude-code"
    )
    assert switched["provider"] == "codex"
    assert any(m.get("kind") == "harness_switch" for m in switched["messages"])

    # Simulate the in-flight turn finishing on the old harness.
    done = sessions.append_message(
        cfg["id"],
        role="assistant",
        content="reply from the original harness",
        provider="claude-code",
    )
    assert done["provider"] == "codex"
    assert any(m.get("kind") == "harness_switch" for m in done["messages"])
    assistant = done["messages"][-1]
    assert assistant["role"] == "assistant"
    assert assistant["provider"] == "claude-code"


def test_search_messages(data_dir: Path) -> None:
    cfg = _make_config()
    cfg["workspacePath"] = "/tmp/zebra-project"
    cfg = store.upsert_configuration(cfg)
    sessions.append_message(
        cfg["id"],
        role="user",
        content="Find the unique zebra token later",
        provider="claude-code",
    )
    result = sessions.search_messages("zebra")
    assert result["query"] == "zebra"
    assert len(result["hits"]) == 1
    assert result["hits"][0]["configurationId"] == cfg["id"]
    assert "zebra" in result["hits"][0]["snippet"].lower()
    assert result["hits"][0]["workspacePath"] == "/tmp/zebra-project"


def test_delete_configuration_removes_session(data_dir: Path) -> None:
    cfg = _make_config()
    sessions.append_message(cfg["id"], role="user", content="gone soon")
    store.delete_configuration(cfg["id"])
    assert sessions.load_session(cfg["id"]) is None
    assert not (data_dir / "sessions" / f"{cfg['id']}.json").exists()


def test_list_sessions_hides_empty(data_dir: Path) -> None:
    empty = _make_config("claude-code")
    sessions.ensure_session(empty["id"])
    switch_only = _make_config("cursor")
    sessions.switch_harness(
        switch_only["id"], to_provider="codex", from_provider="cursor"
    )
    filled = _make_config("codex")
    sessions.append_message(
        filled["id"], role="user", content="visible chat", provider="codex"
    )
    all_summaries = sessions.list_sessions()
    ids = {s["configurationId"] for s in all_summaries}
    assert empty["id"] in ids
    assert switch_only["id"] in ids
    assert filled["id"] in ids
    non_empty = sessions.list_sessions(include_empty=False)
    non_ids = {s["configurationId"] for s in non_empty}
    assert empty["id"] not in non_ids
    assert switch_only["id"] not in non_ids
    assert filled["id"] in non_ids
    assert all(s["messageCount"] > 0 for s in non_empty)


def test_session_message_count(data_dir: Path) -> None:
    cfg = _make_config()
    assert sessions.session_message_count(cfg["id"]) == 0
    sessions.ensure_session(cfg["id"])
    assert sessions.session_message_count(cfg["id"]) == 0
    sessions.append_message(cfg["id"], role="user", content="one")
    assert sessions.session_message_count(cfg["id"]) == 1


def test_empty_search(data_dir: Path) -> None:
    assert sessions.search_messages("   ")["hits"] == []


def test_build_turn_prompt_single_message(data_dir: Path) -> None:
    cfg = _make_config()
    sessions.append_message(
        cfg["id"], role="user", content="just this", provider="claude-code"
    )
    assert sessions.build_turn_prompt(cfg["id"]) == "just this"


def test_build_turn_prompt_includes_history(data_dir: Path) -> None:
    cfg = _make_config()
    sessions.append_message(
        cfg["id"], role="user", content="first", provider="claude-code"
    )
    sessions.append_message(
        cfg["id"], role="assistant", content="ok", provider="claude-code"
    )
    sessions.append_message(
        cfg["id"], role="user", content="second", provider="claude-code"
    )
    prompt = sessions.build_turn_prompt(cfg["id"])
    assert "first" in prompt
    assert "ok" in prompt
    assert prompt.endswith("second")
    assert "Prior messages for context" in prompt


def test_build_turn_prompt_excludes_model_switch_notes(data_dir: Path) -> None:
    cfg = _make_config()
    sessions.append_message(
        cfg["id"], role="user", content="hello", provider="claude-code"
    )
    session = sessions.load_session(cfg["id"])
    assert session is not None
    session["messages"].append(
        {
            "id": "model-note",
            "role": "system",
            "content": "Switched model to opus.",
            "createdAt": "2026-01-01T00:00:00Z",
            "provider": "claude-code",
            "kind": "model_switch",
        }
    )
    sessions.save_session(session)
    prompt = sessions.build_turn_prompt(cfg["id"])
    assert prompt == "hello"
    assert "opus" not in prompt
    assert "Switched model" not in prompt


def test_build_turn_prompt_skips_history_when_resuming(data_dir: Path) -> None:
    cfg = _make_config("antigravity")
    sessions.append_message(
        cfg["id"], role="user", content="first", provider="antigravity"
    )
    sessions.append_message(
        cfg["id"], role="assistant", content="ok", provider="antigravity"
    )
    sessions.append_message(
        cfg["id"], role="user", content="second", provider="antigravity"
    )
    assert sessions.build_turn_prompt(cfg["id"], inject_history=False) == "second"
    assert "Prior messages" not in sessions.build_turn_prompt(
        cfg["id"], inject_history=False
    )


def test_harness_conversation_id_persists_and_clears_on_switch(
    data_dir: Path,
) -> None:
    cfg = _make_config("antigravity")
    sessions.append_message(
        cfg["id"], role="user", content="hi", provider="antigravity"
    )
    sessions.set_harness_conversation_id(cfg["id"], "antigravity", "conv-1")
    assert sessions.harness_conversation_id(cfg["id"], "antigravity") == "conv-1"

    sessions.switch_harness(
        cfg["id"], to_provider="claude-code", from_provider="antigravity"
    )
    assert sessions.harness_conversation_id(cfg["id"], "antigravity") is None
    session = sessions.load_session(cfg["id"])
    assert session is not None
    assert session.get("harnessConversations") == {}
