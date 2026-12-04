"""Unit tests for harness model catalogs, persistence, and CLI flags."""

from __future__ import annotations

from pathlib import Path

import pytest

from unified_agent_desktop.adapters.antigravity import build_command
from unified_agent_desktop.models import model_cli_args, normalize_model_id
from unified_agent_desktop import store


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("UAD_DATA_DIR", str(tmp_path))
    return tmp_path


def test_normalize_model_id_treats_default_as_none() -> None:
    assert normalize_model_id(None) is None
    assert normalize_model_id("") is None
    assert normalize_model_id("default") is None
    assert normalize_model_id("sonnet") == "sonnet"


def test_model_cli_args() -> None:
    assert model_cli_args({}) == []
    assert model_cli_args({"model": "default"}) == []
    assert model_cli_args({"model": "sonnet"}) == ["--model", "sonnet"]


def test_antigravity_build_command_includes_model() -> None:
    cmd = build_command(
        "hello",
        config={
            "model": "gemini-4-hydrogen-medium",
            "settings": {"cliPath": "agy"},
        },
    )
    assert cmd[:4] == ["agy", "-p", "hello", "--output-format"]
    assert "--model" in cmd
    assert cmd[cmd.index("--model") + 1] == "gemini-4-hydrogen-medium"


def test_antigravity_build_command_omits_default_model() -> None:
    cmd = build_command("hello", config={"model": "default", "settings": {}})
    assert "--model" not in cmd


def test_harness_model_persists_per_provider(data_dir: Path) -> None:
    store.set_harness_model("claude-code", "opus")
    store.set_harness_model("codex", "gpt-5.4")
    assert store.remembered_harness_model("claude-code") == "opus"
    assert store.remembered_harness_model("codex") == "gpt-5.4"

    store.set_harness_model("claude-code", "default")
    assert store.remembered_harness_model("claude-code") is None
    assert store.remembered_harness_model("codex") == "gpt-5.4"


def test_new_config_applies_remembered_model(data_dir: Path) -> None:
    store.set_harness_model("cursor", "gpt-5")
    cfg = store.create_blank_configuration("cursor", "Cursor chat")
    assert cfg["model"] == "gpt-5"


def test_set_harness_model_updates_configuration(data_dir: Path) -> None:
    cfg = store.create_blank_configuration("claude-code", "Chat")
    cfg = store.upsert_configuration(cfg)
    state = store.set_harness_model("claude-code", "haiku")
    assert store.remembered_harness_model("claude-code", state) == "haiku"
    updated = store.apply_model_to_configuration(cfg, "haiku")
    saved = store.upsert_configuration(updated)
    assert saved["model"] == "haiku"

    cleared_cfg = store.apply_model_to_configuration(saved, None)
    cleared = store.upsert_configuration(cleared_cfg)
    assert "model" not in cleared
    store.set_harness_model("claude-code", None)
    assert store.remembered_harness_model("claude-code") is None
