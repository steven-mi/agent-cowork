"""Facade over the harness registry — status, oneshot, and streaming turns."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Callable

from .registry import all_harnesses, get_harness
from .spawn import (
    extract_text_payload,
    resolve_run_cwd,
    run_command,
    run_command_streaming,
)
from .stream import extract_final_text_from_stream, parse_stream_line

AdapterStatus = dict[str, Any]
AdapterRunner = Callable[..., dict[str, Any]]


def _status_map() -> dict[str, Callable[[dict[str, Any] | None], AdapterStatus]]:
    return {h.id: h.status for h in all_harnesses()}


def _runner_map() -> dict[str, AdapterRunner]:
    return {h.id: h.run_oneshot for h in all_harnesses()}


# Compat aliases — prefer ``get_harness`` / registry helpers for new code.
PROVIDER_ADAPTERS: dict[str, Callable[[dict[str, Any] | None], AdapterStatus]] = {}
PROVIDER_RUNNERS: dict[str, AdapterRunner] = {}


def _refresh_compat_maps() -> None:
    PROVIDER_ADAPTERS.clear()
    PROVIDER_ADAPTERS.update(_status_map())
    PROVIDER_RUNNERS.clear()
    PROVIDER_RUNNERS.update(_runner_map())


def get_adapter_status(
    provider: str, config: dict[str, Any] | None = None
) -> AdapterStatus:
    harness = get_harness(provider)
    if harness is None:
        return {
            "provider": provider,
            "available": False,
            "binary": None,
            "commandExample": [],
            "message": f"No local CLI adapter wired for {provider} yet.",
        }
    return harness.status(config)


def format_harness_error(provider: str, error: str | None) -> str:
    """Rewrite raw CLI errors into actionable chat/Settings guidance."""
    text = (error or "").strip() or "Harness returned no assistant text"
    harness = get_harness(provider)
    if harness is not None:
        rewritten = harness.format_error(text)
        if rewritten:
            return rewritten
    return text


def _normalize_adapter_result(
    provider: str, result: dict[str, Any]
) -> dict[str, Any]:
    text = str(result.get("text") or "").strip()
    if not text:
        payload = result.get("result")
        if isinstance(payload, str):
            text = payload.strip()
        elif isinstance(payload, dict):
            for key in ("result", "response", "message", "text", "output", "content"):
                value = payload.get(key)
                if isinstance(value, str) and value.strip():
                    text = value.strip()
                    break
            if not text and isinstance(payload.get("raw"), str):
                text = payload["raw"].strip()
    ok = bool(result.get("ok")) and bool(text)
    raw_error = None if ok else (result.get("error") or "Harness returned no assistant text")
    return {
        **result,
        "ok": ok,
        "provider": provider,
        "text": text,
        "error": None if ok else format_harness_error(provider, str(raw_error)),
    }


def run_adapter(
    provider: str,
    prompt: str,
    *,
    config: dict[str, Any] | None = None,
    timeout: float | None = 600.0,
) -> dict[str, Any]:
    """Run a one-shot headless turn for ``provider`` and normalize the reply text."""
    harness = get_harness(provider)
    if harness is None:
        return {
            "ok": False,
            "provider": provider,
            "error": f"No local CLI adapter wired for {provider} yet.",
            "text": "",
            "command": [],
        }
    result = harness.run_oneshot(prompt, config=config, timeout=timeout)
    return _normalize_adapter_result(provider, result)


def _build_stream_command(
    provider: str, prompt: str, config: dict[str, Any] | None
) -> list[str] | None:
    harness = get_harness(provider)
    if harness is None:
        return None
    if not harness.supports_stream_json:
        return None
    return harness.build_command(prompt, config=config, stream=True)


def stream_adapter(
    provider: str,
    prompt: str,
    *,
    config: dict[str, Any] | None = None,
    timeout: float | None = 600.0,
    configuration_id: str | None = None,
    prefer_live: bool = True,
) -> Iterator[dict[str, Any]]:
    """Yield live status/delta events, then a final ``done`` event with the reply.

    Prefer a long-lived stdin process when the harness supports it and a chat
    id is available. Otherwise oneshot stream-json (optionally with native
    ``--resume`` / ``--conversation`` when ``config.conversationId`` is set).
    """
    status = get_adapter_status(provider, config)
    if not status.get("available"):
        yield {
            "type": "done",
            "ok": False,
            "provider": provider,
            "text": "",
            "error": status.get("message") or "Harness CLI unavailable.",
            "command": status.get("commandExample") or [],
            "adapter": status,
        }
        return

    harness = get_harness(provider)

    # Long-lived process per chat+harness when the CLI supports stdin multi-turn.
    if (
        prefer_live
        and configuration_id
        and harness is not None
        and harness.supports_live_stdin
    ):
        from .live import stream_live_turn

        live_done: dict[str, Any] | None = None
        for event in stream_live_turn(
            configuration_id=configuration_id,
            provider=provider,
            prompt=prompt,
            config=config,
            timeout=timeout,
        ):
            if event.get("type") == "done":
                live_done = event
                continue
            yield event
        if live_done is not None:
            err = str(live_done.get("error") or "")
            start_failed = any(
                tip in err
                for tip in (
                    "Failed to start",
                    "Failed to write",
                    "is not running",
                )
            )
            if live_done.get("ok") or not start_failed:
                yield {**live_done, "adapter": status}
                return
            # Otherwise fall through to oneshot stream / resume.

    cmd = _build_stream_command(provider, prompt, config)
    if not cmd:
        result = run_adapter(provider, prompt, config=config, timeout=timeout)
        yield {
            "type": "done",
            **result,
            "adapter": status,
        }
        return

    cfg = config or {}
    resuming = bool(
        str(cfg.get("conversationId") or "").strip()
        or str((cfg.get("settings") or {}).get("conversationId") or "").strip()
    )
    try:
        from agent_cowork.store import PROVIDER_LABELS

        label = PROVIDER_LABELS.get(provider, provider)
    except ImportError:
        label = provider
    yield {
        "type": "status",
        "phase": "starting",
        "detail": f"Continuing {label}…" if resuming else f"Working with {label}…",
        "provider": provider,
        "command": cmd,
        "resuming": resuming,
    }

    assembled = ""
    replaced = False
    thinking_acc = ""
    stdout_buf: list[str] = []
    usage_acc: dict[str, Any] = {}
    conversation_id_acc = ""
    use_stream_json = bool(harness and harness.supports_stream_json)
    stream_env = harness.stream_env(config) if harness else None

    def _merge_usage(parsed: dict[str, Any]) -> None:
        if parsed.get("type") != "usage":
            return
        for key in ("tokensIn", "tokensOut", "spent", "currency"):
            if key in parsed and parsed[key] is not None:
                usage_acc[key] = parsed[key]

    def _merge_conversation(parsed: dict[str, Any]) -> None:
        nonlocal conversation_id_acc
        if parsed.get("type") != "conversation":
            return
        value = str(parsed.get("conversationId") or "").strip()
        if value:
            conversation_id_acc = value

    def _merge_thinking(parsed: dict[str, Any]) -> None:
        nonlocal thinking_acc
        text = str(parsed.get("text") or "")
        if not text:
            return
        if parsed.get("replace"):
            thinking_acc = text
            return
        # Discrete reasoning blocks (Codex items) get a newline; token deltas append.
        if parsed.get("block") and thinking_acc and not thinking_acc.endswith("\n"):
            thinking_acc += "\n"
        thinking_acc += text

    if use_stream_json:
        for event in run_command_streaming(
            cmd, cwd=resolve_run_cwd(config), timeout=timeout, env=stream_env
        ):
            if event.get("type") == "line":
                line = str(event.get("text") or "")
                if event.get("stream") == "stdout":
                    stdout_buf.append(line)
                for parsed in parse_stream_line(line):
                    if parsed.get("type") == "delta":
                        text = str(parsed.get("text") or "")
                        if not text:
                            continue
                        if parsed.get("replace"):
                            assembled = text
                            replaced = True
                            yield {
                                "type": "delta",
                                "text": text,
                                "replace": True,
                                "provider": provider,
                            }
                        else:
                            assembled += text
                            yield {
                                "type": "delta",
                                "text": text,
                                "replace": False,
                                "provider": provider,
                            }
                    elif parsed.get("type") == "thinking":
                        _merge_thinking(parsed)
                        yield {**parsed, "provider": provider}
                    elif parsed.get("type") == "status":
                        yield {**parsed, "provider": provider}
                    elif parsed.get("type") == "conversation":
                        _merge_conversation(parsed)
                    elif parsed.get("type") == "usage":
                        _merge_usage(parsed)
                        yield {**parsed, "provider": provider}
            elif event.get("type") == "exit":
                raw = "".join(stdout_buf) or str(event.get("stdout") or "")
                final_text = assembled.strip()
                if not final_text or (not replaced and not assembled):
                    final_text = (
                        extract_final_text_from_stream(raw)
                        or extract_text_payload(raw)
                        or final_text
                    )
                if not final_text:
                    final_text = extract_text_payload(str(event.get("text") or ""))
                ok = bool(event.get("returncode") == 0) and bool(final_text)
                # Some CLIs exit 0 with only stream-json result envelopes.
                if not ok and final_text and event.get("returncode") == 0:
                    ok = True
                raw_error = None
                if not ok:
                    raw_error = (
                        event.get("error")
                        or event.get("stderr")
                        or "Harness returned no assistant text"
                    )
                done: dict[str, Any] = {
                    "type": "done",
                    "ok": ok,
                    "provider": provider,
                    "text": final_text,
                    "error": None
                    if ok
                    else format_harness_error(provider, str(raw_error)),
                    "command": cmd,
                    "returncode": event.get("returncode"),
                    "adapter": {**status, "binary": status.get("binary")},
                }
                if usage_acc:
                    done["usage"] = dict(usage_acc)
                if thinking_acc.strip():
                    done["thinking"] = thinking_acc.strip()
                if conversation_id_acc:
                    done["conversationId"] = conversation_id_acc
                yield done
                return
        return

    # Non-stream CLIs: keep a working status, then return the oneshot result.
    yield {
        "type": "status",
        "phase": "thinking",
        "detail": "Waiting for harness reply…",
        "provider": provider,
    }
    result = run_command(cmd, cwd=resolve_run_cwd(config), timeout=timeout)
    text = extract_text_payload(
        str(result.get("stdout") or result.get("text") or "")
    )
    normalized = _normalize_adapter_result(
        provider, {**result, "text": text, "command": cmd}
    )
    if normalized.get("text"):
        yield {
            "type": "delta",
            "text": normalized["text"],
            "replace": True,
            "provider": provider,
        }
    yield {"type": "done", **normalized, "adapter": status}


# Populate compat maps on import so existing ``PROVIDER_ADAPTERS`` tests keep working.
_refresh_compat_maps()
