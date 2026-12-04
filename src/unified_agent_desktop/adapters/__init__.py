"""Harness adapters — spawn documented vendor CLIs from the local uad process."""

from .antigravity import (
    adapter_status as antigravity_status,
    build_command as build_antigravity_command,
    resolve_binary as resolve_antigravity_binary,
    run_oneshot as run_antigravity_oneshot,
)
from .base import (
    AdapterStatus,
    PROVIDER_ADAPTERS,
    PROVIDER_RUNNERS,
    get_adapter_status,
    run_adapter,
    stream_adapter,
)

__all__ = [
    "AdapterStatus",
    "PROVIDER_ADAPTERS",
    "PROVIDER_RUNNERS",
    "antigravity_status",
    "build_antigravity_command",
    "get_adapter_status",
    "resolve_antigravity_binary",
    "run_adapter",
    "run_antigravity_oneshot",
    "stream_adapter",
]
