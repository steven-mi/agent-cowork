"""Long-lived harness processes that append turns over stdin.

Prefer this over oneshot ``--resume`` when a CLI supports
``--input-format stream-json`` (Antigravity, Claude Code). Cursor and Codex
have no multi-turn stdin API — those stay on oneshot resume in ``stream_adapter``.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from .registry import get_harness
from .session_ids import extract_conversation_id
from .spawn import resolve_run_cwd
from .stream import parse_stream_line

# Idle processes are reaped so a quiet chat does not pin a CLI forever.
_IDLE_TTL_SECONDS = 30 * 60
_TURN_TIMEOUT_SECONDS = 600.0


@dataclass
class LiveSession:
    key: tuple[str, str]
    provider: str
    configuration_id: str
    fingerprint: tuple[Any, ...]
    process: subprocess.Popen[str]
    command: list[str]
    lock: threading.Lock = field(default_factory=threading.Lock)
    last_used: float = field(default_factory=time.monotonic)
    conversation_id: str | None = None
    started: bool = False
    _stderr_thread: threading.Thread | None = None
    _stderr_chunks: list[str] = field(default_factory=list)

    def alive(self) -> bool:
        return self.process.poll() is None

    def touch(self) -> None:
        self.last_used = time.monotonic()

    def close(self) -> None:
        proc = self.process
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        except OSError:
            pass
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=2)
        except OSError:
            pass


class LiveRunnerPool:
    """Process pool keyed by ``(configuration_id, provider)``."""

    def __init__(self) -> None:
        self._sessions: dict[tuple[str, str], LiveSession] = {}
        self._lock = threading.Lock()

    def has_active(
        self,
        configuration_id: str,
        provider: str,
        *,
        fingerprint: tuple[Any, ...] | None = None,
    ) -> bool:
        key = (configuration_id, provider)
        with self._lock:
            session = self._sessions.get(key)
            if session is None or not session.alive() or not session.started:
                return False
            if fingerprint is not None and session.fingerprint != fingerprint:
                return False
            return True

    def stop(
        self,
        configuration_id: str,
        provider: str | None = None,
    ) -> None:
        with self._lock:
            if provider is None:
                keys = [k for k in self._sessions if k[0] == configuration_id]
            else:
                keys = [(configuration_id, provider)]
            for key in keys:
                session = self._sessions.pop(key, None)
                if session is not None:
                    session.close()

    def stop_all(self) -> None:
        with self._lock:
            sessions = list(self._sessions.values())
            self._sessions.clear()
        for session in sessions:
            session.close()

    def reap_idle(self, *, ttl: float = _IDLE_TTL_SECONDS) -> None:
        now = time.monotonic()
        with self._lock:
            stale = [
                key
                for key, session in self._sessions.items()
                if (now - session.last_used) > ttl or not session.alive()
            ]
            dead = [self._sessions.pop(key) for key in stale]
        for session in dead:
            session.close()

    def stream_turn(
        self,
        *,
        configuration_id: str,
        provider: str,
        prompt: str,
        config: dict[str, Any] | None = None,
        timeout: float | None = _TURN_TIMEOUT_SECONDS,
    ) -> Iterator[dict[str, Any]]:
        """Send one user turn to a live process; yield UI stream events + done."""
        self.reap_idle()
        harness = get_harness(provider)
        if harness is None or not harness.supports_live_stdin:
            yield {
                "type": "done",
                "ok": False,
                "provider": provider,
                "text": "",
                "error": f"{provider} does not support a long-lived stdin session",
                "command": [],
            }
            return

        fingerprint = harness.live_fingerprint(config)
        key = (configuration_id, provider)
        session = self._ensure_session(
            key=key,
            provider=provider,
            configuration_id=configuration_id,
            fingerprint=fingerprint,
            config=config,
        )
        if session is None:
            yield {
                "type": "done",
                "ok": False,
                "provider": provider,
                "text": "",
                "error": f"Failed to start long-lived {provider} process",
                "command": [],
            }
            return

        with session.lock:
            session.touch()
            yield from self._run_turn(session, harness, prompt, config, timeout)

    def _ensure_session(
        self,
        *,
        key: tuple[str, str],
        provider: str,
        configuration_id: str,
        fingerprint: tuple[Any, ...],
        config: dict[str, Any] | None,
    ) -> LiveSession | None:
        with self._lock:
            existing = self._sessions.get(key)
            if (
                existing is not None
                and existing.alive()
                and existing.fingerprint == fingerprint
            ):
                return existing
            if existing is not None:
                self._sessions.pop(key, None)
                existing.close()

        harness = get_harness(provider)
        if harness is None:
            return None
        cmd = harness.build_live_command(config=config)
        if not cmd:
            return None
        cwd = resolve_run_cwd(config)
        env = os.environ.copy()
        extra = harness.stream_env(config)
        if extra:
            env.update(extra)
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                cwd=cwd,
                env=env,
            )
        except (OSError, FileNotFoundError):
            return None

        session = LiveSession(
            key=key,
            provider=provider,
            configuration_id=configuration_id,
            fingerprint=fingerprint,
            process=proc,
            command=cmd,
        )

        def _drain_stderr() -> None:
            assert proc.stderr is not None
            try:
                for line in proc.stderr:
                    session._stderr_chunks.append(line)
            except OSError:
                pass

        session._stderr_thread = threading.Thread(
            target=_drain_stderr, name=f"live-stderr-{provider}", daemon=True
        )
        session._stderr_thread.start()

        with self._lock:
            # Another thread may have won; keep ours and close the loser.
            prior = self._sessions.get(key)
            if prior is not None and prior is not session:
                prior.close()
            self._sessions[key] = session
        return session

    def _run_turn(
        self,
        session: LiveSession,
        harness: Any,
        prompt: str,
        config: dict[str, Any] | None,
        timeout: float | None,
    ) -> Iterator[dict[str, Any]]:
        proc = session.process
        if proc.stdin is None or proc.stdout is None or not session.alive():
            yield {
                "type": "done",
                "ok": False,
                "provider": session.provider,
                "text": "",
                "error": "Live harness process is not running",
                "command": session.command,
            }
            return

        continuing = session.started
        label = session.provider
        try:
            from agent_cowork.store import PROVIDER_LABELS

            label = PROVIDER_LABELS.get(session.provider, session.provider)
        except ImportError:
            pass

        yield {
            "type": "status",
            "phase": "starting",
            "detail": (
                f"Continuing {label}…"
                if continuing
                else f"Working with {label}…"
            ),
            "provider": session.provider,
            "command": session.command,
            "resuming": continuing,
            "live": True,
        }

        payload = harness.format_live_user_message(prompt, config=config)
        try:
            proc.stdin.write(payload if payload.endswith("\n") else payload + "\n")
            proc.stdin.flush()
        except OSError as exc:
            session.close()
            with self._lock:
                self._sessions.pop(session.key, None)
            yield {
                "type": "done",
                "ok": False,
                "provider": session.provider,
                "text": "",
                "error": f"Failed to write to live harness: {exc}",
                "command": session.command,
            }
            return

        session.started = True
        assembled = ""
        thinking_acc = ""
        usage_acc: dict[str, Any] = {}
        conversation_id = session.conversation_id or ""
        deadline = (time.monotonic() + timeout) if timeout else None
        turn_complete = False

        while not turn_complete:
            if deadline is not None and time.monotonic() > deadline:
                session.close()
                with self._lock:
                    self._sessions.pop(session.key, None)
                yield {
                    "type": "done",
                    "ok": False,
                    "provider": session.provider,
                    "text": assembled.strip(),
                    "error": "timed out waiting for live harness turn",
                    "command": session.command,
                    **({"conversationId": conversation_id} if conversation_id else {}),
                }
                return
            if not session.alive() and not proc.stdout:
                break
            line = proc.stdout.readline()
            if not line:
                if proc.poll() is not None:
                    break
                time.sleep(0.02)
                continue

            for parsed in parse_stream_line(line.rstrip("\n")):
                kind = parsed.get("type")
                if kind == "conversation":
                    value = str(parsed.get("conversationId") or "").strip()
                    if value:
                        conversation_id = value
                        session.conversation_id = value
                elif kind == "delta":
                    text = str(parsed.get("text") or "")
                    if not text:
                        continue
                    if parsed.get("replace"):
                        assembled = text
                    else:
                        assembled += text
                    yield {**parsed, "provider": session.provider}
                elif kind == "thinking":
                    text = str(parsed.get("text") or "")
                    if parsed.get("replace"):
                        thinking_acc = text
                    else:
                        if parsed.get("block") and thinking_acc and not thinking_acc.endswith(
                            "\n"
                        ):
                            thinking_acc += "\n"
                        thinking_acc += text
                    yield {**parsed, "provider": session.provider}
                elif kind == "status":
                    yield {**parsed, "provider": session.provider}
                elif kind == "usage":
                    for key in ("tokensIn", "tokensOut", "spent", "currency"):
                        if key in parsed and parsed[key] is not None:
                            usage_acc[key] = parsed[key]
                    yield {**parsed, "provider": session.provider}
                elif kind == "turn_complete":
                    turn_complete = True
                    # Prefer explicit conversation id on the terminal event.
                    value = str(parsed.get("conversationId") or "").strip()
                    if value:
                        conversation_id = value
                        session.conversation_id = value

            # Also sniff raw JSON for session ids / result markers harness parsers
            # may already have mapped above.
            raw = line.strip()
            if raw.startswith("{"):
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError:
                    obj = None
                if isinstance(obj, dict):
                    found = extract_conversation_id(obj)
                    if found:
                        conversation_id = found
                        session.conversation_id = found
                    if harness.is_live_turn_complete(obj):
                        turn_complete = True

        session.touch()
        final_text = assembled.strip()
        ok = bool(final_text) and session.alive()
        stderr = "".join(session._stderr_chunks[-20:]).strip()
        done: dict[str, Any] = {
            "type": "done",
            "ok": ok,
            "provider": session.provider,
            "text": final_text,
            "error": None
            if ok
            else (stderr or "Live harness returned no assistant text"),
            "command": session.command,
            "live": True,
        }
        if usage_acc:
            done["usage"] = dict(usage_acc)
        if thinking_acc.strip():
            done["thinking"] = thinking_acc.strip()
        if conversation_id:
            done["conversationId"] = conversation_id
        if not session.alive():
            with self._lock:
                self._sessions.pop(session.key, None)
        yield done


_POOL = LiveRunnerPool()


def live_pool() -> LiveRunnerPool:
    return _POOL


def stream_live_turn(
    *,
    configuration_id: str,
    provider: str,
    prompt: str,
    config: dict[str, Any] | None = None,
    timeout: float | None = _TURN_TIMEOUT_SECONDS,
) -> Iterator[dict[str, Any]]:
    return live_pool().stream_turn(
        configuration_id=configuration_id,
        provider=provider,
        prompt=prompt,
        config=config,
        timeout=timeout,
    )


def stop_live_sessions(
    configuration_id: str, provider: str | None = None
) -> None:
    live_pool().stop(configuration_id, provider)
