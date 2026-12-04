"""Unit tests for the daily per-harness model catalog cache."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from agent_cowork import model_cache as mc


@pytest.fixture(autouse=True)
def _isolate_cache(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("UAD_DATA_DIR", str(tmp_path))


def _sample_result(provider: str = "codex") -> dict:
    return {
        "provider": provider,
        "options": [
            {"id": "default", "label": "Default"},
            {"id": "gpt-5.4", "label": "GPT-5.4"},
        ],
        "source": "codex_debug_models",
        "query": "codex debug models",
        "live": True,
        "error": None,
    }


def test_write_and_read_fresh_cache() -> None:
    provider = "codex"
    fetched = mc.write_cache(provider, _sample_result(provider))
    assert fetched.endswith("Z")
    cached = mc.read_cache(provider)
    assert cached is not None
    assert cached["cached"] is True
    assert cached["fetchedAt"] == fetched
    assert cached["options"][1]["id"] == "gpt-5.4"
    assert cached["live"] is True


def test_stale_cache_is_ignored() -> None:
    import json

    provider = "cursor"
    mc.write_cache(provider, _sample_result(provider))
    stale = datetime.now(timezone.utc) - timedelta(hours=25)

    path = mc.cache_path_for(provider)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["fetchedAt"] = stale.isoformat().replace("+00:00", "Z")
    path.write_text(json.dumps(data) + "\n", encoding="utf-8")

    assert mc.read_cache(provider) is None


def test_get_harness_models_uses_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = "antigravity"
    calls = {"n": 0}

    def fake_discover(prov: str, config=None):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        return _sample_result(prov)

    monkeypatch.setattr(mc, "discover_models", fake_discover)

    first = mc.get_harness_models(provider, refresh=False)
    assert first["cached"] is False
    assert calls["n"] == 1

    second = mc.get_harness_models(provider, refresh=False)
    assert second["cached"] is True
    assert calls["n"] == 1
    assert second["options"] == first["options"]


def test_refresh_bypasses_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    provider = "claude-code"
    calls = {"n": 0}

    def fake_discover(prov: str, config=None):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        result = _sample_result(prov)
        result["options"] = [
            {"id": "default", "label": "Default"},
            {"id": f"model-{calls['n']}", "label": f"Model {calls['n']}"},
        ]
        return result

    monkeypatch.setattr(mc, "discover_models", fake_discover)

    mc.get_harness_models(provider, refresh=False)
    refreshed = mc.get_harness_models(provider, refresh=True)
    assert calls["n"] == 2
    assert refreshed["cached"] is False
    assert any(o["id"] == "model-2" for o in refreshed["options"])

    # Subsequent reads see the refreshed catalog.
    again = mc.get_harness_models(provider, refresh=False)
    assert again["cached"] is True
    assert any(o["id"] == "model-2" for o in again["options"])


def test_get_all_harness_models_refresh(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"n": 0}

    def fake_discover_all(configs_by_provider=None):  # type: ignore[no-untyped-def]
        calls["n"] += 1
        return {
            "models": {
                "codex": [
                    {"id": "default", "label": "Default"},
                    {"id": f"all-{calls['n']}", "label": f"All {calls['n']}"},
                ],
            },
            "discovery": {
                "codex": {
                    "source": "test",
                    "query": "test",
                    "live": True,
                    "error": None,
                },
            },
        }

    monkeypatch.setattr(mc, "discover_all_models", fake_discover_all)

    first = mc.get_all_harness_models(refresh=True)
    assert calls["n"] == 1
    assert first["discovery"]["codex"]["cached"] is False
    assert any(o["id"] == "all-1" for o in first["models"]["codex"])

    second = mc.get_all_harness_models(refresh=True)
    assert calls["n"] == 2
    assert any(o["id"] == "all-2" for o in second["models"]["codex"])
