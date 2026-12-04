from __future__ import annotations

from pathlib import Path
from typing import Any

import json

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__
from .adapters import (
    get_adapter_status,
    run_adapter,
    stream_adapter,
)
from .host_identity import host_identity
from .paths import data_root
from .sessions import (
    append_message,
    build_turn_prompt,
    delete_session,
    ensure_session,
    harness_conversation_id,
    list_sessions,
    load_session,
    search_messages,
    set_harness_conversation_id,
    switch_harness,
)
from .model_cache import get_all_harness_models, get_harness_models
from .models import HARNESS_MODEL_CLI
from .modes import HARNESS_MODE_CLI, modes_for_provider
from .store import (
    SUPPORTED_PROVIDERS,
    apply_mode_to_configuration,
    apply_model_to_configuration,
    clear_secret,
    complete_first_run,
    create_chat,
    dedupe_empty_configurations,
    delete_configuration,
    effective_adapter_config,
    find_configuration_for_provider,
    get_or_create_configuration,
    harness_budget_summary,
    harness_overview,
    load_state,
    remembered_harness_mode,
    remembered_harness_model,
    secret_present,
    set_harness_enabled,
    set_harness_mode,
    set_harness_model,
    set_secret,
    update_active_workspace,
    upsert_configuration,
)
from .usage_analytics import (
    normalize_usage_fields,
    record_turn_usage,
    session_usage_snapshot,
    usage_analytics_detail,
    usage_analytics_overview,
)
from .vendor_detect import detect_vendor_configs
from .workspace import get_active_workspace, pick_directory


class FirstRunBody(BaseModel):
    reuseProviderIds: list[str] = Field(default_factory=list)


class NewConfigBody(BaseModel):
    provider: str
    name: str | None = None
    # When False, create a Deactivated profile (Settings setup). Omit / True for chat.
    enabled: bool | None = None


class WorkspaceBody(BaseModel):
    path: str | None = None


class WorkspaceBrowseBody(BaseModel):
    start: str | None = None


class SecretBody(BaseModel):
    configurationId: str
    kind: str
    value: str | None = None


class AdapterRunBody(BaseModel):
    prompt: str
    configurationId: str | None = None
    dryRun: bool = False


class SessionTurnBody(BaseModel):
    """User message + live harness reply in one request."""

    content: str
    provider: str | None = None


class SessionMessageBody(BaseModel):
    role: str = "user"
    content: str
    provider: str | None = None
    kind: str = "chat"


class SwitchHarnessBody(BaseModel):
    provider: str
    fromProvider: str | None = None


class HarnessModelBody(BaseModel):
    provider: str
    model: str | None = None
    configurationId: str | None = None


class HarnessModeBody(BaseModel):
    provider: str
    mode: str | None = None
    configurationId: str | None = None


class HarnessEnabledBody(BaseModel):
    enabled: bool


def static_dir() -> Path:
    return Path(__file__).resolve().parent / "static"


def create_app() -> FastAPI:
    app = FastAPI(title="Agent Cowork", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        root = data_root()
        root.mkdir(parents=True, exist_ok=True)
        return {
            "available": True,
            "url": "local",
            "version": __version__,
            "message": "Local CLI is serving the UI and APIs.",
            "dataDir": str(root),
        }

    @app.get("/api/vendors/detect")
    def vendors_detect() -> list[dict[str, Any]]:
        return detect_vendor_configs()

    @app.get("/api/harnesses")
    def harnesses_overview() -> dict[str, Any]:
        """All supported harnesses with Not Configured / Deactivated / Active."""
        return harness_overview()

    @app.put("/api/harnesses/{provider}/enabled")
    def harnesses_set_enabled(provider: str, body: HarnessEnabledBody) -> dict[str, Any]:
        """Flip Active/Deactivated for every configuration of this harness."""
        if provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(400, "unsupported provider")
        try:
            return set_harness_enabled(provider, body.enabled)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/api/state")
    def state() -> dict[str, Any]:
        return load_state()

    @app.get("/api/data-dir")
    def data_dir_route() -> dict[str, str]:
        root = data_root()
        root.mkdir(parents=True, exist_ok=True)
        return {"path": str(root)}

    @app.post("/api/first-run")
    def first_run(body: FirstRunBody) -> dict[str, Any]:
        return complete_first_run(body.reuseProviderIds)

    @app.get("/api/configurations")
    def list_configurations() -> list[dict[str, Any]]:
        return load_state()["configurations"]

    @app.put("/api/configurations")
    def put_configuration(config: dict[str, Any]) -> dict[str, Any]:
        if not config.get("id") or not config.get("provider"):
            raise HTTPException(400, "id and provider are required")
        return upsert_configuration(config)

    @app.post("/api/configurations/new")
    def new_configuration(body: NewConfigBody) -> dict[str, Any]:
        """Chat New → ``create_chat``; Settings setup → ``get_or_create``.

        New reuses an empty draft for the harness, or opens a fresh thread when
        the latest chat already has messages. Settings passes ``enabled=False``.
        """
        if body.provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(400, "unsupported provider")
        active = get_active_workspace(load_state())
        try:
            if body.enabled is False:
                return get_or_create_configuration(
                    body.provider,
                    body.name,
                    workspace_path=active,
                    enabled=False,
                )
            return create_chat(
                body.provider,
                body.name,
                workspace_path=active,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/configurations/dedupe")
    def dedupe_configurations() -> dict[str, Any]:
        """Prune extra empty chat drafts (keep at most one empty per harness)."""
        result = dedupe_empty_configurations()
        return {
            "ok": True,
            "removedIds": result["removedIds"],
            "state": result["state"],
        }

    @app.get("/api/workspace")
    def workspace_get() -> dict[str, Any]:
        path = get_active_workspace(load_state())
        return {"path": path}

    @app.put("/api/workspace")
    def workspace_put(body: WorkspaceBody) -> dict[str, Any]:
        try:
            state = update_active_workspace(body.path)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"path": get_active_workspace(state)}

    @app.post("/api/workspace/browse")
    def workspace_browse(body: WorkspaceBrowseBody = WorkspaceBrowseBody()) -> dict[str, Any]:
        start = body.start or get_active_workspace(load_state())
        picked = pick_directory(start)
        if not picked:
            return {"path": None, "cancelled": True, "available": False}
        try:
            state = update_active_workspace(picked)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {
            "path": get_active_workspace(state),
            "cancelled": False,
            "available": True,
        }

    @app.get("/api/adapters/{provider}")
    def adapter_status(provider: str, configurationId: str | None = None) -> dict[str, Any]:
        config: dict[str, Any] | None = None
        if configurationId:
            config = next(
                (
                    c
                    for c in load_state()["configurations"]
                    if c.get("id") == configurationId
                ),
                None,
            )
            if config is None:
                raise HTTPException(404, "Configuration not found")
            if config.get("provider") != provider:
                raise HTTPException(400, "configuration provider mismatch")
        return get_adapter_status(provider, config)

    def _config_for_adapter(
        provider: str, configuration_id: str | None
    ) -> dict[str, Any] | None:
        if not configuration_id:
            return None
        config = next(
            (
                c
                for c in load_state()["configurations"]
                if c.get("id") == configuration_id
            ),
            None,
        )
        if config is None:
            raise HTTPException(404, "Configuration not found")
        if config.get("provider") != provider:
            raise HTTPException(400, "configuration provider mismatch")
        return config

    def _run_adapter_request(provider: str, body: AdapterRunBody) -> dict[str, Any]:
        if provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(400, "unsupported provider")
        config = _config_for_adapter(provider, body.configurationId)
        status = get_adapter_status(provider, config)
        if body.dryRun:
            return {
                "ok": True,
                "dryRun": True,
                "available": status["available"],
                "command": status.get("commandExample") or [],
                "message": status["message"],
            }
        if not status["available"]:
            raise HTTPException(503, status["message"])
        return run_adapter(provider, body.prompt, config=config)

    @app.post("/api/adapters/{provider}/run")
    def adapter_run(provider: str, body: AdapterRunBody) -> dict[str, Any]:
        """One-shot headless run for any wired harness (or dry-run preview)."""
        return _run_adapter_request(provider, body)

    @app.post("/api/adapters/antigravity/run")
    def antigravity_run(body: AdapterRunBody) -> dict[str, Any]:
        """Back-compat alias for `/api/adapters/antigravity/run`."""
        return _run_adapter_request("antigravity", body)

    @app.delete("/api/configurations/{config_id}")
    def remove_configuration(config_id: str) -> dict[str, bool]:
        delete_configuration(config_id)
        return {"ok": True}

    @app.post("/api/secrets")
    def write_secret_route(body: SecretBody) -> dict[str, Any]:
        if body.kind not in {"apiKey", "adminKey"}:
            raise HTTPException(400, "kind must be apiKey or adminKey")
        if not body.value:
            raise HTTPException(400, "value is required")
        try:
            return set_secret(body.configurationId, body.kind, body.value)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.delete("/api/secrets")
    def delete_secret_route(body: SecretBody) -> dict[str, Any]:
        if body.kind not in {"apiKey", "adminKey"}:
            raise HTTPException(400, "kind must be apiKey or adminKey")
        try:
            return clear_secret(body.configurationId, body.kind)
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/api/secrets/has")
    def has_secret_route(body: SecretBody) -> dict[str, bool]:
        if body.kind not in {"apiKey", "adminKey"}:
            raise HTTPException(400, "kind must be apiKey or adminKey")
        return {"present": secret_present(body.configurationId, body.kind)}

    # Register /summary and /analytics before /{config_id} so those segments are not captured.
    @app.get("/api/usage/summary")
    def usage_summary() -> dict[str, Any]:
        return harness_budget_summary()

    @app.get("/api/usage/analytics")
    def usage_analytics(window: str = "cycle") -> dict[str, Any]:
        return usage_analytics_overview(window)

    @app.get("/api/usage/analytics/{provider}")
    def usage_analytics_provider(provider: str, window: str = "cycle") -> dict[str, Any]:
        if provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(404, f"Unknown provider: {provider}")
        try:
            return usage_analytics_detail(provider, window)
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/api/usage/{config_id}")
    def usage(config_id: str) -> dict[str, Any]:
        # Session-aware snapshot (stream tokens + multi-harness breakdown).
        return session_usage_snapshot(config_id)

    @app.get("/api/host-identity")
    def host_identity_route() -> dict[str, Any]:
        return host_identity()

    # —— Chat sessions (disk under ~/.agent-cowork/sessions) ——

    @app.get("/api/sessions")
    def sessions_list(includeEmpty: bool = True) -> list[dict[str, Any]]:
        return list_sessions(include_empty=includeEmpty)

    @app.get("/api/sessions/search")
    def sessions_search(q: str = "", limit: int = 40) -> dict[str, Any]:
        return search_messages(q, limit=max(1, min(limit, 100)))

    @app.get("/api/sessions/{configuration_id}")
    def sessions_get(configuration_id: str) -> dict[str, Any]:
        session = load_session(configuration_id)
        if session is None:
            # Auto-create when the configuration exists.
            state = load_state()
            exists = any(
                c.get("id") == configuration_id for c in state.get("configurations") or []
            )
            if not exists:
                raise HTTPException(404, "Session not found")
            session = ensure_session(configuration_id)
        return session

    @app.delete("/api/sessions/{configuration_id}")
    def sessions_delete(configuration_id: str) -> dict[str, bool]:
        """Delete a chat: configuration + session file + secrets."""
        from agent_cowork.adapters.live import stop_live_sessions

        state = load_state()
        exists = any(
            c.get("id") == configuration_id for c in state.get("configurations") or []
        )
        if not exists and load_session(configuration_id) is None:
            raise HTTPException(404, "Session not found")
        stop_live_sessions(configuration_id)
        if exists:
            delete_configuration(configuration_id)
        else:
            delete_session(configuration_id)
        return {"ok": True}

    @app.post("/api/sessions/{configuration_id}/messages")
    def sessions_append_message(
        configuration_id: str, body: SessionMessageBody
    ) -> dict[str, Any]:
        state = load_state()
        config = next(
            (
                c
                for c in state.get("configurations") or []
                if c.get("id") == configuration_id
            ),
            None,
        )
        if config is None:
            raise HTTPException(404, "Configuration not found")
        try:
            session = append_message(
                configuration_id,
                role=body.role,
                content=body.content,
                provider=body.provider or config.get("provider"),
                kind=body.kind,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        # Keep sidebar chat title aligned with the session title.
        title = session.get("title")
        if title and title != config.get("name"):
            next_cfg = dict(config)
            next_cfg["name"] = title
            upsert_configuration(next_cfg)
        return session

    def _prepare_turn(
        configuration_id: str, body: SessionTurnBody
    ) -> tuple[dict[str, Any], dict[str, Any], str, str]:
        content = (body.content or "").strip()
        if not content:
            raise HTTPException(400, "content is required")
        state = load_state()
        config = next(
            (
                c
                for c in state.get("configurations") or []
                if c.get("id") == configuration_id
            ),
            None,
        )
        if config is None:
            raise HTTPException(404, "Configuration not found")
        provider = str(body.provider or config.get("provider") or "")
        if provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(400, "unsupported provider")
        # Session may run a different Active harness than the chat's home
        # profile. Never rewrite this row's provider — that made other Active
        # harnesses disappear from the chip list.
        target = find_configuration_for_provider(provider, state=state)
        if target is None or target.get("enabled") is False:
            raise HTTPException(
                400, "Harness is deactivated — enable it in Settings"
            )
        adapter_config = effective_adapter_config(config, provider, state=state)
        return config, adapter_config, provider, content

    def _with_harness_resume(
        configuration_id: str,
        provider: str,
        adapter_config: dict[str, Any],
        *,
        for_stream: bool = True,
    ) -> tuple[dict[str, Any], str | None, bool]:
        """Decide native continuity vs history injection for this turn.

        Returns ``(config, resume_id, use_latest_only)``.

        Streaming path prefers a long-lived stdin process when available.
        Oneshot path (and Cursor/Codex) uses native resume flags + stored ids.
        """
        from agent_cowork.adapters.live import live_pool
        from agent_cowork.adapters.registry import get_harness

        harness = get_harness(provider)
        if for_stream and harness is not None and harness.supports_live_stdin:
            fingerprint = harness.live_fingerprint(adapter_config)
            if live_pool().has_active(
                configuration_id, provider, fingerprint=fingerprint
            ):
                return adapter_config, None, True
            # New live process: inject history on the first stdin turn.
            return adapter_config, None, False

        if harness is None or not harness.supports_oneshot_resume:
            return adapter_config, None, False
        conversation_id = harness_conversation_id(configuration_id, provider)
        if not conversation_id:
            return adapter_config, None, False
        next_cfg = dict(adapter_config)
        next_cfg["conversationId"] = conversation_id
        return next_cfg, conversation_id, True

    def _persist_harness_conversation(
        configuration_id: str, provider: str, result: dict[str, Any] | None
    ) -> None:
        from agent_cowork.adapters.registry import get_harness

        conversation_id = str((result or {}).get("conversationId") or "").strip()
        harness = get_harness(provider)
        if conversation_id and harness is not None and (
            harness.supports_oneshot_resume or harness.supports_live_stdin
        ):
            set_harness_conversation_id(configuration_id, provider, conversation_id)

    @app.post("/api/sessions/{configuration_id}/turn")
    def sessions_turn(configuration_id: str, body: SessionTurnBody) -> dict[str, Any]:
        """Persist the user message, run the Active harness CLI, persist the reply."""
        config, adapter_config, provider, content = _prepare_turn(configuration_id, body)

        try:
            session = append_message(
                configuration_id,
                role="user",
                content=content,
                provider=provider,
                kind="chat",
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

        title = session.get("title")
        if title and title != config.get("name"):
            next_cfg = dict(config)
            next_cfg["name"] = title
            config = upsert_configuration(next_cfg)

        adapter_config, _resume_id, use_latest_only = _with_harness_resume(
            configuration_id, str(provider), adapter_config, for_stream=False
        )
        status = get_adapter_status(str(provider), adapter_config)
        if not status.get("available"):
            session = append_message(
                configuration_id,
                role="assistant",
                content=(
                    f"{status.get('message') or 'Harness CLI unavailable.'} "
                    "Install/sign in on this Mac, then retry."
                ),
                provider=provider,
                kind="chat",
            )
            return {
                "ok": False,
                "session": session,
                "adapter": status,
                "error": status.get("message"),
            }

        # Live process / oneshot resume: latest user text only. Else inject history.
        prompt = (
            content
            if use_latest_only
            else (build_turn_prompt(configuration_id) or content)
        )
        result = run_adapter(str(provider), prompt, config=adapter_config)
        _persist_harness_conversation(configuration_id, str(provider), result)
        reply = (result.get("text") or "").strip()
        if not reply:
            reply = (
                result.get("error")
                or status.get("message")
                or "Harness returned an empty reply."
            )
        usage_fields = normalize_usage_fields(
            result.get("usage") if isinstance(result.get("usage"), dict) else None
        )
        session = append_message(
            configuration_id,
            role="assistant",
            content=reply,
            provider=provider,
            kind="chat",
            tokens_in=usage_fields.get("tokensIn"),
            tokens_out=usage_fields.get("tokensOut"),
            spent=usage_fields.get("spent"),
            currency=usage_fields.get("currency"),
        )
        if usage_fields:
            record_turn_usage(
                provider=str(provider),
                tokens_in=usage_fields.get("tokensIn"),
                tokens_out=usage_fields.get("tokensOut"),
                spent=usage_fields.get("spent"),
                currency=usage_fields.get("currency"),
            )
        return {
            "ok": bool(result.get("ok")),
            "session": session,
            "adapter": {
                "provider": provider,
                "available": True,
                "binary": status.get("binary"),
                "command": result.get("command"),
                "returncode": result.get("returncode"),
                "error": result.get("error"),
            },
            "error": None if result.get("ok") else result.get("error"),
        }

    @app.post("/api/sessions/{configuration_id}/turn/stream")
    def sessions_turn_stream(configuration_id: str, body: SessionTurnBody) -> StreamingResponse:
        """SSE: status/delta events while the harness runs, then a final done+session."""
        config, adapter_config, provider, content = _prepare_turn(configuration_id, body)

        try:
            session = append_message(
                configuration_id,
                role="user",
                content=content,
                provider=provider,
                kind="chat",
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

        title = session.get("title")
        if title and title != config.get("name"):
            next_cfg = dict(config)
            next_cfg["name"] = title
            upsert_configuration(next_cfg)

        def event_stream():
            def emit(payload: dict[str, Any]) -> str:
                return f"data: {json.dumps(payload, default=str)}\n\n"

            yield emit(
                {
                    "type": "session",
                    "session": session,
                    "provider": provider,
                }
            )
            turn_config, _resume_id, use_latest_only = _with_harness_resume(
                configuration_id, str(provider), adapter_config, for_stream=True
            )
            prompt = (
                content
                if use_latest_only
                else (build_turn_prompt(configuration_id) or content)
            )
            final: dict[str, Any] | None = None
            for event in stream_adapter(
                str(provider),
                prompt,
                config=turn_config,
                configuration_id=configuration_id,
            ):
                if event.get("type") == "done":
                    final = event
                    continue
                yield emit(event)

            _persist_harness_conversation(configuration_id, str(provider), final)
            reply = ((final or {}).get("text") or "").strip()
            if not reply:
                reply = (
                    (final or {}).get("error")
                    or "Harness returned an empty reply."
                )
            thinking = str((final or {}).get("thinking") or "").strip() or None
            usage_raw = (final or {}).get("usage")
            usage_fields = normalize_usage_fields(
                usage_raw if isinstance(usage_raw, dict) else None
            )
            done_session = append_message(
                configuration_id,
                role="assistant",
                content=reply,
                provider=provider,
                kind="chat",
                thinking=thinking,
                tokens_in=usage_fields.get("tokensIn"),
                tokens_out=usage_fields.get("tokensOut"),
                spent=usage_fields.get("spent"),
                currency=usage_fields.get("currency"),
            )
            if usage_fields:
                record_turn_usage(
                    provider=str(provider),
                    tokens_in=usage_fields.get("tokensIn"),
                    tokens_out=usage_fields.get("tokensOut"),
                    spent=usage_fields.get("spent"),
                    currency=usage_fields.get("currency"),
                )
            yield emit(
                {
                    "type": "done",
                    "ok": bool((final or {}).get("ok")),
                    "session": done_session,
                    "adapter": (final or {}).get("adapter"),
                    "error": None
                    if (final or {}).get("ok")
                    else (final or {}).get("error"),
                    "text": reply,
                    "provider": provider,
                    **({"usage": usage_fields} if usage_fields else {}),
                }
            )

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    def _config_for_provider(provider: str) -> dict[str, Any] | None:
        state = load_state()
        for cfg in state.get("configurations") or []:
            if cfg.get("provider") == provider:
                return cfg
        return None

    def _harness_models_payload(provider: str, *, refresh: bool) -> dict[str, Any]:
        cli = HARNESS_MODEL_CLI.get(provider) or {"flag": "--model", "wired": False}
        result = get_harness_models(
            provider,
            _config_for_provider(provider),
            refresh=refresh,
        )
        return {
            "provider": provider,
            "options": result.get("options") or [],
            "cli": cli,
            "selected": remembered_harness_model(provider),
            "source": result.get("source"),
            "query": result.get("query"),
            "live": bool(result.get("live")),
            "error": result.get("error"),
            "cached": bool(result.get("cached")),
            "fetchedAt": result.get("fetchedAt"),
            "cacheTtlSeconds": result.get("cacheTtlSeconds"),
        }

    def _configs_by_provider() -> dict[str, dict[str, Any]]:
        state = load_state()
        by_provider: dict[str, dict[str, Any]] = {}
        for cfg in state.get("configurations") or []:
            provider = str(cfg.get("provider") or "")
            if provider and provider not in by_provider:
                by_provider[provider] = cfg
        return by_provider

    def _harness_models_catalog_payload(*, refresh: bool) -> dict[str, Any]:
        state = load_state()
        discovered = get_all_harness_models(
            _configs_by_provider(),
            refresh=refresh,
        )
        return {
            "models": discovered["models"],
            "discovery": discovered["discovery"],
            "cli": HARNESS_MODEL_CLI,
            "harnessModels": (state.get("meta") or {}).get("harnessModels") or {},
        }

    @app.get("/api/harness-models")
    def harness_models_catalog() -> dict[str, Any]:
        return _harness_models_catalog_payload(refresh=False)

    @app.post("/api/harness-models/refresh")
    def harness_models_refresh_all() -> dict[str, Any]:
        """Bypass the daily disk cache and re-query every harness model list."""
        return _harness_models_catalog_payload(refresh=True)

    @app.get("/api/harness-models/{provider}")
    def harness_models_for_provider(provider: str) -> dict[str, Any]:
        if provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(400, "unsupported provider")
        return _harness_models_payload(provider, refresh=False)

    @app.post("/api/harness-models/{provider}/refresh")
    def harness_models_refresh(provider: str) -> dict[str, Any]:
        """Bypass the daily disk cache and re-query the harness model list."""
        if provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(400, "unsupported provider")
        return _harness_models_payload(provider, refresh=True)

    @app.put("/api/harness-models")
    def harness_models_put(body: HarnessModelBody) -> dict[str, Any]:
        if body.provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(400, "unsupported provider")
        state = set_harness_model(body.provider, body.model)
        config_out: dict[str, Any] | None = None
        # Persist the model on the dedicated profile for this harness — never
        # rewrite another chat's provider field.
        profile = find_configuration_for_provider(body.provider, state=state)
        if body.configurationId and profile is None:
            raise HTTPException(404, "Configuration not found")
        if profile is not None:
            next_cfg = apply_model_to_configuration(profile, body.model)
            config_out = upsert_configuration(next_cfg)
            state = load_state()
        return {
            "ok": True,
            "provider": body.provider,
            "model": remembered_harness_model(body.provider, state),
            "harnessModels": (state.get("meta") or {}).get("harnessModels") or {},
            "configuration": config_out,
        }

    @app.get("/api/harness-modes/{provider}")
    def harness_modes_for_provider(provider: str) -> dict[str, Any]:
        if provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(400, "unsupported provider")
        cli = HARNESS_MODE_CLI.get(provider) or {
            "flag": None,
            "wired": False,
            "reason": "Unknown harness",
        }
        return {
            "provider": provider,
            "options": modes_for_provider(provider),
            "cli": cli,
            "selected": remembered_harness_mode(provider),
        }

    @app.put("/api/harness-modes")
    def harness_modes_put(body: HarnessModeBody) -> dict[str, Any]:
        if body.provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(400, "unsupported provider")
        cli = HARNESS_MODE_CLI.get(body.provider) or {}
        if not cli.get("wired"):
            # Persist nothing for harnesses without a mode flag (Codex).
            state = load_state()
            return {
                "ok": True,
                "provider": body.provider,
                "mode": None,
                "harnessModes": (state.get("meta") or {}).get("harnessModes") or {},
                "configuration": None,
                "cli": cli,
            }
        state = set_harness_mode(body.provider, body.mode)
        config_out: dict[str, Any] | None = None
        profile = find_configuration_for_provider(body.provider, state=state)
        if body.configurationId and profile is None:
            raise HTTPException(404, "Configuration not found")
        if profile is not None:
            next_cfg = apply_mode_to_configuration(profile, body.mode)
            config_out = upsert_configuration(next_cfg)
            state = load_state()
        return {
            "ok": True,
            "provider": body.provider,
            "mode": remembered_harness_mode(body.provider, state),
            "harnessModes": (state.get("meta") or {}).get("harnessModes") or {},
            "configuration": config_out,
            "cli": cli,
        }

    @app.post("/api/sessions/{configuration_id}/switch-harness")
    def sessions_switch_harness(
        configuration_id: str, body: SwitchHarnessBody
    ) -> dict[str, Any]:
        if body.provider not in SUPPORTED_PROVIDERS:
            raise HTTPException(400, "unsupported provider")
        state = load_state()
        config = next(
            (
                c
                for c in state.get("configurations") or []
                if c.get("id") == configuration_id
            ),
            None,
        )
        if config is None:
            raise HTTPException(404, "Configuration not found")
        target = find_configuration_for_provider(body.provider, state=state)
        if target is None or target.get("enabled") is False:
            raise HTTPException(
                400, "Harness is deactivated — enable it in Settings"
            )
        session = load_session(configuration_id) or ensure_session(configuration_id)
        from_provider = body.fromProvider or session.get("provider") or config.get(
            "provider"
        )
        from agent_cowork.adapters.live import stop_live_sessions

        # Drop long-lived CLI processes so the next harness starts clean.
        stop_live_sessions(configuration_id)
        # Session-only switch: keep every Active harness profile intact.
        return switch_harness(
            configuration_id,
            to_provider=body.provider,
            from_provider=from_provider,
        )

    assets = static_dir()
    assets.mkdir(parents=True, exist_ok=True)
    index = assets / "index.html"
    if not index.is_file():
        index.write_text(
            "<!doctype html><html><body><h1>UI not built</h1>"
            "<p>From the repo: <code>uv run uad serve --build</code> "
            "(or <code>npm run build</code>), then restart.</p>"
            "<p>Customers (no npm): "
            "<code>uvx --refresh --from git+https://github.com/steven-mi/agent-cowork uad serve --replace</code>.</p>"
            "<p>For hot reload during development: <code>uv run uad dev</code>.</p>"
            "</body></html>",
            encoding="utf-8",
        )

    assets_dir = assets / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/")
    def spa_root() -> FileResponse:
        return FileResponse(assets / "index.html")

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(404, "Not found")
        candidate = (assets / full_path).resolve()
        try:
            candidate.relative_to(assets.resolve())
        except ValueError as exc:
            raise HTTPException(404, "Not found") from exc
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(assets / "index.html")

    return app
