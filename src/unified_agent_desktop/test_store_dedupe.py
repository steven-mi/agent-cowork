"""Tests for draft reuse + empty-config dedupe."""

from __future__ import annotations

from pathlib import Path

import pytest

from unified_agent_desktop import sessions, store


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("UAD_DATA_DIR", str(tmp_path))
    return tmp_path


def test_get_or_create_reuses_empty_draft(data_dir: Path) -> None:
    first = store.get_or_create_configuration("claude-code")
    second = store.get_or_create_configuration("claude-code")
    assert first["id"] == second["id"]
    state = store.load_state()
    claude = [c for c in state["configurations"] if c["provider"] == "claude-code"]
    assert len(claude) == 1


def test_get_or_create_makes_new_when_draft_has_messages(data_dir: Path) -> None:
    first = store.get_or_create_configuration("claude-code")
    sessions.append_message(
        first["id"], role="user", content="hello", provider="claude-code"
    )
    second = store.get_or_create_configuration("claude-code")
    assert first["id"] != second["id"]
    state = store.load_state()
    claude = [c for c in state["configurations"] if c["provider"] == "claude-code"]
    assert len(claude) == 2


def test_dedupe_keeps_one_empty_default_per_provider(data_dir: Path) -> None:
    a = store.upsert_configuration(store.create_blank_configuration("claude-code"))
    b = store.upsert_configuration(store.create_blank_configuration("claude-code"))
    c = store.upsert_configuration(store.create_blank_configuration("claude-code"))
    sessions.ensure_session(a["id"])
    sessions.ensure_session(b["id"])
    sessions.ensure_session(c["id"])
    # One with messages must survive even if default-named.
    filled = store.upsert_configuration(store.create_blank_configuration("claude-code"))
    sessions.append_message(
        filled["id"], role="user", content="keep me", provider="claude-code"
    )
    imported = store.create_blank_configuration("claude-code", "Claude Code (imported)")
    imported["importedFrom"] = {
        "provider": "claude-code",
        "path": "/tmp/.claude",
        "importedAt": "2026-01-01T00:00:00Z",
        "via": "local_cli",
    }
    imported = store.upsert_configuration(imported)

    result = store.dedupe_empty_configurations()
    assert set(result["removedIds"]) == {a["id"], b["id"]}
    ids = {cfg["id"] for cfg in result["state"]["configurations"]}
    assert filled["id"] in ids
    assert imported["id"] in ids
    # Exactly one empty default draft remains among a/b/c (newest).
    assert ({a["id"], b["id"], c["id"]} & ids) == {c["id"]}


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
