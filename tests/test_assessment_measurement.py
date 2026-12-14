"""Informal placement and privacy-safe funnel measurement."""

import time

import main
from courses.assessment import ITEMS, evaluate, public_items


def _grant_paid(username):
    """Speaking practice is an Allo Plus feature; grant it for pipeline tests."""
    from db import User
    with main.storage.Session() as session:
        row = session.query(User).filter_by(username=username).first()
        user_id = row.id if row else None
    assert user_id
    main.storage.set_entitlement(user_id, "plus_monthly", "active", time.time() + 86400, "khalti", "ref")


def test_placement_items_hide_answers():
    items = public_items()
    assert len(items) == 12
    assert all("answer_index" not in item for item in items)


def test_placement_evaluation_is_honest():
    perfect = {item.id: item.answer_index for item in ITEMS}
    result = evaluate(perfect)
    assert result["levelEstimate"] == "B2"
    assert result["unassessedSkills"] == ["listening", "speaking", "writing"]
    assert "not a CEFR or NCLC" in result["notice"]
    assert evaluate({})["levelEstimate"] == "A1"


def test_placement_endpoints(client):
    r = client.get("/api/assessment/placement")
    assert r.status_code == 200 and len(r.json()["items"]) == 12
    answers = {item.id: item.answer_index for item in ITEMS[:3]}
    submitted = client.post("/api/assessment/placement/submit", json={"answers": answers})
    assert submitted.status_code == 200
    assert submitted.json()["levelEstimate"] in {"A1", "A2", "B1", "B2"}


def test_learning_events_are_coarse_and_funnel_counts_aggregate(auth_client):
    r = auth_client.post("/api/events", json={
        "name": "lesson_start", "props": {"level": "A1", "user_answer": "secret text"},
    })
    assert r.status_code == 200
    counts = main.storage.funnel_counts()
    assert counts.get("lesson_start") == 1
    with main.storage.Session() as session:
        from db import LearningEvent
        row = session.query(LearningEvent).first()
    assert row.props == {"level": "A1"}  # free-text key was dropped


def test_events_reject_unknown_names(auth_client):
    assert auth_client.post("/api/events", json={"name": "drop_all_tables"}).status_code == 400


def test_placement_submit_works_with_browser_shaped_payload(auth_client):
    items = auth_client.get("/api/assessment/placement").json()["items"]
    answers = {item["id"]: index for index, item in enumerate(items)}
    r = auth_client.post("/api/assessment/placement/submit", json={"answers": answers})
    assert r.status_code == 200
    assert r.json()["levelEstimate"] in {"A1", "A2", "B1", "B2"}
    assert auth_client.post(
        "/api/assessment/placement/submit", json={"answers": {items[0]["id"]: 0}}
    ).status_code == 200


def test_chat_fact_memory_and_mid_turn_guidance(auth_client, monkeypatch):
    added = auth_client.post("/api/chat/facts", json={"fact": "I am preparing for TEF Canada in 2027."})
    assert added.status_code == 200
    listed = auth_client.get("/api/chat/facts").json()["facts"]
    assert "TEF Canada" in listed[0]

    captured = {}

    async def fake_call(messages, max_tokens=None, operation="chat"):
        captured["messages"] = messages
        return {"choices": [{"message": {"content": "Bonjour !"}}]}

    monkeypatch.setattr(main, "call_nvidia", fake_call)
    r = auth_client.post("/api/chat", json={"message": "Je ne comprends pas, can you repeat?"})
    assert r.status_code == 200
    system = captured["messages"][0]["content"]
    assert "SESSION CHECK" in system
    assert "TEF Canada" in system


def test_speaking_attempts_are_saved_without_audio(auth_client):
    _grant_paid("testuser")
    saved = auth_client.post("/api/speaking/attempts", json={
        "scenario": "Bonjour ! Comment t'appelles-tu ?",
        "transcript": "Je m'appelle Noah et je viens du Népal.",
        "self_rating": 4,
    })
    assert saved.status_code == 200
    attempts = auth_client.get("/api/speaking/attempts").json()["attempts"]
    assert attempts[0]["self_rating"] == 4
    assert attempts[0]["transcript"].startswith("Je m'appelle")
    assert "audio" not in attempts[0]


def test_speaking_attempt_requires_transcript(auth_client):
    _grant_paid("testuser")
    assert auth_client.post("/api/speaking/attempts", json={
        "scenario": "Bonjour", "transcript": "   ",
    }).status_code == 400


def test_experiment_assignment_is_stable(auth_client):
    first = auth_client.get("/api/experiments/onboarding-copy").json()["variant"]
    second = auth_client.get("/api/experiments/onboarding-copy").json()["variant"]
    assert first == second
    assert first in {"control", "variant"}
