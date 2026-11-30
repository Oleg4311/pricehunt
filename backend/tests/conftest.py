"""All test data is synthetic. Tests must not reach any external host."""
import socket

import pytest

from app.parsers import http_client

_LOOPBACK = {"127.0.0.1", "::1", "localhost"}
_real_connect = socket.socket.connect
_real_getaddrinfo = socket.getaddrinfo


@pytest.fixture(autouse=True)
def no_external_network(monkeypatch):
    def connect(sock, address):
        if isinstance(address, tuple) and address[0] not in _LOOPBACK:
            raise AssertionError(f"test tried to connect to {address[0]}")
        return _real_connect(sock, address)

    def getaddrinfo(host, *args, **kwargs):
        if host not in _LOOPBACK and host is not None:
            raise AssertionError(f"test tried to resolve {host}")
        return _real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.delenv("DEMO_MODE", raising=False)
    # Fresh memory of refusals and no pauses between requests.
    monkeypatch.setattr(http_client, "host_policy", http_client.HostPolicy(min_delay=0))
