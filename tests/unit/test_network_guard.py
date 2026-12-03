"""The unit suite must never reach the network (docs/TESTING_STRATEGY.md, principle 3)."""

import socket

import pytest
from pytest_socket import SocketBlockedError


def test_opening_a_socket_is_blocked() -> None:
    with pytest.raises(SocketBlockedError):
        socket.socket(socket.AF_INET, socket.SOCK_STREAM)


def test_outbound_connection_is_blocked() -> None:
    with pytest.raises(SocketBlockedError):
        socket.create_connection(("example.com", 443), timeout=1)
