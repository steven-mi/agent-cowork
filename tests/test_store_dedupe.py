"""Tests for chat draft reuse, multi-chat upsert, and empty-draft prune."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_cowork import sessions, store


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("UAD_DATA_DIR", str(tmp_path))
    return tmp_path


def test_get_or_create_reuses_existing_profile(data_dir: Path) -> None:
    first = store.get_or_create_configuration("claude-code")
    sessions.append_message(
        first["id"], role="user", content="hello", provider="claude-code"
    )
    second = store.get_or_create_configuration("claude-code")
    assert first["id"] == second["id"]
    state = store.load_state()
    claude = [c for c in state["configurations"] if c["provider"] == "claude-code"]
    assert len(claude) == 1


def test_get_or_create_makes_only_one(data_dir: Path) -> None:
    first = store.get_or_create_configuration("claude-code")
    second = store.get_or_create_configuration("claude-code")
    assert first["id"] == second["id"]
    state = store.load_state()
    claude = [c for c in state["configurations"] if c["provider"] == "claude-code"]
    assert len(claude) == 1


def test_upsert_allows_second_chat_for_provider(data_dir: Path) -> None:
    first = store.upsert_configuration(store.create_blank_configuration("antigravity"))
    second = store.upsert_configuration(
        store.create_blank_configuration("antigravity", "Antigravity again")
    )
    assert second["id"] != first["id"]
    assert second["name"] == "Antigravity again"
    state = store.load_state()
    assert len([c for c in state["configurations"] if c["provider"] == "antigravity"]) == 2


def test_create_chat_reuses_empty_draft(data_dir: Path) -> None:
    first = store.create_chat("claude-code")
    again = store.create_chat("claude-code")
    assert again["id"] == first["id"]
    state = store.load_state()
    claude = [c for c in state["configurations"] if c["provider"] == "claude-code"]
    assert len(claude) == 1


def test_create_chat_opens_new_when_latest_has_messages(data_dir: Path) -> None:
    first = store.create_chat("claude-code")
    sessions.append_message(
        first["id"], role="user", content="filled", provider="claude-code"
    )
    second = store.create_chat("claude-code")
    assert second["id"] != first["id"]
    state = store.load_state()
    claude = [c for c in state["configurations"] if c["provider"] == "claude-code"]
    assert len(claude) == 2


def test_create_chat_reuses_after_silent_harness_switch(data_dir: Path) -> None:
    first = store.create_chat("claude-code")
    switched = sessions.switch_harness(
        first["id"], to_provider="codex", from_provider="claude-code"
    )
    assert switched["messages"] == []
    again = store.create_chat("claude-code")
    assert again["id"] == first["id"]
    state = store.load_state()
    claude = [c for c in state["configurations"] if c["provider"] == "claude-code"]
    assert len(claude) == 1


def test_create_chat_no_folder_does_not_reuse_project_draft(
    data_dir: Path, tmp_path: Path
) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    foldered = store.create_chat("claude-code", workspace_path=str(project))
    assert foldered.get("workspacePath") == str(project)
    # Active No folder must open a Recent draft, not retag the project empty.
    plain = store.create_chat("claude-code", workspace_path=None)
    assert plain["id"] != foldered["id"]
    assert not (plain.get("workspacePath") or "").strip()
    # Folder New still reuses the project empty.
    again = store.create_chat("claude-code", workspace_path=str(project))
    assert again["id"] == foldered["id"]


def test_dedupe_keeps_messaged_and_one_empty(data_dir: Path) -> None:
    a = store.create_blank_configuration("claude-code")
    b = store.create_blank_configuration("claude-code")
    c = store.create_blank_configuration("claude-code")
    state = store.load_state()
    state["configurations"] = [a, b, c]
    store.save_state(state)
    sessions.ensure_session(a["id"])
    sessions.ensure_session(b["id"])
    sessions.ensure_session(c["id"])
    sessions.append_message(
        b["id"], role="user", content="keep me", provider="claude-code"
    )

    result = store.dedupe_empty_configurations()
    # Newest empty kept; older empty dropped. Messaged chat always kept.
    assert b["id"] not in result["removedIds"]
    assert len(result["removedIds"]) == 1
    ids = {cfg["id"] for cfg in result["state"]["configurations"]}
    assert b["id"] in ids
    assert len(ids) == 2


def test_dedupe_keeps_one_empty_per_folder_mode(
    data_dir: Path, tmp_path: Path
) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    no_folder_a = store.create_blank_configuration("claude-code", "A")
    no_folder_b = store.create_blank_configuration("claude-code", "B")
    folder_a = store.create_blank_configuration(
        "claude-code", "FA", workspace_path=str(project)
    )
    folder_b = store.create_blank_configuration(
        "claude-code", "FB", workspace_path=str(project)
    )
    state = store.load_state()
    state["configurations"] = [no_folder_a, no_folder_b, folder_a, folder_b]
    store.save_state(state)
    for cfg in state["configurations"]:
        sessions.ensure_session(cfg["id"])

    result = store.dedupe_empty_configurations()
    ids = {cfg["id"] for cfg in result["state"]["configurations"]}
    # One No-folder empty + one project empty remain.
    assert len(ids) == 2
    assert len(result["removedIds"]) == 2
    kept = [c for c in result["state"]["configurations"] if c["id"] in ids]
    keys = {
        (str(c["workspacePath"]).strip() or None) if c.get("workspacePath") else None
        for c in kept
    }
    assert keys == {None, str(project)}


def test_first_run_skips_existing_provider(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    existing = store.upsert_configuration(
        store.create_blank_configuration("claude-code", "Already here")
    )
    monkeypatch.setattr(
        store,
        "detect_vendor_configs",
        lambda: [
            {
                "provider": "claude-code",
                "suggestedName": "Claude Code (imported)",
                "previewSettings": {"cliPath": "claude"},
                "paths": ["/tmp/.claude"],
            }
        ],
    )
    state = store.complete_first_run(["claude-code"])
    claude = [c for c in state["configurations"] if c["provider"] == "claude-code"]
    assert len(claude) == 1
    assert claude[0]["id"] == existing["id"]
    assert state["meta"]["firstRunCompleted"] is True
