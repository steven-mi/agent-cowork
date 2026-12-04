from __future__ import annotations

import errno
import json
import socket
from argparse import ArgumentTypeError
from pathlib import Path

import pytest

from agent_cowork import cli, runtime


def test_port_type_accepts_valid() -> None:
    assert cli._port_type("1") == 1
    assert cli._port_type("8787") == 8787
    assert cli._port_type("65535") == 65535


@pytest.mark.parametrize("value", ["0", "-1", "65536", "abc", "87.87"])
def test_port_type_rejects_invalid(value: str) -> None:
    with pytest.raises(ArgumentTypeError):
        cli._port_type(value)


def test_parser_rejects_out_of_range_port() -> None:
    parser = cli.build_parser()
    with pytest.raises(SystemExit):
        parser.parse_args(["serve", "--port", "0"])
    with pytest.raises(SystemExit):
        parser.parse_args(["dev", "--ui-port", "70000"])


def test_parser_accepts_replace_reuse_and_stop() -> None:
    parser = cli.build_parser()
    serve = parser.parse_args(["serve", "--replace", "--no-open"])
    assert serve.replace is True
    assert serve.reuse is False
    reuse = parser.parse_args(["serve", "--reuse"])
    assert reuse.reuse is True
    stop = parser.parse_args(["stop", "--port", "8788"])
    assert stop.command == "stop"
    assert stop.port == 8788


def test_is_addr_in_use_detects_errno() -> None:
    assert cli._is_addr_in_use(OSError(errno.EADDRINUSE, "Address already in use"))
    assert cli._is_addr_in_use(OSError("address already in use"))
    assert not cli._is_addr_in_use(OSError(errno.ECONNREFUSED, "Connection refused"))
    assert not cli._is_addr_in_use(ValueError("nope"))


def test_port_in_use_message_mentions_alt_port_and_replace() -> None:
    foreign = cli._port_in_use_message("127.0.0.1", 8787, ours=False)
    assert "8787" in foreign
    assert "--port 8788" in foreign

    ours = cli._port_in_use_message("127.0.0.1", 8787, ours=True)
    assert "--replace" in ours
    assert "--reuse" in ours
    assert "uvx --refresh" in ours


def test_ensure_listen_available_ok_on_free_port() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as holder:
        holder.bind(("127.0.0.1", 0))
        port = holder.getsockname()[1]
    # Port released — should be free to claim.
    cli._ensure_listen_available("127.0.0.1", port)


def test_ensure_listen_available_fails_when_listening() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as holder:
        holder.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        holder.bind(("127.0.0.1", 0))
        holder.listen(1)
        port = holder.getsockname()[1]
        with pytest.raises(SystemExit, match="already in use") as raised:
            cli._ensure_listen_available("127.0.0.1", port)
        assert "--port" in str(raised.value)


def test_prepare_listen_reuses_healthy_occupant(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cli, "_tcp_accepting", lambda *_a, **_k: True)
    monkeypatch.setattr(cli, "_bind_available", lambda *_a, **_k: False)
    monkeypatch.setattr(
        cli,
        "inspect_port_occupant",
        lambda *_a, **_k: runtime.PortOccupant(
            pid=4242,
            ours=True,
            health={"available": True, "version": "0.1.0", "dataDir": "/tmp"},
            source="health",
        ),
    )
    url = cli._prepare_listen_port(
        "127.0.0.1", 8791, reuse=True, auto_replace_ours=False
    )
    assert url == "http://127.0.0.1:8791"


def test_prepare_listen_replace_stops_ours(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    occupant = runtime.PortOccupant(
        pid=4242,
        ours=True,
        health={"available": True, "version": "0.1.0", "dataDir": "/tmp"},
        source="cmdline",
        cmdline="uvx uad serve",
    )
    monkeypatch.setattr(cli, "_tcp_accepting", lambda *_a, **_k: True)
    monkeypatch.setattr(cli, "_bind_available", lambda *_a, **_k: False)
    monkeypatch.setattr(cli, "inspect_port_occupant", lambda *_a, **_k: occupant)
    monkeypatch.setattr(
        cli,
        "stop_occupant",
        lambda *_a, **_k: calls.append("stop"),
    )
    monkeypatch.setattr(cli, "wait_until_bindable", lambda *_a, **_k: True)

    result = cli._prepare_listen_port(
        "127.0.0.1", 8792, replace=True, auto_replace_ours=False
    )
    assert result is None
    assert calls == ["stop"]


def test_pid_file_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("UAD_DATA_DIR", str(tmp_path))
    path = runtime.write_pid_file("127.0.0.1", 8787, pid=12345)
    assert path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["pid"] == 12345
    assert data["port"] == 8787
    runtime.clear_pid_file("127.0.0.1", 8787, pid=12345)
    assert not path.is_file()


def test_cmdline_looks_like_uad() -> None:
    assert runtime.cmdline_looks_like_uad("uvx … uad serve --replace")
    assert runtime.cmdline_looks_like_uad("python -m agent_cowork serve")
    assert runtime.cmdline_looks_like_uad("python -m agent_cowork")
    assert runtime.cmdline_looks_like_uad("python -m unified_agent_desktop serve")
    assert not runtime.cmdline_looks_like_uad("nginx: master process")
    assert not runtime.cmdline_looks_like_uad("pytest tests/test_cli.py")
