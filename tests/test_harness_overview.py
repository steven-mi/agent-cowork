"""Tests for harness overview + usage rows limited to active harnesses."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_cowork import store


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("UAD_DATA_DIR", str(tmp_path))
    return tmp_path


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
