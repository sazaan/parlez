"""Account deletion tests (Phase 4 / ALL-10 Task 2).

A user must be able to delete their own account with password
re-confirmation, and the deletion must propagate to every table that
holds their data: the user row, normalized per-user tables, flashcards,
chat history, shared links and authored comments.
"""

import uuid

import pytest

from db import (
    ChatFact, ChatMessage, CommentGroup, Conversation, Entitlement,
    ExerciseEvent, ExamTaskAttempt, ExperimentAssignment, LearningEvent,
    LessonCompletion, LlmUsage, PaymentAttempt, RewardEvent, SharedLink,
    SpeakingAttempt, StreakState, TokenUsage, UserBadge, UserFlashcard,
    UserTestResult, XpLedger,
)

import main


@pytest.fixture
def user_client(client):
    """Register + log in a dedicated user, returning (client, credentials)."""
    creds = {
        "email": "deleteme@example.com",
        "username": "deleteme",
        "password": "sup3rsecret!",
        "name": "Delete Me",
        "accept_terms": True,
    }
    r = client.post("/api/auth/signup", json=creds)
    assert r.status_code == 200, r.text
    client.post("/api/auth/login", json={
        "username": creds["username"], "password": creds["password"],
    })
    return client, creds


def _seed_owned_rows(user_id):
    """Insert one row per user-owned table so propagation is observable."""
    with main.storage.Session() as session:
        with session.begin():
            session.add(LlmUsage(user_id=user_id, day="2026-12-14", count=3, updated_at=1.0))
            session.add(TokenUsage(user_id=user_id, day="2026-12-14", updated_at=1.0))
            session.add(RewardEvent(event_id="evt-del-1", user_id=user_id, event_type="lesson", created_at=1.0))
            session.add(XpLedger(user_id=user_id, delta=5, reason="lesson", event_id="evt-del-1", day="2026-12-14", created_at=1.0))
            session.add(StreakState(user_id=user_id))
            session.add(UserBadge(user_id=user_id, badge_id="first-lesson", earned_at=1.0))
            session.add(PaymentAttempt(id="pay-del-1", user_id=user_id, plan_id="core", provider="esewa", amount_npr=499, created_at=1.0, updated_at=1.0))
            session.add(Entitlement(user_id=user_id, plan="core", updated_at=1.0))
            session.add(LearningEvent(user_id=user_id, name="lesson_completed", created_at=1.0))
            session.add(ExamTaskAttempt(user_id=user_id, exam="tef", skill="writing", task_id="t1", response="text", created_at=1.0))
            session.add(SpeakingAttempt(user_id=user_id, scenario="intro", transcript="text", created_at=1.0))
            session.add(ChatFact(user_id=user_id, fact="goal: TEF Canada", created_at=1.0))
            session.add(ExperimentAssignment(user_id=user_id, experiment="hero", variant="a", assigned_at=1.0))
            conv_id = f"conv-{user_id[:8]}"
            session.add(Conversation(id=conv_id, user_id=user_id, created_at=1.0, updated_at=1.0))
            session.add(ChatMessage(conv_id=conv_id, user_id=user_id, role="user", content="bonjour", created_at=1.0))
            session.add(UserFlashcard(card_id="card-del-1", user_id=user_id, card={"front": "le"}, updated_at=1.0))
            session.add(ExerciseEvent(user_id=user_id, entry={"q": 1}, created_at=1.0))
            session.add(UserTestResult(user_id=user_id, result={"score": 1}, created_at=1.0))
            session.add(LessonCompletion(user_id=user_id, lesson_id="a1-l1", completed_at=1.0))
    return conv_id


def _count(model, user_id=None):
    with main.storage.Session() as session:
        q = session.query(model)
        if user_id is not None:
            q = q.filter_by(user_id=user_id)
        return q.count()


def test_delete_requires_authentication(client):
    r = client.request("DELETE", "/api/auth/me", json={"password": "whatever"})
    assert r.status_code == 401


def test_delete_requires_matching_password(user_client):
    client, _ = user_client
    r = client.request("DELETE", "/api/auth/me", json={"password": "wrong-password"})
    assert r.status_code == 403


def test_delete_removes_user_and_blocks_relogin(user_client):
    client, creds = user_client
    user = main.storage.get_user_by_login(creds["username"])
    conv_id = _seed_owned_rows(user["id"])

    r = client.request("DELETE", "/api/auth/me", json={"password": creds["password"]})
    assert r.status_code == 200, r.text

    # User row is gone; login with the old credentials fails.
    assert main.storage.get_user_by_id(user["id"]) is None
    assert main.storage.email_exists(creds["email"]) is False
    r = client.post("/api/auth/login", json={
        "username": creds["username"], "password": creds["password"],
    })
    assert r.status_code == 401

    # The old session cookie no longer resolves to anything.
    r = client.get("/api/auth/me")
    assert r.status_code == 401

    # Owned rows are propagated: normalized per-user tables.
    assert _count(LlmUsage, user["id"]) == 0
    assert _count(TokenUsage, user["id"]) == 0
    assert _count(RewardEvent, user["id"]) == 0
    assert _count(XpLedger, user["id"]) == 0
    assert _count(StreakState, user["id"]) == 0
    assert _count(UserBadge, user["id"]) == 0
    assert _count(PaymentAttempt, user["id"]) == 0
    assert _count(Entitlement, user["id"]) == 0
    assert _count(LearningEvent, user["id"]) == 0
    assert _count(ExamTaskAttempt, user["id"]) == 0
    assert _count(SpeakingAttempt, user["id"]) == 0
    assert _count(ChatFact, user["id"]) == 0
    assert _count(ExperimentAssignment, user["id"]) == 0
    assert _count(UserFlashcard, user["id"]) == 0
    assert _count(ExerciseEvent, user["id"]) == 0
    assert _count(UserTestResult, user["id"]) == 0
    assert _count(LessonCompletion, user["id"]) == 0

    # Conversations and their messages are gone.
    with main.storage.Session() as session:
        assert session.query(Conversation).filter_by(user_id=user["id"]).count() == 0
        assert session.query(ChatMessage).filter_by(user_id=user["id"]).count() == 0
        assert session.query(Conversation).filter_by(id=conv_id).count() == 0


def test_delete_propagates_to_shared_links_and_comments(user_client):
    client, creds = user_client
    user = main.storage.get_user_by_login(creds["username"])
    user_id = user["id"]

    # A shared link owned by the user (same JSON shape /api/share writes).
    share = {
        "id": "share-del-1",
        "conv_id": "conv-share",
        "user_id": user_id,
        "title": "bonjour",
        "messages": [{"role": "user", "content": "bonjour"}],
        "created_at": 1.0,
    }
    main.storage.create_shared("share-del-1", share)
    # A comment authored by the user, plus one by someone else.
    main.storage.set_comments("conv-share", [
        {"id": "c1", "user_id": user_id, "author": "Delete Me", "message": "mine"},
        {"id": "c2", "user_id": "other-user", "author": "Other", "message": "theirs"},
    ])

    r = client.request("DELETE", "/api/auth/me", json={"password": creds["password"]})
    assert r.status_code == 200

    assert main.storage.get_shared("share-del-1") is None
    remaining = main.storage.get_comments("conv-share")
    assert [c["id"] for c in remaining] == ["c2"], "only the other author's comment must survive"
