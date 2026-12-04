"""Harness agent-mode catalogs + CLI flag helpers.

Mode option lists and CLI metadata come from ``shared/harness-registry.json``
via the harness registry. Normalize / display / sync logic lives on each
``Harness`` implementation.
"""

from __future__ import annotations

from typing import Any

from .adapters.registry import all_harnesses, get_harness


def _mode_maps() -> tuple[
    dict[str, list[dict[str, str]]],
    dict[str, dict[str, Any]],
]:
    modes: dict[str, list[dict[str, str]]] = {}
    cli: dict[str, dict[str, Any]] = {}
    for harness in all_harnesses():
        modes[harness.id] = [dict(m) for m in harness.modes]
        cli[harness.id] = harness.mode_cli.as_dict()
    return modes, cli


class _LazyModeMap(dict):
    _kind: str = "modes"
    _ready = False

    def _ensure(self) -> None:
        if self._ready:
            return
        modes, cli = _mode_maps()
        self.update(modes if self._kind == "modes" else cli)
        self._ready = True

    def __getitem__(self, key: str):  # type: ignore[override]
        self._ensure()
        return super().__getitem__(key)

    def __contains__(self, key: object) -> bool:
        self._ensure()
        return super().__contains__(key)

    def get(self, key: str, default: Any = None):  # type: ignore[override]
        self._ensure()
        return super().get(key, default)

    def keys(self):  # type: ignore[override]
        self._ensure()
        return super().keys()

    def items(self):  # type: ignore[override]
        self._ensure()
        return super().items()

    def values(self):  # type: ignore[override]
        self._ensure()
        return super().values()

    def __iter__(self):
        self._ensure()
        return super().__iter__()

    def __len__(self) -> int:
        self._ensure()
        return super().__len__()


class _LazyModes(_LazyModeMap):
    _kind = "modes"


class _LazyModeCli(_LazyModeMap):
    _kind = "cli"


HARNESS_MODES: dict[str, list[dict[str, str]]] = _LazyModes()
HARNESS_MODE_CLI: dict[str, dict[str, Any]] = _LazyModeCli()


def modes_for_provider(provider: str) -> list[dict[str, str]]:
    harness = get_harness(provider)
    if harness is None:
        return []
    return [dict(m) for m in harness.modes]


def display_mode_id(provider: str, mode: str | None) -> str:
    """UI selection id for a stored / unset mode."""
    harness = get_harness(provider)
    if harness is None:
        return (mode or "").strip() or "default"
    return harness.display_mode_id(mode)


def normalize_mode_for_storage(provider: str, mode: str | None) -> str | None:
    """Return a persisted mode id, or None when the harness default should apply."""
    harness = get_harness(provider)
    if harness is None:
        return None
    return harness.normalize_mode_for_storage(mode)


def resolve_mode(config: dict[str, Any] | None = None) -> str | None:
    """Resolve mode from top-level ``mode``, then legacy settings keys."""
    cfg = config or {}
    provider = str(cfg.get("provider") or "")
    harness = get_harness(provider)
    raw = cfg.get("mode")
    if raw is None or str(raw).strip() == "":
        settings = cfg.get("settings") or {}
        if provider == "claude-code":
            raw = settings.get("permissionMode")
        else:
            raw = settings.get("mode")
    if harness is None:
        return None if raw is None else str(raw).strip() or None
    return harness.normalize_mode_for_storage(
        None if raw is None else str(raw)
    )


def sync_mode_settings(config: dict[str, Any]) -> dict[str, Any]:
    """Keep top-level ``mode`` and settings.mode / permissionMode aligned.

    When top-level mode is unset, promote a legacy settings value (e.g.
    Antigravity ``settings.mode = auto``) so existing profiles keep working.
    """
    provider = str(config.get("provider") or "")
    harness = get_harness(provider)
    if harness is None:
        return dict(config)
    return harness.sync_mode_settings(config)
