"""Agent-mode catalogs + adapter CLI wiring."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_cowork.adapters import antigravity, claude_code, codex, cursor
from agent_cowork.modes import (
    HARNESS_MODE_CLI,
    HARNESS_MODES,
    normalize_mode_for_storage,
    resolve_mode,
    sync_mode_settings,
)


def test_mode_catalogs_match_wired_harnesses() -> None:
    for provider, meta in HARNESS_MODE_CLI.items():
        options = HARNESS_MODES.get(provider) or []
        if meta.get("wired"):
            assert options, f"{provider} should list real CLI modes"
            assert meta.get("flag")
        else:
            assert options == []
            assert meta.get("flag") is None
            assert meta.get("reason")


def test_codex_autonomy_modes_are_wired() -> None:
    assert HARNESS_MODE_CLI["codex"]["wired"] is True
    assert HARNESS_MODE_CLI["codex"]["flag"] == "--sandbox/--ask-for-approval"
    ids = [m["id"] for m in HARNESS_MODES["codex"]]
    assert ids == [
        "bounded-auto",
        "no-approval",
        "auto-review",
        "bypass",
    ]
    assert normalize_mode_for_storage("codex", "bounded-auto") is None
    assert normalize_mode_for_storage("codex", "auto-review") == "auto-review"
    assert normalize_mode_for_storage("codex", "plan") is None


def test_normalize_storage_sentinels() -> None:
    assert normalize_mode_for_storage("claude-code", "adapter") is None
    assert normalize_mode_for_storage("claude-code", "default") == "default"
    assert normalize_mode_for_storage("cursor", "agent") is None
    assert normalize_mode_for_storage("cursor", "plan") == "plan"
    assert normalize_mode_for_storage("antigravity", "default") is None
    assert normalize_mode_for_storage("antigravity", "auto") == "auto"


def test_resolve_mode_promotes_legacy_settings() -> None:
    assert (
        resolve_mode(
            {
                "provider": "antigravity",
                "settings": {"mode": "auto"},
            }
        )
        == "auto"
    )
    assert (
        resolve_mode(
            {
                "provider": "claude-code",
                "settings": {"permissionMode": "plan"},
            }
        )
        == "plan"
    )
    assert (
        resolve_mode({"provider": "cursor", "mode": "ask", "settings": {}})
        == "ask"
    )


def test_sync_mode_settings_keeps_antigravity_auto() -> None:
    synced = sync_mode_settings(
        {"provider": "antigravity", "settings": {"mode": "auto", "cliPath": "agy"}}
    )
    assert synced.get("mode") == "auto"
    assert synced["settings"].get("mode") == "auto"


def test_claude_passes_permission_mode(tmp_path: Path) -> None:
    binary = tmp_path / "claude"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = claude_code.build_command(
        "hello",
        config={
            "provider": "claude-code",
            "mode": "plan",
            "settings": {"cliPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
    )
    assert "--permission-mode" in cmd
    assert cmd[cmd.index("--permission-mode") + 1] == "plan"


def test_cursor_passes_mode_when_folder(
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
            "  -f, --force\n  --mode <mode>\n  --workspace <path>\n"
        ),
    )
    cmd = cursor.build_command(
        "hello",
        config={
            "provider": "cursor",
            "mode": "plan",
            "settings": {"agentPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
    )
    assert "--mode" in cmd
    assert cmd[cmd.index("--mode") + 1] == "plan"
    assert "--force" not in cmd


def test_cursor_agent_mode_uses_force(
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
            "Usage: agent\n  -p, --print\n  --force\n  --mode <mode>\n"
            "  --workspace <path>\n"
        ),
    )
    cmd = cursor.build_command(
        "hello",
        config={
            "provider": "cursor",
            "settings": {"agentPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
    )
    assert "--mode" not in cmd
    assert "--force" in cmd


def test_antigravity_passes_mode(tmp_path: Path) -> None:
    binary = tmp_path / "agy"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = antigravity.build_command(
        "hello",
        config={
            "provider": "antigravity",
            "mode": "plan",
            "settings": {"cliPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
    )
    assert "--mode" in cmd
    assert cmd[cmd.index("--mode") + 1] == "plan"


def test_antigravity_omits_default_mode(tmp_path: Path) -> None:
    binary = tmp_path / "agy"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = antigravity.build_command(
        "hello",
        config={
            "provider": "antigravity",
            "settings": {"cliPath": str(binary), "mode": "default"},
            "workspacePath": str(tmp_path),
        },
    )
    assert "--mode" not in cmd


def test_codex_bounded_auto_flags(tmp_path: Path) -> None:
    binary = tmp_path / "codex"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = codex.build_command(
        "hello",
        config={
            "provider": "codex",
            "settings": {"cliPath": str(binary)},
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
    assert "--approve-for-me" not in cmd
    assert "--yolo" not in cmd


def test_codex_no_approval_flags(tmp_path: Path) -> None:
    binary = tmp_path / "codex"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = codex.build_command(
        "hello",
        config={
            "provider": "codex",
            "mode": "no-approval",
            "settings": {"cliPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
    )
    assert cmd[2:6] == [
        "--sandbox",
        "workspace-write",
        "--ask-for-approval",
        "never",
    ]


def test_codex_auto_review_uses_approve_for_me(tmp_path: Path) -> None:
    binary = tmp_path / "codex"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = codex.build_command(
        "hello",
        config={
            "provider": "codex",
            "mode": "auto-review",
            "settings": {"cliPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
    )
    assert "--approve-for-me" in cmd
    # Conflicts with --sandbox / --yolo per Codex CLI.
    assert "--sandbox" not in cmd
    assert "--yolo" not in cmd
    assert "--ask-for-approval" not in cmd


def test_codex_bypass_uses_yolo(tmp_path: Path) -> None:
    binary = tmp_path / "codex"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = codex.build_command(
        "hello",
        config={
            "provider": "codex",
            "mode": "bypass",
            "settings": {"cliPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
    )
    assert "--yolo" in cmd
    assert "--sandbox" not in cmd
    assert "--approve-for-me" not in cmd


def test_codex_nofolder_never_bypasses(tmp_path: Path) -> None:
    binary = tmp_path / "codex"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    for mode in ("bypass", "auto-review", "no-approval", "bounded-auto"):
        cmd = codex.build_command(
            "hello",
            config={
                "provider": "codex",
                "mode": mode,
                "settings": {"cliPath": str(binary)},
            },
        )
        assert "--sandbox" in cmd
        assert "read-only" in cmd
        assert "--yolo" not in cmd
        assert "--approve-for-me" not in cmd
        approval = cmd[cmd.index("--ask-for-approval") + 1]
        if mode == "no-approval":
            assert approval == "never"
        else:
            assert approval == "on-request"


def test_codex_sync_mode_settings() -> None:
    synced = sync_mode_settings(
        {
            "provider": "codex",
            "mode": "auto-review",
            "settings": {"cliPath": "codex", "sandbox": "read-only"},
        }
    )
    assert synced.get("mode") == "auto-review"
    assert synced["settings"].get("mode") == "auto-review"
    assert synced["settings"].get("sandbox") == "workspace-write"


def test_codex_autonomy_flags_precede_resume(tmp_path: Path) -> None:
    binary = tmp_path / "codex"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    cmd = codex.build_command(
        "again",
        config={
            "provider": "codex",
            "mode": "auto-review",
            "conversationId": "thread-9",
            "settings": {"cliPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
        json_stream=True,
    )
    assert cmd.index("--approve-for-me") < cmd.index("resume")
    assert cmd[cmd.index("resume") + 1] == "thread-9"
