from __future__ import annotations

import json
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any

from .paths import data_root, state_path
from .secrets import delete_secret, has_secret, write_secret
from .vendor_detect import detect_vendor_configs

PROVIDER_LABELS = {
    "claude-code": "Claude Code",
    "codex": "OpenAI Codex",
    "cursor": "Cursor",
    "antigravity": "Antigravity",
}

SUPPORTED_PROVIDERS = set(PROVIDER_LABELS)
CORE_PROVIDERS = ("claude-code", "codex", "cursor")
ALL_PROVIDERS = (*CORE_PROVIDERS, "antigravity")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def empty_state() -> dict[str, Any]:
    t = _now()
    return {
        "meta": {
            "firstRunCompleted": False,
            "reusedProviders": [],
            "activeWorkspacePath": None,
            "harnessModels": {},
            "createdAt": t,
            "updatedAt": t,
        },
        "configurations": [],
    }


def load_state() -> dict[str, Any]:
    path = state_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "meta" not in data or "configurations" not in data:
            return empty_state()
        return data
    except (OSError, json.JSONDecodeError):
        return empty_state()


def save_state(state: dict[str, Any]) -> None:
    root = data_root()
    root.mkdir(parents=True, exist_ok=True)
    state = deepcopy(state)
    state["meta"]["updatedAt"] = _now()
    state_path().write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def default_settings(provider: str) -> dict[str, Any]:
    if provider == "claude-code":
        return {"cliPath": "claude", "allowedTools": ""}
    if provider == "codex":
        return {"cliPath": "codex", "sandbox": "workspace-write"}
    if provider == "antigravity":
        return {
            "cliPath": "agy",
            "mode": "auto",
            "outputFormat": "stream-json",
            "sandbox": False,
        }
    return {"agentPath": "agent", "mode": "agent"}


def _stable_stub_percent(seed: str, lo: int = 8, hi: int = 72) -> int:
    """Deterministic placeholder % until vendor/session adapters land."""
    total = sum(ord(c) for c in seed) or 1
    span = max(hi - lo, 1)
    return lo + (total % (span + 1))


def remembered_harness_model(provider: str, state: dict[str, Any] | None = None) -> str | None:
    """Last model picked for a harness, or None for the vendor default."""
    root = state if state is not None else load_state()
    models = (root.get("meta") or {}).get("harnessModels") or {}
    raw = models.get(provider)
    if raw is None:
        return None
    value = str(raw).strip()
    if not value or value.lower() == "default":
        return None
    return value


def set_harness_model(provider: str, model: str | None) -> dict[str, Any]:
    """Persist the chosen model for a harness and return updated state."""
    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(f"unsupported provider: {provider}")
    state = load_state()
    meta = dict(state.get("meta") or {})
    harness_models = dict(meta.get("harnessModels") or {})
    value = (model or "").strip()
    if not value or value.lower() == "default":
        harness_models.pop(provider, None)
        value = None
    else:
        harness_models[provider] = value
    meta["harnessModels"] = harness_models
    state["meta"] = meta
    save_state(state)
    return state


def apply_model_to_configuration(
    config: dict[str, Any], model: str | None
) -> dict[str, Any]:
    """Set or clear ``config['model']`` (None / default → omit)."""
    next_cfg = dict(config)
    value = (model or "").strip()
    if not value or value.lower() == "default":
        next_cfg.pop("model", None)
    else:
        next_cfg["model"] = value
    return next_cfg


def default_configuration_name(provider: str) -> str:
    return f"{PROVIDER_LABELS.get(provider, provider)} config"


def create_blank_configuration(
    provider: str,
    name: str | None = None,
    workspace_path: str | None = None,
) -> dict[str, Any]:
    t = _now()
    config: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "name": name or default_configuration_name(provider),
        "provider": provider,
        "enabled": True,
        "authMode": "subscription_login",
        "executionBackend": "local_cli",
        "settings": default_settings(provider),
        "usage": {
            "preferredSource": "deep_link",
            "vendorAccountKind": "unknown",
        },
        "createdAt": t,
        "updatedAt": t,
    }
    if workspace_path:
        config["workspacePath"] = workspace_path
    remembered = remembered_harness_model(provider)
    if remembered:
        config["model"] = remembered
    return config


def _parse_ts(raw: Any) -> float:
    if not raw:
        return 0.0
    try:
        return datetime.fromisoformat(str(raw).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _is_default_named(config: dict[str, Any]) -> bool:
    provider = str(config.get("provider") or "")
    name = str(config.get("name") or "").strip()
    return name == default_configuration_name(provider) or name.endswith(" config")


def find_empty_configuration(
    provider: str,
    *,
    workspace_path: str | None = None,
    state: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Return the best reusable empty (zero-message) config for a harness."""
    from .sessions import session_message_count

    root = state if state is not None else load_state()
    want = (workspace_path or "").strip()
    empties: list[dict[str, Any]] = []
    for config in root.get("configurations") or []:
        if not isinstance(config, dict):
            continue
        if config.get("provider") != provider or not config.get("id"):
            continue
        if session_message_count(str(config["id"])) == 0:
            empties.append(config)
    if not empties:
        return None

    def rank(config: dict[str, Any]) -> tuple[int, float]:
        ws = str(config.get("workspacePath") or "").strip()
        workspace_match = 1 if want and ws == want else 0
        ts = _parse_ts(config.get("updatedAt") or config.get("createdAt"))
        return (workspace_match, ts)

    return max(empties, key=rank)


def get_or_create_configuration(
    provider: str,
    name: str | None = None,
    workspace_path: str | None = None,
) -> dict[str, Any]:
    """Reuse an empty draft for this harness when possible; otherwise create one.

    Stops New chat from stacking blank “Claude Code config” rows in Settings.
    """
    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(f"unsupported provider: {provider}")
    state = load_state()
    existing = find_empty_configuration(
        provider, workspace_path=workspace_path, state=state
    )
    if existing is not None:
        next_cfg = deepcopy(existing)
        # Keep existing names for reused drafts (imported / custom).
        if workspace_path is not None:
            want = workspace_path.strip() or None
            have = next_cfg.get("workspacePath") or None
            if want != have:
                if want:
                    next_cfg["workspacePath"] = want
                else:
                    next_cfg.pop("workspacePath", None)
                return upsert_configuration(next_cfg)
        return next_cfg

    config = create_blank_configuration(provider, name, workspace_path=workspace_path)
    return upsert_configuration(config)


def dedupe_empty_configurations() -> dict[str, Any]:
    """Keep one empty default-named draft per harness; drop the rest.

    Preserves chats with messages, imported profiles, and custom-named empties.
    Returns ``{state, removedIds}``.
    """
    from .sessions import delete_session, session_message_count

    state = load_state()
    configs: list[dict[str, Any]] = list(state.get("configurations") or [])
    # provider -> empty default-named drafts
    spam: dict[str, list[dict[str, Any]]] = {}

    for config in configs:
        if not isinstance(config, dict) or not config.get("id"):
            continue
        cid = str(config["id"])
        provider = str(config.get("provider") or "")
        has_messages = session_message_count(cid) > 0
        imported = bool(config.get("importedFrom"))
        if has_messages or imported or not _is_default_named(config):
            continue
        spam.setdefault(provider, []).append(config)

    removed_ids: list[str] = []
    for group in spam.values():
        group.sort(
            key=lambda c: _parse_ts(c.get("updatedAt") or c.get("createdAt")),
            reverse=True,
        )
        for duplicate in group[1:]:
            removed_ids.append(str(duplicate["id"]))

    if not removed_ids:
        return {"state": state, "removedIds": []}

    removed_set = set(removed_ids)
    # Preserve original relative order among survivors.
    state["configurations"] = [
        c for c in configs if str(c.get("id")) not in removed_set
    ]
    save_state(state)

    for cid in removed_ids:
        delete_secret(f"{cid}-apiKey")
        delete_secret(f"{cid}-adminKey")
        delete_session(cid)
    return {"state": load_state(), "removedIds": removed_ids}


def update_active_workspace(raw: str | None) -> dict[str, Any]:
    """Persist active workspace path (or clear). Returns updated state."""
    from .workspace import set_active_workspace

    state = load_state()
    set_active_workspace(state, raw)
    save_state(state)
    return state


def complete_first_run(reuse_provider_ids: list[str]) -> dict[str, Any]:
    state = load_state()
    if state["meta"].get("firstRunCompleted"):
        return state

    hits = detect_vendor_configs()
    reuse = set(reuse_provider_ids)
    reused: list[str] = []
    existing_providers = {
        c.get("provider")
        for c in (state.get("configurations") or [])
        if isinstance(c, dict) and c.get("provider")
    }

    for hit in hits:
        provider = hit["provider"]
        if provider not in reuse:
            continue
        # Don't stack a second imported profile for the same harness.
        if provider in existing_providers:
            reused.append(provider)
            continue
        config = create_blank_configuration(provider, hit.get("suggestedName"))
        config["settings"] = {**config["settings"], **(hit.get("previewSettings") or {})}
        paths = hit.get("paths") or []
        config["importedFrom"] = {
            "provider": provider,
            "path": paths[0] if paths else "",
            "importedAt": _now(),
            "via": "local_cli",
        }
        state["configurations"].append(config)
        existing_providers.add(provider)
        reused.append(provider)

    state["meta"]["firstRunCompleted"] = True
    state["meta"]["reusedProviders"] = reused
    save_state(state)
    # Clean any empty default drafts that may have been created before first-run.
    return dedupe_empty_configurations()["state"]


def upsert_configuration(config: dict[str, Any]) -> dict[str, Any]:
    state = load_state()
    configs: list[dict[str, Any]] = state["configurations"]
    next_cfg = deepcopy(config)
    next_cfg["updatedAt"] = _now()
    # Normalize model: empty / "default" means vendor default (omit key).
    raw = next_cfg.get("model")
    value = str(raw).strip() if raw is not None else ""
    if not value or value.lower() == "default":
        next_cfg.pop("model", None)
    else:
        next_cfg["model"] = value
    idx = next((i for i, c in enumerate(configs) if c.get("id") == next_cfg.get("id")), -1)
    created = idx < 0
    if idx >= 0:
        if "secretRefs" not in next_cfg:
            next_cfg["secretRefs"] = configs[idx].get("secretRefs")
        configs[idx] = next_cfg
    else:
        next_cfg.setdefault("createdAt", _now())
        configs.append(next_cfg)
    save_state(state)
    if created:
        # Lazy import avoids circular import with sessions → store.
        from .sessions import ensure_session

        ensure_session(str(next_cfg["id"]))
    return next_cfg


def delete_configuration(config_id: str) -> None:
    state = load_state()
    delete_secret(f"{config_id}-apiKey")
    delete_secret(f"{config_id}-adminKey")
    state["configurations"] = [c for c in state["configurations"] if c.get("id") != config_id]
    save_state(state)
    from .sessions import delete_session

    delete_session(config_id)


def set_secret(configuration_id: str, kind: str, value: str) -> dict[str, Any]:
    state = load_state()
    config = next((c for c in state["configurations"] if c.get("id") == configuration_id), None)
    if not config:
        raise KeyError("Configuration not found")
    write_secret(f"{configuration_id}-{kind}", value)
    refs = dict(config.get("secretRefs") or {})
    refs[kind] = True
    config["secretRefs"] = refs
    if kind == "adminKey":
        usage = dict(config.get("usage") or {})
        usage["preferredSource"] = "vendor_admin"
        config["usage"] = usage
    config["updatedAt"] = _now()
    save_state(state)
    return config


def clear_secret(configuration_id: str, kind: str) -> dict[str, Any]:
    state = load_state()
    config = next((c for c in state["configurations"] if c.get("id") == configuration_id), None)
    if not config:
        raise KeyError("Configuration not found")
    delete_secret(f"{configuration_id}-{kind}")
    refs = dict(config.get("secretRefs") or {})
    refs.pop(kind, None)
    config["secretRefs"] = refs or None
    config["updatedAt"] = _now()
    save_state(state)
    return config


def secret_present(configuration_id: str, kind: str) -> bool:
    return has_secret(f"{configuration_id}-{kind}")


def usage_stub(configuration_id: str) -> dict[str, Any]:
    state = load_state()
    config = next((c for c in state["configurations"] if c.get("id") == configuration_id), None)
    as_of = _now()
    if not config:
        return {
            "asOf": as_of,
            "source": "stub",
            "confidence": "low",
            "message": "Configuration not found.",
        }

    provider = config.get("provider", "")
    label = PROVIDER_LABELS.get(provider, provider)
    envelope_pct = _stable_stub_percent(f"envelope:{provider}", 12, 64)
    session_pct = _stable_stub_percent(f"session:{configuration_id}", 1, 18)
    session_spent = round(session_pct * 0.42, 2)

    base: dict[str, Any] = {
        "asOf": as_of,
        "percentUsed": envelope_pct,
        "sessionPercent": session_pct,
        "sessionSpent": session_spent,
        "currency": "USD",
        "confidence": "low",
        "vendorLabel": label,
    }

    if secret_present(configuration_id, "adminKey"):
        return {
            **base,
            "source": "stub",
            "vendorLabel": f"{label} Admin/Analytics (not wired)",
            "message": (
                f"Admin key stored. Stub session {session_pct}% · "
                f"${session_spent:.2f} of {label} envelope until the official client lands."
            ),
        }
    usage = config.get("usage") or {}
    if usage.get("vendorAccountKind") == "personal_subscription":
        extra = ""
        if provider == "antigravity":
            extra = " Antigravity personal quota is via CLI `/usage` (TUI), not a public HTTP API."
        return {
            **base,
            "source": "deep_link_only",
            "message": (
                "Personal plans rarely expose live spend APIs. "
                f"Session stub {session_pct}% (${session_spent:.2f}); deep-link for the real envelope."
                + extra
            ),
        }
    if provider == "antigravity":
        return {
            **base,
            "source": "stub",
            "message": (
                "Antigravity: use session stream token fields from `agy --output-format json`, "
                "or Gemini Enterprise / Cloud PAYG billing when on those accounts. "
                f"Session stub {session_pct}% (${session_spent:.2f}). "
                "No confirmed personal quota HTTP API."
            ),
        }
    return {
        **base,
        "source": "stub",
        "message": (
            f"Session using ~{session_pct}% of the {label} stub envelope "
            f"(${session_spent:.2f}). Wire Admin keys or adapters for live figures."
        ),
    }


def harness_budget_summary() -> dict[str, Any]:
    """Usage rows only for harnesses the user has configured/enabled."""
    state = load_state()
    configs = state.get("configurations") or []
    present = {
        str(c.get("provider"))
        for c in configs
        if isinstance(c, dict)
        and c.get("provider")
        and c.get("enabled", True) is not False
    }
    rows: list[dict[str, Any]] = []
    for provider in ALL_PROVIDERS:
        if provider not in present:
            continue
        label = PROVIDER_LABELS.get(provider, provider)
        pct = _stable_stub_percent(f"envelope:{provider}", 12, 64)
        rows.append(
            {
                "provider": provider,
                "label": label,
                "percentUsed": pct,
                "present": True,
                "source": "stub",
            }
        )
    return {"asOf": _now(), "rows": rows}


def _harness_detail(
    *,
    enabled: bool,
    config_count: int,
    detected: bool,
    reused: bool,
) -> str:
    """Quiet secondary line for the Settings harness overview."""
    if enabled:
        parts: list[str] = []
        if reused:
            parts.append("Imported at first run")
        elif detected:
            parts.append("Detected on this Mac")
        if config_count == 1:
            parts.append("1 profile")
        elif config_count > 1:
            parts.append(f"{config_count} profiles")
        return " · ".join(parts) if parts else "Ready"
    if detected:
        return "Detected — not set up yet"
    return "Not set up on this Mac"


def harness_overview() -> dict[str, Any]:
    """All supported harnesses with Enabled / Not enabled for Settings."""
    state = load_state()
    meta = state.get("meta") or {}
    configs = [
        c
        for c in (state.get("configurations") or [])
        if isinstance(c, dict) and c.get("provider")
    ]
    reused = {
        str(p)
        for p in (meta.get("reusedProviders") or [])
        if isinstance(p, str) and p
    }
    hits = {str(h["provider"]): h for h in detect_vendor_configs() if h.get("provider")}

    rows: list[dict[str, Any]] = []
    for provider in ALL_PROVIDERS:
        matching = [
            c
            for c in configs
            if c.get("provider") == provider and c.get("enabled", True) is not False
        ]
        config_count = len(matching)
        enabled = config_count > 0
        hit = hits.get(provider)
        detected = hit is not None
        was_reused = provider in reused
        rows.append(
            {
                "provider": provider,
                "label": PROVIDER_LABELS.get(provider, provider),
                "enabled": enabled,
                "configCount": config_count,
                "detected": detected,
                "reusedOnFirstRun": was_reused,
                "detail": _harness_detail(
                    enabled=enabled,
                    config_count=config_count,
                    detected=detected,
                    reused=was_reused,
                ),
            }
        )
    return {
        "firstRunCompleted": bool(meta.get("firstRunCompleted")),
        "rows": rows,
    }
