"""Tests for harness overview + usage rows limited to enabled harnesses."""

from __future__ import annotations

from pathlib import Path

import pytest

from unified_agent_desktop import store


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("UAD_DATA_DIR", str(tmp_path))
    return tmp_path


def test_overview_lists_all_harnesses_disabled_by_default(data_dir: Path) -> None:
    overview = store.harness_overview()
    assert overview["firstRunCompleted"] is False
    providers = [row["provider"] for row in overview["rows"]]
    assert providers == ["claude-code", "codex", "cursor", "antigravity"]
    assert all(row["enabled"] is False for row in overview["rows"])
    assert all(row["configCount"] == 0 for row in overview["rows"])


def test_overview_enables_when_config_present(data_dir: Path) -> None:
    store.upsert_configuration(store.create_blank_configuration("claude-code"))
    store.upsert_configuration(store.create_blank_configuration("codex"))
    overview = store.harness_overview()
    by_provider = {row["provider"]: row for row in overview["rows"]}
    assert by_provider["claude-code"]["enabled"] is True
    assert by_provider["claude-code"]["configCount"] == 1
    assert by_provider["codex"]["enabled"] is True
    assert by_provider["cursor"]["enabled"] is False
    assert by_provider["antigravity"]["enabled"] is False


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
    assert cursor["enabled"] is True
    assert cursor["detected"] is True
    assert cursor["reusedOnFirstRun"] is True
    assert "Imported" in cursor["detail"]


def test_budget_summary_only_enabled_harnesses(data_dir: Path) -> None:
    empty = store.harness_budget_summary()
    assert empty["rows"] == []

    store.upsert_configuration(store.create_blank_configuration("claude-code"))
    store.upsert_configuration(store.create_blank_configuration("antigravity"))
    summary = store.harness_budget_summary()
    providers = [row["provider"] for row in summary["rows"]]
    assert providers == ["claude-code", "antigravity"]
    assert all(row["present"] is True for row in summary["rows"])
    assert all(row["percentUsed"] > 0 for row in summary["rows"])
