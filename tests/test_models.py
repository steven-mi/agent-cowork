"""Unit tests for harness model catalogs, persistence, and CLI flags."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agent_cowork.adapters.antigravity import build_command
from agent_cowork.models import model_cli_args, normalize_model_id
from agent_cowork import sessions, store
from agent_cowork.server import create_app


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
    assert "--conversation" not in cmd


def test_antigravity_build_command_resumes_conversation() -> None:
    cmd = build_command(
        "follow up",
        config={
            "conversationId": "055a398f-db14-4c5f-abbb-1bf03f8120a7",
            "settings": {"cliPath": "agy"},
        },
    )
    assert "--conversation" in cmd
    assert (
        cmd[cmd.index("--conversation") + 1]
        == "055a398f-db14-4c5f-abbb-1bf03f8120a7"
    )
    assert "--continue" not in cmd


def test_antigravity_live_command_uses_stdin_stream() -> None:
    from agent_cowork.adapters.antigravity import build_live_command

    cmd = build_live_command(config={"settings": {"cliPath": "agy"}})
    assert cmd[0] == "agy"
    assert "--input-format" in cmd and "stream-json" in cmd
    assert "--output-format" in cmd
    assert "-p" not in cmd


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


def test_rapid_model_switches_keep_only_latest(data_dir: Path) -> None:
    store.set_harness_model("claude-code", "sonnet")
    store.set_harness_model("claude-code", "opus")
    store.set_harness_model("claude-code", "haiku")
    assert store.remembered_harness_model("claude-code") == "haiku"


def test_set_harness_model_api_does_not_append_session_messages(
    data_dir: Path,
) -> None:
    """Model selection is in-place — never a per-switch system note in the thread."""
    cfg = store.upsert_configuration(
        store.create_blank_configuration("claude-code", "Chat")
    )
    sessions.append_message(
        cfg["id"], role="user", content="already chatting", provider="claude-code"
    )
    before = sessions.load_session(cfg["id"])
    assert before is not None
    before_count = len(before["messages"])

    client = TestClient(create_app())
    for model in ("sonnet", "opus", "haiku"):
        res = client.put(
            "/api/harness-models",
            json={
                "provider": "claude-code",
                "model": model,
                "configurationId": cfg["id"],
            },
        )
        assert res.status_code == 200, res.text
        assert res.json()["model"] == model

    after = sessions.load_session(cfg["id"])
    assert after is not None
    assert len(after["messages"]) == before_count
    assert not any(m.get("kind") == "model_switch" for m in after["messages"])
    assert store.remembered_harness_model("claude-code") == "haiku"


def test_refresh_all_harness_models_api(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Settings global Refresh models hits every harness once."""
    calls: list[str] = []

    def fake_discover(provider: str, config=None):  # type: ignore[no-untyped-def]
        calls.append(provider)
        return {
            "provider": provider,
            "options": [
                {"id": "default", "label": "Default"},
                {"id": f"{provider}-fresh", "label": f"{provider} fresh"},
            ],
            "source": "test",
            "query": "test",
            "live": True,
            "error": None,
        }

    monkeypatch.setattr(
        "agent_cowork.model_discovery.discover_models", fake_discover
    )
    monkeypatch.setattr(
        "agent_cowork.model_cache.discover_models", fake_discover
    )

    def fake_discover_all(configs_by_provider=None):  # type: ignore[no-untyped-def]
        from agent_cowork.models import HARNESS_MODELS

        models = {}
        discovery = {}
        for provider in HARNESS_MODELS:
            result = fake_discover(provider)
            models[provider] = result["options"]
            discovery[provider] = {
                "source": result["source"],
                "query": result["query"],
                "live": result["live"],
                "error": result["error"],
            }
        return {"models": models, "discovery": discovery}

    monkeypatch.setattr(
        "agent_cowork.model_cache.discover_all_models", fake_discover_all
    )

    client = TestClient(create_app())
    res = client.post("/api/harness-models/refresh")
    assert res.status_code == 200, res.text
    body = res.json()
    assert "models" in body
    assert "discovery" in body
    assert set(body["models"]) == {
        "claude-code",
        "codex",
        "cursor",
        "antigravity",
    }
    assert any(
        o["id"] == "codex-fresh" for o in body["models"]["codex"]
    )
    assert body["discovery"]["codex"]["cached"] is False
    assert set(calls) == {"claude-code", "codex", "cursor", "antigravity"}
