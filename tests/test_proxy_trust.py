"""Proxy-trust regression tests: the app must not trust arbitrary forwarded headers.

Task 4 (Phase 4): uvicorn previously ran with ``forwarded_allow_ips="*"``,
so any client able to reach the backend port could spoof ``X-Forwarded-For``
and poison slowapi's per-IP rate-limit buckets. The trusted set must come
from the ``FORWARDED_ALLOW_IPS`` environment variable and default to
loopback only.
"""

import runpy
from unittest import mock

import main


def test_default_forwarded_allow_ips_is_loopback_only(monkeypatch):
    monkeypatch.delenv("FORWARDED_ALLOW_IPS", raising=False)
    assert main.resolve_forwarded_allow_ips() == "127.0.0.1,::1"


def test_forwarded_allow_ips_env_override_is_honoured(monkeypatch):
    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "172.16.0.0/12")
    assert main.resolve_forwarded_allow_ips() == "172.16.0.0/12"


def test_server_startup_uses_resolved_trusted_proxies_not_wildcard(monkeypatch):
    monkeypatch.delenv("FORWARDED_ALLOW_IPS", raising=False)
    with mock.patch("uvicorn.run") as run:
        runpy.run_path(main.__file__, run_name="__main__")
    kwargs = run.call_args.kwargs
    assert kwargs.get("proxy_headers") is True
    assert kwargs.get("forwarded_allow_ips") == "127.0.0.1,::1"
