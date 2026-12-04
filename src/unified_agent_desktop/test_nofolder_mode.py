"""No-folder / conversation-only cwd helpers."""

from __future__ import annotations

from pathlib import Path

from unified_agent_desktop.adapters.spawn import (
    conversation_only_cwd,
    is_conversation_only,
    resolve_run_cwd,
    workspace_cwd,
)
from unified_agent_desktop.adapters import antigravity


def test_is_conversation_only() -> None:
    assert is_conversation_only(None) is True
    assert is_conversation_only({}) is True
    assert is_conversation_only({"workspacePath": "  "}) is True
    assert is_conversation_only({"workspacePath": "/tmp/project"}) is False


def test_resolve_run_cwd_uses_temp_when_empty(tmp_path: Path) -> None:
    assert workspace_cwd({"workspacePath": None}) is None
    nofolder = resolve_run_cwd({})
    assert nofolder == conversation_only_cwd()
    assert "agent-cowork-nofolder" in nofolder
    assert Path(nofolder).is_dir()

    project = tmp_path / "repo"
    project.mkdir()
    assert resolve_run_cwd({"workspacePath": str(project)}) == str(project.resolve())


def test_antigravity_nofolder_enables_sandbox(tmp_path: Path) -> None:
    binary = tmp_path / "agy"
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)
    with_folder = antigravity.build_command(
        "hi",
        config={
            "settings": {"cliPath": str(binary)},
            "workspacePath": str(tmp_path),
        },
    )
    assert "--sandbox" not in with_folder

    nofolder = antigravity.build_command(
        "hi",
        config={
            "settings": {
                "cliPath": str(binary),
                "dangerouslySkipPermissions": True,
            },
        },
    )
    assert "--sandbox" in nofolder
    assert "--dangerously-skip-permissions" not in nofolder
