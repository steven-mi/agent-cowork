"""Harness plugin boundary — what every local CLI adapter must implement.

Aligns with the real Claude Code / Codex / Cursor / Antigravity surfaces used
by Agent Cowork (discovery, models, modes, turn/stream execution, capabilities).
Do not add unused abstract methods; extend only when a second harness needs it.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class HarnessCapabilities:
    """Capability flags mirrored in ``shared/harness-registry.json`` / the UI."""

    interactive_chat: bool = True
    config_read_write: bool = True
    usage_read_official: bool = True
    usage_read_session: bool = True
    launch_external: bool = True
    requires_local_cli: bool = True

    def as_dict(self) -> dict[str, bool]:
        return {
            "interactiveChat": self.interactive_chat,
            "configReadWrite": self.config_read_write,
            "usageReadOfficial": self.usage_read_official,
            "usageReadSession": self.usage_read_session,
            "launchExternal": self.launch_external,
            "requiresLocalCli": self.requires_local_cli,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> HarnessCapabilities:
        data = dict(raw or {})
        return cls(
            interactive_chat=bool(data.get("interactiveChat", True)),
            config_read_write=bool(data.get("configReadWrite", True)),
            usage_read_official=bool(data.get("usageReadOfficial", True)),
            usage_read_session=bool(data.get("usageReadSession", True)),
            launch_external=bool(data.get("launchExternal", True)),
            requires_local_cli=bool(data.get("requiresLocalCli", True)),
        )


@dataclass(frozen=True)
class ModeCliMeta:
    flag: str | None
    wired: bool
    reason: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {"flag": self.flag, "wired": self.wired, "reason": self.reason}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> ModeCliMeta:
        data = dict(raw or {})
        flag = data.get("flag")
        return cls(
            flag=None if flag is None else str(flag),
            wired=bool(data.get("wired", False)),
            reason=None if data.get("reason") is None else str(data.get("reason")),
        )


@dataclass(frozen=True)
class ModelCliMeta:
    flag: str | None
    wired: bool = True

    def as_dict(self) -> dict[str, Any]:
        return {"flag": self.flag, "wired": self.wired}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> ModelCliMeta:
        data = dict(raw or {})
        flag = data.get("flag")
        return cls(
            flag=None if flag is None else str(flag),
            wired=bool(data.get("wired", True)),
        )


# Status / turn result shapes stay plain dicts for JSON/API compatibility.
AdapterStatus = dict[str, Any]
TurnResult = dict[str, Any]
ModelDiscoveryResult = dict[str, Any]


class Harness(ABC):
    """Standard interface every harness adapter implements."""

    #: Provider id used in configs, APIs, and the UI (e.g. ``claude-code``).
    id: str
    #: Human-readable label.
    label: str
    #: Accepted CLI basenames for path retargeting / detection.
    cli_names: tuple[str, ...] = ()
    #: First-run / picker “core” harnesses.
    core: bool = False
    #: Whether live chat can stream NDJSON / JSONL from the CLI.
    supports_stream_json: bool = True
    #: Long-lived stdin session (``--input-format stream-json``). Prefer over oneshot resume.
    supports_live_stdin: bool = False
    #: Oneshot ``--resume`` / ``--conversation`` / ``exec resume`` between turns.
    supports_oneshot_resume: bool = False
    capabilities: HarnessCapabilities = HarnessCapabilities()
    setup_instructions: tuple[str, ...] = ()
    model_cli: ModelCliMeta = ModelCliMeta(flag="--model", wired=True)
    mode_cli: ModeCliMeta = ModeCliMeta(flag=None, wired=False)
    modes: tuple[dict[str, str], ...] = ()

    def default_settings(self) -> dict[str, Any]:
        """Default ``configuration.settings`` for a new profile."""
        raw = getattr(self, "_default_settings", None)
        return deepcopy(raw) if isinstance(raw, dict) else {}

    @abstractmethod
    def status(self, config: dict[str, Any] | None = None) -> AdapterStatus:
        """CLI availability + example command for Settings / adapters API."""

    @abstractmethod
    def build_command(
        self,
        prompt: str,
        *,
        config: dict[str, Any] | None = None,
        stream: bool = False,
    ) -> list[str]:
        """Build the argv for a oneshot (``stream=False``) or streaming turn."""

    @abstractmethod
    def run_oneshot(
        self,
        prompt: str,
        *,
        config: dict[str, Any] | None = None,
        timeout: float | None = 600.0,
    ) -> TurnResult:
        """Run one non-streaming headless turn."""

    @abstractmethod
    def discover_models(
        self, config: dict[str, Any] | None = None
    ) -> ModelDiscoveryResult:
        """Live model catalog (falls back to static options on failure)."""

    def fallback_models(self) -> list[dict[str, str]]:
        """Offline model catalog used when live discovery fails."""
        from agent_cowork.models import HARNESS_MODELS

        return list(HARNESS_MODELS.get(self.id) or [])

    def stream_env(
        self, config: dict[str, Any] | None = None
    ) -> dict[str, str] | None:
        """Optional env overrides for streaming spawns (e.g. Cursor API key)."""
        _ = config
        return None

    def live_fingerprint(self, config: dict[str, Any] | None = None) -> tuple[Any, ...]:
        """Values that force a live process restart when they change."""
        cfg = config or {}
        settings = cfg.get("settings") or {}
        return (
            self.id,
            str(cfg.get("model") or ""),
            str(cfg.get("mode") or settings.get("mode") or ""),
            str(cfg.get("workspacePath") or ""),
            str(settings.get("cliPath") or settings.get("agentPath") or ""),
        )

    def build_live_command(
        self, *, config: dict[str, Any] | None = None
    ) -> list[str]:
        """Argv for a long-lived stdin session (no per-turn prompt on argv)."""
        _ = config
        return []

    def format_live_user_message(
        self, prompt: str, *, config: dict[str, Any] | None = None
    ) -> str:
        """One NDJSON line written to a live process stdin for this user turn."""
        _ = config
        return json.dumps(
            {"type": "user", "message": {"role": "user", "content": prompt}}
        )

    def is_live_turn_complete(self, payload: dict[str, Any]) -> bool:
        """True when a parsed stdout JSON object ends the current live turn."""
        _ = payload
        return False

    def format_error(self, error: str | None) -> str | None:
        """Rewrite a raw CLI error, or return ``None`` for the default message."""
        _ = error
        return None

    def display_mode_id(self, mode: str | None) -> str:
        """UI selection id for a stored / unset mode."""
        value = (mode or "").strip()
        return value or "default"

    def normalize_mode_for_storage(self, mode: str | None) -> str | None:
        """Persistable mode id, or ``None`` when the harness default applies."""
        if not self.mode_cli.wired:
            return None
        value = (mode or "").strip()
        return value or None

    def sync_mode_settings(self, config: dict[str, Any]) -> dict[str, Any]:
        """Keep top-level ``mode`` aligned with provider-specific settings keys."""
        next_cfg = dict(config)
        settings = dict(next_cfg.get("settings") or {})
        stored = self.normalize_mode_for_storage(
            None if next_cfg.get("mode") is None else str(next_cfg.get("mode"))
        )
        if stored is None:
            next_cfg.pop("mode", None)
        else:
            next_cfg["mode"] = stored
        next_cfg["settings"] = settings
        return next_cfg
