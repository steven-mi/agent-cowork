"""Cursor agent CLI: ignore app-bundled agent-cli; require user install."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_cowork.adapters import cursor
from agent_cowork import vendor_detect


@pytest.mark.parametrize(
    "path",
    [
        "/Users/steven/Library/Application Support/Cursor/User/globalStorage/anysphere.cursor-agent-worker/agent-cli/.local/bin/cursor-agent",
        "/Users/steven/Library/Application Support/Cursor/User/globalStorage/anysphere.cursor-agent-worker/agent-cli/.local/share/cursor-agent/versions/2026.12.02-8b70b6c/cursor-agent",
        "C:/Users/steven/AppData/Roaming/Cursor/User/globalStorage/anysphere.cursor-agent-worker/agent-cli/cursor-agent.exe",
        "/home/steven/.config/Cursor/User/globalStorage/anysphere.cursor-agent-worker/agent-cli/cursor-agent",
    ],
)
def test_rejects_app_bundled_agent_cli(path: str) -> None:
    assert cursor.is_cursor_app_bundled_cli(path) is True


@pytest.mark.parametrize(
    "path",
    [
        "/Users/steven/.local/bin/cursor-agent",
        "/Users/steven/.local/bin/agent",
        "/Users/steven/.local/share/cursor-agent/versions/2026.12.02-8b70b6c/cursor-agent",
        "/usr/local/bin/cursor-agent",
        "C:/Users/steven/AppData/Local/cursor-agent/cursor-agent.exe",
    ],
)
def test_accepts_user_installed_paths(path: str) -> None:
    assert cursor.is_cursor_app_bundled_cli(path) is False


def test_which_user_cursor_cli_skips_bundled(monkeypatch: pytest.MonkeyPatch) -> None:
    bundled = (
        "/Users/steven/Library/Application Support/Cursor/User/globalStorage/"
        "anysphere.cursor-agent-worker/agent-cli/.local/bin/cursor-agent"
    )

    def fake_which(name: str, path: str | None = None) -> str | None:
        del path
        if name in ("cursor-agent", "agent"):
            return bundled
        return None

    monkeypatch.setattr(cursor.shutil, "which", fake_which)
    monkeypatch.setenv("PATH", "/bundled/bin:/usr/bin")
    assert cursor.which_user_cursor_cli() is None


def test_which_user_cursor_cli_prefers_real_install(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real = "/Users/steven/.local/bin/cursor-agent"

    def fake_which(name: str, path: str | None = None) -> str | None:
        del path
        if name == "cursor-agent":
            return real
        return None

    monkeypatch.setattr(cursor.shutil, "which", fake_which)
    monkeypatch.setenv("PATH", "/Users/steven/.local/bin")
    assert cursor.which_user_cursor_cli() == real


def test_which_user_cursor_cli_skips_bundled_then_finds_user_install(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Worker-prepended agent-cli must not hide ~/.local/bin (the refresh bug)."""
    bundled = (
        "/Users/steven/Library/Application Support/Cursor/User/globalStorage/"
        "anysphere.cursor-agent-worker/agent-cli/.local/bin/cursor-agent"
    )
    real = "/Users/steven/.local/bin/cursor-agent"
    bundled_dir = str(Path(bundled).parent)
    real_dir = str(Path(real).parent)

    def fake_which(name: str, path: str | None = None) -> str | None:
        if name != "cursor-agent" or not path:
            return None
        if path == bundled_dir:
            return bundled
        if path == real_dir:
            return real
        return None

    monkeypatch.setattr(cursor.shutil, "which", fake_which)
    monkeypatch.setenv("PATH", f"{bundled_dir}:{real_dir}")
    assert cursor.which_user_cursor_cli() == real


def test_resolve_honors_explicit_bundled_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Explicit agentPath is user-configured — accepted even under Application Support."""
    bundled_dir = tmp_path / "Application Support" / "Cursor" / "agent-cli"
    bundled_dir.mkdir(parents=True)
    binary = bundled_dir / "cursor-agent"
    binary.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
    binary.chmod(0o755)
    monkeypatch.setattr(
        cursor.shutil, "which", lambda _name, path=None: None
    )
    found = cursor.resolve_binary_for(
        {"settings": {"agentPath": str(binary)}}
    )
    assert found == str(binary)


def test_resolve_skips_bundled_on_path(monkeypatch: pytest.MonkeyPatch) -> None:
    bundled = (
        "/tmp/Application Support/Cursor/User/globalStorage/"
        "anysphere.cursor-agent-worker/agent-cli/.local/bin/cursor-agent"
    )

    def fake_which(name: str, path: str | None = None) -> str | None:
        del path
        if name in ("cursor-agent", "agent"):
            return bundled
        return None

    monkeypatch.setattr(cursor.shutil, "which", fake_which)
    monkeypatch.setenv("PATH", "/bundled/bin")
    assert cursor.resolve_binary_for({}) is None
    assert cursor.resolve_binary_for({"settings": {"agentPath": "cursor-agent"}}) is None


def test_resolve_bare_agent_path_walks_past_bundled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bundled = (
        "/Users/steven/Library/Application Support/Cursor/User/globalStorage/"
        "anysphere.cursor-agent-worker/agent-cli/.local/bin/cursor-agent"
    )
    real = "/Users/steven/.local/bin/cursor-agent"
    bundled_dir = str(Path(bundled).parent)
    real_dir = str(Path(real).parent)

    def fake_which(name: str, path: str | None = None) -> str | None:
        if name != "cursor-agent" or not path:
            return None
        if path == bundled_dir:
            return bundled
        if path == real_dir:
            return real
        return None

    monkeypatch.setattr(cursor.shutil, "which", fake_which)
    monkeypatch.setenv("PATH", f"{bundled_dir}:{real_dir}")
    assert (
        cursor.resolve_binary_for({"settings": {"agentPath": "cursor-agent"}})
        == real
    )


def test_vendor_detect_ignores_config_without_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cursor_home = tmp_path / ".cursor"
    cursor_home.mkdir()
    (cursor_home / "cli-config.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(vendor_detect, "home", lambda *parts: tmp_path.joinpath(*parts))
    monkeypatch.setattr(cursor, "which_user_cursor_cli", lambda: None)
    hits = vendor_detect.detect_vendor_configs()
    assert all(h.get("provider") != "cursor" for h in hits)


def test_vendor_detect_requires_user_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(vendor_detect, "home", lambda *parts: tmp_path.joinpath(*parts))
    real = str(tmp_path / "cursor-agent")
    monkeypatch.setattr(cursor, "which_user_cursor_cli", lambda: real)
    hits = vendor_detect.detect_vendor_configs()
    cursor_hits = [h for h in hits if h.get("provider") == "cursor"]
    assert len(cursor_hits) == 1
    assert cursor_hits[0]["paths"] == [real]
