"""Password change + session revocation tests (Phase 4 / ALL-10 Task 3).

Changing the password must require the current password and revoke all
previously issued tokens (via a per-user token_version claim), forcing
every session to log in again.
"""

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def user_client(client):
    creds = {
        "email": "pwchange@example.com",
        "username": "pwchange",
        "password": "old-password-1",
        "name": "Pw Change",
        "accept_terms": True,
    }
    r = client.post("/api/auth/signup", json=creds)
    assert r.status_code == 200, r.text
    return client, creds


def test_change_password_requires_auth(client):
    r = client.post("/api/auth/change-password", json={
        "current_password": "old-password-1", "new_password": "new-password-2",
    })
    assert r.status_code == 401


def test_change_password_rejects_wrong_current_password(user_client):
    client, _ = user_client
    r = client.post("/api/auth/change-password", json={
        "current_password": "not-my-password", "new_password": "new-password-2",
    })
    assert r.status_code in (400, 403)


def test_change_password_validates_new_password(user_client):
    client, creds = user_client
    for bad in ("short", "x" * 100):
        r = client.post("/api/auth/change-password", json={
            "current_password": creds["password"], "new_password": bad,
        })
        assert r.status_code == 400, bad


def test_change_password_revokes_old_sessions(user_client):
    client, creds = user_client
    # Capture a pre-change token from the signup session.
    pre_change_token = client.cookies.get("token")
    assert pre_change_token
    # The session cookie from signup works before the change.
    assert client.get("/api/auth/me").status_code == 200

    r = client.post("/api/auth/change-password", json={
        "current_password": creds["password"], "new_password": "new-password-2",
    })
    assert r.status_code == 200, r.text

    # A token issued before the change must now be rejected. A fresh client
    # isolates the old cookie from the post-change jar (no duplicate-cookie
    # jar artifacts).
    old_session = TestClient(main.app)
    old_session.cookies.set("token", pre_change_token)
    assert old_session.get("/api/auth/me").status_code == 401

    # Old credentials no longer work; new ones do.
    r = client.post("/api/auth/login", json={
        "username": creds["username"], "password": creds["password"],
    })
    assert r.status_code == 401
    r = client.post("/api/auth/login", json={
        "username": creds["username"], "password": "new-password-2",
    })
    assert r.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_change_password_rejects_missing_current_password(user_client):
    client, _ = user_client
    r = client.post("/api/auth/change-password", json={"new_password": "new-password-2"})
    assert r.status_code in (400, 422)
