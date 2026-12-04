from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import base64

from .paths import secrets_dir


def _fernet() -> Fernet:
    secret = os.environ.get("UAD_SECRET_KEY", "").strip() or f"uad-local-{os.environ.get('USER', 'user')}-v1"
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"agent-cowork-salt",
        iterations=120_000,
    )
    key = base64.urlsafe_b64encode(kdf.derive(secret.encode("utf-8")))
    return Fernet(key)


def write_secret(secret_id: str, value: str) -> None:
    root = secrets_dir()
    root.mkdir(parents=True, exist_ok=True)
    token = _fernet().encrypt(value.encode("utf-8"))
    (root / f"{secret_id}.bin").write_bytes(token)


def read_secret(secret_id: str) -> str | None:
    path = secrets_dir() / f"{secret_id}.bin"
    if not path.is_file():
        return None
    try:
        return _fernet().decrypt(path.read_bytes()).decode("utf-8")
    except (InvalidToken, OSError):
        return None


def delete_secret(secret_id: str) -> None:
    path = secrets_dir() / f"{secret_id}.bin"
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def has_secret(secret_id: str) -> bool:
    return read_secret(secret_id) is not None
