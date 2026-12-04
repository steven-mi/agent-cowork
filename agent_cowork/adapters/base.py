from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Callable

from . import antigravity, claude_code, codex, cursor
from .antigravity import adapter_status as antigravity_adapter_status
from .antigravity import run_oneshot as antigravity_run
from .claude_code import adapter_status as claude_code_adapter_status
from .claude_code import run_oneshot as claude_code_run
from .codex import adapter_status as codex_adapter_status
from .codex import run_oneshot as codex_run
from .cursor import adapter_status as cursor_adapter_status
from .cursor import run_oneshot as cursor_run
from .spawn import (
    extract_text_payload,
    resolve_run_cwd,
    run_command,
    run_command_streaming,
)
from .stream import extract_final_text_from_stream, parse_stream_line

AdapterStatus = dict[str, Any]
AdapterRunner = Callable[..., dict[str, Any]]

PROVIDER_ADAPTERS: dict[str, Callable[[dict[str, Any] | None], AdapterStatus]] = {
    "claude-code": claude_code_adapter_status,
    "codex": codex_adapter_status,
    "cursor": cursor_adapter_status,
    "antigravity": antigravity_adapter_status,
}

PROVIDER_RUNNERS: dict[str, AdapterRunner] = {
    "claude-code": claude_code_run,
    "codex": codex_run,
    "cursor": cursor_run,
    "antigravity": antigravity_run,
}

# Harnesses that speak NDJSON / JSONL on stdout for live chat updates.
_STREAM_JSON_PROVIDERS = frozenset({"claude-code", "cursor", "antigravity", "codex"})


def get_adapter_status(
    provider: str, config: dict[str, Any] | None = None
) -> AdapterStatus:
    handler = PROVIDER_ADAPTERS.get(provider)
    if handler is None:
        return {
            "provider": provider,
            "available": False,
            "binary": None,
            "commandExample": [],
            "message": f"No local CLI adapter wired for {provider} yet.",
        }
    return handler(config)


def format_harness_error(provider: str, error: str | None) -> str:
    """Rewrite raw CLI errors into actionable chat/Settings guidance."""
    text = (error or "").strip() or "Harness returned no assistant text"
    lower = text.lower()
    if provider == "cursor" and (
        "authentication required" in lower
        or "cursor_api_key" in lower
        or "agent login" in lower
    ):
        return (
            "Cursor authentication required. With a user-installed agent CLI on "
            "PATH, run `agent login` (or `cursor-agent login`), or set "
            "CURSOR_API_KEY in the environment that starts Agent Cowork. "
            "Agent Cowork does not install the CLI — open Settings → Cursor if "
            "you still need the install steps."
        )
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
    runner = PROVIDER_RUNNERS.get(provider)
    if runner is None:
        return {
            "ok": False,
            "provider": provider,
            "error": f"No local CLI adapter wired for {provider} yet.",
            "text": "",
            "command": [],
        }
    result = runner(prompt, config=config, timeout=timeout)
    return _normalize_adapter_result(provider, result)


def _build_stream_command(
    provider: str, prompt: str, config: dict[str, Any] | None
) -> list[str] | None:
    cfg = dict(config or {})
    settings = dict(cfg.get("settings") or {})
    if provider == "claude-code":
        settings["outputFormat"] = "stream-json"
        cfg["settings"] = settings
        return claude_code.build_command(prompt, config=cfg, output_format="stream-json")
    if provider == "cursor":
        settings["outputFormat"] = "stream-json"
        cfg["settings"] = settings
        return cursor.build_command(prompt, config=cfg, output_format="stream-json")
    if provider == "antigravity":
        settings["outputFormat"] = "stream-json"
        cfg["settings"] = settings
        return antigravity.build_command(
            prompt, config=cfg, output_format="stream-json"
        )
    if provider == "codex":
        return codex.build_command(prompt, config=cfg, json_stream=True)
    return None


def stream_adapter(
    provider: str,
    prompt: str,
    *,
    config: dict[str, Any] | None = None,
    timeout: float | None = 600.0,
) -> Iterator[dict[str, Any]]:
    """Yield live status/delta events, then a final ``done`` event with the reply."""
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

    cmd = _build_stream_command(provider, prompt, config)
    if not cmd:
        result = run_adapter(provider, prompt, config=config, timeout=timeout)
        yield {
            "type": "done",
            **result,
            "adapter": status,
        }
        return

    yield {
        "type": "status",
        "phase": "starting",
        "detail": f"Starting {provider}…",
        "provider": provider,
        "command": cmd,
    }

    assembled = ""
    replaced = False
    thinking_acc = ""
    stdout_buf: list[str] = []
    usage_acc: dict[str, Any] = {}
    use_stream_json = provider in _STREAM_JSON_PROVIDERS
    stream_env = cursor._cursor_env(config) if provider == "cursor" else None

    def _merge_usage(parsed: dict[str, Any]) -> None:
        if parsed.get("type") != "usage":
            return
        for key in ("tokensIn", "tokensOut", "spent", "currency"):
            if key in parsed and parsed[key] is not None:
                usage_acc[key] = parsed[key]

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
