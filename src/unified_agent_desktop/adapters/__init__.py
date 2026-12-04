"""Harness adapters — spawn documented vendor CLIs from the local uad process."""

from .antigravity import (
    adapter_status as antigravity_status,
    build_command as build_antigravity_command,
    resolve_binary as resolve_antigravity_binary,
    run_oneshot as run_antigravity_oneshot,
)
from .base import AdapterStatus, PROVIDER_ADAPTERS, get_adapter_status

__all__ = [
    "AdapterStatus",
    "PROVIDER_ADAPTERS",
    "antigravity_status",
    "build_antigravity_command",
    "get_adapter_status",
    "resolve_antigravity_binary",
    "run_antigravity_oneshot",
]
