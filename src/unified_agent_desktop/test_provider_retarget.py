"""Harness switch must not keep another provider’s binary path."""

from __future__ import annotations

from pathlib import Path

import pytest

from unified_agent_desktop import store


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("UAD_DATA_DIR", str(tmp_path))
    return tmp_path


def test_retarget_claude_to_antigravity_resets_cli(data_dir: Path) -> None:
    claude = store.upsert_configuration(
        store.create_blank_configuration("claude-code", "Claude chat")
    )
    assert claude["settings"]["cliPath"] == "claude"

    next_cfg = store.retarget_configuration_provider(claude, "antigravity")
    assert next_cfg["provider"] == "antigravity"
    assert next_cfg["settings"]["cliPath"] == "agy"
    assert "claude" not in str(next_cfg["settings"].get("cliPath"))


def test_upsert_heals_wrong_antigravity_binary(data_dir: Path) -> None:
    broken = store.create_blank_configuration("antigravity")
    broken["settings"]["cliPath"] = "claude"
    saved = store.upsert_configuration(broken)
    assert saved["settings"]["cliPath"] == "agy"


def test_settings_match_provider() -> None:
    assert store.settings_match_provider("antigravity", {"cliPath": "agy"})
    assert store.settings_match_provider(
        "antigravity", {"cliPath": "/usr/local/bin/agy"}
    )
    assert not store.settings_match_provider(
        "antigravity", {"cliPath": "claude"}
    )
    assert store.settings_match_provider("cursor", {"agentPath": "cursor-agent"})
    assert not store.settings_match_provider("cursor", {"cliPath": "claude"})


def test_effective_adapter_config_prefers_profile_settings(data_dir: Path) -> None:
    agy_profile = store.upsert_configuration(
        {
            **store.create_blank_configuration("antigravity"),
            "settings": {
                **store.default_settings("antigravity"),
                "cliPath": "agy",
                "mode": "plan",
            },
        }
    )
    chat = store.create_blank_configuration("claude-code")
    chat["id"] = "chat-1"
    effective = store.effective_adapter_config(chat, "antigravity")
    assert effective["provider"] == "antigravity"
    assert effective["settings"]["cliPath"] == "agy"
    assert effective["settings"].get("mode") == agy_profile["settings"].get("mode")
