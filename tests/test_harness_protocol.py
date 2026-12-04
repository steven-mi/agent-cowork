"""Contract tests for the Harness plugin boundary + registry."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from agent_cowork.adapters.protocol import (
    Harness,
    HarnessCapabilities,
    ModelCliMeta,
    ModeCliMeta,
)
from agent_cowork.adapters.registry import (
    all_harnesses,
    get_harness,
    load_registry_meta,
    register,
    registered_ids,
    registry_json_path,
    require_harness,
    reset_registry_for_tests,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
SHARED_REGISTRY = REPO_ROOT / "shared" / "harness-registry.json"
# Packaged wheels get this via hatch force-include — do not commit a copy here.
PACKAGE_TREE_REGISTRY = (
    REPO_ROOT / "agent_cowork" / "adapters" / "harness-registry.json"
)
PYPROJECT = REPO_ROOT / "pyproject.toml"


class FakeHarness(Harness):
    """Minimal harness for isolation tests — no real CLI."""

    id = "fake-harness"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def status(self, config: dict[str, Any] | None = None) -> dict[str, Any]:
        self.calls.append("status")
        return {
            "provider": self.id,
            "available": True,
            "binary": "/bin/fake",
            "commandExample": ["fake", "--print", "hi"],
            "message": "ok",
        }

    def build_command(
        self,
        prompt: str,
        *,
        config: dict[str, Any] | None = None,
        stream: bool = False,
    ) -> list[str]:
        self.calls.append(f"build:{stream}")
        cmd = ["fake", "--print", prompt]
        if stream:
            cmd[1:1] = ["--stream"]
        return cmd

    def run_oneshot(
        self,
        prompt: str,
        *,
        config: dict[str, Any] | None = None,
        timeout: float | None = 600.0,
    ) -> dict[str, Any]:
        self.calls.append("run")
        return {"ok": True, "text": f"echo:{prompt}", "provider": self.id}

    def discover_models(
        self, config: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        self.calls.append("discover")
        return {
            "options": [{"id": "default", "label": "Default"}],
            "live": False,
            "source": "fake",
        }


REQUIRED_METHODS = (
    "status",
    "build_command",
    "run_oneshot",
    "discover_models",
    "fallback_models",
    "stream_env",
    "format_error",
    "default_settings",
    "display_mode_id",
    "normalize_mode_for_storage",
    "sync_mode_settings",
)


def test_shared_registry_is_sole_source_of_truth() -> None:
    """``shared/`` is canonical; hatch force-includes it into wheels.

    A committed copy under ``agent_cowork/adapters/`` would collide with the
    force-include and break ``python -m build`` / hatchling.
    """
    assert SHARED_REGISTRY.is_file()
    assert not PACKAGE_TREE_REGISTRY.exists()
    shared = json.loads(SHARED_REGISTRY.read_text(encoding="utf-8"))
    assert isinstance(shared, dict)
    assert "order" in shared and "harnesses" in shared

    pyproject = PYPROJECT.read_text(encoding="utf-8")
    assert "[tool.hatch.build.targets.wheel.force-include]" in pyproject
    assert (
        '"shared/harness-registry.json" = "agent_cowork/adapters/harness-registry.json"'
        in pyproject
    )


def test_registry_json_path_prefers_shared() -> None:
    path = registry_json_path()
    assert path == SHARED_REGISTRY


def test_all_builtin_harnesses_implement_contract() -> None:
    meta = load_registry_meta()
    ids = registered_ids()
    assert ids == tuple(meta["order"])
    assert set(ids) == set(meta["harnesses"])

    for harness in all_harnesses():
        assert isinstance(harness, Harness)
        for name in REQUIRED_METHODS:
            assert callable(getattr(harness, name)), f"{harness.id}.{name}"
        assert harness.label
        assert harness.cli_names
        assert isinstance(harness.capabilities, HarnessCapabilities)
        assert isinstance(harness.model_cli, ModelCliMeta)
        assert isinstance(harness.mode_cli, ModeCliMeta)
        status = harness.status({"settings": {}})
        assert status["provider"] == harness.id
        assert "available" in status
        assert "commandExample" in status
        settings = harness.default_settings()
        assert isinstance(settings, dict)
        modes = harness.modes
        assert isinstance(modes, tuple)
        # Streaming vs oneshot argv should both be non-empty lists.
        oneshot = harness.build_command("ping", config={"settings": settings})
        streamed = harness.build_command(
            "ping", config={"settings": settings}, stream=True
        )
        assert isinstance(oneshot, list) and oneshot
        assert isinstance(streamed, list) and streamed


def test_registry_lookups() -> None:
    assert get_harness("missing-harness") is None
    with pytest.raises(KeyError):
        require_harness("missing-harness")
    claude = require_harness("claude-code")
    assert claude.id == "claude-code"
    assert claude.label == "Claude Code"


def test_fake_harness_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    """New harnesses can be validated the same way via the registry API."""
    reset_registry_for_tests()

    # Minimal meta so register() accepts the fake id.
    fake_meta = {
        "order": ["fake-harness"],
        "core": [],
        "harnesses": {
            "fake-harness": {
                "label": "Fake",
                "cliNames": ["fake"],
                "supportsStreamJson": True,
                "defaultSettings": {"cliPath": "fake"},
                "capabilities": HarnessCapabilities().as_dict(),
                "setupInstructions": ["Install fake."],
                "modelCli": {"flag": "--model", "wired": True},
                "modeCli": {"flag": None, "wired": False, "reason": "n/a"},
                "modes": [],
            }
        },
    }

    monkeypatch.setattr(
        "agent_cowork.adapters.registry.load_registry_meta",
        lambda: fake_meta,
    )
    # Bypass boot of real adapters.
    monkeypatch.setattr(
        "agent_cowork.adapters.registry._ensure_booted",
        lambda: None,
    )

    try:
        fake = FakeHarness()
        register(fake)
        assert get_harness("fake-harness") is fake
        assert fake.label == "Fake"
        assert fake.default_settings() == {"cliPath": "fake"}

        assert fake.status()["available"] is True
        assert fake.run_oneshot("hi")["text"] == "echo:hi"
        assert fake.build_command("x", stream=True) == [
            "fake",
            "--stream",
            "--print",
            "x",
        ]
        assert fake.discover_models()["source"] == "fake"
        assert fake.calls == ["status", "run", "build:True", "discover"]
    finally:
        # Clear before monkeypatch teardown so cache_clear still works.
        from agent_cowork.adapters import registry as reg

        reg._HARNESSES.clear()
        reg._BOOTED = False


def test_compat_provider_maps() -> None:
    from agent_cowork.adapters.base import PROVIDER_ADAPTERS, PROVIDER_RUNNERS

    for provider in registered_ids():
        assert provider in PROVIDER_ADAPTERS
        assert provider in PROVIDER_RUNNERS


def test_store_constants_follow_registry() -> None:
    from agent_cowork import store

    assert store.ALL_PROVIDERS == registered_ids()
    assert set(store.PROVIDER_LABELS) == set(registered_ids())
    for harness in all_harnesses():
        assert store.PROVIDER_LABELS[harness.id] == harness.label
        assert store.PROVIDER_CLI_NAMES[harness.id] == harness.cli_names
        assert store.default_settings(harness.id) == harness.default_settings()
