"""Smoke test that the CI service containers are reachable from integration tests.

Skipped unless the address variables are set (CI sets them; locally, point them at
`docker compose` services once RV-015 lands).
"""

import os
import socket

import pytest

SERVICES = {
    "postgres": "REELVAULT_TEST_POSTGRES_ADDR",
    "redis": "REELVAULT_TEST_REDIS_ADDR",
}


@pytest.mark.parametrize("env_var", SERVICES.values(), ids=SERVICES.keys())
def test_service_accepts_tcp_connections(env_var: str) -> None:
    addr = os.environ.get(env_var)
    if not addr:
        pytest.skip(f"{env_var} is not set")
    host, _, port = addr.rpartition(":")
    with socket.create_connection((host, int(port)), timeout=5):
        pass
