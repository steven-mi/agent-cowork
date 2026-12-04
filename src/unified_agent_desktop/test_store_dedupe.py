"""Tests for one-profile-per-harness reuse + dedupe."""

from __future__ import annotations

from pathlib import Path

import pytest

from unified_agent_desktop import sessions, store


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


def test_upsert_folds_second_profile_into_first(data_dir: Path) -> None:
    first = store.upsert_configuration(store.create_blank_configuration("pi"))
    second = store.create_blank_configuration("pi", "Pi again")
    folded = store.upsert_configuration(second)
    assert folded["id"] == first["id"]
    assert folded["name"] == "Pi again"
    state = store.load_state()
    assert len([c for c in state["configurations"] if c["provider"] == "pi"]) == 1


def test_dedupe_keeps_one_per_provider(data_dir: Path) -> None:
    a = store.create_blank_configuration("claude-code")
    # Bypass upsert fold by writing state directly for legacy stacks.
    state = store.load_state()
    b = store.create_blank_configuration("claude-code")
    c = store.create_blank_configuration("claude-code")
    state["configurations"] = [a, b, c]
    store.save_state(state)
    sessions.ensure_session(a["id"])
    sessions.ensure_session(b["id"])
    sessions.ensure_session(c["id"])
    sessions.append_message(
        b["id"], role="user", content="keep me", provider="claude-code"
    )

    result = store.dedupe_empty_configurations()
    assert set(result["removedIds"]) == {a["id"], c["id"]}
    ids = {cfg["id"] for cfg in result["state"]["configurations"]}
    assert ids == {b["id"]}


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
