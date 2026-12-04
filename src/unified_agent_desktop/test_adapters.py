"""Adapter status + command builders for each harness CLI."""

from __future__ import annotations

from pathlib import Path

import pytest

from unified_agent_desktop.adapters import get_adapter_status, run_adapter
from unified_agent_desktop.adapters import claude_code, codex, cursor, pi
from unified_agent_desktop.adapters.base import PROVIDER_ADAPTERS, PROVIDER_RUNNERS


def test_all_supported_providers_have_adapters() -> None:
    for provider in ("claude-code", "codex", "cursor", "antigravity", "pi"):
        assert provider in PROVIDER_ADAPTERS
        assert provider in PROVIDER_RUNNERS


def test_status_reports_missing_binaries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "unified_agent_desktop.adapters.spawn.resolve_binary",
        lambda *a, **k: None,
    )
    # Patch per-module resolve used by status helpers.
    monkeypatch.setattr(claude_code, "resolve_binary_for", lambda config=None: None)
    monkeypatch.setattr(codex, "resolve_binary_for", lambda config=None: None)
    monkeypatch.setattr(cursor, "resolve_binary_for", lambda config=None: None)
    monkeypatch.setattr(pi, "resolve_binary_for", lambda config=None: None)
    monkeypatch.setattr(
        "unified_agent_desktop.adapters.antigravity.resolve_binary",
        lambda config=None: None,
    )

    for provider in ("claude-code", "codex", "cursor", "antigravity", "pi"):
        status = get_adapter_status(provider)
        assert status["available"] is False
        assert status["provider"] == provider
        assert status["commandExample"]


def test_claude_command_uses_print(tmp_path: Path) -> None:
    binary = tmp_path / "claude"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = claude_code.build_command(
        "hello",
        config={"settings": {"cliPath": str(binary)}, "model": "sonnet"},
    )
    assert cmd[0] == str(binary)
    assert "--print" in cmd
    assert "--model" in cmd
    assert "sonnet" in cmd
    assert cmd[-1] == "hello"


def test_codex_command_uses_exec(tmp_path: Path) -> None:
    binary = tmp_path / "codex"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = codex.build_command(
        "hello",
        config={"settings": {"cliPath": str(binary), "sandbox": "read-only"}},
    )
    assert cmd[:2] == [str(binary), "exec"]
    assert "--sandbox" in cmd
    assert "read-only" in cmd
    assert "--skip-git-repo-check" in cmd
    assert cmd[-1] == "hello"


def test_cursor_command_uses_print(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binary = tmp_path / "cursor-agent"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cursor._help_text.cache_clear()
    monkeypatch.setattr(
        cursor,
        "_help_text",
        lambda _binary: (
            "Usage: agent\n  -p, --print\n  --output-format <format>\n"
            "  -f, --force\n  --workspace <path>\n  --stream-partial-output\n"
            "  --trust\n"
        ),
    )
    cmd = cursor.build_command(
        "hello",
        config={"settings": {"agentPath": str(binary)}},
    )
    assert cmd[0] == str(binary)
    assert "--print" in cmd
    assert "--force" in cmd
    assert "--trust" not in cmd
    assert cmd[-1] == "hello"


def test_cursor_never_passes_trust_even_if_help_lists_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binary = tmp_path / "cursor-agent"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cursor._help_text.cache_clear()
    monkeypatch.setattr(
        cursor,
        "_help_text",
        lambda _binary: "  --print\n  --trust\n  --force\n",
    )
    cmd = cursor.build_command(
        "hello",
        config={"settings": {"agentPath": str(binary), "trust": True}},
    )
    assert "--trust" not in cmd


def test_cursor_skips_unsupported_optional_flags(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    binary = tmp_path / "cursor-agent"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cursor._help_text.cache_clear()
    monkeypatch.setattr(
        cursor,
        "_help_text",
        lambda _binary: "Usage: agent\n  -p, --print\n  --output-format <format>\n",
    )
    cmd = cursor.build_command(
        "hello",
        config={
            "settings": {"agentPath": str(binary), "outputFormat": "stream-json"},
            "workspacePath": str(tmp_path),
        },
    )
    assert "--print" in cmd
    assert "--force" not in cmd
    assert "--stream-partial-output" not in cmd
    assert "--workspace" not in cmd
    assert "--trust" not in cmd


def test_antigravity_ignores_claude_clipath(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from unified_agent_desktop.adapters import antigravity

    agy = tmp_path / "agy"
    agy.write_text("#!/bin/sh\n", encoding="utf-8")
    agy.chmod(0o755)
    claude = tmp_path / "claude"
    claude.write_text("#!/bin/sh\n", encoding="utf-8")
    claude.chmod(0o755)

    monkeypatch.setenv("PATH", str(tmp_path))
    binary = antigravity.resolve_binary(
        {"provider": "antigravity", "settings": {"cliPath": str(claude)}}
    )
    assert binary == str(agy)
    cmd = antigravity.build_command(
        "hi",
        config={"settings": {"cliPath": str(claude)}},
    )
    assert cmd[0] == str(agy)


def test_pi_command_uses_print(tmp_path: Path) -> None:
    binary = tmp_path / "pi"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = pi.build_command(
        "hello",
        config={"settings": {"cliPath": str(binary)}},
    )
    assert cmd[:2] == [str(binary), "--print"]
    assert cmd[-1] == "hello"


def test_run_adapter_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        claude_code,
        "adapter_status",
        lambda config=None: {
            "provider": "claude-code",
            "available": False,
            "binary": None,
            "commandExample": ["claude", "--print", "x"],
            "message": "missing",
        },
    )
    result = run_adapter("claude-code", "hi")
    assert result["ok"] is False
    assert "missing" in (result.get("error") or "")
