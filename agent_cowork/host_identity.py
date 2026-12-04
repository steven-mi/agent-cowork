from __future__ import annotations

import base64
import getpass
import os
import platform
import socket
from pathlib import Path
from typing import Any


def _initials(display: str, username: str) -> str:
    parts = [p for p in display.replace(".", " ").replace("_", " ").split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    if parts:
        token = parts[0]
        return token[:2].upper() if len(token) >= 2 else token[0].upper()
    return (username[:2] or "?").upper()


def _display_name(username: str) -> str:
    try:
        import pwd

        record = pwd.getpwnam(username)
        gecos = (record.pw_gecos or "").split(",")[0].strip()
        if gecos:
            return gecos
    except (ImportError, KeyError, OSError):
        pass
    env_name = (os.environ.get("USER_FULL_NAME") or "").strip()
    if env_name:
        return env_name
    return username


def _avatar_candidates(username: str) -> list[Path]:
    home = Path.home()
    return [
        home / ".face",
        home / ".face.icon",
        Path(f"/var/lib/AccountsService/icons/{username}"),
        home / ".local/share/icons/avatar.png",
        home / ".config/face.png",
    ]


def _load_avatar_data_url(username: str) -> str | None:
    for path in _avatar_candidates(username):
        try:
            if not path.is_file():
                continue
            data = path.read_bytes()
            if not data or len(data) > 512_000:
                continue
            suffix = path.suffix.lower()
            mime = {
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".webp": "image/webp",
                ".gif": "image/gif",
            }.get(suffix, "image/png")
            # ~/.face often has no extension
            if suffix == "" or suffix == ".icon":
                if data[:8].startswith(b"\x89PNG"):
                    mime = "image/png"
                elif data[:2] == b"\xff\xd8":
                    mime = "image/jpeg"
            b64 = base64.b64encode(data).decode("ascii")
            return f"data:{mime};base64,{b64}"
        except OSError:
            continue
    return None


def host_identity() -> dict[str, Any]:
    username = getpass.getuser() or os.environ.get("USER") or os.environ.get("USERNAME") or "user"
    hostname = socket.gethostname() or "localhost"
    display = _display_name(username)
    return {
        "username": username,
        "hostname": hostname,
        "displayName": display,
        "initials": _initials(display, username),
        "os": platform.system(),
        "avatarDataUrl": _load_avatar_data_url(username),
    }
