from __future__ import annotations

from typing import Any, Callable

from .antigravity import adapter_status as antigravity_adapter_status

AdapterStatus = dict[str, Any]

PROVIDER_ADAPTERS: dict[str, Callable[[dict[str, Any] | None], AdapterStatus]] = {
    "antigravity": antigravity_adapter_status,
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
            "message": (
                f"No local CLI adapter wired for {provider} yet. "
                "Antigravity is the first with a documented spawn path."
            ),
        }
    return handler(config)
