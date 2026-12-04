"""Unit tests for live harness model discovery parsers + fallbacks."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from unified_agent_desktop import model_discovery as md
from unified_agent_desktop.models import HARNESS_MODELS


def test_parse_codex_models_orders_visible_first() -> None:
    payload = {
        "models": [
            {"slug": "hidden-one", "display_name": "Hidden", "visibility": "hide"},
            {"slug": "gpt-5.4", "display_name": "GPT-5.4", "visibility": "list"},
            {"slug": "o3", "name": "o3", "visibility": "list"},
        ]
    }
    options = md._parse_codex_models(payload)
    ids = [o["id"] for o in options]
    assert ids[0] == "default"
    assert ids.index("gpt-5.4") < ids.index("hidden-one")
    assert "o3" in ids


def test_parse_cursor_models() -> None:
    text = """
Available models

auto - Auto (default)
composer-2 - Composer 2
gpt-5.3-codex - Codex 5.3 (current)

Tip: use --model <id> to select a model
"""
    options = md._parse_cursor_models(text)
    by_id = {o["id"]: o["label"] for o in options}
    assert by_id["auto"] == "Auto"
    assert by_id["composer-2"] == "Composer 2"
    assert by_id["gpt-5.3-codex"] == "Codex 5.3"
    assert options[0]["id"] == "default"


def test_parse_agy_models() -> None:
    text = """
gemini-4-neon-xhigh           Gemini 4 Neon (XHigh)
gemini-4-hydrogen-medium      Gemini 4 Hydrogen (Medium)
gemini-pro-orchestrator       Orchestrator (Carbon)
"""
    options = md._parse_agy_models(text)
    ids = [o["id"] for o in options]
    assert "gemini-4-neon-xhigh" in ids
    assert "gemini-4-hydrogen-medium" in ids
    neon = next(o for o in options if o["id"] == "gemini-4-neon-xhigh")
    assert "Neon" in neon["label"]


def test_discover_codex_uses_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    binary = tmp_path / "codex"
    binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    binary.chmod(0o755)

    catalog = {
        "models": [
            {"slug": "gpt-5.4", "display_name": "GPT-5.4", "visibility": "list"},
            {"slug": "o3", "display_name": "o3", "visibility": "list"},
        ]
    }

    def fake_run(cmd, **kwargs):  # type: ignore[no-untyped-def]
        assert cmd[0] == str(binary)
        assert cmd[1:3] == ["debug", "models"]
        return 0, json.dumps(catalog), ""

    monkeypatch.setattr(md, "_resolve_binary", lambda config, *c: str(binary))
    monkeypatch.setattr(md, "_run_cli", fake_run)

    result = md.discover_codex()
    assert result["live"] is True
    assert result["source"] == "codex_debug_models"
    assert any(o["id"] == "gpt-5.4" for o in result["options"])


def test_discover_cursor_falls_back_when_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(md, "_resolve_binary", lambda config, *c: None)
    result = md.discover_cursor()
    assert result["live"] is False
    assert result["source"] == "fallback"
    assert result["options"] == HARNESS_MODELS["cursor"]


def test_discover_claude_falls_back_without_creds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(md, "_claude_api_key", lambda: None)
    monkeypatch.setattr(md, "_claude_oauth_token", lambda: None)
    result = md.discover_claude_code()
    assert result["live"] is False
    assert result["source"] == "fallback"
    assert len(result["options"]) == len(HARNESS_MODELS["claude-code"])


def test_discover_claude_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(md, "_claude_api_key", lambda: "sk-test")
    monkeypatch.setattr(md, "_claude_oauth_token", lambda: None)

    class FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "data": [
                        {"id": "claude-opus-5-5", "display_name": "Opus 5.5"},
                        {"id": "claude-sonnet-5-5", "display_name": "Sonnet 5.5"},
                    ]
                }
            ).encode("utf-8")

    monkeypatch.setattr(md.urllib.request, "urlopen", lambda *a, **k: FakeResp())
    result = md.discover_claude_code()
    assert result["live"] is True
    assert result["source"] == "anthropic_api"
    ids = [o["id"] for o in result["options"]]
    assert ids[0] == "default"
    assert "sonnet" in ids  # aliases prepended
    assert "claude-opus-5-5" in ids


def test_discover_antigravity_cli(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    binary = tmp_path / "agy"
    binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    binary.chmod(0o755)

    def fake_run(cmd, **kwargs):  # type: ignore[no-untyped-def]
        assert cmd == [str(binary), "models"]
        return (
            0,
            "gemini-4-neon-medium      Gemini 4 Neon (Medium)\n"
            "gemini-4-hydrogen-high   Gemini 4 Hydrogen (High)\n",
            "",
        )

    monkeypatch.setattr(md, "_resolve_binary", lambda config, *c: str(binary))
    monkeypatch.setattr(md, "_run_cli", fake_run)
    result = md.discover_antigravity()
    assert result["live"] is True
    assert result["query"] == "agy models"
    assert any(o["id"] == "gemini-4-neon-medium" for o in result["options"])


def test_parse_pi_models() -> None:
    text = """
provider   model              context  max-out  thinking  images
anthropic  claude-sonnet-5-5  200K     64K      yes       yes
openai     gpt-5.4            128K     16K      yes       no
google     gemini-3.1-pro     1M       8K       yes       yes
"""
    options = md._parse_pi_models(text)
    ids = [o["id"] for o in options]
    assert ids[0] == "default"
    assert "anthropic/claude-sonnet-5-5" in ids
    assert "openai/gpt-5.4" in ids
    assert "google/gemini-3.1-pro" in ids


def test_discover_pi_uses_list_models(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    binary = tmp_path / "pi"
    binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    binary.chmod(0o755)

    def fake_run(cmd, **kwargs):  # type: ignore[no-untyped-def]
        assert cmd == [str(binary), "--list-models"]
        return (
            0,
            "provider   model\n"
            "anthropic  claude-opus-5-5\n"
            "openai     gpt-5.4\n",
            "",
        )

    monkeypatch.setattr(md, "_resolve_binary", lambda config, *c: str(binary))
    monkeypatch.setattr(md, "_run_cli", fake_run)
    result = md.discover_pi()
    assert result["live"] is True
    assert result["source"] == "pi_list_models"
    assert any(o["id"] == "anthropic/claude-opus-5-5" for o in result["options"])


def test_discover_all_models_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        md,
        "discover_models",
        lambda provider, config=None: {
            "provider": provider,
            "options": [{"id": "default", "label": "Default"}],
            "source": "fallback",
            "query": "x",
            "live": False,
            "error": None,
        },
    )
    out = md.discover_all_models()
    assert set(out["models"]) == set(HARNESS_MODELS)
    assert out["discovery"]["codex"]["source"] == "fallback"
