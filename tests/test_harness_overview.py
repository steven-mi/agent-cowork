"""Tests for harness overview + usage rows limited to active harnesses."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent_cowork import sessions, store
from agent_cowork.server import create_app


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("UAD_DATA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture()
def client(data_dir: Path) -> TestClient:
    return TestClient(create_app())


def test_overview_lists_all_harnesses_not_configured(data_dir: Path) -> None:
    overview = store.harness_overview()
    assert overview["firstRunCompleted"] is False
    providers = [row["provider"] for row in overview["rows"]]
    assert providers == ["claude-code", "codex", "cursor", "antigravity"]
    assert all(row["status"] == "not_configured" for row in overview["rows"])
    assert all(row["statusLabel"] == "Not Configured" for row in overview["rows"])
    assert all(row["enabled"] is False for row in overview["rows"])
    assert all(row["configId"] is None for row in overview["rows"])
    assert all(row["setupInstructions"] for row in overview["rows"])


def test_overview_active_and_deactivated(data_dir: Path) -> None:
    active = store.upsert_configuration(store.create_blank_configuration("claude-code"))
    deactivated = store.create_blank_configuration("codex")
    deactivated["enabled"] = False
    deactivated = store.upsert_configuration(deactivated)

    overview = store.harness_overview()
    by_provider = {row["provider"]: row for row in overview["rows"]}
    assert by_provider["claude-code"]["status"] == "active"
    assert by_provider["claude-code"]["statusLabel"] == "Active"
    assert by_provider["claude-code"]["enabled"] is True
    assert by_provider["claude-code"]["configId"] == active["id"]
    assert by_provider["codex"]["status"] == "deactivated"
    assert by_provider["codex"]["statusLabel"] == "Deactivated"
    assert by_provider["codex"]["enabled"] is False
    assert by_provider["codex"]["configId"] == deactivated["id"]
    assert by_provider["cursor"]["status"] == "not_configured"
    assert by_provider["antigravity"]["status"] == "not_configured"


def test_overview_marks_detected_and_reused(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        store,
        "detect_vendor_configs",
        lambda: [
            {
                "provider": "cursor",
                "label": "Cursor",
                "paths": ["/tmp/fake-cursor"],
                "summary": "found",
                "suggestedName": "Cursor (imported)",
                "previewSettings": {},
            }
        ],
    )
    state = store.load_state()
    state["meta"]["firstRunCompleted"] = True
    state["meta"]["reusedProviders"] = ["cursor"]
    store.save_state(state)
    store.upsert_configuration(store.create_blank_configuration("cursor", "Cursor (imported)"))

    overview = store.harness_overview()
    cursor = next(row for row in overview["rows"] if row["provider"] == "cursor")
    assert cursor["status"] == "active"
    assert cursor["detected"] is True
    assert cursor["reusedOnFirstRun"] is True
    assert "Imported" in cursor["detail"]


def test_settings_setup_create_stays_deactivated(data_dir: Path) -> None:
    """Settings click creates a profile without flipping it Active."""
    created = store.get_or_create_configuration("cursor", enabled=False)
    assert created["enabled"] is False
    overview = store.harness_overview()
    cursor = next(row for row in overview["rows"] if row["provider"] == "cursor")
    assert cursor["status"] == "deactivated"
    assert cursor["enabled"] is False
    assert cursor["configId"] == created["id"]

    # Re-open must not activate.
    again = store.get_or_create_configuration("cursor", enabled=False)
    assert again["id"] == created["id"]
    assert again["enabled"] is False


def test_budget_summary_only_active_harnesses(data_dir: Path) -> None:
    empty = store.harness_budget_summary()
    assert empty["rows"] == []

    store.upsert_configuration(store.create_blank_configuration("claude-code"))
    off = store.create_blank_configuration("codex")
    off["enabled"] = False
    store.upsert_configuration(off)
    store.upsert_configuration(store.create_blank_configuration("antigravity"))
    summary = store.harness_budget_summary()
    providers = [row["provider"] for row in summary["rows"]]
    # Deactivated configs still count as present in store filter (enabled check).
    assert "claude-code" in providers
    assert "antigravity" in providers
    assert "codex" not in providers


def test_set_harness_enabled_syncs_all_configs(data_dir: Path) -> None:
    """Active/Deactivated is per-harness — every sibling row must flip together."""
    profile = store.create_blank_configuration("claude-code")
    profile["enabled"] = False
    profile = store.upsert_configuration(profile)
    chat = store.create_blank_configuration("claude-code", "New chat")
    chat["enabled"] = False
    chat = store.upsert_configuration(chat)
    sessions.append_message(
        chat["id"], role="user", content="hi", provider="claude-code"
    )

    # Old bug: upsert only the ranked chat → profile stays deactivated.
    store.set_harness_enabled("claude-code", True)
    state = store.load_state()
    claude = [c for c in state["configurations"] if c["provider"] == "claude-code"]
    assert len(claude) == 2
    assert all(c.get("enabled") is not False for c in claude)

    overview = store.harness_overview()
    row = next(r for r in overview["rows"] if r["provider"] == "claude-code")
    assert row["status"] == "active"

    store.set_harness_enabled("claude-code", False)
    state = store.load_state()
    claude = [c for c in state["configurations"] if c["provider"] == "claude-code"]
    assert all(c.get("enabled") is False for c in claude)

    # Deleting the messaged chat must not flip the remaining profile to Active
    # (nor leave a surprise Deactivated if siblings were out of sync before).
    store.delete_configuration(chat["id"])
    overview = store.harness_overview()
    row = next(r for r in overview["rows"] if r["provider"] == "claude-code")
    assert row["status"] == "deactivated"
    assert row["configId"] == profile["id"]


def test_overview_active_if_any_sibling_enabled(data_dir: Path) -> None:
    """Inconsistent legacy rows: any enabled sibling → Active in Settings."""
    profile = store.create_blank_configuration("codex")
    profile["enabled"] = True
    profile = store.upsert_configuration(profile)
    chat = store.create_blank_configuration("codex", "Kept chat")
    chat["enabled"] = True
    chat = store.upsert_configuration(chat)
    sessions.append_message(
        chat["id"], role="user", content="x", provider="codex"
    )

    # Old bug: deactivate only the ranked (messaged) chat.
    chat = next(c for c in store.load_state()["configurations"] if c["id"] == chat["id"])
    chat = dict(chat)
    chat["enabled"] = False
    store.upsert_configuration(chat)

    overview = store.harness_overview()
    row = next(r for r in overview["rows"] if r["provider"] == "codex")
    # Sibling profile still enabled → still Active.
    assert row["status"] == "active"

    store.delete_configuration(chat["id"])
    overview = store.harness_overview()
    row = next(r for r in overview["rows"] if r["provider"] == "codex")
    assert row["status"] == "active"
    assert row["configId"] == profile["id"]


def test_sudden_disable_when_only_ranked_was_enabled(data_dir: Path) -> None:
    """Regression: enable-only-ranked left siblings off; deleting chat → Deactivated."""
    profile = store.create_blank_configuration("claude-code")
    profile["enabled"] = False
    profile = store.upsert_configuration(profile)
    chat = store.create_blank_configuration("claude-code", "New chat")
    chat["enabled"] = True
    chat = store.upsert_configuration(chat)
    sessions.append_message(
        chat["id"], role="user", content="hi", provider="claude-code"
    )

    overview = store.harness_overview()
    row = next(r for r in overview["rows"] if r["provider"] == "claude-code")
    assert row["status"] == "active"
    assert row["configId"] == chat["id"]

    store.delete_configuration(chat["id"])
    overview = store.harness_overview()
    row = next(r for r in overview["rows"] if r["provider"] == "claude-code")
    # Pre-fix symptom: leftover profile was still Deactivated.
    assert row["status"] == "deactivated"
    assert row["configId"] == profile["id"]

    # Sync enable heals every sibling so a later delete cannot surprise-disable.
    store.set_harness_enabled("claude-code", True)
    chat2 = store.create_blank_configuration("claude-code", "Another")
    chat2 = store.upsert_configuration(chat2)
    sessions.append_message(
        chat2["id"], role="user", content="again", provider="claude-code"
    )
    store.set_harness_enabled("claude-code", True)
    store.delete_configuration(chat2["id"])
    overview = store.harness_overview()
    row = next(r for r in overview["rows"] if r["provider"] == "claude-code")
    assert row["status"] == "active"
    assert row["configId"] == profile["id"]


def test_set_harness_enabled_api(client: TestClient, data_dir: Path) -> None:
    first = store.upsert_configuration(store.create_blank_configuration("cursor"))
    second = store.upsert_configuration(
        store.create_blank_configuration("cursor", "Cursor chat")
    )
    res = client.put("/api/harnesses/cursor/enabled", json={"enabled": False})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["ok"] is True
    assert body["enabled"] is False
    assert body["provider"] == "cursor"
    state = store.load_state()
    cursor = [c for c in state["configurations"] if c["provider"] == "cursor"]
    assert {c["id"] for c in cursor} == {first["id"], second["id"]}
    assert all(c.get("enabled") is False for c in cursor)

    res = client.put("/api/harnesses/cursor/enabled", json={"enabled": True})
    assert res.status_code == 200, res.text
    cursor = [
        c
        for c in store.load_state()["configurations"]
        if c["provider"] == "cursor"
    ]
    assert all(c.get("enabled") is not False for c in cursor)


def test_get_or_create_does_not_retarget_existing_workspace(
    data_dir: Path, tmp_path: Path
) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    existing = store.create_blank_configuration(
        "antigravity", workspace_path=str(project)
    )
    existing = store.upsert_configuration(existing)
    again = store.get_or_create_configuration(
        "antigravity",
        workspace_path=None,
        enabled=False,
    )
    assert again["id"] == existing["id"]
    assert again.get("workspacePath") == str(project)
