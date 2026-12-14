"""Token-based LLM budget metering: reservation, settlement and ceilings."""

import sys
import threading

import pytest
from fastapi import HTTPException

sys.path.insert(0, ".")

import main
from db import LlmUsage


def _row(user_id):
    with main.storage.Session() as session:
        row = session.query(LlmUsage).filter_by(user_id=user_id).one()
        return row.count, row.tokens_used, row.tokens_held


def test_estimate_combines_input_and_output_ceiling():
    messages = [{"role": "system", "content": "x" * 400}, {"role": "user", "content": "y" * 400}]
    estimate = main.estimate_llm_tokens(messages, 1000)
    assert estimate == 1200  # (800 chars / 4) + 1000 max_tokens


def test_reservation_is_persisted_transactionally():
    user = {"id": "meter-user"}
    handle = main.reserve_llm_budget(user, [{"role": "user", "content": "Bonjour"}], 1000)

    count, tokens_used, tokens_held = _row("meter-user")
    assert count == 1
    assert tokens_used == 0
    assert tokens_held == handle["reserved"] > 0


def test_settlement_moves_reservation_to_actual_usage():
    user = {"id": "settle-user"}
    handle = main.reserve_llm_budget(user, [{"role": "user", "content": "Bonjour"}], 1000)
    result = {"usage": {"prompt_tokens": 120, "completion_tokens": 300}}
    main.settle_llm_budget(handle, result)

    count, tokens_used, tokens_held = _row("settle-user")
    assert tokens_used == 420
    assert tokens_held == 0


def test_settlement_without_usage_consumes_the_reservation():
    """Provider failures / missing metadata must not leak outstanding holds."""
    user = {"id": "pessimistic-user"}
    handle = main.reserve_llm_budget(user, [{"role": "user", "content": "Bonjour"}], 1000)
    main.settle_llm_budget(handle, None)

    count, tokens_used, tokens_held = _row("pessimistic-user")
    assert tokens_used == handle["reserved"]
    assert tokens_held == 0


def test_settlement_never_goes_below_the_used_counter():
    user = {"id": "floor-user"}
    handle = main.reserve_llm_budget(user, [{"role": "user", "content": "Bonjour"}], 1000)
    # Actual usage smaller than the reservation only releases the hold.
    main.settle_llm_budget(handle, {"usage": {"prompt_tokens": 10, "completion_tokens": 0}})

    count, tokens_used, tokens_held = _row("floor-user")
    assert tokens_used == 10
    assert tokens_held == 0


def test_settled_budget_frees_room_for_more_calls(monkeypatch):
    """Reconciliation must refund the estimate-vs-actual difference."""
    monkeypatch.setattr(main, "DAILY_LLM_TOKEN_BUDGET", 10000)
    user = {"id": "refund-user"}
    big_messages = [{"role": "user", "content": "z" * 20000}]  # ~5k estimated tokens
    handle = main.reserve_llm_budget(user, big_messages, 4096)
    with pytest.raises(HTTPException) as exc:
        main.reserve_llm_budget(user, big_messages, 4096)
    assert exc.value.status_code == 429

    main.settle_llm_budget(handle, {"usage": {"prompt_tokens": 50, "completion_tokens": 30}})
    second = main.reserve_llm_budget(user, [{"role": "user", "content": "Salut"}], 1000)
    assert second["requests"] == 2


def test_parallel_reservations_cannot_overrun_the_budget():
    """Concurrent threads must not collectively reserve past the ceiling."""
    user = {"id": "race-user", "username": "race"}
    messages = [{"role": "user", "content": "w" * 800}]  # 200 + max_tokens
    monkeypatched_limit = 1000
    original = main.DAILY_LLM_TOKEN_BUDGET
    main.DAILY_LLM_TOKEN_BUDGET = monkeypatched_limit
    try:
        accepted, rejected = [], []
        barrier = threading.Barrier(8)

        def attempt():
            barrier.wait()
            try:
                main.reserve_llm_budget(user, messages, 200)
                accepted.append(1)
            except HTTPException as e:
                if e.status_code == 429:
                    rejected.append(1)
                else:
                    raise

        threads = [threading.Thread(target=attempt) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        main.DAILY_LLM_TOKEN_BUDGET = original

    count, tokens_used, tokens_held = _row("race-user")
    assert len(accepted) + len(rejected) == 8
    assert count == len(accepted)
    assert tokens_used + tokens_held <= monkeypatched_limit


def test_chat_endpoint_returns_429_when_token_budget_exhausted(auth_client, monkeypatch):
    monkeypatch.setattr(main, "DAILY_LLM_TOKEN_BUDGET", 1)
    r = auth_client.post("/api/chat", json={"message": "Bonjour"})
    assert r.status_code == 429
    assert "tokens/day" in r.json()["detail"]


def test_chat_endpoint_settles_usage_after_success(auth_client, monkeypatch):
    async def fake_call(messages, max_tokens=main.CHAT_MAX_TOKENS, operation="chat"):
        return {
            "choices": [{"message": {"content": "Bonjour !"}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20},
        }

    monkeypatch.setattr(main, "call_nvidia", fake_call)
    r = auth_client.post("/api/chat", json={"message": "Salut"})
    assert r.status_code == 200

    user = main.storage.get_user_by_username("testuser")
    count, tokens_used, tokens_held = _row(user["id"])
    assert count == 1
    assert tokens_used == 120
    assert tokens_held == 0
    # Legacy blob stays in sync for older clients.
    assert user["llm_daily"]["tokens"] == 120


def test_failed_provider_call_still_settles_the_reservation(auth_client, monkeypatch):
    async def failing_call(messages, max_tokens=main.CHAT_MAX_TOKENS, operation="chat"):
        raise HTTPException(status_code=503, detail="AI service is temporarily unavailable.")

    monkeypatch.setattr(main, "call_nvidia", failing_call)
    r = auth_client.post("/api/chat", json={"message": "Salut"})
    assert r.status_code == 503

    user = main.storage.get_user_by_username("testuser")
    count, tokens_used, tokens_held = _row(user["id"])
    assert count == 1
    assert tokens_used > 0  # reservation consumed, no leaked hold
    assert tokens_held == 0


def test_llm_usage_summary_reads_the_ledger():
    user = {"id": "summary-user"}
    main.reserve_llm_budget(user, [{"role": "user", "content": "Bonjour"}], 128)
    summary = main.storage.llm_usage_summary("summary-user", main._utc_day())
    assert summary["requests"] == 1
    assert summary["tokens_held"] > 0
    assert main.storage.llm_usage_summary("nobody", main._utc_day()) == {
        "requests": 0, "tokens_used": 0, "tokens_held": 0,
    }
