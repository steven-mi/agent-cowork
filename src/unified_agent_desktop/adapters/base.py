from __future__ import annotations

from typing import Any, Callable

from .antigravity import adapter_status as antigravity_adapter_status
from .antigravity import run_oneshot as antigravity_run
from .claude_code import adapter_status as claude_code_adapter_status
from .claude_code import run_oneshot as claude_code_run
from .codex import adapter_status as codex_adapter_status
from .codex import run_oneshot as codex_run
from .cursor import adapter_status as cursor_adapter_status
from .cursor import run_oneshot as cursor_run
from .pi import adapter_status as pi_adapter_status
from .pi import run_oneshot as pi_run

AdapterStatus = dict[str, Any]
AdapterRunner = Callable[..., dict[str, Any]]

PROVIDER_ADAPTERS: dict[str, Callable[[dict[str, Any] | None], AdapterStatus]] = {
    "claude-code": claude_code_adapter_status,
    "codex": codex_adapter_status,
    "cursor": cursor_adapter_status,
    "antigravity": antigravity_adapter_status,
    "pi": pi_adapter_status,
}

PROVIDER_RUNNERS: dict[str, AdapterRunner] = {
    "claude-code": claude_code_run,
    "codex": codex_run,
    "cursor": cursor_run,
    "antigravity": antigravity_run,
    "pi": pi_run,
}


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
    text = str(result.get("text") or "").strip()
    if not text:
        # Antigravity returns structured `result`; unwrap common shapes.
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
    return {
        **result,
        "ok": ok,
        "provider": provider,
        "text": text,
        "error": None
        if ok
        else (result.get("error") or "Harness returned no assistant text"),
    }
