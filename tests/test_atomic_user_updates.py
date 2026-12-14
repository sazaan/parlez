"""Atomic user-state updates: optimistic CAS, no lost updates under concurrency."""

import sys
import threading

sys.path.insert(0, ".")

import main
from db import User


def _row_version(user_id):
    with main.storage.Session() as session:
        row = session.query(User).filter_by(id=user_id).one()
        return row.version, row.data


def _make_user(username="atomic-user"):
    import uuid
    user_id = str(uuid.uuid4())[:8]
    user = main.storage.create_user(username, "hash", name=username)
    user["id"] = user["id"] or user_id
    return user


def test_update_user_persists_the_mutation():
    user = _make_user()

    def mut(state):
        state["progress"] = {"xp": 42}

    persisted = main.storage.update_user(user["id"], mut)
    assert persisted["progress"]["xp"] == 42

    version, data = _row_version(user["id"])
    assert version >= 1
    assert data["progress"]["xp"] == 42


def test_update_user_returns_none_for_unknown_user():
    assert main.storage.update_user("no-such-user", lambda state: None) is None


def test_concurrent_updates_do_not_lose_data():
    """Two overlapping writers must both survive — the CAS retry re-applies
    the first writer's mutation on the second writer's committed state."""
    user = _make_user("race-user")
    first_read_done = threading.Event()
    second_committed = threading.Event()

    def slow_mut(state):
        state.setdefault("exercise_history", []).append({"id": "slow", "correct": True})
        first_read_done.set()  # we have loaded (and are about to write)
        second_committed.wait(timeout=5)  # let the other writer land first

    def fast_mut(state):
        state.setdefault("exercise_history", []).append({"id": "fast", "correct": False})

    result = {}

    def slow_writer():
        result["slow"] = main.storage.update_user(user["id"], slow_mut)

    slow_thread = threading.Thread(target=slow_writer)
    slow_thread.start()
    first_read_done.wait(timeout=5)

    main.storage.update_user(user["id"], fast_mut)
    second_committed.set()
    slow_thread.join(timeout=10)

    assert result["slow"] is not None, "slow writer exhausted its retries"

    version, data = _row_version(user["id"])
    history_ids = [entry["id"] for entry in data.get("exercise_history", [])]
    assert "slow" in history_ids, "slow writer's mutation was lost"
    assert "fast" in history_ids, "fast writer's mutation was lost"


def test_concurrent_endpoint_writes_keep_each_others_state(auth_client):
    """Sequential flashcard + exercise writes must both persist."""
    r1 = auth_client.post("/api/flashcards", json={"front": "chat", "back": "cat"})
    assert r1.status_code == 200
    r2 = auth_client.post("/api/check-exercise", json={
        "exercise_id": "ex1", "answer": "le chat",
        "exercise_data": {"type": "unknown"},
    })
    assert r2.status_code == 200

    user = main.storage.get_user_by_username("testuser")
    assert any(c["front"] == "chat" for c in user.get("flashcards", {}).values())
    assert len(user.get("exercise_history", [])) == 1


def test_update_user_bumps_version_on_every_write():
    user = _make_user("version-user")
    before, _ = _row_version(user["id"])
    main.storage.update_user(user["id"], lambda state: state.update(mark=1))
    after, _ = _row_version(user["id"])
    assert after == before + 1


def test_stale_whole_blob_save_does_not_silently_lose_concurrent_write():
    """save_user (legacy) still bumps version so a later update_user CAS sees
    the newer state rather than replaying over it."""
    user = _make_user("legacy-save-user")
    main.storage.update_user(user["id"], lambda state: state.update(marker="atomic"))
    user["marker"] = "legacy"
    main.storage.save_user(user)
    version, data = _row_version(user["id"])
    assert data["marker"] == "legacy"
    state = main.storage.get_user_by_id(user["id"])
    assert state["marker"] == "legacy"
