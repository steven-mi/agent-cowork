from __future__ import annotations

import os
from pathlib import Path


def data_root() -> Path:
    override = os.environ.get("UAD_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".agent-cowork"


def state_path() -> Path:
    return data_root() / "state.json"


def secrets_dir() -> Path:
    return data_root() / "secrets"


def sessions_dir() -> Path:
    """Per-chat message history (JSON files), durable across restarts."""
    return data_root() / "sessions"


def usage_dir() -> Path:
    """Host-aggregated usage day buckets and related analytics files."""
    return data_root() / "usage"


def model_cache_dir() -> Path:
    """Per-harness model catalog cache (daily TTL)."""
    return data_root() / "model-cache"


def home(*parts: str) -> Path:
    return Path.home().joinpath(*parts)
