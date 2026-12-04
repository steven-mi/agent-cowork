"""Usage analytics: day buckets + overview/detail façades.

Phase A/B: stub envelope % with honest source chips, plus session-stream token
aggregates when adapters emit usage. Official Admin clients are Phase C.
"""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from .paths import usage_dir
from .sessions import list_sessions, load_session
from .store import (
    ALL_PROVIDERS,
    PROVIDER_LABELS,
    _stable_stub_percent,
    load_state,
    secret_present,
    usage_stub,
)

UsageWindow = Literal["cycle", "7d", "30d"]

VENDOR_USAGE_URLS: dict[str, str] = {
    "claude-code": "https://claude.ai/settings/usage",
    "codex": "https://chatgpt.com/",
    "cursor": "https://cursor.com/dashboard?tab=usage",
    "antigravity": "https://antigravity.google/docs/cli/commands/usage/",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _host_today() -> date:
    return date.today()


def _day_buckets_path() -> Path:
    return usage_dir() / "day-buckets.json"


def _empty_buckets() -> dict[str, Any]:
    return {"updatedAt": _now(), "days": {}}


def load_day_buckets() -> dict[str, Any]:
    path = _day_buckets_path()
    if not path.is_file():
        return _empty_buckets()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return _empty_buckets()
    if not isinstance(data, dict):
        return _empty_buckets()
    days = data.get("days")
    if not isinstance(days, dict):
        days = {}
    return {"updatedAt": data.get("updatedAt") or _now(), "days": days}


def save_day_buckets(data: dict[str, Any]) -> None:
    root = usage_dir()
    root.mkdir(parents=True, exist_ok=True)
    payload = {
        "updatedAt": _now(),
        "days": dict(data.get("days") or {}),
    }
    _day_buckets_path().write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n >= 0 else None


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def normalize_usage_fields(raw: dict[str, Any] | None) -> dict[str, Any]:
    """Pick tokens/spend from a harness usage object (best-effort)."""
    if not isinstance(raw, dict):
        return {}
    nested = raw.get("usage") if isinstance(raw.get("usage"), dict) else raw
    tokens_in = (
        _as_int(nested.get("tokensIn"))
        or _as_int(nested.get("input_tokens"))
        or _as_int(nested.get("inputTokens"))
        or _as_int(nested.get("prompt_tokens"))
    )
    tokens_out = (
        _as_int(nested.get("tokensOut"))
        or _as_int(nested.get("output_tokens"))
        or _as_int(nested.get("outputTokens"))
        or _as_int(nested.get("completion_tokens"))
    )
    cache_read = (
        _as_int(nested.get("cache_read_input_tokens"))
        or _as_int(nested.get("cacheReadInputTokens"))
        or _as_int(nested.get("cache_read_tokens"))
    )
    cache_create = (
        _as_int(nested.get("cache_creation_input_tokens"))
        or _as_int(nested.get("cacheCreationInputTokens"))
    )
    # Claude reports cache tokens separately from input_tokens.
    cache_extra = (cache_read or 0) + (cache_create or 0)
    if tokens_in is not None:
        tokens_in = tokens_in + cache_extra
    elif cache_extra:
        tokens_in = cache_extra
    spent = (
        _as_float(nested.get("spent"))
        or _as_float(nested.get("total_cost_usd"))
        or _as_float(nested.get("totalCostUsd"))
        or _as_float(nested.get("cost_usd"))
    )
    currency = nested.get("currency")
    if spent is not None and not currency:
        currency = "USD"
    out: dict[str, Any] = {}
    if tokens_in is not None:
        out["tokensIn"] = tokens_in
    if tokens_out is not None:
        out["tokensOut"] = tokens_out
    if spent is not None:
        out["spent"] = round(spent, 6)
    if isinstance(currency, str) and currency.strip():
        out["currency"] = currency.strip()
    return out


def record_turn_usage(
    *,
    provider: str,
    tokens_in: int | None = None,
    tokens_out: int | None = None,
    spent: float | None = None,
    currency: str | None = None,
    day: str | None = None,
) -> dict[str, Any]:
    """Accumulate one turn into the host-local day bucket file."""
    if not provider or provider not in ALL_PROVIDERS:
        return load_day_buckets()
    if tokens_in is None and tokens_out is None and spent is None:
        return load_day_buckets()

    day_key = day or _host_today().isoformat()
    data = load_day_buckets()
    days = dict(data.get("days") or {})
    bucket = deepcopy(days.get(day_key) or {"date": day_key, "byProvider": {}})
    by_provider = dict(bucket.get("byProvider") or {})
    entry = dict(by_provider.get(provider) or {})

    if tokens_in is not None:
        entry["tokensIn"] = int(entry.get("tokensIn") or 0) + int(tokens_in)
        bucket["tokensIn"] = int(bucket.get("tokensIn") or 0) + int(tokens_in)
    if tokens_out is not None:
        entry["tokensOut"] = int(entry.get("tokensOut") or 0) + int(tokens_out)
        bucket["tokensOut"] = int(bucket.get("tokensOut") or 0) + int(tokens_out)
    if spent is not None:
        entry["spent"] = round(float(entry.get("spent") or 0) + float(spent), 6)
        bucket["spent"] = round(float(bucket.get("spent") or 0) + float(spent), 6)
        cur = currency or entry.get("currency") or bucket.get("currency") or "USD"
        entry["currency"] = cur
        bucket["currency"] = cur

    by_provider[provider] = entry
    bucket["byProvider"] = by_provider
    bucket["date"] = day_key
    days[day_key] = bucket
    data["days"] = days
    save_day_buckets(data)
    return data


def _window_dates(window: UsageWindow) -> list[str]:
    today = _host_today()
    if window == "30d":
        days = 30
    elif window == "7d":
        days = 7
    else:
        # "This cycle" — until Admin APIs land, treat as last 30 host days.
        days = 30
    return [(today - timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]


def _series_for_window(
    window: UsageWindow, *, provider: str | None = None
) -> list[dict[str, Any]]:
    stored = load_day_buckets().get("days") or {}
    series: list[dict[str, Any]] = []
    for day_key in _window_dates(window):
        raw = stored.get(day_key) if isinstance(stored, dict) else None
        if not isinstance(raw, dict):
            series.append({"date": day_key})
            continue
        if provider:
            by_p = raw.get("byProvider") if isinstance(raw.get("byProvider"), dict) else {}
            entry = by_p.get(provider) if isinstance(by_p, dict) else None
            if not isinstance(entry, dict):
                series.append({"date": day_key})
                continue
            point: dict[str, Any] = {"date": day_key}
            if entry.get("tokensIn") is not None:
                point["tokensIn"] = entry["tokensIn"]
            if entry.get("tokensOut") is not None:
                point["tokensOut"] = entry["tokensOut"]
            if entry.get("spent") is not None:
                point["spent"] = entry["spent"]
            if entry.get("currency"):
                point["currency"] = entry["currency"]
            series.append(point)
            continue
        point = {"date": day_key}
        if raw.get("tokensIn") is not None:
            point["tokensIn"] = raw["tokensIn"]
        if raw.get("tokensOut") is not None:
            point["tokensOut"] = raw["tokensOut"]
        if raw.get("spent") is not None:
            point["spent"] = raw["spent"]
        if raw.get("currency"):
            point["currency"] = raw["currency"]
        if isinstance(raw.get("byProvider"), dict):
            point["byProvider"] = raw["byProvider"]
        series.append(point)
    return series


def _active_configs() -> list[dict[str, Any]]:
    state = load_state()
    configs = state.get("configurations") or []
    active: list[dict[str, Any]] = []
    seen: set[str] = set()
    for provider in ALL_PROVIDERS:
        for cfg in configs:
            if not isinstance(cfg, dict):
                continue
            if cfg.get("provider") != provider:
                continue
            if cfg.get("enabled", True) is False:
                continue
            if provider in seen:
                continue
            seen.add(provider)
            active.append(cfg)
            break
    return active


def _accumulate_message_usage(
    messages: list[Any], *, provider: str | None = None
) -> dict[str, Any]:
    """Sum token/spend fields from session messages, optionally filtered by provider."""
    tokens_in = 0
    tokens_out = 0
    spent = 0.0
    currency = "USD"
    found = False
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        if provider is not None and msg.get("provider") != provider:
            continue
        ti = _as_int(msg.get("tokensIn"))
        to = _as_int(msg.get("tokensOut"))
        sp = _as_float(msg.get("spent"))
        if ti is None and to is None and sp is None:
            continue
        found = True
        tokens_in += ti or 0
        tokens_out += to or 0
        if sp is not None:
            spent += sp
            if isinstance(msg.get("currency"), str) and msg.get("currency"):
                currency = str(msg["currency"])
    if not found:
        return {}
    out: dict[str, Any] = {
        "tokensIn": tokens_in,
        "tokensOut": tokens_out,
    }
    if spent:
        out["spent"] = round(spent, 6)
        out["currency"] = currency
    return out


def _session_totals_for_config(configuration_id: str) -> dict[str, Any]:
    session = load_session(configuration_id)
    if not session:
        return {}
    return _accumulate_message_usage(list(session.get("messages") or []))


def providers_used_in_session(session: dict[str, Any] | None) -> list[str]:
    """Unique harnesses that touched this chat, in first-seen order."""
    if not session:
        return []
    order: list[str] = []
    seen: set[str] = set()

    def _add(raw: Any) -> None:
        provider = str(raw or "").strip()
        if not provider or provider not in ALL_PROVIDERS or provider in seen:
            return
        seen.add(provider)
        order.append(provider)

    for msg in session.get("messages") or []:
        if isinstance(msg, dict):
            _add(msg.get("provider"))
    for switch in session.get("harnessSwitches") or []:
        if not isinstance(switch, dict):
            continue
        _add(switch.get("fromProvider"))
        _add(switch.get("toProvider"))
    _add(session.get("provider"))
    return order


def _harness_row_for_session(
    *,
    configuration_id: str,
    provider: str,
    messages: list[Any],
    home_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One harness's share of this session — stream tokens when present, else stub."""
    label = PROVIDER_LABELS.get(provider, provider)
    totals = _accumulate_message_usage(messages, provider=provider)
    session_pct = _stable_stub_percent(
        f"session:{configuration_id}:{provider}", 1, 18
    )
    session_spent_stub = round(session_pct * 0.42, 2)
    row: dict[str, Any] = {
        "provider": provider,
        "label": label,
        "currency": "USD",
        "source": "stub",
        "confidence": "low",
    }
    if totals:
        row["tokensIn"] = totals.get("tokensIn", 0)
        row["tokensOut"] = totals.get("tokensOut", 0)
        if totals.get("spent") is not None:
            row["sessionSpent"] = totals["spent"]
            row["currency"] = totals.get("currency") or "USD"
        # Prefer honesty from the chat's home snapshot when this is that harness.
        if home_snapshot and home_snapshot.get("source") == "deep_link_only":
            row["source"] = "deep_link_only"
            row["confidence"] = "low"
        else:
            row["source"] = "session_stream"
            row["confidence"] = "high"
        # Keep a quiet envelope hint alongside real tokens.
        row["sessionPercent"] = session_pct
    else:
        row["sessionPercent"] = session_pct
        row["sessionSpent"] = session_spent_stub
        if home_snapshot and home_snapshot.get("source") == "deep_link_only":
            row["source"] = "deep_link_only"
    return row


def session_usage_snapshot(configuration_id: str) -> dict[str, Any]:
    """Chat-header usage: session totals + optional per-harness breakdown.

    Reuses analytics token aggregation. When the thread used more than one
    harness, ``byHarness`` lists each harness's share for the header strip.
    """
    state = load_state()
    config = next(
        (
            c
            for c in (state.get("configurations") or [])
            if isinstance(c, dict) and c.get("id") == configuration_id
        ),
        None,
    )
    if not config:
        return usage_stub(configuration_id)

    snap = _snapshot_for_config(config)
    session = load_session(configuration_id)
    providers = providers_used_in_session(session)
    home = str(config.get("provider") or "")
    if home and home in ALL_PROVIDERS and home not in providers:
        providers = [home, *providers]
    if not providers and home:
        providers = [home]

    messages = list((session or {}).get("messages") or [])
    rows = [
        _harness_row_for_session(
            configuration_id=configuration_id,
            provider=provider,
            messages=messages,
            home_snapshot=snap if provider == home else None,
        )
        for provider in providers
    ]
    if len(rows) > 1:
        snap["byHarness"] = rows
        # Multi-harness: surface combined stream tokens at the top level when known.
        combined = _accumulate_message_usage(messages)
        if combined:
            snap["tokensIn"] = combined.get("tokensIn", snap.get("tokensIn"))
            snap["tokensOut"] = combined.get("tokensOut", snap.get("tokensOut"))
            if combined.get("spent") is not None:
                snap["sessionSpent"] = combined["spent"]
                snap["currency"] = (
                    combined.get("currency") or snap.get("currency") or "USD"
                )
            if snap.get("source") != "deep_link_only":
                snap["source"] = "session_stream"
                snap["confidence"] = "high"
            snap["message"] = (
                f"This session used {len(rows)} harnesses · "
                f"{combined.get('tokensIn', 0):,} in / "
                f"{combined.get('tokensOut', 0):,} out."
            )
        else:
            snap["message"] = (
                f"This session used {len(rows)} harnesses. "
                "Per-harness figures are stubs until stream usage lands."
            )
    return snap


def _snapshot_for_config(config: dict[str, Any]) -> dict[str, Any]:
    snap = usage_stub(str(config.get("id") or ""))
    session_totals = _session_totals_for_config(str(config.get("id") or ""))
    if not session_totals:
        return snap
    personal = snap.get("source") == "deep_link_only"
    message = (
        f"Session stream totals · {session_totals.get('tokensIn', 0):,} in / "
        f"{session_totals.get('tokensOut', 0):,} out. "
        + (
            "Personal plans rarely expose live spend APIs — open the vendor link for the envelope."
            if personal
            else "Stub envelope % until Admin APIs are wired."
        )
    )
    next_snap = {
        **snap,
        "tokensIn": session_totals.get("tokensIn", snap.get("tokensIn")),
        "tokensOut": session_totals.get("tokensOut", snap.get("tokensOut")),
        "message": message,
    }
    if session_totals.get("spent") is not None:
        next_snap["sessionSpent"] = session_totals["spent"]
        next_snap["currency"] = (
            session_totals.get("currency") or snap.get("currency") or "USD"
        )
    if personal:
        # Keep deep_link_only honesty for personal plans; tokens are still shown.
        return next_snap
    next_snap["source"] = "session_stream"
    next_snap["confidence"] = "high"
    return next_snap


def _capabilities_for_config(config: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, bool]:
    cid = str(config.get("id") or "")
    has_admin = secret_present(cid, "adminKey")
    source = snapshot.get("source")
    deep_only = source == "deep_link_only" or (
        not has_admin and str(config.get("authMode") or "") == "subscription_login"
    )
    return {
        "officialReadable": bool(has_admin),  # Phase C will actually read
        "sessionReadable": True,
        "deepLinkOnly": bool(deep_only and not has_admin),
    }


def usage_analytics_overview(window: str = "cycle") -> dict[str, Any]:
    win: UsageWindow = window if window in {"cycle", "7d", "30d"} else "cycle"
    configs = _active_configs()
    rows: list[dict[str, Any]] = []
    for config in configs:
        provider = str(config.get("provider") or "")
        snap = _snapshot_for_config(config)
        label = PROVIDER_LABELS.get(provider, provider)
        rows.append(
            {
                "provider": provider,
                "label": label,
                "percentUsed": snap.get("percentUsed")
                if snap.get("percentUsed") is not None
                else _stable_stub_percent(f"envelope:{provider}", 12, 64),
                "present": True,
                "source": snap.get("source") or "stub",
                "spent": snap.get("spent") or snap.get("sessionSpent"),
                "tokensIn": snap.get("tokensIn"),
                "tokensOut": snap.get("tokensOut"),
                "currency": snap.get("currency") or "USD",
                "confidence": snap.get("confidence") or "low",
                "deepLinkUrl": VENDOR_USAGE_URLS.get(provider),
                "message": snap.get("message") or "",
            }
        )
    return {
        "asOf": _now(),
        "window": win,
        "rows": rows,
        "series": _series_for_window(win),
    }


def usage_analytics_detail(provider: str, window: str = "cycle") -> dict[str, Any]:
    if provider not in ALL_PROVIDERS:
        raise ValueError(f"Unknown provider: {provider}")
    win: UsageWindow = window if window in {"cycle", "7d", "30d"} else "cycle"
    state = load_state()
    config = next(
        (
            c
            for c in (state.get("configurations") or [])
            if isinstance(c, dict) and c.get("provider") == provider
        ),
        None,
    )
    if config is None:
        # No profile yet — still return an honest empty detail shell.
        stub_pct = _stable_stub_percent(f"envelope:{provider}", 12, 64)
        snapshot = {
            "asOf": _now(),
            "percentUsed": stub_pct,
            "source": "stub",
            "confidence": "low",
            "vendorLabel": PROVIDER_LABELS.get(provider, provider),
            "message": "Configure a harness before usage can appear.",
            "currency": "USD",
        }
        return {
            "provider": provider,
            "snapshot": snapshot,
            "window": win,
            "series": _series_for_window(win, provider=provider),
            "sessions": [],
            "deepLinkUrl": VENDOR_USAGE_URLS.get(provider),
            "capabilities": {
                "officialReadable": False,
                "sessionReadable": False,
                "deepLinkOnly": True,
            },
        }

    snapshot = _snapshot_for_config(config)
    config_id = str(config.get("id") or "")
    sessions_out: list[dict[str, Any]] = []
    for summary in list_sessions(include_empty=False):
        cid = str(summary.get("configurationId") or "")
        belongs = cid == config_id or summary.get("provider") == provider
        if not belongs:
            continue
        session = load_session(cid)
        if not session:
            continue
        tokens_in = 0
        tokens_out = 0
        spent = 0.0
        has_usage = False
        used_provider = False
        for msg in session.get("messages") or []:
            if not isinstance(msg, dict):
                continue
            msg_provider = msg.get("provider")
            if msg_provider == provider:
                used_provider = True
            if msg_provider and msg_provider != provider:
                continue
            ti = _as_int(msg.get("tokensIn"))
            to = _as_int(msg.get("tokensOut"))
            sp = _as_float(msg.get("spent"))
            if ti is None and to is None and sp is None:
                continue
            has_usage = True
            tokens_in += ti or 0
            tokens_out += to or 0
            if sp is not None:
                spent += sp
        if not used_provider and session.get("provider") != provider and cid != config_id:
            continue
        row: dict[str, Any] = {
            "sessionId": session.get("id") or summary.get("id"),
            "title": session.get("title") or summary.get("title") or "Chat",
            "updatedAt": session.get("updatedAt") or summary.get("updatedAt") or _now(),
        }
        if has_usage:
            row["tokensIn"] = tokens_in
            row["tokensOut"] = tokens_out
            if spent:
                row["sessionSpent"] = round(spent, 6)
        sessions_out.append(row)
        if len(sessions_out) >= 20:
            break

    return {
        "provider": provider,
        "snapshot": snapshot,
        "window": win,
        "series": _series_for_window(win, provider=provider),
        "sessions": sessions_out,
        "deepLinkUrl": VENDOR_USAGE_URLS.get(provider),
        "capabilities": _capabilities_for_config(config, snapshot),
    }
