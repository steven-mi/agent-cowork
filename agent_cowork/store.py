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

HARNESS_STATUS_LABELS = {
    "not_configured": "Not Configured",
    "deactivated": "Deactivated",
    "active": "Active",
}

HARNESS_SETUP_INSTRUCTIONS: dict[str, list[str]] = {
    "claude-code": [
        "Install the Claude Code CLI (`claude`) from Anthropic.",
        "Run `claude` once in a terminal and complete login.",
        "Return here to finish the Agent Cowork profile (binary path, workspace, auth).",
    ],
    "codex": [
        "Install the OpenAI Codex CLI (`codex`).",
        "Authenticate with your OpenAI / ChatGPT account in the CLI.",
        "Return here to finish the Agent Cowork profile.",
    ],
    "cursor": [
        "Install the Cursor agent CLI yourself (Agent Cowork does not install it): `curl https://cursor.com/install -fsS | bash`.",
        "Ensure `agent` or `cursor-agent` is on your PATH (often add `~/.local/bin`), then verify with `agent --version`.",
        "The Cursor desktop app’s bundled agent-cli is not enough — a standalone user install is required.",
        "Authenticate: run `agent login` (or `cursor-agent login`), or set `CURSOR_API_KEY` before starting Agent Cowork.",
        "Return here once the CLI is on PATH (or set settings.agentPath to that binary) to finish the profile.",
    ],
    "antigravity": [
        "Install the Google Antigravity CLI (`agy`).",
        "Sign in via the CLI if prompted (see antigravity.google docs).",
        "Return here to finish the Agent Cowork profile.",
    ],
}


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
            "harnessModes": {},
            "createdAt": t,
            "updatedAt": t,
        },
        "configurations": [],
    }


def _prune_unsupported_providers(state: dict[str, Any]) -> dict[str, Any]:
    """Drop removed harness profiles (e.g. legacy Pi) from persisted state."""
    configs = [
        c
        for c in (state.get("configurations") or [])
        if isinstance(c, dict) and c.get("provider") in SUPPORTED_PROVIDERS
    ]
    meta = dict(state.get("meta") or {})
    reused = [
        p for p in (meta.get("reusedProviders") or []) if p in SUPPORTED_PROVIDERS
    ]
    harness_models = {
        k: v
        for k, v in dict(meta.get("harnessModels") or {}).items()
        if k in SUPPORTED_PROVIDERS
    }
    harness_modes = {
        k: v
        for k, v in dict(meta.get("harnessModes") or {}).items()
        if k in SUPPORTED_PROVIDERS
    }
    meta["reusedProviders"] = reused
    meta["harnessModels"] = harness_models
    meta["harnessModes"] = harness_modes
    return {**state, "meta": meta, "configurations": configs}


def load_state() -> dict[str, Any]:
    path = state_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "meta" not in data or "configurations" not in data:
            return empty_state()
        return _prune_unsupported_providers(data)
    except (OSError, json.JSONDecodeError):
        return empty_state()


def save_state(state: dict[str, Any]) -> None:
    root = data_root()
    root.mkdir(parents=True, exist_ok=True)
    state = deepcopy(state)
    state["meta"]["updatedAt"] = _now()
    state_path().write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


# Expected CLI basenames per harness — stale cliPath from another provider is ignored.
PROVIDER_CLI_NAMES: dict[str, tuple[str, ...]] = {
    "claude-code": ("claude",),
    "codex": ("codex",),
    "cursor": ("cursor-agent", "agent"),
    "antigravity": ("agy",),
}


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
    return {"agentPath": "cursor-agent", "mode": "agent"}


def _basename_hints(settings: dict[str, Any]) -> set[str]:
    from pathlib import Path

    hints: set[str] = set()
    for key in ("cliPath", "agentPath"):
        raw = str(settings.get(key) or "").strip()
        if not raw:
            continue
        name = Path(raw).name.lower()
        if name:
            hints.add(name)
            # Strip common versioned suffixes: cursor-agent-2026.12.02
            stem = name.split("-20")[0] if "-20" in name else name
            hints.add(stem)
    return hints


def settings_match_provider(provider: str, settings: dict[str, Any] | None) -> bool:
    """True when settings point at this harness’s CLI (or have no binary path yet)."""
    expected = PROVIDER_CLI_NAMES.get(provider)
    if not expected:
        return True
    hints = _basename_hints(settings or {})
    if not hints:
        return True
    expected_l = {name.lower() for name in expected}
    return bool(hints & expected_l)


def retarget_configuration_provider(
    config: dict[str, Any],
    provider: str,
    *,
    state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Point a chat/profile at ``provider`` with that harness’s own settings/binary.

    Harness switches used to keep the previous ``cliPath`` (e.g. Claude’s
    ``claude``) which made Antigravity spawn Claude. Reset settings whenever
    the provider changes or the stored binary does not match.
    """
    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(f"unsupported provider: {provider}")
    next_cfg = deepcopy(config)
    prev_provider = str(next_cfg.get("provider") or "")
    prev_settings = dict(next_cfg.get("settings") or {})
    next_cfg["provider"] = provider

    profile = find_configuration_for_provider(provider, state=state)
    if (
        profile
        and str(profile.get("id")) != str(next_cfg.get("id"))
        and settings_match_provider(provider, profile.get("settings") or {})
    ):
        # Prefer the dedicated harness profile’s settings when retargeting a chat.
        next_cfg["settings"] = deepcopy(profile.get("settings") or default_settings(provider))
        if profile.get("authMode"):
            next_cfg["authMode"] = profile["authMode"]
        if profile.get("executionBackend"):
            next_cfg["executionBackend"] = profile["executionBackend"]
        if profile.get("usage"):
            next_cfg["usage"] = deepcopy(profile["usage"])
    elif prev_provider != provider or not settings_match_provider(provider, prev_settings):
        next_cfg["settings"] = default_settings(provider)

    remembered = remembered_harness_model(provider, state)
    next_cfg = apply_model_to_configuration(next_cfg, remembered)
    remembered_mode = remembered_harness_mode(provider, state)
    next_cfg = apply_mode_to_configuration(next_cfg, remembered_mode)
    if _is_default_named(next_cfg) or prev_provider != provider:
        # Keep custom chat titles; refresh default/imported names to the new harness.
        if _is_default_named(next_cfg) or (
            prev_provider
            and prev_provider != provider
            and PROVIDER_LABELS.get(prev_provider, "") in str(next_cfg.get("name") or "")
        ):
            next_cfg["name"] = default_configuration_name(provider)
    return next_cfg


def effective_adapter_config(
    config: dict[str, Any],
    provider: str,
    *,
    state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Config used to spawn ``provider`` — never reuse another harness’s binary."""
    root = state if state is not None else load_state()
    next_cfg = retarget_configuration_provider(config, provider, state=root)
    # Always ensure settings match before spawn (defense in depth).
    if not settings_match_provider(provider, next_cfg.get("settings") or {}):
        next_cfg["settings"] = default_settings(provider)
    return next_cfg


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


def remembered_harness_mode(provider: str, state: dict[str, Any] | None = None) -> str | None:
    """Last agent mode picked for a harness, or None for the adapter default."""
    from .modes import normalize_mode_for_storage, resolve_mode

    root = state if state is not None else load_state()
    modes = (root.get("meta") or {}).get("harnessModes") or {}
    raw = modes.get(provider)
    if raw is not None:
        return normalize_mode_for_storage(provider, str(raw))
    profile = find_configuration_for_provider(provider, state=root)
    if profile is not None:
        return resolve_mode(profile)
    return None


def set_harness_mode(provider: str, mode: str | None) -> dict[str, Any]:
    """Persist the chosen agent mode for a harness and return updated state."""
    from .modes import normalize_mode_for_storage

    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(f"unsupported provider: {provider}")
    state = load_state()
    meta = dict(state.get("meta") or {})
    harness_modes = dict(meta.get("harnessModes") or {})
    value = normalize_mode_for_storage(provider, mode)
    if value is None:
        harness_modes.pop(provider, None)
    else:
        harness_modes[provider] = value
    meta["harnessModes"] = harness_modes
    state["meta"] = meta
    save_state(state)
    return state


def apply_mode_to_configuration(
    config: dict[str, Any], mode: str | None
) -> dict[str, Any]:
    """Set or clear ``config['mode']`` and keep settings keys in sync."""
    from .modes import normalize_mode_for_storage, sync_mode_settings

    next_cfg = dict(config)
    provider = str(next_cfg.get("provider") or "")
    stored = normalize_mode_for_storage(provider, mode)
    if stored is None:
        next_cfg.pop("mode", None)
    else:
        next_cfg["mode"] = stored
    return sync_mode_settings(next_cfg)


def default_configuration_name(provider: str) -> str:
    return f"{PROVIDER_LABELS.get(provider, provider)} config"


def create_blank_configuration(
    provider: str,
    name: str | None = None,
    workspace_path: str | None = None,
    *,
    enabled: bool = True,
) -> dict[str, Any]:
    t = _now()
    config: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "name": name or default_configuration_name(provider),
        "provider": provider,
        # Settings setup creates deactivated profiles; Active needs explicit Enable.
        "enabled": bool(enabled),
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
    remembered_mode = remembered_harness_mode(provider)
    if remembered_mode:
        config = apply_mode_to_configuration(config, remembered_mode)
    else:
        from .modes import sync_mode_settings

        config = sync_mode_settings(config)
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


def find_configuration_for_provider(
    provider: str,
    *,
    state: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Return the single profile for a harness, if any (prefer active, then newest)."""
    from .sessions import session_message_count

    root = state if state is not None else load_state()
    matches: list[dict[str, Any]] = []
    for config in root.get("configurations") or []:
        if not isinstance(config, dict):
            continue
        if config.get("provider") != provider or not config.get("id"):
            continue
        matches.append(config)
    if not matches:
        return None

    def rank(config: dict[str, Any]) -> tuple[int, int, int, float]:
        enabled = 0 if config.get("enabled", True) is False else 1
        has_messages = 1 if session_message_count(str(config["id"])) > 0 else 0
        imported = 1 if config.get("importedFrom") else 0
        ts = _parse_ts(config.get("updatedAt") or config.get("createdAt"))
        return (enabled, has_messages, imported, ts)

    return max(matches, key=rank)


def _workspace_key(raw: Any) -> str | None:
    """Normalize workspace path for equality (None / blank = No folder)."""
    if raw is None:
        return None
    text = str(raw).strip()
    return text or None


def find_empty_configuration(
    provider: str,
    *,
    workspace_path: str | None = None,
    state: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Newest empty (no messages) chat for ``provider``.

    Matches ``workspace_path`` exactly (``None`` / blank = No folder). New chat
    must not reuse a project-folder draft when Active is No folder, or vice versa.
    """
    from .sessions import session_message_count

    want = _workspace_key(workspace_path)
    root = state if state is not None else load_state()
    empties: list[dict[str, Any]] = []
    for config in root.get("configurations") or []:
        if not isinstance(config, dict):
            continue
        if config.get("provider") != provider or not config.get("id"):
            continue
        if config.get("enabled") is False:
            continue
        if _workspace_key(config.get("workspacePath")) != want:
            continue
        if session_message_count(str(config["id"])) > 0:
            continue
        empties.append(config)
    if not empties:
        return None
    return max(
        empties,
        key=lambda c: _parse_ts(c.get("updatedAt") or c.get("createdAt")),
    )


def get_or_create_configuration(
    provider: str,
    name: str | None = None,
    workspace_path: str | None = None,
    *,
    enabled: bool | None = None,
) -> dict[str, Any]:
    """Return the Settings harness profile, creating it if missing.

    Used by Settings setup (typically ``enabled=False``). Chat **New** uses
    ``create_chat`` instead — reuse an empty draft, otherwise open a new thread.
    """
    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(f"unsupported provider: {provider}")
    state = load_state()
    existing = find_configuration_for_provider(provider, state=state)
    if existing is not None:
        next_cfg = deepcopy(existing)
        dirty = False
        if name and name.strip() and next_cfg.get("name") != name.strip():
            # Keep imported / custom names; only fill default names.
            if _is_default_named(next_cfg):
                next_cfg["name"] = name.strip()
                dirty = True
        if workspace_path is not None:
            want = workspace_path.strip() or None
            have = next_cfg.get("workspacePath") or None
            if want != have:
                if want:
                    next_cfg["workspacePath"] = want
                else:
                    next_cfg.pop("workspacePath", None)
                dirty = True
        if dirty:
            return upsert_configuration(next_cfg)
        return next_cfg

    create_enabled = True if enabled is None else bool(enabled)
    config = create_blank_configuration(
        provider,
        name,
        workspace_path=workspace_path,
        enabled=create_enabled,
    )
    return upsert_configuration(config)


def create_chat(
    provider: str,
    name: str | None = None,
    workspace_path: str | None = None,
) -> dict[str, Any]:
    """Open a chat thread for ``provider``.

    - If an empty draft already exists for this harness + folder (or No folder),
      reuse it (no stack).
    - If existing chats already have messages (or only wrong-folder empties),
      create a fresh draft for the requested folder mode.
    - Extra empty drafts are temporary and pruned (keep at most one).

    ``workspace_path`` of ``None`` / blank means No folder (Recent), not
    "leave the draft's folder alone".
    """
    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(f"unsupported provider: {provider}")
    want = _workspace_key(workspace_path)
    prune_empty_chat_drafts(provider)
    state = load_state()
    empty = find_empty_configuration(
        provider, workspace_path=want, state=state
    )
    if empty is not None:
        return empty

    template = find_configuration_for_provider(provider, state=state)
    config = create_blank_configuration(
        provider,
        name or "New chat",
        workspace_path=want,
        enabled=True,
    )
    if template:
        config["settings"] = deepcopy(template.get("settings") or config["settings"])
        if template.get("authMode"):
            config["authMode"] = template["authMode"]
        if template.get("executionBackend"):
            config["executionBackend"] = template["executionBackend"]
        if template.get("model"):
            config["model"] = template["model"]
        # Chats inherit Active/Deactivated from the harness profile.
        config["enabled"] = template.get("enabled", True) is not False
    return upsert_configuration(config)


def prune_empty_chat_drafts(
    provider: str | None = None,
    *,
    state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Keep at most one empty draft per harness + folder (No folder included)."""
    from .sessions import delete_session, session_message_count

    root = state if state is not None else load_state()
    configs: list[dict[str, Any]] = list(root.get("configurations") or [])
    # Keyed by (provider, workspace_key) so Recent + each Project keep a draft.
    by_bucket: dict[tuple[str, str | None], list[dict[str, Any]]] = {}
    for config in configs:
        if not isinstance(config, dict) or not config.get("id"):
            continue
        prov = str(config.get("provider") or "")
        if not prov:
            continue
        if provider is not None and prov != provider:
            continue
        if session_message_count(str(config["id"])) > 0:
            continue
        bucket = (prov, _workspace_key(config.get("workspacePath")))
        by_bucket.setdefault(bucket, []).append(config)

    removed_ids: list[str] = []
    keep_ids = {str(c.get("id")) for c in configs if c.get("id")}
    for group in by_bucket.values():
        ranked = sorted(
            group,
            key=lambda c: _parse_ts(c.get("updatedAt") or c.get("createdAt")),
            reverse=True,
        )
        for extra in ranked[1:]:
            cid = str(extra["id"])
            removed_ids.append(cid)
            keep_ids.discard(cid)

    if not removed_ids:
        return {"state": root, "removedIds": []}

    for cid in removed_ids:
        delete_secret(f"{cid}-apiKey")
        delete_secret(f"{cid}-adminKey")
        delete_session(cid)

    root["configurations"] = [
        c for c in configs if str(c.get("id")) in keep_ids
    ]
    save_state(root)
    return {"state": load_state(), "removedIds": removed_ids}


def dedupe_empty_configurations() -> dict[str, Any]:
    """Prune temporary empty chat drafts (at most one empty per harness).

    Chats with messages are never removed.
    """
    return prune_empty_chat_drafts()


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
    # Normalize agent mode + keep settings.mode / permissionMode aligned.
    from .modes import sync_mode_settings

    next_cfg = sync_mode_settings(next_cfg)
    if "enabled" not in next_cfg:
        next_cfg["enabled"] = True
    provider = str(next_cfg.get("provider") or "")
    if provider in SUPPORTED_PROVIDERS and not settings_match_provider(
        provider, next_cfg.get("settings") or {}
    ):
        # Heal profiles that still point at another harness’s binary (e.g. agy→claude).
        next_cfg["settings"] = {
            **default_settings(provider),
            **{
                k: v
                for k, v in dict(next_cfg.get("settings") or {}).items()
                if k not in {"cliPath", "agentPath"}
            },
        }
        defaults = default_settings(provider)
        next_cfg["settings"]["cliPath"] = defaults.get("cliPath", next_cfg["settings"].get("cliPath"))
        if "agentPath" in defaults:
            next_cfg["settings"]["agentPath"] = defaults["agentPath"]
        elif "agentPath" in next_cfg["settings"]:
            next_cfg["settings"].pop("agentPath", None)
    idx = next((i for i, c in enumerate(configs) if c.get("id") == next_cfg.get("id")), -1)
    created = idx < 0
    if idx >= 0:
        if "secretRefs" not in next_cfg:
            next_cfg["secretRefs"] = configs[idx].get("secretRefs")
        configs[idx] = next_cfg
    else:
        next_cfg.setdefault("createdAt", _now())
        configs.append(next_cfg)
    # Mirror mode onto meta.harnessModes (same pattern as set_harness_mode).
    if provider in SUPPORTED_PROVIDERS:
        from .modes import resolve_mode

        meta = dict(state.get("meta") or {})
        harness_modes = dict(meta.get("harnessModes") or {})
        stored_mode = resolve_mode(next_cfg)
        if stored_mode is None:
            harness_modes.pop(provider, None)
        else:
            harness_modes[provider] = stored_mode
        meta["harnessModes"] = harness_modes
        state["meta"] = meta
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
    # Infer personal vs org from auth mode (and legacy vendorAccountKind if set).
    # Settings no longer asks for account kind — Admin key / authMode are enough.
    usage = config.get("usage") or {}
    auth_mode = str(config.get("authMode") or "")
    is_personal = (
        usage.get("vendorAccountKind") == "personal_subscription"
        or auth_mode == "subscription_login"
    )
    if is_personal:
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


def _harness_status(config: dict[str, Any] | None) -> str:
    if config is None:
        return "not_configured"
    if config.get("enabled", True) is False:
        return "deactivated"
    return "active"


def _harness_detail(
    *,
    status: str,
    detected: bool,
    reused: bool,
) -> str:
    """Quiet secondary line for the Settings harness overview."""
    if status == "active":
        parts: list[str] = []
        if reused:
            parts.append("Imported at first run")
        elif detected:
            parts.append("User-installed CLI on PATH")
        return " · ".join(parts) if parts else "Ready for chat"
    if status == "deactivated":
        return "Profile saved — enable to use in chat"
    if detected:
        return "CLI on PATH — open to finish profile"
    return "Install the agent CLI yourself, then return here"


def harness_overview() -> dict[str, Any]:
    """All supported harnesses with Not Configured / Deactivated / Active."""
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
        matching = [c for c in configs if c.get("provider") == provider]
        profile = find_configuration_for_provider(provider, state=state)
        status = _harness_status(profile)
        hit = hits.get(provider)
        detected = hit is not None
        was_reused = provider in reused
        rows.append(
            {
                "provider": provider,
                "label": PROVIDER_LABELS.get(provider, provider),
                "status": status,
                "statusLabel": HARNESS_STATUS_LABELS[status],
                "enabled": status == "active",
                "configId": str(profile["id"]) if profile else None,
                "configCount": len(matching),
                "detected": detected,
                "reusedOnFirstRun": was_reused,
                "detail": _harness_detail(
                    status=status,
                    detected=detected,
                    reused=was_reused,
                ),
                "setupInstructions": list(
                    HARNESS_SETUP_INSTRUCTIONS.get(provider) or []
                ),
            }
        )
    return {
        "firstRunCompleted": bool(meta.get("firstRunCompleted")),
        "rows": rows,
    }
