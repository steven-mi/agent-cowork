"""Central harness registry — one place to register adapters + shared metadata.

Static identity / capability / mode metadata lives in
``shared/harness-registry.json`` (kept in sync with the TypeScript UI).
Behavioral implementations are ``Harness`` subclasses registered here.
"""

from __future__ import annotations

import json
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any

from .protocol import (
    Harness,
    HarnessCapabilities,
    ModelCliMeta,
    ModeCliMeta,
)

def registry_json_path() -> Path:
    """Resolve harness metadata JSON (repo ``shared/`` in dev, packaged copy in wheels)."""
    adapters_dir = Path(__file__).resolve().parent
    shared = adapters_dir.parents[1] / "shared" / "harness-registry.json"
    packaged = adapters_dir / "harness-registry.json"
    if shared.is_file():
        return shared
    if packaged.is_file():
        return packaged
    raise FileNotFoundError(
        "harness-registry.json not found in shared/ or agent_cowork/adapters/"
    )


@lru_cache(maxsize=1)
def load_registry_meta() -> dict[str, Any]:
    path = registry_json_path()
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or "harnesses" not in raw or "order" not in raw:
        raise RuntimeError(f"invalid harness registry at {path}")
    return raw


_HARNESSES: dict[str, Harness] = {}
_BOOTED = False


def _apply_meta(harness: Harness, meta: dict[str, Any], *, core: bool) -> None:
    harness.label = str(meta.get("label") or harness.id)
    harness.cli_names = tuple(str(x) for x in (meta.get("cliNames") or ()))
    harness.core = core
    harness.supports_stream_json = bool(meta.get("supportsStreamJson", True))
    harness.capabilities = HarnessCapabilities.from_dict(
        meta.get("capabilities") if isinstance(meta.get("capabilities"), dict) else {}
    )
    harness.setup_instructions = tuple(
        str(x) for x in (meta.get("setupInstructions") or ())
    )
    harness.model_cli = ModelCliMeta.from_dict(
        meta.get("modelCli") if isinstance(meta.get("modelCli"), dict) else {}
    )
    harness.mode_cli = ModeCliMeta.from_dict(
        meta.get("modeCli") if isinstance(meta.get("modeCli"), dict) else {}
    )
    modes_raw = meta.get("modes") or []
    harness.modes = tuple(
        {"id": str(m["id"]), "label": str(m["label"])}
        for m in modes_raw
        if isinstance(m, dict) and m.get("id") is not None
    )
    defaults = meta.get("defaultSettings")
    if isinstance(defaults, dict):
        harness._default_settings = deepcopy(defaults)  # type: ignore[attr-defined]


def register(harness: Harness) -> Harness:
    """Register a harness implementation (idempotent by id)."""
    if not getattr(harness, "id", None):
        raise ValueError("harness.id is required")
    meta_root = load_registry_meta()
    harnesses = meta_root.get("harnesses") or {}
    meta = harnesses.get(harness.id)
    if not isinstance(meta, dict):
        raise KeyError(
            f"harness {harness.id!r} missing from shared/harness-registry.json"
        )
    core_ids = {str(x) for x in (meta_root.get("core") or [])}
    _apply_meta(harness, meta, core=harness.id in core_ids)
    _HARNESSES[harness.id] = harness
    return harness


def _ensure_booted() -> None:
    global _BOOTED
    if _BOOTED:
        return
    _BOOTED = True  # set first to break re-entrant boot during adapter imports
    # Import submodule files directly (not package __init__) to avoid cycles.
    from .antigravity import AntigravityHarness
    from .claude_code import ClaudeCodeHarness
    from .codex import CodexHarness
    from .cursor import CursorHarness

    register(ClaudeCodeHarness())
    register(CodexHarness())
    register(CursorHarness())
    register(AntigravityHarness())


def get_harness(provider: str) -> Harness | None:
    _ensure_booted()
    return _HARNESSES.get(provider)


def require_harness(provider: str) -> Harness:
    harness = get_harness(provider)
    if harness is None:
        raise KeyError(f"unknown harness: {provider}")
    return harness


def all_harnesses() -> list[Harness]:
    _ensure_booted()
    order = [str(x) for x in (load_registry_meta().get("order") or [])]
    out: list[Harness] = []
    seen: set[str] = set()
    for provider in order:
        h = _HARNESSES.get(provider)
        if h is not None:
            out.append(h)
            seen.add(provider)
    for provider, h in _HARNESSES.items():
        if provider not in seen:
            out.append(h)
    return out


def registered_ids() -> tuple[str, ...]:
    return tuple(h.id for h in all_harnesses())


def core_ids() -> tuple[str, ...]:
    _ensure_booted()
    return tuple(str(x) for x in (load_registry_meta().get("core") or []))


def provider_labels() -> dict[str, str]:
    return {h.id: h.label for h in all_harnesses()}


def provider_cli_names() -> dict[str, tuple[str, ...]]:
    return {h.id: h.cli_names for h in all_harnesses()}


def setup_instructions() -> dict[str, list[str]]:
    return {h.id: list(h.setup_instructions) for h in all_harnesses()}


def default_settings_for(provider: str) -> dict[str, Any]:
    harness = get_harness(provider)
    if harness is None:
        return {}
    return harness.default_settings()


def reset_registry_for_tests() -> None:
    """Clear registration state (unit tests only)."""
    global _BOOTED
    _HARNESSES.clear()
    _BOOTED = False
    clear = getattr(load_registry_meta, "cache_clear", None)
    if callable(clear):
        clear()
