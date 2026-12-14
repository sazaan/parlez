"""Phase 4 follow-up tests (ALL-24).

Covers the follow-ups that needed no operator decision:

- Full-account data export: GET /api/account/export returns every
  user-keyed record and nothing belonging to anyone else (follow-up 3).
- Payment webhook inbox purge: rows older than the retention window are
  removed; recent rows survive (follow-up 7).
"""

import time

import bcrypt
import pytest

from db import (
    ChatMessage, Conversation, Entitlement, PaymentAttempt, PaymentEvent,
    User, UserFlashcard, XpLedger,
)

import main


@pytest.fixture
def signed_up_client(client):
    """Register + log in a dedicated user; return (client, token)."""
    creds = {
        "email": "exportme@example.com",
        "username": "exportme",
        "password": "sup3rsecret!",
        "name": "Export Me",
        "accept_terms": True,
    }
    r = client.post("/api/auth/signup", json=creds)
    assert r.status_code == 200, r.text
    r = client.post("/api/auth/login", json={
        "username": creds["username"], "password": creds["password"],
    })
    assert r.status_code == 200, r.text
    client.headers["Authorization"] = f"Bearer {r.json()['token']}"
    return client


def _seed_user_data(user_id, suffix=""):
    """Seed one row in each exported table for this user."""
    with main.storage.Session() as session:
        with session.begin():
            conv_id = f"conv-{user_id[:8]}{suffix}"
            session.add(Conversation(id=conv_id, user_id=user_id, title="Small talk",
                                     created_at=1.0, updated_at=2.0))
            session.add(ChatMessage(conv_id=conv_id, user_id=user_id, role="user",
                                    content="bonjour", created_at=1.0))
            session.add(XpLedger(user_id=user_id, delta=5, reason="lesson",
                                 event_id=f"evt-{suffix or 'x'}", day="2026-12-14", created_at=1.0))
            session.add(UserFlashcard(card_id=f"card-{suffix or 'x'}", user_id=user_id,
                                      card={"front": "le"}, updated_at=1.0))
            session.add(PaymentAttempt(id=f"pay-{suffix or 'x'}", user_id=user_id,
                                       plan_id="core", provider="esewa", amount_npr=499,
                                       created_at=1.0, updated_at=1.0))
            session.add(Entitlement(user_id=user_id, plan="core", updated_at=1.0))
    return conv_id


def test_export_requires_authentication(client):
    r = client.get("/api/account/export")
    assert r.status_code == 401


def test_export_returns_everything(signed_up_client):
    client = signed_up_client
    # Find the caller's id via /api/auth/me.
    me = client.get("/api/auth/me").json()
    user_id = me["id"]

    conv_id = _seed_user_data(user_id)

    r = client.get("/api/account/export")
    assert r.status_code == 200, r.text
    payload = r.json()

    assert payload["format_version"] == 1
    assert payload["account"]["id"] == user_id
    assert payload["account"]["username"] == "exportme"

    convs = payload["conversations"]
    assert [c["id"] for c in convs] == [conv_id]
    assert convs[0]["title"] == "Small talk"
    assert convs[0]["messages"] == [{"role": "user", "content": "bonjour", "created_at": 1.0}]

    assert [f["card"] for f in payload["flashcards"]] == [{"front": "le"}]
    assert [x["delta"] for x in payload["xp_ledger"]] == [5]
    assert [a["id"] for a in payload["payments"]["attempts"]] and \
        payload["payments"]["attempts"][0]["amount_npr"] == 499
    assert payload["payments"]["entitlement"]["plan"] == "core"


def test_export_is_scoped_to_the_caller(client, signed_up_client):
    """Rows owned by another user must not leak into the export."""
    other = main.storage.create_user(
        "otheruser",
        bcrypt.hashpw(b"whatever", bcrypt.gensalt()).decode(),
    )
    _seed_user_data(other["id"], suffix="other")

    r = signed_up_client.get("/api/account/export")
    assert r.status_code == 200
    payload = r.json()

    assert payload["conversations"] == []
    assert payload["flashcards"] == []
    assert payload["xp_ledger"] == []
    assert payload["payments"]["attempts"] == []
    assert payload["payments"]["entitlement"] is None


def test_payment_event_purge_removes_only_old_rows():
    """Follow-up 7: aged idempotency rows are purged, recent rows survive."""
    now = time.time()
    with main.storage.Session() as session:
        with session.begin():
            session.add(PaymentEvent(id="old:1", provider="esewa", event_type="payment_completed",
                                     payload={"attempt_id": "a1", "amount_npr": 499},
                                     created_at=now - 91 * 86400))
            session.add(PaymentEvent(id="fresh:1", provider="esewa", event_type="payment_completed",
                                     payload={"attempt_id": "a2", "amount_npr": 499},
                                     created_at=now - 10 * 86400))

    purged = main.storage.purge_old_payment_events(now - 90 * 86400)
    assert purged >= 1

    with main.storage.Session() as session:
        remaining = {row.id for row in session.query(PaymentEvent).all()}
    assert "old:1" not in remaining
    assert "fresh:1" in remaining


def test_retention_default_is_ninety_days():
    """The documented window (§2) and the code default must stay in sync."""
    assert main.PAYMENT_EVENT_RETENTION_DAYS == 90


def test_frontend_wiring():
    """The settings modal exposes the export button and app.js calls the API."""
    with open("static/index.html", encoding="utf-8") as fh:
        html = fh.read()
    assert 'id="btnExportAll"' in html

    with open("static/app.js", encoding="utf-8") as fh:
        js = fh.read()
    assert "/api/account/export" in js
    assert "exportAllDataSubmit" in js
