from __future__ import annotations

import errno
import socket
from argparse import ArgumentTypeError

import pytest

from unified_agent_desktop import cli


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


def test_is_addr_in_use_detects_errno() -> None:
    assert cli._is_addr_in_use(OSError(errno.EADDRINUSE, "Address already in use"))
    assert cli._is_addr_in_use(OSError("address already in use"))
    assert not cli._is_addr_in_use(OSError(errno.ECONNREFUSED, "Connection refused"))
    assert not cli._is_addr_in_use(ValueError("nope"))


def test_port_in_use_message_mentions_alt_port_and_stale_ui() -> None:
    msg = cli._port_in_use_message("127.0.0.1", 8787)
    assert "8787" in msg
    assert "--port 8788" in msg
    assert "stale" in msg.lower()
    assert "first-run" in msg.lower()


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
