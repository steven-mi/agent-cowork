"""Adapter status + command builders for each harness CLI."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_cowork.adapters import get_adapter_status, run_adapter
from agent_cowork.adapters import claude_code, codex, cursor
from agent_cowork.adapters.base import PROVIDER_ADAPTERS, PROVIDER_RUNNERS


def test_all_supported_providers_have_adapters() -> None:
    for provider in ("claude-code", "codex", "cursor", "antigravity"):
        assert provider in PROVIDER_ADAPTERS
        assert provider in PROVIDER_RUNNERS


def test_status_reports_missing_binaries(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "agent_cowork.adapters.spawn.resolve_binary",
        lambda *a, **k: None,
    )
    # Patch per-module resolve used by status helpers.
    monkeypatch.setattr(claude_code, "resolve_binary_for", lambda config=None: None)
    monkeypatch.setattr(codex, "resolve_binary_for", lambda config=None: None)
    monkeypatch.setattr(cursor, "resolve_binary_for", lambda config=None: None)
    monkeypatch.setattr(
        "agent_cowork.adapters.antigravity.resolve_binary",
        lambda config=None: None,
    )

    for provider in ("claude-code", "codex", "cursor", "antigravity"):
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
        config={
            "settings": {"cliPath": str(binary)},
            "model": "sonnet",
            "workspacePath": str(tmp_path),
        },
    )
    assert cmd[0] == str(binary)
    assert "--print" in cmd
    assert "--model" in cmd
    assert "sonnet" in cmd
    assert "--tools" not in cmd
    assert cmd[-1] == "hello"


def test_claude_nofolder_disables_tools(tmp_path: Path) -> None:
    binary = tmp_path / "claude"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = claude_code.build_command(
        "hello",
        config={"settings": {"cliPath": str(binary)}},
    )
    assert "--tools" in cmd
    assert cmd[cmd.index("--tools") + 1] == ""
    assert "--permission-mode" in cmd
    assert "dontAsk" in cmd


def test_claude_stream_json_requires_verbose(tmp_path: Path) -> None:
    binary = tmp_path / "claude"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    for workspace in (str(tmp_path), None):
        config: dict = {"settings": {"cliPath": str(binary), "outputFormat": "stream-json"}}
        if workspace:
            config["workspacePath"] = workspace
        cmd = claude_code.build_command("hello", config=config, output_format="stream-json")
        assert "--output-format" in cmd
        assert cmd[cmd.index("--output-format") + 1] == "stream-json"
        assert "--verbose" in cmd
        assert "--include-partial-messages" in cmd
    text_cmd = claude_code.build_command(
        "hello",
        config={"settings": {"cliPath": str(binary), "outputFormat": "text"}},
    )
    assert "--verbose" not in text_cmd
    assert "--include-partial-messages" not in text_cmd


def test_codex_command_uses_exec(tmp_path: Path) -> None:
    binary = tmp_path / "codex"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = codex.build_command(
        "hello",
        config={
            "provider": "codex",
            "settings": {"cliPath": str(binary), "sandbox": "workspace-write"},
            "workspacePath": str(tmp_path),
        },
    )
    assert cmd[:2] == [str(binary), "exec"]
    assert cmd[2:6] == [
        "--sandbox",
        "workspace-write",
        "--ask-for-approval",
        "on-request",
    ]
    assert "--skip-git-repo-check" in cmd
    assert cmd[-1] == "hello"


def test_codex_nofolder_forces_readonly(tmp_path: Path) -> None:
    binary = tmp_path / "codex"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = codex.build_command(
        "hello",
        config={
            "provider": "codex",
            "settings": {"cliPath": str(binary), "sandbox": "workspace-write"},
        },
    )
    assert "read-only" in cmd
    assert "workspace-write" not in cmd
    assert "--ask-for-approval" in cmd
    assert "--yolo" not in cmd


def test_codex_json_stream_flag(tmp_path: Path) -> None:
    binary = tmp_path / "codex"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    plain = codex.build_command(
        "hello",
        config={
            "settings": {"cliPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
    )
    assert "--json" not in plain
    streamed = codex.build_command(
        "hello",
        config={
            "settings": {"cliPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
        json_stream=True,
    )
    assert "--json" in streamed
    via_settings = codex.build_command(
        "hello",
        config={
            "settings": {"cliPath": str(binary), "outputFormat": "json"},
            "workspacePath": str(tmp_path),
        },
    )
    assert "--json" in via_settings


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
        config={
            "settings": {"agentPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
    )
    assert cmd[0] == str(binary)
    assert "--print" in cmd
    assert "--force" in cmd
    assert "--trust" not in cmd
    assert "--workspace" in cmd
    assert cmd[-1] == "hello"


def test_cursor_nofolder_uses_ask_sandbox(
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
            "  -f, --force\n  --mode <mode>\n  --sandbox <mode>\n"
            "  --workspace <path>\n"
        ),
    )
    cmd = cursor.build_command(
        "hello",
        config={"settings": {"agentPath": str(binary)}},
    )
    assert "--force" not in cmd
    assert "--mode" in cmd
    assert "ask" in cmd
    assert "--sandbox" in cmd
    assert "enabled" in cmd
    assert "--workspace" in cmd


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
    from agent_cowork.adapters import antigravity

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


def test_resolve_run_cwd_never_inherits_none(tmp_path: Path) -> None:
    from agent_cowork.adapters.spawn import (
        conversation_only_cwd,
        resolve_run_cwd,
        workspace_cwd,
    )

    assert workspace_cwd({}) is None
    assert workspace_cwd({"workspacePath": ""}) is None
    cwd = resolve_run_cwd({})
    assert cwd == conversation_only_cwd()
    assert Path(cwd).is_dir()
    project = resolve_run_cwd({"workspacePath": str(tmp_path)})
    assert project == str(tmp_path.resolve()) or project == str(tmp_path)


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
