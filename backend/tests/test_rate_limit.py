"""Chiave del rate limit: IP della connessione o hop fidato di X-Forwarded-For."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import rate_limit  # noqa: E402


class FakeRequest:
    def __init__(self, peer, forwarded=None):
        self.client = type("Client", (), {"host": peer})()
        self.headers = {"x-forwarded-for": forwarded} if forwarded else {}
        self.scope = {"client": (peer, 1234)}


def test_default_uses_connection_ip(monkeypatch):
    monkeypatch.setattr(rate_limit, "PROXY_HOPS", 0)
    req = FakeRequest("10.0.0.5", "1.2.3.4")
    assert rate_limit.client_ip(req) == "10.0.0.5"


def test_one_proxy_hop_ignores_spoofed_entries(monkeypatch):
    monkeypatch.setattr(rate_limit, "PROXY_HOPS", 1)
    # Il client ha inserito "6.6.6.6"; il proxy fidato ha aggiunto l'IP reale in coda.
    req = FakeRequest("10.0.0.5", "6.6.6.6, 203.0.113.9")
    assert rate_limit.client_ip(req) == "203.0.113.9"


def test_missing_header_falls_back_to_connection_ip(monkeypatch):
    monkeypatch.setattr(rate_limit, "PROXY_HOPS", 2)
    req = FakeRequest("10.0.0.5", "203.0.113.9")
    assert rate_limit.client_ip(req) == "10.0.0.5"
