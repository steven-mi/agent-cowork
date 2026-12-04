"""Switching harnesses must not rewrite other Active profiles away."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from unified_agent_desktop import sessions, store
from unified_agent_desktop.server import create_app


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("UAD_DATA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture()
def client(data_dir: Path) -> TestClient:
    return TestClient(create_app())


def _enable(provider: str) -> dict:
    cfg = store.create_blank_configuration(provider)
    cfg["enabled"] = True
    return store.upsert_configuration(cfg)


def test_switch_harness_keeps_all_active_profiles(client: TestClient, data_dir: Path) -> None:
    claude = _enable("claude-code")
    codex = _enable("codex")
    cursor = _enable("cursor")

    sessions.append_message(
        claude["id"], role="user", content="hi", provider="claude-code"
    )

    res = client.post(
        f"/api/sessions/{claude['id']}/switch-harness",
        json={"provider": "codex", "fromProvider": "claude-code"},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["provider"] == "codex"
    assert any(m.get("kind") == "harness_switch" for m in body["messages"])

    state = store.load_state()
    by_provider = {
        c["provider"]: c for c in state["configurations"] if c.get("enabled") is not False
    }
    assert "claude-code" in by_provider
    assert "codex" in by_provider
    assert "cursor" in by_provider
    # Home profile for this chat stays Claude — session carries the switch.
    home = next(c for c in state["configurations"] if c["id"] == claude["id"])
    assert home["provider"] == "claude-code"
    assert by_provider["codex"]["id"] == codex["id"]
    assert by_provider["cursor"]["id"] == cursor["id"]


def test_prepare_turn_does_not_retarget_home_profile(
    client: TestClient, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    claude = _enable("claude-code")
    _enable("codex")

    monkeypatch.setattr(
        "unified_agent_desktop.server.get_adapter_status",
        lambda provider, config=None: {
            "provider": provider,
            "available": True,
            "binary": "fake",
            "message": "ok",
        },
    )
    monkeypatch.setattr(
        "unified_agent_desktop.server.run_adapter",
        lambda provider, prompt, config=None, timeout=None: {
            "ok": True,
            "text": "reply",
            "provider": provider,
        },
    )

    res = client.post(
        f"/api/sessions/{claude['id']}/turn",
        json={"content": "hello", "provider": "codex"},
    )
    assert res.status_code == 200, res.text
    state = store.load_state()
    home = next(c for c in state["configurations"] if c["id"] == claude["id"])
    assert home["provider"] == "claude-code"
    providers = {c["provider"] for c in state["configurations"]}
    assert "claude-code" in providers
    assert "codex" in providers
