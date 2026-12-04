"""Curated harness model catalogs + CLI flag helpers.

Lists are sensible defaults for the composer when live vendor discovery is not
wired yet. IDs match documented CLI `--model` values where known.
"""

from __future__ import annotations

from typing import Any

# id → short label. "default" means omit --model (vendor runtime default).
HARNESS_MODELS: dict[str, list[dict[str, str]]] = {
    "claude-code": [
        {"id": "default", "label": "Default"},
        {"id": "sonnet", "label": "Sonnet"},
        {"id": "opus", "label": "Opus"},
        {"id": "haiku", "label": "Haiku"},
    ],
    "codex": [
        {"id": "default", "label": "Default"},
        {"id": "gpt-5.4", "label": "GPT-5.4"},
        {"id": "gpt-5.3-codex", "label": "GPT-5.3 Codex"},
        {"id": "o3", "label": "o3"},
    ],
    "cursor": [
        {"id": "default", "label": "Default"},
        {"id": "gpt-5", "label": "GPT-5"},
        {"id": "claude-4-sonnet", "label": "Claude 4 Sonnet"},
        {"id": "composer-1", "label": "Composer"},
    ],
    "antigravity": [
        {"id": "default", "label": "Default"},
        {"id": "gemini-4-hydrogen-medium", "label": "Hydrogen Medium"},
        {"id": "gemini-4-hydrogen-high", "label": "Hydrogen High"},
        {"id": "gemini-4-neon-medium", "label": "Neon Medium"},
        {"id": "gemini-4-carbon-medium", "label": "Carbon Medium"},
    ],
}

# Adapters that already append --model when spawning.
HARNESS_MODEL_CLI: dict[str, dict[str, Any]] = {
    "claude-code": {"flag": "--model", "wired": False},
    "codex": {"flag": "--model", "wired": False},
    "cursor": {"flag": "--model", "wired": False},
    "antigravity": {"flag": "--model", "wired": True},
}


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
