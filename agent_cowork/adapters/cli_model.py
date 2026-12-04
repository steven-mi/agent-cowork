"""Shared `--model` flag wiring for harness spawn commands."""

from __future__ import annotations

from typing import Any

from ..models import model_cli_args


def append_model_flag(cmd: list[str], config: dict[str, Any] | None = None) -> list[str]:
    """Return a new command list with optional ``--model`` from config."""
    return [*cmd, *model_cli_args(config)]
