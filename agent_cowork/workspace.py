"""Active project folder helpers (path normalize, persist, native browse)."""

from __future__ import annotations

import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any


def normalize_workspace_path(raw: str | None) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    path = Path(text).expanduser()
    try:
        path = path.resolve()
    except OSError:
        path = path.absolute()
    return str(path)


def validate_workspace_dir(raw: str | None) -> Path:
    normalized = normalize_workspace_path(raw)
    if not normalized:
        raise ValueError("Path is required")
    path = Path(normalized)
    if not path.exists():
        raise ValueError(f"Path does not exist: {path}")
    if not path.is_dir():
        raise ValueError(f"Not a directory: {path}")
    return path


def get_active_workspace(state: dict[str, Any]) -> str | None:
    meta = state.get("meta") or {}
    return normalize_workspace_path(meta.get("activeWorkspacePath"))


def set_active_workspace(state: dict[str, Any], raw: str | None) -> str | None:
    """Set or clear activeWorkspacePath on state['meta']. Returns normalized path or None."""
    meta = dict(state.get("meta") or {})
    if raw is None or not str(raw).strip():
        meta.pop("activeWorkspacePath", None)
        state["meta"] = meta
        return None
    path = validate_workspace_dir(raw)
    meta["activeWorkspacePath"] = str(path)
    state["meta"] = meta
    return str(path)


def pick_directory(start: str | None = None) -> str | None:
    """Open a native folder dialog when possible. Returns absolute path or None if cancelled."""
    initial = normalize_workspace_path(start) or str(Path.home())
    system = platform.system()
    if system == "Darwin":
        return _pick_macos(initial)
    if system == "Windows":
        return _pick_windows(initial)
    return _pick_linux(initial)


def _pick_macos(initial: str) -> str | None:
    # AppleScript; empty string means cancel.
    script = (
        f'set theFolder to choose folder with prompt "Select project folder" '
        f'default location POSIX file "{_osa_escape(initial)}"\n'
        f"POSIX path of theFolder"
    )
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    path = (result.stdout or "").strip().rstrip("/")
    return normalize_workspace_path(path) if path else None


def _osa_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _pick_windows(initial: str) -> str | None:
    ps = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        "$d = New-Object System.Windows.Forms.FolderBrowserDialog; "
        f"$d.SelectedPath = '{initial.replace(chr(39), chr(39)+chr(39))}'; "
        "$d.Description = 'Select project folder'; "
        "if ($d.ShowDialog() -eq 'OK') { Write-Output $d.SelectedPath }"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps],
            capture_output=True,
            text=True,
            check=False,
            timeout=300,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    path = (result.stdout or "").strip()
    return normalize_workspace_path(path) if path else None


def _pick_linux(initial: str) -> str | None:
    if shutil.which("zenity"):
        try:
            result = subprocess.run(
                [
                    "zenity",
                    "--file-selection",
                    "--directory",
                    f"--filename={initial}/",
                    "--title=Select project folder",
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=300,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode != 0:
            return None
        path = (result.stdout or "").strip()
        return normalize_workspace_path(path) if path else None

    if shutil.which("kdialog"):
        try:
            result = subprocess.run(
                [
                    "kdialog",
                    "--getexistingdirectory",
                    initial,
                    "--title",
                    "Select project folder",
                ],
                capture_output=True,
                text=True,
                check=False,
                timeout=300,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode != 0:
            return None
        path = (result.stdout or "").strip()
        return normalize_workspace_path(path) if path else None

    return None
