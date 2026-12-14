"""Bounded retries, failover and cost ceilings on the tutor LLM call path."""

import sys

import asyncio
import pytest
from fastapi import HTTPException

sys.path.insert(0, ".")

import main


class _FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {
            "choices": [{"message": {"content": "Bonjour"}}],
        }

    @staticmethod
    def json():
        return _FakeResponse.current_payload


class _FakeAsyncClient:
    """Returns queued responses, one per attempt."""

    queue = []

    def __init__(self, *args, **kwargs):
        self.calls = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, headers, json):
        status, payload = _FakeAsyncClient.queue.pop(0) if _FakeAsyncClient.queue else (200, None)
        self.calls += 1
        response = _FakeResponse()
        response.status_code = status
        _FakeResponse.current_payload = payload or {"choices": [{"message": {"content": "Bonjour"}}]}
        return response


@pytest.fixture(autouse=True)
def _fast_llm(monkeypatch):
    monkeypatch.setattr(main.httpx, "AsyncClient", _FakeAsyncClient)

    async def _no_sleep(_delay):
        return None

    monkeypatch.setattr(main.asyncio, "sleep", _no_sleep)
    _FakeAsyncClient.queue.clear()
    main._provider_circuit.clear()
    yield
    _FakeAsyncClient.queue.clear()
    main._provider_circuit.clear()


def _queue(*items):
    _FakeAsyncClient.queue = list(items)


def test_transient_500s_are_retried_within_bounds():
    _queue((500, None), (500, None), (200, None))
    result = asyncio.run(main.call_ai_provider(
        [{"role": "user", "content": "Bonjour"}], "nvidia", "nvidia/test-model"
    ))
    assert result["choices"][0]["message"]["content"] == "Bonjour"
    assert len(_FakeAsyncClient.queue) == 0  # exactly three attempts used


def test_retry_budget_is_bounded_at_three_attempts():
    _queue((500, None), (500, None), (500, None), (200, None), (200, None))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main.call_ai_provider(
            [{"role": "user", "content": "Bonjour"}], "nvidia", "nvidia/test-model"
        ))
    assert exc.value.status_code == 503
    # Only 3 attempts consumed; the queued 200s were never used.
    assert len(_FakeAsyncClient.queue) == 2


def test_client_error_is_not_retried():
    _queue((400, {"error": "bad request"}))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main.call_ai_provider(
            [{"role": "user", "content": "Bonjour"}], "nvidia", "nvidia/test-model"
        ))
    assert exc.value.status_code == 502
    assert _FakeAsyncClient.queue == [] or len(_FakeAsyncClient.queue) == 0


def test_empty_200_response_is_retried_then_rejected():
    _queue((200, {"choices": []}), (200, {"choices": []}), (200, {"choices": []}))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(main.call_ai_provider(
            [{"role": "user", "content": "Bonjour"}], "nvidia", "nvidia/test-model"
        ))
    assert exc.value.status_code == 503


def test_circuit_breaker_excludes_failing_provider():
    for _ in range(main._CIRCUIT_FAILURE_THRESHOLD):
        main._record_provider_failure("nvidia")
    assert main._circuit_is_open("nvidia")
    candidates = main._provider_candidates("nvidia")
    assert "nvidia" not in candidates


def test_circuit_breaker_resets_after_success():
    main._record_provider_failure("nvidia")
    main._record_provider_success("nvidia")
    assert not main._circuit_is_open("nvidia")


def test_token_budget_is_the_cost_ceiling(monkeypatch):
    """The daily token budget (not a request count) is the enforced cap."""
    assert main.DAILY_LLM_TOKEN_BUDGET >= 1000
    monkeypatch.setattr(main, "DAILY_LLM_TOKEN_BUDGET", 10)
    user = {"id": "ceiling-user"}
    with pytest.raises(HTTPException) as exc:
        main.reserve_llm_budget(user, [{"role": "user", "content": "Bonjour"}], main.CHAT_MAX_TOKENS)
    assert exc.value.status_code == 429


def test_failover_tries_other_configured_providers(monkeypatch):
    calls = []

    async def fake_call(messages, provider, model, max_tokens=2048, operation="chat"):
        calls.append(provider)
        if provider == "gemini":
            raise HTTPException(status_code=503, detail="down")
        return {"choices": [{"message": {"content": "ok"}}]}

    monkeypatch.setattr(main, "call_ai_provider", fake_call)
    monkeypatch.setenv("GEMINI_API_KEY", "fallback-key")
    result = asyncio.run(main.call_nvidia([{"role": "user", "content": "Bonjour"}]))
    assert result["choices"][0]["message"]["content"] == "ok"
    assert calls[0] == "gemini"
    assert "nvidia" in calls
