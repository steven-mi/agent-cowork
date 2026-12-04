"""Serve runtime helpers: PID files, port occupants, clean stop/replace."""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__
from .paths import data_root


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def runtime_dir() -> Path:
    path = data_root() / "runtime"
    path.mkdir(parents=True, exist_ok=True)
    return path


def pid_file_path(host: str, port: int) -> Path:
    safe_host = (
        host.strip()
        .replace(":", "_")
        .replace("/", "_")
        .replace("[", "")
        .replace("]", "")
        or "localhost"
    )
    return runtime_dir() / f"serve-{safe_host}-{port}.json"


def write_pid_file(host: str, port: int, *, pid: int | None = None) -> Path:
    path = pid_file_path(host, port)
    payload = {
        "pid": int(pid if pid is not None else os.getpid()),
        "host": host,
        "port": int(port),
        "version": __version__,
        "startedAt": _now(),
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def clear_pid_file(host: str, port: int, *, pid: int | None = None) -> None:
    path = pid_file_path(host, port)
    if not path.is_file():
        return
    if pid is not None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            data = {}
        recorded = data.get("pid")
        if recorded is not None and int(recorded) != int(pid):
            return
    try:
        path.unlink()
    except OSError:
        pass


def read_pid_file(host: str, port: int) -> dict[str, Any] | None:
    path = pid_file_path(host, port)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def bind_host_family(host: str) -> tuple[str, int]:
    if host.startswith("[") and host.endswith("]"):
        return host[1:-1], socket.AF_INET6
    if ":" in host and host.count(":") >= 2:
        return host, socket.AF_INET6
    return host, socket.AF_INET


def probe_host_for(host: str) -> str:
    host_bind, _ = bind_host_family(host)
    if host_bind in {"0.0.0.0", "::", ""}:
        return "127.0.0.1"
    return host_bind


def probe_uad_health(host: str, port: int, *, timeout: float = 0.5) -> dict[str, Any] | None:
    """Return /api/health JSON when an Agent Cowork instance answers."""
    target = probe_host_for(host)
    url = f"http://{target}:{port}/api/health"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            raw = resp.read()
        data = json.loads(raw.decode("utf-8"))
    except (OSError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("available") is not True:
        return None
    if "dataDir" not in data and "version" not in data:
        return None
    return data


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        # OpenProcess would be better; tasklist is widely available.
        try:
            completed = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                check=False,
                capture_output=True,
                text=True,
                timeout=2,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return str(pid) in (completed.stdout or "")
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _process_cmdline(pid: int) -> str:
    if pid <= 0:
        return ""
    if sys.platform == "linux":
        try:
            raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        except OSError:
            return ""
        return raw.replace(b"\x00", b" ").decode("utf-8", errors="replace")
    try:
        completed = subprocess.run(
            ["ps", "-p", str(pid), "-o", "args="],
            check=False,
            capture_output=True,
            text=True,
            timeout=2,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (completed.stdout or "").strip()


# Require a serve/dev entrypoint — bare module names also match pytest.
_UAD_CMDLINE_PATTERNS = (
    "uad serve",
    "uad prod",
    "uad dev",
    "agent-cowork serve",
    "agent-cowork prod",
    "agent-cowork dev",
    "agent_cowork.cli",
    "agent_cowork.__main__",
    "-m agent_cowork",
    # Legacy import path (pre layout rename) so `uad stop` still finds old processes.
    "unified_agent_desktop.cli",
    "unified_agent_desktop.__main__",
    "-m unified_agent_desktop",
)


def cmdline_looks_like_uad(cmdline: str) -> bool:
    lower = cmdline.lower().replace("'", " ").replace('"', " ")
    if "pytest" in lower or "test_cli" in lower:
        return False
    return any(pattern in lower for pattern in _UAD_CMDLINE_PATTERNS)


def _listener_pids(port: int) -> list[int]:
    """Best-effort PIDs listening on TCP ``port`` (any interface)."""
    pids: list[int] = []

    def _add(raw: str) -> None:
        for part in raw.replace(",", " ").split():
            part = part.strip()
            if part.isdigit():
                value = int(part)
                if value > 0 and value not in pids:
                    pids.append(value)

    # macOS / many Linux installs
    lsof = shutil.which("lsof")
    if lsof:
        try:
            completed = subprocess.run(
                [lsof, "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
                check=False,
                capture_output=True,
                text=True,
                timeout=2,
            )
            _add(completed.stdout or "")
        except (OSError, subprocess.TimeoutExpired):
            pass

    if pids:
        return pids

    # Linux ss
    ss = shutil.which("ss")
    if ss:
        try:
            completed = subprocess.run(
                [ss, "-ltnp", f"sport = :{port}"],
                check=False,
                capture_output=True,
                text=True,
                timeout=2,
            )
            for match in re.finditer(r"pid=(\d+)", completed.stdout or ""):
                _add(match.group(1))
        except (OSError, subprocess.TimeoutExpired):
            pass

    return pids


@dataclass(frozen=True)
class PortOccupant:
    pid: int | None
    ours: bool
    health: dict[str, Any] | None
    source: str
    cmdline: str = ""


def inspect_port_occupant(host: str, port: int) -> PortOccupant | None:
    """Return who holds ``host:port``, or None if nothing is answering/bound."""
    health = probe_uad_health(host, port)
    recorded = read_pid_file(host, port)
    recorded_pid = None
    if recorded and recorded.get("pid") is not None:
        try:
            recorded_pid = int(recorded["pid"])
        except (TypeError, ValueError):
            recorded_pid = None

    listener_pids = _listener_pids(port)
    candidate_pids: list[int] = []
    for pid in (recorded_pid, *listener_pids):
        if pid and pid not in candidate_pids and _pid_alive(pid):
            candidate_pids.append(pid)

    # Prefer a cmdline that looks like uad; else recorded pid; else first listener.
    chosen_pid: int | None = None
    cmdline = ""
    source = "unknown"
    ours = False

    for pid in candidate_pids:
        cmd = _process_cmdline(pid)
        if cmdline_looks_like_uad(cmd):
            chosen_pid = pid
            cmdline = cmd
            source = "cmdline"
            ours = True
            break

    if chosen_pid is None and recorded_pid and _pid_alive(recorded_pid):
        chosen_pid = recorded_pid
        cmdline = _process_cmdline(recorded_pid)
        source = "pidfile"
        ours = cmdline_looks_like_uad(cmdline) or health is not None

    if chosen_pid is None and listener_pids:
        chosen_pid = listener_pids[0]
        cmdline = _process_cmdline(chosen_pid)
        source = "listener"
        ours = cmdline_looks_like_uad(cmdline)

    if health is not None:
        ours = True
        if source == "unknown":
            source = "health"

    if health is None and chosen_pid is None:
        # Nothing answering and no listener PID — treat as free (caller may still
        # hit TIME_WAIT via bind probe).
        return None

    if health is None and not ours and chosen_pid is None:
        return None

    # Something is on the port (health miss but listener, or ours via health).
    if health is None and chosen_pid is None:
        return None

    if not ours and health is None and chosen_pid is not None:
        return PortOccupant(
            pid=chosen_pid,
            ours=False,
            health=None,
            source=source,
            cmdline=cmdline,
        )

    return PortOccupant(
        pid=chosen_pid,
        ours=ours or health is not None,
        health=health,
        source=source if chosen_pid is not None else "health",
        cmdline=cmdline,
    )


def stop_pid(pid: int, *, timeout: float = 5.0) -> None:
    if pid <= 0 or pid == os.getpid():
        return
    if not _pid_alive(pid):
        return

    if sys.platform == "win32":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/T", "/F"],
                check=False,
                capture_output=True,
                text=True,
                timeout=max(timeout, 2.0),
            )
        except (OSError, subprocess.TimeoutExpired):
            pass
        return

    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    except PermissionError as exc:
        raise RuntimeError(f"No permission to stop pid {pid}") from exc

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return
        time.sleep(0.1)

    try:
        os.kill(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        return

    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return
        time.sleep(0.05)


def wait_until_bindable(
    host: str,
    port: int,
    *,
    timeout: float = 8.0,
    interval: float = 0.15,
) -> bool:
    """Retry a plain bind until the address is free (handles TIME_WAIT)."""
    host_bind, family = bind_host_family(host)
    deadline = time.monotonic() + timeout
    while True:
        try:
            with socket.socket(family, socket.SOCK_STREAM) as sock:
                sock.bind((host_bind, port))
            return True
        except OSError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(interval)


def stop_occupant(occupant: PortOccupant, host: str, port: int) -> None:
    if occupant.pid is not None:
        stop_pid(occupant.pid)
    clear_pid_file(host, port, pid=occupant.pid)
    if not wait_until_bindable(host, port):
        # Last resort: kill any remaining listeners on the port that look like us.
        for pid in _listener_pids(port):
            if pid == os.getpid():
                continue
            cmd = _process_cmdline(pid)
            if cmdline_looks_like_uad(cmd) or occupant.ours:
                stop_pid(pid)
        if not wait_until_bindable(host, port, timeout=4.0):
            raise RuntimeError(
                f"Stopped the previous process but {host}:{port} is still busy "
                "(TIME_WAIT or another listener). Wait a few seconds and retry."
            )
