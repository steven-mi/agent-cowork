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


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def empty_state() -> dict[str, Any]:
    t = _now()
    return {
        "meta": {
            "firstRunCompleted": False,
            "reusedProviders": [],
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


def create_blank_configuration(provider: str, name: str | None = None) -> dict[str, Any]:
    t = _now()
    return {
        "id": str(uuid.uuid4()),
        "name": name or f"{PROVIDER_LABELS.get(provider, provider)} config",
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


def complete_first_run(reuse_provider_ids: list[str]) -> dict[str, Any]:
    state = load_state()
    if state["meta"].get("firstRunCompleted"):
        return state

    hits = detect_vendor_configs()
    reuse = set(reuse_provider_ids)
    reused: list[str] = []

    for hit in hits:
        provider = hit["provider"]
        if provider not in reuse:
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
        reused.append(provider)

    state["meta"]["firstRunCompleted"] = True
    state["meta"]["reusedProviders"] = reused
    save_state(state)
    return state


def upsert_configuration(config: dict[str, Any]) -> dict[str, Any]:
    state = load_state()
    configs: list[dict[str, Any]] = state["configurations"]
    next_cfg = deepcopy(config)
    next_cfg["updatedAt"] = _now()
    idx = next((i for i, c in enumerate(configs) if c.get("id") == next_cfg.get("id")), -1)
    if idx >= 0:
        if "secretRefs" not in next_cfg:
            next_cfg["secretRefs"] = configs[idx].get("secretRefs")
        configs[idx] = next_cfg
    else:
        next_cfg.setdefault("createdAt", _now())
        configs.append(next_cfg)
    save_state(state)
    return next_cfg


def delete_configuration(config_id: str) -> None:
    state = load_state()
    delete_secret(f"{config_id}-apiKey")
    delete_secret(f"{config_id}-adminKey")
    state["configurations"] = [c for c in state["configurations"] if c.get("id") != config_id]
    save_state(state)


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
    if secret_present(configuration_id, "adminKey"):
        label = PROVIDER_LABELS.get(config["provider"], config["provider"])
        return {
            "asOf": as_of,
            "source": "stub",
            "confidence": "low",
            "vendorLabel": f"{label} Admin/Analytics (not wired)",
            "message": "Admin key stored by local CLI. Official usage client will plug in here — no scraping.",
        }
    usage = config.get("usage") or {}
    provider = config.get("provider")
    if usage.get("vendorAccountKind") == "personal_subscription":
        extra = ""
        if provider == "antigravity":
            extra = " Antigravity personal quota is via CLI `/usage` (TUI), not a public HTTP API."
        return {
            "asOf": as_of,
            "source": "deep_link_only",
            "confidence": "low",
            "message": (
                "Personal subscriptions usually lack a public usage API. "
                "Deep-link to the vendor dashboard; session metrics come with chat adapters."
                + extra
            ),
        }
    if provider == "antigravity":
        return {
            "asOf": as_of,
            "source": "stub",
            "confidence": "low",
            "message": (
                "Antigravity: use session stream token fields from `agy --output-format json`, "
                "or Gemini Enterprise / Cloud PAYG billing when on those accounts. "
                "No confirmed personal quota HTTP API."
            ),
        }
    return {
        "asOf": as_of,
        "source": "stub",
        "confidence": "low",
        "message": "Add an Admin/Analytics key when your account supports it, or wait for session metrics from harness runs.",
    }
