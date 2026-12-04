"""Disk cache for per-harness model catalogs (≈24h TTL).

Chat and Settings both read through this layer so a manual refresh updates
the shared store used by the next picker fetch.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .model_discovery import discover_all_models, discover_models
from .models import HARNESS_MODELS
from .paths import model_cache_dir

# Soft daily TTL — refresh button bypasses regardless.
MODEL_CACHE_TTL_SECONDS = 24 * 60 * 60

_SAFE_PROVIDER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat().replace("+00:00", "Z")


def _parse_iso(value: str | None) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def cache_path_for(provider: str) -> Path:
    if not _SAFE_PROVIDER.match(provider):
        raise ValueError(f"unsafe provider id: {provider!r}")
    return model_cache_dir() / f"{provider}.json"


def _envelope(
    result: dict[str, Any],
    *,
    cached: bool,
    fetched_at: str | None,
) -> dict[str, Any]:
    out = dict(result)
    out["cached"] = cached
    out["fetchedAt"] = fetched_at
    out["cacheTtlSeconds"] = MODEL_CACHE_TTL_SECONDS
    return out


def read_cache(provider: str) -> dict[str, Any] | None:
    """Return a fresh cache envelope, or None if missing / stale / corrupt."""
    try:
        path = cache_path_for(provider)
    except ValueError:
        return None
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    fetched_at = _parse_iso(str(data.get("fetchedAt") or ""))
    if fetched_at is None:
        return None
    age = (_now() - fetched_at).total_seconds()
    if age < 0 or age > MODEL_CACHE_TTL_SECONDS:
        return None
    options = data.get("options")
    if not isinstance(options, list) or not options:
        return None
    return _envelope(
        {
            "provider": provider,
            "options": options,
            "source": data.get("source"),
            "query": data.get("query"),
            "live": bool(data.get("live")),
            "error": data.get("error"),
        },
        cached=True,
        fetched_at=fetched_at.isoformat().replace("+00:00", "Z"),
    )


def write_cache(provider: str, result: dict[str, Any]) -> str:
    """Persist a discovery result and return the fetchedAt timestamp."""
    path = cache_path_for(provider)
    path.parent.mkdir(parents=True, exist_ok=True)
    fetched_at = _now_iso()
    payload = {
        "provider": provider,
        "fetchedAt": fetched_at,
        "options": list(result.get("options") or []),
        "source": result.get("source"),
        "query": result.get("query"),
        "live": bool(result.get("live")),
        "error": result.get("error"),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return fetched_at


def get_harness_models(
    provider: str,
    config: dict[str, Any] | None = None,
    *,
    refresh: bool = False,
) -> dict[str, Any]:
    """Return model options from cache, or discover + store when needed."""
    if not refresh:
        cached = read_cache(provider)
        if cached is not None:
            return cached

    result = discover_models(provider, config)
    try:
        fetched_at = write_cache(provider, result)
    except (OSError, ValueError):
        fetched_at = _now_iso()
    return _envelope(result, cached=False, fetched_at=fetched_at)


def get_all_harness_models(
    configs_by_provider: dict[str, dict[str, Any]] | None = None,
    *,
    refresh: bool = False,
) -> dict[str, Any]:
    """Cached catalogs for every known harness (or force-refresh all)."""
    configs_by_provider = configs_by_provider or {}
    if refresh:
        discovered = discover_all_models(configs_by_provider)
        meta: dict[str, dict[str, Any]] = {}
        models: dict[str, list[dict[str, str]]] = {}
        for provider, options in discovered["models"].items():
            result = {
                "provider": provider,
                "options": options,
                **(discovered["discovery"].get(provider) or {}),
            }
            try:
                fetched_at = write_cache(provider, result)
            except (OSError, ValueError):
                fetched_at = _now_iso()
            models[provider] = list(options)
            entry = dict(discovered["discovery"].get(provider) or {})
            entry["cached"] = False
            entry["fetchedAt"] = fetched_at
            meta[provider] = entry
        return {"models": models, "discovery": meta}

    models = {}
    meta = {}
    # Prefer per-provider cache so one harness's TTL doesn't force others.
    for provider in HARNESS_MODELS:
        result = get_harness_models(
            provider,
            configs_by_provider.get(provider),
            refresh=False,
        )
        models[provider] = list(result.get("options") or [])
        meta[provider] = {
            "source": result.get("source"),
            "query": result.get("query"),
            "live": bool(result.get("live")),
            "error": result.get("error"),
            "cached": bool(result.get("cached")),
            "fetchedAt": result.get("fetchedAt"),
        }
    return {"models": models, "discovery": meta}
