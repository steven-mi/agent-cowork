"""Harness adapters — spawn documented vendor CLIs from the local uad process.

New harnesses: implement ``protocol.Harness``, add metadata to
``shared/harness-registry.json``, and ``register()`` in ``registry.py``.
See ``docs/DEVELOPMENT.md`` → “Adding a harness”.
"""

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
from .cursor import auth_status as cursor_auth_status
from .cursor import run_login as cursor_run_login
from .protocol import (
    Harness,
    HarnessCapabilities,
    ModelCliMeta,
    ModeCliMeta,
)
from .registry import (
    all_harnesses,
    get_harness,
    register,
    registered_ids,
    require_harness,
)

__all__ = [
    "AdapterStatus",
    "Harness",
    "HarnessCapabilities",
    "ModelCliMeta",
    "ModeCliMeta",
    "PROVIDER_ADAPTERS",
    "PROVIDER_RUNNERS",
    "all_harnesses",
    "antigravity_status",
    "build_antigravity_command",
    "cursor_auth_status",
    "cursor_run_login",
    "get_adapter_status",
    "get_harness",
    "register",
    "registered_ids",
    "require_harness",
    "resolve_antigravity_binary",
    "run_adapter",
    "run_antigravity_oneshot",
    "stream_adapter",
]
