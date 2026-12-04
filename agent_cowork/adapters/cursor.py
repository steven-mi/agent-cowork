"""Cursor Agent harness — `cursor-agent --print` / `agent -p` headless mode."""

from __future__ import annotations

import os
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

from .cli_model import append_model_flag
from .protocol import Harness
from .session_ids import conversation_id_from_config, extract_conversation_id
from .spawn import (
    extract_text_payload,
    is_conversation_only,
    resolve_run_cwd,
    run_command,
)

# Prefer cursor-agent: bare `agent` collides with unrelated tools.
DEFAULT_BINARIES = ("cursor-agent", "agent")

# Never pass these — some installed builds reject them with
# `error: unknown option '--trust'` even though newer builds list --trust in --help.
_BANNED_FLAGS = frozenset({"--trust"})


def is_cursor_app_bundled_cli(path: str | Path) -> bool:
    """True for Cursor IDE / agent-worker nested CLIs — not a user install.

    Example (macOS): ``…/Application Support/Cursor/User/globalStorage/
    anysphere.cursor-agent-worker/agent-cli/…/cursor-agent``.
    Those binaries can appear on PATH when Agent Cowork is launched from a
    Cursor worker, but they are not a standalone ``curl https://cursor.com/install``
    install and must not count as “detected”.
    """
    norm = Path(path).expanduser().as_posix().lower().replace("\\", "/")
    if "anysphere.cursor-agent-worker" in norm:
        return True
    parts = [p for p in norm.split("/") if p]
    if "agent-cli" not in parts:
        return False
    joined = "/".join(parts)
    if "application support/cursor/" in joined:
        return True
    if "/cursor/user/globalstorage/" in f"/{joined}/":
        return True
    # Windows-style Roaming/Local Cursor trees.
    if "/appdata/roaming/cursor/" in f"/{joined}/" or "/appdata/local/cursor/" in f"/{joined}/":
        return True
    return False


def _which_all(name: str) -> list[str]:
    """Return every PATH hit for ``name`` (in PATH order), not just the first.

    ``shutil.which`` alone is not enough: when Agent Cowork is launched from a
    Cursor worker, the app-bundled agent-cli is often prepended on PATH ahead of
    a real ``~/.local/bin`` install. We must walk past skipped bundled hits.
    """
    results: list[str] = []
    seen: set[str] = set()
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        if not directory:
            continue
        found = shutil.which(name, path=directory)
        if not found:
            continue
        try:
            key = str(Path(found).resolve())
        except OSError:
            key = found
        if key in seen:
            continue
        seen.add(key)
        results.append(found)
    return results


def which_user_cursor_cli() -> str | None:
    """Return a user-installed ``cursor-agent`` / ``agent`` on PATH, if any.

    Ignores Cursor app-bundled agent-cli trees. Prefer ``cursor-agent`` so a
    generic ``agent`` binary from another tool is less likely to win. Walks
    every PATH entry so a bundled hit does not hide a later user install.
    """
    for name in DEFAULT_BINARIES:
        for found in _which_all(name):
            if not is_cursor_app_bundled_cli(found):
                return found
    return None


def _basename_ok(name: str) -> bool:
    base = Path(name).name.lower()
    allowed = {item.lower() for item in DEFAULT_BINARIES}
    if base in allowed:
        return True
    return any(base.startswith(f"{item.lower()}-") for item in DEFAULT_BINARIES)


def resolve_binary_for(config: dict[str, Any] | None = None) -> str | None:
    """Resolve Cursor CLI: explicit profile path, else user-installed PATH binary.

    Explicit ``settings.agentPath`` / ``cliPath`` values the user configured are
    honored even when they point at an unusual location. PATH discovery never
    accepts the Cursor app-bundled agent-cli — and keeps searching PATH after
    skipping a bundled hit so ``~/.local/bin`` installs still win.
    """
    settings = (config or {}).get("settings") or {}
    seen: set[str] = set()
    for key in ("agentPath", "cliPath"):
        custom = str(settings.get(key) or "").strip()
        if not custom or custom in seen or not _basename_ok(custom):
            continue
        seen.add(custom)
        path = Path(custom).expanduser()
        if path.is_file() and os.access(path, os.X_OK):
            # Explicit configured path — user chose it.
            return str(path)
        # Bare name / relative token: walk PATH, skipping app-bundled hits.
        if Path(custom).name == custom:
            for found in _which_all(custom):
                if not is_cursor_app_bundled_cli(found):
                    return found
            continue
        found = shutil.which(custom)
        if found and not is_cursor_app_bundled_cli(found):
            return found
    return which_user_cursor_cli()


@lru_cache(maxsize=8)
def _help_text(binary: str) -> str:
    try:
        completed = subprocess.run(
            [binary, "--help"],
            check=False,
            capture_output=True,
            text=True,
            timeout=4,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return f"{completed.stdout or ''}\n{completed.stderr or ''}"


def _help_mentions(help_text: str, flag: str) -> bool:
    """True when ``flag`` appears as its own token in help text (not a substring)."""
    for raw_line in help_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # Typical: `-f, --force` or `--output-format <format>`
        tokens = line.replace(",", " ").split()
        if flag in tokens:
            return True
    return False


def _supports(binary: str, flag: str) -> bool:
    if flag in _BANNED_FLAGS:
        return False
    help_text = _help_text(binary)
    if not help_text.strip():
        # Unknown binary help — only allow the oldest common flags.
        return flag in {
            "--print",
            "-p",
            "--output-format",
            "--force",
            "-f",
            "--resume",
            "--continue",
        }
    return _help_mentions(help_text, flag)


def build_command(
    prompt: str,
    *,
    config: dict[str, Any] | None = None,
    output_format: str = "text",
) -> list[str]:
    cfg = config or {}
    settings = cfg.get("settings") or {}
    binary = (
        resolve_binary_for(cfg)
        or str(settings.get("agentPath") or settings.get("cliPath") or DEFAULT_BINARIES[0])
    )
    fmt = str(settings.get("outputFormat") or output_format or "text").strip() or "text"

    # Minimal headless argv. --trust is intentionally never added.
    cmd: list[str] = [binary]
    if _supports(binary, "--print") or _supports(binary, "-p"):
        cmd.append("--print")
    if _supports(binary, "--output-format"):
        cmd.extend(["--output-format", fmt])
    cmd = append_model_flag(cmd, cfg)

    from agent_cowork.modes import resolve_mode

    conversation_only = is_conversation_only(cfg)
    # Official: --mode plan|ask; agent is the default when the flag is omitted.
    mode = resolve_mode({**cfg, "provider": "cursor"})
    if conversation_only:
        # Ask + sandbox against empty temp workspace; never --force.
        # No-folder always forces ask for safety (overrides plan/agent).
        if _supports(binary, "--mode"):
            cmd.extend(["--mode", "ask"])
        if _supports(binary, "--sandbox"):
            cmd.extend(["--sandbox", "enabled"])
    else:
        if mode in {"plan", "ask"} and _supports(binary, "--mode"):
            cmd.extend(["--mode", mode])
        elif settings.get("force", True) and (
            _supports(binary, "--force") or _supports(binary, "-f")
        ):
            # Auto-approve tool use when a project folder is selected (agent mode).
            cmd.append("--force")

    if (
        fmt in {"stream-json", "streaming-json"}
        and settings.get("streamPartial", True)
        and _supports(binary, "--stream-partial-output")
    ):
        cmd.append("--stream-partial-output")

    # Always pass an explicit workspace — project folder or empty no-folder dir.
    if _supports(binary, "--workspace"):
        cmd.extend(["--workspace", resolve_run_cwd(cfg)])

    # Cursor has no multi-turn stdin API — resume the prior chat id per turn.
    conversation_id = conversation_id_from_config(cfg)
    if conversation_id and _supports(binary, "--resume"):
        cmd.extend(["--resume", conversation_id])

    # Final safety: strip banned flags if anything reintroduced them.
    cmd = [part for part in cmd if part not in _BANNED_FLAGS]
    cmd.append(prompt)
    return cmd


def adapter_status(config: dict[str, Any] | None = None) -> dict[str, Any]:
    binary = resolve_binary_for(config)
    example = build_command(
        "In one sentence, what is a git rebase?",
        config=config
        or {"settings": {"agentPath": binary or DEFAULT_BINARIES[0]}},
    )
    if binary:
        return {
            "provider": "cursor",
            "available": True,
            "binary": binary,
            "commandExample": example,
            "message": (
                "Cursor Agent CLI found. Headless runs use "
                "`cursor-agent --print --output-format text` (never `--trust`)."
            ),
        }
    return {
        "provider": "cursor",
        "available": False,
        "binary": None,
        "commandExample": example,
        "message": (
            "cursor-agent/agent not on PATH. Install the Cursor agent CLI yourself "
            "(`curl https://cursor.com/install -fsS | bash`), ensure it is on PATH "
            "(often ~/.local/bin), then sign in — or set settings.agentPath to that "
            "binary. Agent Cowork does not install the CLI. The Cursor app’s bundled "
            "agent-cli is not enough."
        ),
    }


def _cursor_env(config: dict[str, Any] | None) -> dict[str, str] | None:
    """Pass a stored profile API key as CURSOR_API_KEY when the process env lacks one."""
    if os.environ.get("CURSOR_API_KEY", "").strip():
        return None
    cfg = config or {}
    cid = str(cfg.get("id") or "").strip()
    if not cid:
        return None
    try:
        from agent_cowork.secrets import read_secret
    except ImportError:
        return None
    key = (read_secret(f"{cid}-apiKey") or "").strip()
    if not key:
        return None
    return {"CURSOR_API_KEY": key}


def run_oneshot(
    prompt: str,
    *,
    config: dict[str, Any] | None = None,
    timeout: float | None = 600.0,
) -> dict[str, Any]:
    status = adapter_status(config)
    if not status["available"]:
        return {
            "ok": False,
            "error": status["message"],
            "command": status["commandExample"],
            "text": "",
        }
    cmd = build_command(prompt, config=config)
    if "--trust" in cmd:
        return {
            "ok": False,
            "error": "internal error: refused to spawn cursor-agent with --trust",
            "command": cmd,
            "text": "",
            "provider": "cursor",
        }
    result = run_command(
        cmd,
        cwd=resolve_run_cwd(config),
        timeout=timeout,
        env=_cursor_env(config),
    )
    text = extract_text_payload(result.get("text") or "")
    conversation_id = None
    stdout = str(result.get("stdout") or result.get("text") or "")
    if stdout.strip().startswith("{"):
        try:
            import json

            payload = json.loads(stdout)
        except (json.JSONDecodeError, ValueError):
            payload = None
        if isinstance(payload, dict):
            conversation_id = extract_conversation_id(payload)
    out = {
        **result,
        "ok": bool(result.get("ok")) and bool(text),
        "text": text,
        "provider": "cursor",
    }
    if conversation_id:
        out["conversationId"] = conversation_id
    return out


class CursorHarness(Harness):
    """Harness plugin entry for Cursor Agent CLI."""

    id = "cursor"
    # No long-lived stdin API — oneshot ``--resume <chatId>`` between turns.
    supports_oneshot_resume = True

    def status(self, config: dict[str, Any] | None = None) -> dict[str, Any]:
        return adapter_status(config)

    def build_command(
        self,
        prompt: str,
        *,
        config: dict[str, Any] | None = None,
        stream: bool = False,
    ) -> list[str]:
        cfg = dict(config or {})
        if stream:
            settings = dict(cfg.get("settings") or {})
            settings["outputFormat"] = "stream-json"
            cfg["settings"] = settings
            return build_command(prompt, config=cfg, output_format="stream-json")
        return build_command(prompt, config=cfg)

    def run_oneshot(
        self,
        prompt: str,
        *,
        config: dict[str, Any] | None = None,
        timeout: float | None = 600.0,
    ) -> dict[str, Any]:
        return run_oneshot(prompt, config=config, timeout=timeout)

    def discover_models(
        self, config: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        from agent_cowork.model_discovery import discover_cursor

        return discover_cursor(config)

    def stream_env(
        self, config: dict[str, Any] | None = None
    ) -> dict[str, str] | None:
        return _cursor_env(config)

    def format_error(self, error: str | None) -> str | None:
        text = (error or "").strip()
        lower = text.lower()
        if (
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
        return None

    def display_mode_id(self, mode: str | None) -> str:
        value = (mode or "").strip()
        if not value or value in {"default", "agent"}:
            return "agent"
        return value

    def normalize_mode_for_storage(self, mode: str | None) -> str | None:
        value = (mode or "").strip()
        if not value or value in {"default", "agent"}:
            return None
        return value

    def sync_mode_settings(self, config: dict[str, Any]) -> dict[str, Any]:
        next_cfg = dict(config)
        settings = dict(next_cfg.get("settings") or {})
        raw = next_cfg.get("mode")
        if raw is None or str(raw).strip() == "":
            raw = settings.get("mode")
        stored = self.normalize_mode_for_storage(
            None if raw is None else str(raw)
        )
        if stored is None:
            next_cfg.pop("mode", None)
        else:
            next_cfg["mode"] = stored
        settings["mode"] = stored or "agent"
        next_cfg["settings"] = settings
        return next_cfg
