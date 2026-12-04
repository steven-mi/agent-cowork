"""Harness model catalogs + CLI flag helpers.

``HARNESS_MODELS`` is the offline fallback when live vendor discovery fails.
Prefer ``model_discovery.discover_models`` for the picker — that shells out to
each harness CLI/API and only falls back here on error.
"""

from __future__ import annotations

from typing import Any

# id → short label. "default" means omit --model (vendor runtime default).
# Kept broad on purpose: live discovery should supersede these at runtime.
HARNESS_MODELS: dict[str, list[dict[str, str]]] = {
    "claude-code": [
        {"id": "default", "label": "Default"},
        {"id": "best", "label": "Best (alias)"},
        {"id": "fable", "label": "Fable (alias)"},
        {"id": "sonnet", "label": "Sonnet (alias)"},
        {"id": "opus", "label": "Opus (alias)"},
        {"id": "haiku", "label": "Haiku (alias)"},
        {"id": "sonnet[1m]", "label": "Sonnet 1M (alias)"},
        {"id": "opus[1m]", "label": "Opus 1M (alias)"},
        {"id": "opusplan", "label": "Opus plan (alias)"},
        {"id": "claude-fable-5-2", "label": "Fable 5.2"},
        {"id": "claude-haiku-5-5", "label": "Haiku 5.5"},
        {"id": "claude-sonnet-5-5", "label": "Sonnet 5.5"},
        {"id": "claude-opus-5-5", "label": "Opus 5.5"},
        {"id": "claude-fable-5-1", "label": "Fable 5.1"},
        {"id": "claude-opus-5", "label": "Opus 5"},
        {"id": "claude-sonnet-5", "label": "Sonnet 5"},
        {"id": "claude-fable-5", "label": "Fable 5"},
        {"id": "claude-opus-4-8", "label": "Opus 4.8"},
        {"id": "claude-opus-4-7", "label": "Opus 4.7"},
        {"id": "claude-sonnet-4-6", "label": "Sonnet 4.6"},
        {"id": "claude-opus-4-6", "label": "Opus 4.6"},
        {"id": "claude-opus-4-5-20251101", "label": "Opus 4.5"},
        {"id": "claude-haiku-4-5-20251001", "label": "Haiku 4.5"},
        {"id": "claude-sonnet-4-5-20250929", "label": "Sonnet 4.5"},
    ],
    "codex": [
        {"id": "default", "label": "Default"},
        {"id": "gpt-5.4", "label": "GPT-5.4"},
        {"id": "gpt-5.3-codex", "label": "GPT-5.3 Codex"},
        {"id": "gpt-5.2-codex", "label": "GPT-5.2 Codex"},
        {"id": "gpt-5.1-codex", "label": "GPT-5.1 Codex"},
        {"id": "gpt-5-codex", "label": "GPT-5 Codex"},
        {"id": "gpt-5", "label": "GPT-5"},
        {"id": "gpt-4.1", "label": "GPT-4.1"},
        {"id": "o3", "label": "o3"},
        {"id": "o4-mini", "label": "o4-mini"},
    ],
    "cursor": [
        {"id": "default", "label": "Default"},
        {"id": "auto", "label": "Auto"},
        {"id": "composer-2", "label": "Composer 2"},
        {"id": "composer-2-fast", "label": "Composer 2 Fast"},
        {"id": "composer-1", "label": "Composer 1"},
        {"id": "gpt-5", "label": "GPT-5"},
        {"id": "gpt-5.3-codex", "label": "GPT-5.3 Codex"},
        {"id": "claude-4-sonnet", "label": "Claude 4 Sonnet"},
        {"id": "claude-opus-4-thinking", "label": "Claude Opus 4 Thinking"},
    ],
    "antigravity": [
        {"id": "default", "label": "Default"},
        {"id": "gemini-4-neon-xhigh", "label": "Gemini 4 Neon (XHigh)"},
        {"id": "gemini-4-neon-high", "label": "Gemini 4 Neon (High)"},
        {"id": "gemini-4-neon-medium", "label": "Gemini 4 Neon (Medium)"},
        {"id": "gemini-4-neon-low", "label": "Gemini 4 Neon (Low)"},
        {"id": "gemini-4-carbon-high", "label": "Gemini 4 Carbon (High)"},
        {"id": "gemini-4-carbon-medium", "label": "Gemini 4 Carbon (Medium)"},
        {"id": "gemini-4-carbon-low", "label": "Gemini 4 Carbon (Low)"},
        {"id": "gemini-4-hydrogen-xhigh", "label": "Gemini 4 Hydrogen (XHigh)"},
        {"id": "gemini-4-hydrogen-high", "label": "Gemini 4 Hydrogen (High)"},
        {"id": "gemini-4-hydrogen-medium", "label": "Gemini 4 Hydrogen (Medium)"},
        {"id": "gemini-4-hydrogen-low", "label": "Gemini 4 Hydrogen (Low)"},
        {"id": "gemini-pro-orchestrator-neon", "label": "Orchestrator (Neon)"},
        {"id": "gemini-pro-orchestrator", "label": "Orchestrator (Carbon)"},
        {"id": "gemini-4-argon-high", "label": "Gemini 4 Argon (High)"},
        {"id": "gemini-4-argon-medium", "label": "Gemini 4 Argon (Medium)"},
        {"id": "gemini-3.8-flash-high", "label": "Gemini 3.8 Flash (High)"},
        {"id": "gemini-3.8-flash-medium", "label": "Gemini 3.8 Flash (Medium)"},
        {"id": "gemini-3.7-flash-high", "label": "Gemini 3.7 Flash (High)"},
        {"id": "gemini-3.7-flash-medium", "label": "Gemini 3.7 Flash (Medium)"},
        {"id": "gemini-3.6-flash-high", "label": "Gemini 3.6 Flash (High)"},
        {"id": "gemini-3.6-flash-medium", "label": "Gemini 3.6 Flash (Medium)"},
        {"id": "gemini-3.1-pro-high", "label": "Gemini 3.1 Pro (High)"},
    ],
}

def _model_cli_map() -> dict[str, dict[str, Any]]:
    from .adapters.registry import all_harnesses

    return {h.id: h.model_cli.as_dict() for h in all_harnesses()}


class _LazyModelCli(dict):
    """Populate from the harness registry on first access (avoids import cycles)."""

    _ready = False

    def _ensure(self) -> None:
        if self._ready:
            return
        self.update(_model_cli_map())
        self._ready = True

    def __getitem__(self, key: str) -> dict[str, Any]:  # type: ignore[override]
        self._ensure()
        return super().__getitem__(key)

    def __contains__(self, key: object) -> bool:
        self._ensure()
        return super().__contains__(key)

    def get(self, key: str, default: Any = None) -> Any:  # type: ignore[override]
        self._ensure()
        return super().get(key, default)

    def keys(self):  # type: ignore[override]
        self._ensure()
        return super().keys()

    def items(self):  # type: ignore[override]
        self._ensure()
        return super().items()

    def values(self):  # type: ignore[override]
        self._ensure()
        return super().values()

    def __iter__(self):
        self._ensure()
        return super().__iter__()

    def __len__(self) -> int:
        self._ensure()
        return super().__len__()


# Adapters that already append --model when spawning (from harness registry).
HARNESS_MODEL_CLI: dict[str, dict[str, Any]] = _LazyModelCli()


def normalize_model_id(model: str | None) -> str | None:
    """Return a CLI model id, or None when the vendor default should be used."""
    if model is None:
        return None
    value = str(model).strip()
    if not value or value.lower() == "default":
        return None
    return value


def model_cli_args(config: dict[str, Any] | None = None) -> list[str]:
    """Return ``['--model', id]`` when the config pins a non-default model."""
    model = normalize_model_id((config or {}).get("model"))
    if not model:
        return []
    return ["--model", model]


def models_for_provider(provider: str) -> list[dict[str, str]]:
    return list(HARNESS_MODELS.get(provider) or HARNESS_MODELS["claude-code"])
