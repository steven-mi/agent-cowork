"""Live harness model discovery via vendor CLIs / APIs.

Each provider has a preferred query path. Failures fall back to the static
catalogs in ``models.HARNESS_MODELS`` so the picker stays usable offline.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .models import models_for_provider
from .paths import home

_ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_CLI_TIMEOUT = 20.0

# Documented Claude Code aliases (always offered; CLI has no `models` subcommand).
_CLAUDE_ALIASES: list[dict[str, str]] = [
    {"id": "default", "label": "Default"},
    {"id": "best", "label": "Best (alias)"},
    {"id": "fable", "label": "Fable (alias)"},
    {"id": "sonnet", "label": "Sonnet (alias)"},
    {"id": "opus", "label": "Opus (alias)"},
    {"id": "haiku", "label": "Haiku (alias)"},
    {"id": "sonnet[1m]", "label": "Sonnet 1M (alias)"},
    {"id": "opus[1m]", "label": "Opus 1M (alias)"},
    {"id": "opusplan", "label": "Opus plan (alias)"},
]


def _strip_ansi(text: str) -> str:
    return _ANSI_RE.sub("", text)


def _default_row() -> dict[str, str]:
    return {"id": "default", "label": "Default"}


def _dedupe(options: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for row in options:
        mid = str(row.get("id") or "").strip()
        if not mid or mid in seen:
            continue
        seen.add(mid)
        label = str(row.get("label") or mid).strip() or mid
        out.append({"id": mid, "label": label})
    return out


def _with_default(options: list[dict[str, str]]) -> list[dict[str, str]]:
    rows = _dedupe(options)
    if not any(r["id"] == "default" for r in rows):
        rows = [_default_row(), *rows]
    else:
        # Keep Default first.
        head = [r for r in rows if r["id"] == "default"]
        rest = [r for r in rows if r["id"] != "default"]
        rows = [*head, *rest]
    return rows


def _resolve_binary(
    config: dict[str, Any] | None,
    *candidates: str,
) -> str | None:
    settings = (config or {}).get("settings") or {}
    custom = str(settings.get("cliPath") or "").strip()
    names = [custom, *candidates] if custom else list(candidates)
    for name in names:
        if not name:
            continue
        path = Path(name)
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
        found = shutil.which(name)
        if found:
            return found
    return None


def _run_cli(
    cmd: list[str],
    *,
    env: dict[str, str] | None = None,
    timeout: float = _CLI_TIMEOUT,
) -> tuple[int, str, str]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    try:
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=merged_env,
            stdin=subprocess.DEVNULL,
            check=False,
        )
    except FileNotFoundError:
        return 127, "", f"not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", "timed out"
    except OSError as exc:
        return 1, "", str(exc)
    return (
        completed.returncode,
        _strip_ansi(completed.stdout or ""),
        _strip_ansi(completed.stderr or ""),
    )


def _fallback(
    provider: str,
    *,
    query: str,
    error: str | None = None,
) -> dict[str, Any]:
    return {
        "provider": provider,
        "options": models_for_provider(provider),
        "source": "fallback",
        "query": query,
        "error": error,
        "live": False,
    }


def _claude_config_dir() -> Path:
    override = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    return home(".claude")


def _claude_oauth_token() -> str | None:
    for key in (
        "CLAUDE_CODE_OAUTH_TOKEN",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_OAUTH_TOKEN",
    ):
        value = os.environ.get(key, "").strip()
        if value:
            return value
    cred_path = _claude_config_dir() / ".credentials.json"
    try:
        data = json.loads(cred_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    oauth = data.get("claudeAiOauth") or data.get("oauth") or {}
    if isinstance(oauth, dict):
        token = str(oauth.get("accessToken") or oauth.get("access_token") or "").strip()
        if token:
            return token
    token = str(data.get("accessToken") or "").strip()
    return token or None


def _claude_api_key() -> str | None:
    for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY_HELPER"):
        value = os.environ.get(key, "").strip()
        if value:
            return value
    cred_path = _claude_config_dir() / ".credentials.json"
    try:
        data = json.loads(cred_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    for key in ("apiKey", "api_key"):
        value = str(data.get(key) or "").strip()
        if value:
            return value
    return None


def _fetch_anthropic_models() -> tuple[list[dict[str, str]] | None, str, str | None]:
    """GET /v1/models — Claude Code has no `claude models` CLI yet."""
    api_key = _claude_api_key()
    oauth = None if api_key else _claude_oauth_token()
    if not api_key and not oauth:
        return None, "GET https://api.anthropic.com/v1/models", "no Anthropic credentials"

    base = (
        os.environ.get("ANTHROPIC_BASE_URL", "").strip().rstrip("/")
        or "https://api.anthropic.com"
    )
    url = f"{base}/v1/models?limit=1000"
    headers = {
        "anthropic-version": "2023-06-01",
        "accept": "application/json",
        "user-agent": "agent-cowork/uad",
    }
    if api_key:
        headers["x-api-key"] = api_key
        query = f"GET {url} (x-api-key)"
    else:
        headers["Authorization"] = f"Bearer {oauth}"
        headers["anthropic-beta"] = "oauth-2025-04-20"
        query = f"GET {url} (OAuth bearer)"

    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")[:200]
        except Exception:
            pass
        return None, query, f"HTTP {exc.code}: {body or exc.reason}"
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return None, query, str(exc)

    # Claude Code accepts documented aliases + full Claude model names.
    # Keep non-Claude Anthropic API rows out of the picker.
    rows: list[dict[str, str]] = list(_CLAUDE_ALIASES)
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list):
        return None, query, "unexpected /v1/models payload"
    for item in data:
        if not isinstance(item, dict):
            continue
        mid = str(item.get("id") or "").strip()
        if not mid or not mid.startswith("claude-"):
            continue
        label = str(item.get("display_name") or item.get("displayName") or mid).strip()
        rows.append({"id": mid, "label": label or mid})
    return _with_default(rows), query, None


def discover_claude_code(config: dict[str, Any] | None = None) -> dict[str, Any]:
    del config  # credentials come from env / ~/.claude
    options, query, error = _fetch_anthropic_models()
    if options:
        return {
            "provider": "claude-code",
            "options": options,
            "source": "anthropic_api",
            "query": query,
            "error": None,
            "live": True,
        }
    return _fallback("claude-code", query=query, error=error)


def _parse_codex_models(payload: Any) -> list[dict[str, str]]:
    models = []
    if isinstance(payload, dict):
        models = payload.get("models") or []
    elif isinstance(payload, list):
        models = payload
    if not isinstance(models, list):
        return []

    visible: list[dict[str, str]] = []
    hidden: list[dict[str, str]] = []
    for item in models:
        if not isinstance(item, dict):
            continue
        slug = str(
            item.get("slug") or item.get("id") or item.get("model") or ""
        ).strip()
        if not slug:
            continue
        label = str(
            item.get("display_name")
            or item.get("displayName")
            or item.get("name")
            or slug
        ).strip() or slug
        visibility = str(item.get("visibility") or "list").strip().lower()
        row = {"id": slug, "label": label}
        if visibility == "hide":
            hidden.append(row)
        else:
            visible.append(row)
    # Prefer picker-visible models, then the rest of the catalog.
    return _with_default([*visible, *hidden])


def discover_codex(config: dict[str, Any] | None = None) -> dict[str, Any]:
    binary = _resolve_binary(config, "codex")
    query = "codex debug models"
    if not binary:
        return _fallback("codex", query=query, error="codex not on PATH")

    # Live refresh first; bundled catalog if offline / unauthenticated.
    last_err = "empty model catalog"
    for args, source in (
        ([binary, "debug", "models"], "codex_debug_models"),
        ([binary, "debug", "models", "--bundled"], "codex_debug_models_bundled"),
    ):
        code, stdout, stderr = _run_cli(args)
        query = f"{Path(binary).name} {' '.join(args[1:])}"
        if code != 0 or not stdout.strip():
            last_err = (stderr or stdout or f"exit {code}").strip()[:300]
            continue
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError:
            last_err = "invalid JSON from codex debug models"
            continue
        options = _parse_codex_models(payload)
        if options and len(options) > 1:
            return {
                "provider": "codex",
                "options": options,
                "source": source,
                "query": query,
                "error": None,
                "live": True,
            }
        last_err = "empty model catalog"

    return _fallback("codex", query=query, error=last_err)


_CURSOR_DASH_RE = re.compile(r"\s+[–—-]\s+")  # hyphen / en-dash / em-dash


def _parse_cursor_models(text: str) -> list[dict[str, str]]:
    """Parse ``agent models`` / ``--list-models`` text catalogs.

    Cursor chalk-colors the id and wraps ``- label`` in dim sequences. Callers
    must ANSI-strip first (``_run_cli`` does). Rows look like::

        auto - Auto (default)
        composer-2 - Composer 2
    """
    rows: list[dict[str, str]] = []
    for raw in _strip_ansi(text).splitlines():
        line = raw.strip()
        if not line or line.lower() in {"available models", "available models:"}:
            continue
        if line.lower().startswith("tip:"):
            continue
        # Tolerate bullet prefixes some wrappers add.
        if line.startswith(("- ", "* ")):
            line = line[2:].strip()
        # Legacy one-liner: "Available models: a, b, c"
        if line.lower().startswith("available models:"):
            payload = line.split(":", 1)[1]
            for token in payload.split(","):
                mid = token.strip()
                if mid and " " not in mid:
                    rows.append({"id": mid, "label": mid})
            continue
        match = _CURSOR_DASH_RE.search(line)
        if not match:
            continue
        mid = line[: match.start()].strip()
        label = line[match.end() :].strip()
        if not mid or " " in mid:
            continue
        # Drop "(current, default)" style annotations from the display label.
        if "(" in label:
            label = label[: label.index("(")].strip() or mid
        rows.append({"id": mid, "label": label or mid})
    return _with_default(rows)


def _cursor_discovery_env(config: dict[str, Any] | None) -> dict[str, str]:
    """Env for ``agent models``: profile API key + plain (non-chalk) text."""
    from .adapters import cursor as cursor_adapter

    env: dict[str, str] = {
        # Chalk otherwise wraps ``- label`` so the literal `` - `` separator
        # disappears until ANSI is stripped; force plain text for reliability.
        "NO_COLOR": "1",
        "FORCE_COLOR": "0",
    }
    extra = cursor_adapter._cursor_env(config)  # noqa: SLF001 — shared adapter helper
    if extra:
        env.update(extra)
    return env


def discover_cursor(config: dict[str, Any] | None = None) -> dict[str, Any]:
    # Prefer user-installed cursor-agent; never the Cursor app-bundled agent-cli.
    from .adapters import cursor as cursor_adapter

    binary = cursor_adapter.resolve_binary_for(config)
    query = "cursor-agent --list-models"
    if not binary:
        return _fallback(
            "cursor",
            query=query,
            error=(
                "cursor-agent/agent not on PATH (install the standalone Cursor "
                "agent CLI; app-bundled agent-cli is ignored)"
            ),
        )

    name = Path(binary).name
    # Prefer --list-models first: older builds may treat a bare ``models``
    # token as a prompt and hang until timeout (OmniRoute / Cursor CLI notes).
    attempts = (
        [binary, "--list-models"],
        [binary, "models"],
    )
    cli_env = _cursor_discovery_env(config)
    last_err = "no model rows"
    for args in attempts:
        code, stdout, stderr = _run_cli(args, env=cli_env)
        query = f"{name} {' '.join(args[1:])}"
        combined = f"{stdout}\n{stderr}"
        lower = combined.lower()
        if (
            "authentication required" in lower
            or "authentication failed" in lower
            or ("agent login" in lower and "required" in lower)
        ):
            last_err = "authentication required (run agent login)"
            continue
        # Prefer stdout; some builds leak the catalog onto stderr.
        options = _parse_cursor_models(stdout) or _parse_cursor_models(combined)
        if options and len(options) > 1:
            return {
                "provider": "cursor",
                "options": options,
                "source": "cursor_cli_models",
                "query": query,
                "error": None,
                "live": True,
            }
        if code != 0:
            last_err = (stderr or stdout or f"exit {code}").strip()[:300]
        elif not options or len(options) <= 1:
            last_err = "empty or unparsed model list"
    return _fallback("cursor", query=query, error=last_err)


def _parse_agy_models(text: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.lower().startswith(("available", "tip:", "usage:", "error")):
            continue
        # "slug   Display Name" or "slug Display Name"
        parts = re.split(r"\s{2,}|\t+", line, maxsplit=1)
        if len(parts) == 1:
            # Single-space split: first token is slug if it looks like one.
            tokens = line.split(None, 1)
            if len(tokens) < 2:
                continue
            mid, label = tokens[0], tokens[1]
        else:
            mid, label = parts[0].strip(), parts[1].strip()
        if not mid or not re.match(r"^[A-Za-z0-9][A-Za-z0-9._:+/-]*$", mid):
            continue
        rows.append({"id": mid, "label": label or mid})
    return _with_default(rows)


def discover_antigravity(config: dict[str, Any] | None = None) -> dict[str, Any]:
    binary = _resolve_binary(config, "agy")
    query = "agy models"
    if not binary:
        return _fallback("antigravity", query=query, error="agy not on PATH")

    code, stdout, stderr = _run_cli([binary, "models"])
    query = f"{Path(binary).name} models"
    options = _parse_agy_models(stdout)
    if options and len(options) > 1:
        return {
            "provider": "antigravity",
            "options": options,
            "source": "agy_models",
            "query": query,
            "error": None,
            "live": True,
        }
    err = (stderr or stdout or f"exit {code}").strip()[:300] or "empty model list"
    return _fallback("antigravity", query=query, error=err)


def discover_models(
    provider: str,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    from .adapters.registry import get_harness

    harness = get_harness(provider)
    if harness is None:
        return _fallback(
            provider,
            query="(unsupported)",
            error=f"unsupported provider: {provider}",
        )
    try:
        return harness.discover_models(config)
    except Exception as exc:  # noqa: BLE001 — never break the picker
        return _fallback(provider, query=provider, error=str(exc)[:300])


def discover_all_models(
    configs_by_provider: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Return live-or-fallback catalogs for every known harness."""
    from .adapters.registry import registered_ids

    configs_by_provider = configs_by_provider or {}
    models: dict[str, list[dict[str, str]]] = {}
    meta: dict[str, dict[str, Any]] = {}
    for provider in registered_ids():
        result = discover_models(provider, configs_by_provider.get(provider))
        models[provider] = list(result.get("options") or [])
        meta[provider] = {
            "source": result.get("source"),
            "query": result.get("query"),
            "live": bool(result.get("live")),
            "error": result.get("error"),
        }
    return {"models": models, "discovery": meta}
