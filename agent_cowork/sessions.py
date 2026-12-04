"""Durable chat sessions stored on disk under the local data directory.

Sessions are keyed by configuration id (the sidebar “chat”). Messages live with
the session so switching harnesses keeps the same thread.
"""

from __future__ import annotations

import json
import re
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .paths import sessions_dir
from .store import PROVIDER_LABELS, load_state

_SNIPPET_PAD = 48

# System notes for harness/model switches — not real chat content.
_SWITCH_NOTE_KINDS = frozenset({"harness_switch", "model_switch"})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _is_switch_note(message: Any) -> bool:
    if not isinstance(message, dict):
        return False
    kind = message.get("kind") or "chat"
    return kind in _SWITCH_NOTE_KINDS


def _chat_messages(messages: list[Any] | None) -> list[dict[str, Any]]:
    """Messages that count as real thread content (excludes switch notes)."""
    out: list[dict[str, Any]] = []
    for message in messages or []:
        if not isinstance(message, dict) or _is_switch_note(message):
            continue
        out.append(message)
    return out


def session_has_user_message(session: dict[str, Any] | None) -> bool:
    """True once the user has sent at least one real chat message."""
    if not session:
        return False
    for message in session.get("messages") or []:
        if not isinstance(message, dict) or _is_switch_note(message):
            continue
        if message.get("role") == "user" and (message.get("kind") or "chat") == "chat":
            return True
    return False


def _session_path(session_id: str) -> Path:
    safe = session_id.replace("/", "_").replace("..", "_")
    return sessions_dir() / f"{safe}.json"


def empty_session(
    configuration_id: str,
    *,
    title: str | None = None,
    provider: str | None = None,
) -> dict[str, Any]:
    t = _now()
    return {
        "id": configuration_id,
        "configurationId": configuration_id,
        "title": title or "Chat",
        "provider": provider,
        "createdAt": t,
        "updatedAt": t,
        "messages": [],
        "harnessSwitches": [],
        # Per-provider CLI conversation / session ids for native resume
        # (e.g. Antigravity ``--conversation``). Cleared on harness switch so
        # the next provider turn uses history injection instead of a stale id.
        "harnessConversations": {},
    }


def _normalize(session: dict[str, Any], configuration_id: str) -> dict[str, Any]:
    base = empty_session(configuration_id)
    out = {**base, **session}
    out["id"] = configuration_id
    out["configurationId"] = configuration_id
    out["messages"] = list(out.get("messages") or [])
    out["harnessSwitches"] = list(out.get("harnessSwitches") or [])
    conversations = out.get("harnessConversations")
    if not isinstance(conversations, dict):
        conversations = {}
    cleaned: dict[str, str] = {}
    for key, value in conversations.items():
        provider = str(key or "").strip()
        conv_id = str(value or "").strip()
        if provider and conv_id:
            cleaned[provider] = conv_id
    out["harnessConversations"] = cleaned
    return out


def harness_conversation_id(
    configuration_id: str, provider: str
) -> str | None:
    """Return the stored CLI conversation id for ``provider``, if any."""
    session = load_session(configuration_id)
    if session is None:
        return None
    conversations = session.get("harnessConversations") or {}
    if not isinstance(conversations, dict):
        return None
    value = str(conversations.get(provider) or "").strip()
    return value or None


def set_harness_conversation_id(
    configuration_id: str,
    provider: str,
    conversation_id: str | None,
) -> dict[str, Any]:
    """Persist or clear the CLI conversation id for ``provider`` on this chat."""
    session = ensure_session(configuration_id)
    conversations = dict(session.get("harnessConversations") or {})
    value = str(conversation_id or "").strip()
    if value:
        conversations[provider] = value
    else:
        conversations.pop(provider, None)
    session["harnessConversations"] = conversations
    return save_session(session)


def clear_harness_conversations(configuration_id: str) -> dict[str, Any]:
    """Drop all native CLI conversation ids (used on harness switch)."""
    session = ensure_session(configuration_id)
    session["harnessConversations"] = {}
    return save_session(session)


def load_session(configuration_id: str) -> dict[str, Any] | None:
    path = _session_path(configuration_id)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return _normalize(data, configuration_id)


def save_session(session: dict[str, Any]) -> dict[str, Any]:
    configuration_id = session.get("configurationId") or session.get("id")
    if not configuration_id:
        raise ValueError("configurationId is required")
    root = sessions_dir()
    root.mkdir(parents=True, exist_ok=True)
    next_session = _normalize(deepcopy(session), str(configuration_id))
    next_session["updatedAt"] = _now()
    path = _session_path(str(configuration_id))
    path.write_text(json.dumps(next_session, indent=2) + "\n", encoding="utf-8")
    return next_session


def ensure_session(configuration_id: str) -> dict[str, Any]:
    existing = load_session(configuration_id)
    if existing is not None:
        return existing

    state = load_state()
    config = next(
        (c for c in state.get("configurations") or [] if c.get("id") == configuration_id),
        None,
    )
    title = (config or {}).get("name") or "Chat"
    provider = (config or {}).get("provider")
    session = empty_session(configuration_id, title=title, provider=provider)
    return save_session(session)


def delete_session(configuration_id: str) -> None:
    path = _session_path(configuration_id)
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def session_message_count(configuration_id: str) -> int:
    """Count of real chat messages (switch notes do not count).

    Used by New-chat draft reuse / prune so silent harness or model switches
    on an empty thread do not make the session look non-empty.
    """
    session = load_session(configuration_id)
    if session is None:
        return 0
    return len(_chat_messages(session.get("messages")))


def list_sessions(*, include_empty: bool = True) -> list[dict[str, Any]]:
    """Summaries for sidebar/search.

    Empty chats (no real chat messages — switch notes alone do not count) are
    omitted when ``include_empty`` is False.
    """
    root = sessions_dir()
    if not root.is_dir():
        return []
    summaries: list[dict[str, Any]] = []
    for path in root.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        cid = str(data.get("configurationId") or data.get("id") or path.stem)
        session = _normalize(data, cid)
        chatty = _chat_messages(session["messages"])
        if not include_empty and not chatty:
            continue
        last = chatty[-1] if chatty else None
        summaries.append(
            {
                "id": session["id"],
                "configurationId": session["configurationId"],
                "title": session.get("title") or "Chat",
                "provider": session.get("provider"),
                "messageCount": len(chatty),
                "updatedAt": session.get("updatedAt"),
                "createdAt": session.get("createdAt"),
                "preview": (last or {}).get("content", "")[:120] if last else "",
            }
        )
    summaries.sort(key=lambda s: s.get("updatedAt") or "", reverse=True)
    return summaries


def _title_from_content(content: str) -> str:
    line = " ".join(content.strip().split())
    if not line:
        return "Chat"
    return line[:56] + ("…" if len(line) > 56 else "")


def latest_user_content(configuration_id: str) -> str:
    """Latest real user chat message text, or empty string."""
    session = load_session(configuration_id) or ensure_session(configuration_id)
    for message in reversed(session.get("messages") or []):
        if not isinstance(message, dict):
            continue
        if (message.get("kind") or "chat") != "chat":
            continue
        if message.get("role") != "user":
            continue
        content = str(message.get("content") or "").strip()
        if content:
            return content
    return ""


def build_turn_prompt(
    configuration_id: str,
    *,
    inject_history: bool = True,
) -> str:
    """Prompt for the next adapter turn, including prior chat when present.

    Single-message threads send the latest user text alone. Multi-turn threads
    include the transcript so harness switches and later replies keep context
    when the CLI is oneshot (no native resume).

    When ``inject_history`` is False (native CLI resume via conversation id),
    only the latest user message is returned — the harness already has prior
    turns in its own session.
    """
    session = load_session(configuration_id) or ensure_session(configuration_id)
    chatty: list[dict[str, Any]] = []
    for message in session.get("messages") or []:
        if not isinstance(message, dict):
            continue
        kind = message.get("kind") or "chat"
        role = message.get("role")
        content = str(message.get("content") or "").strip()
        if not content:
            continue
        # Model switches are selection-only — never inject into the harness prompt.
        if kind == "model_switch":
            continue
        if kind == "harness_switch":
            chatty.append({"role": "system", "content": content})
            continue
        if role in {"user", "assistant"} and kind == "chat":
            chatty.append({"role": role, "content": content})

    if not chatty:
        return ""

    latest_user = next(
        (m for m in reversed(chatty) if m["role"] == "user"),
        None,
    )
    if latest_user is None:
        return chatty[-1]["content"]

    if not inject_history:
        return latest_user["content"]

    prior = [m for m in chatty if m is not latest_user]
    # Drop trailing system notes after the latest user (shouldn't happen).
    if not prior:
        return latest_user["content"]

    lines: list[str] = [
        "Continue this conversation. Prior messages for context:",
        "",
    ]
    for message in prior:
        role = message["role"]
        if role == "user":
            label = "User"
        elif role == "assistant":
            label = "Assistant"
        else:
            label = "System"
        lines.append(f"{label}: {message['content']}")
        lines.append("")
    lines.append("Respond to the latest user message:")
    lines.append(latest_user["content"])
    return "\n".join(lines).strip()


def append_message(
    configuration_id: str,
    *,
    role: str,
    content: str,
    provider: str | None = None,
    kind: str = "chat",
    thinking: str | None = None,
    tokens_in: int | None = None,
    tokens_out: int | None = None,
    spent: float | None = None,
    currency: str | None = None,
) -> dict[str, Any]:
    if role not in {"user", "assistant", "system"}:
        raise ValueError("role must be user, assistant, or system")
    text = (content or "").strip()
    if not text:
        raise ValueError("content is required")

    session = ensure_session(configuration_id)
    message: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "role": role,
        "content": text,
        "createdAt": _now(),
        "provider": provider or session.get("provider"),
        "kind": kind,
    }
    thinking_text = (thinking or "").strip()
    if thinking_text:
        message["thinking"] = thinking_text
    if tokens_in is not None:
        message["tokensIn"] = int(tokens_in)
    if tokens_out is not None:
        message["tokensOut"] = int(tokens_out)
    if spent is not None:
        message["spent"] = float(spent)
        message["currency"] = (currency or "USD").strip() or "USD"
    elif currency:
        message["currency"] = currency.strip()
    session["messages"].append(message)
    # Active harness is owned by user turns and explicit switch_harness.
    # Assistant replies must not undo a mid-stream harness switch (the in-flight
    # turn still records its own provider on the message).
    if provider and role != "assistant":
        session["provider"] = provider
    # Always retitle from the latest human message (sidebar + header).
    if role == "user":
        session["title"] = _title_from_content(text)
    return save_session(session)


def switch_harness(
    configuration_id: str,
    *,
    to_provider: str,
    from_provider: str | None = None,
) -> dict[str, Any]:
    """Keep the same message thread; record the harness change.

    On threads with no user messages yet, the switch is silent: update the
    session provider only — do not append a “switched” system note (so New chat
    draft reuse still treats the session as empty).
    """
    session = ensure_session(configuration_id)
    previous = from_provider or session.get("provider")
    if previous == to_provider:
        session["provider"] = to_provider
        return save_session(session)

    session["harnessSwitches"].append(
        {
            "fromProvider": previous,
            "toProvider": to_provider,
            "at": _now(),
        }
    )
    session["provider"] = to_provider
    # Drop native CLI conversation ids so the next harness turn cold-starts
    # with history injection (cross-harness context) instead of resuming a
    # vendor session that never saw the other harness's replies.
    session["harnessConversations"] = {}

    if not session_has_user_message(session):
        # Drop any leftover switch notes so the draft stays visually empty.
        session["messages"] = _chat_messages(session.get("messages"))
        return save_session(session)

    label_from = PROVIDER_LABELS.get(previous or "", previous or "none")
    label_to = PROVIDER_LABELS.get(to_provider, to_provider)
    session["messages"].append(
        {
            "id": str(uuid.uuid4()),
            "role": "system",
            "content": f"Switched harness from {label_from} to {label_to}. Conversation history carried over.",
            "createdAt": _now(),
            "provider": to_provider,
            "kind": "harness_switch",
        }
    )
    return save_session(session)


def _snippet(text: str, match: re.Match[str]) -> str:
    start = max(0, match.start() - _SNIPPET_PAD)
    end = min(len(text), match.end() + _SNIPPET_PAD)
    chunk = text[start:end].replace("\n", " ")
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(text) else ""
    return f"{prefix}{chunk}{suffix}"


def search_messages(query: str, *, limit: int = 40) -> dict[str, Any]:
    q = (query or "").strip()
    if not q:
        return {"query": q, "hits": []}

    pattern = re.compile(re.escape(q), re.IGNORECASE)
    hits: list[dict[str, Any]] = []
    root = sessions_dir()
    if not root.is_dir():
        return {"query": q, "hits": []}

    state = load_state()
    configs_by_id = {
        str(c.get("id")): c
        for c in (state.get("configurations") or [])
        if isinstance(c, dict) and c.get("id")
    }

    for path in root.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        cid = str(data.get("configurationId") or data.get("id") or path.stem)
        session = _normalize(data, cid)
        title = session.get("title") or "Chat"
        workspace = (configs_by_id.get(cid) or {}).get("workspacePath")
        for message in session["messages"]:
            content = str(message.get("content") or "")
            match = pattern.search(content)
            if not match:
                continue
            hits.append(
                {
                    "sessionId": session["id"],
                    "configurationId": session["configurationId"],
                    "sessionTitle": title,
                    "messageId": message.get("id"),
                    "role": message.get("role"),
                    "provider": message.get("provider"),
                    "workspacePath": workspace,
                    "snippet": _snippet(content, match),
                    "createdAt": message.get("createdAt"),
                }
            )
            if len(hits) >= limit:
                hits.sort(key=lambda h: h.get("createdAt") or "", reverse=True)
                return {"query": q, "hits": hits}

    hits.sort(key=lambda h: h.get("createdAt") or "", reverse=True)
    return {"query": q, "hits": hits[:limit]}
