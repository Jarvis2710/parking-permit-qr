"""Tests for the database layer. Each test uses its own temporary database."""

import sqlite3
import threading
import time
from datetime import datetime, timedelta

import pytest

import config
import db


@pytest.fixture
def db_path(tmp_path):
    """Create a fresh, empty database in a temporary folder."""
    path = tmp_path / "test.db"
    db.init_db(path)
    return path


def fetch_all(db_path, sql):
    """Run a read-only query directly against the test database."""
    conn = sqlite3.connect(db_path)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def test_token_created_and_only_hash_stored(db_path):
    raw_token = db.create_token(db_path).raw_token

    rows = fetch_all(
        db_path, "SELECT token_hash, created_at, expires_at, used_at FROM qr_tokens"
    )
    assert len(rows) == 1
    token_hash, created_at, expires_at, used_at = rows[0]
    assert token_hash == db.hash_token(raw_token)
    assert token_hash != raw_token
    assert used_at is None

    created = datetime.fromisoformat(created_at)
    expires = datetime.fromisoformat(expires_at)
    assert created.utcoffset() == timedelta(0)  # stored in UTC
    assert expires - created == timedelta(minutes=config.TOKEN_VALIDITY_MINUTES)


def test_expired_token_rejected(db_path, monkeypatch):
    raw_token = db.create_token(db_path).raw_token
    later = db.utc_now() + timedelta(minutes=config.TOKEN_VALIDITY_MINUTES + 1)
    monkeypatch.setattr(db, "utc_now", lambda: later)

    with pytest.raises(db.TokenRejectedError) as error:
        db.redeem_token_and_create_permit(raw_token, "M-AB 123", db_path)

    assert error.value.reason == "expired"
    assert db.list_permits(db_path) == []


def test_used_token_rejected(db_path):
    raw_token = db.create_token(db_path).raw_token
    db.redeem_token_and_create_permit(raw_token, "M-AB 123", db_path)

    with pytest.raises(db.TokenRejectedError) as error:
        db.redeem_token_and_create_permit(raw_token, "B-XY 999", db_path)

    assert error.value.reason == "used"
    assert len(db.list_permits(db_path)) == 1


def test_unknown_token_rejected(db_path):
    with pytest.raises(db.TokenRejectedError) as error:
        db.redeem_token_and_create_permit("not-a-real-token", "M-AB 123", db_path)

    assert error.value.reason == "unknown"


def test_permit_lasts_exactly_24_hours(db_path):
    raw_token = db.create_token(db_path).raw_token
    permit = db.redeem_token_and_create_permit(raw_token, " m-ab 123 ", db_path)

    valid_from = datetime.fromisoformat(permit["valid_from"])
    valid_until = datetime.fromisoformat(permit["valid_until"])
    assert valid_until - valid_from == timedelta(hours=24)
    assert permit["license_plate"] == "M-AB 123"
    assert db.list_permits(db_path) == [permit]


def test_access_log_never_contains_raw_token(db_path):
    raw_token = db.create_token(db_path).raw_token
    db.redeem_token_and_create_permit(raw_token, "M-AB 123", db_path)

    rows = fetch_all(db_path, "SELECT timestamp, event, result FROM access_log")
    assert [(event, result) for _, event, result in rows] == [
        ("token_created", "success"),
        ("token_redeemed", "success"),
    ]
    assert all(raw_token not in " ".join(row) for row in rows)


def test_failed_permit_creation_rolls_back_and_token_stays_unused(db_path):
    raw_token = db.create_token(db_path).raw_token

    # Make every INSERT into permits fail inside the database itself.
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TRIGGER fail_permit BEFORE INSERT ON permits "
        "BEGIN SELECT RAISE(ABORT, 'forced failure'); END"
    )
    conn.commit()
    conn.close()

    with pytest.raises(sqlite3.Error, match="forced failure"):
        db.redeem_token_and_create_permit(raw_token, "M-AB 123", db_path)

    # The UPDATE that set used_at was rolled back together with the INSERT.
    assert fetch_all(db_path, "SELECT used_at FROM qr_tokens") == [(None,)]
    assert db.list_permits(db_path) == []
    assert fetch_all(db_path, "SELECT event FROM access_log") == [("token_created",)]

    # Once the problem is gone, the same token can still be redeemed.
    conn = sqlite3.connect(db_path)
    conn.execute("DROP TRIGGER fail_permit")
    conn.commit()
    conn.close()
    permit = db.redeem_token_and_create_permit(raw_token, "M-AB 123", db_path)
    assert db.list_permits(db_path) == [permit]


class SteppingClock:
    """A clock the test can move forward while another thread is waiting."""

    def __init__(self, start):
        self.now = start

    def __call__(self):
        return self.now


def redeem_while_lock_is_held(db_path, monkeypatch, raw_token, time_jump):
    """Redeem a token while another connection holds the write lock.

    The clock jumps forward by time_jump while the redemption is waiting
    for the lock. Returns ("ok", permit) or ("rejected", reason).
    """
    clock = SteppingClock(db.utc_now())
    monkeypatch.setattr(db, "utc_now", clock)
    result = {}

    def redeem():
        try:
            result["ok"] = db.redeem_token_and_create_permit(
                raw_token, "M-AB 123", db_path
            )
        except db.TokenRejectedError as error:
            result["rejected"] = error.reason

    blocker = sqlite3.connect(db_path, isolation_level=None)
    blocker.execute("BEGIN IMMEDIATE")  # hold the write lock
    thread = threading.Thread(target=redeem)
    thread.start()
    time.sleep(0.5)  # the redemption is now waiting for the lock
    clock.now += time_jump
    blocker.execute("COMMIT")  # release the lock
    blocker.close()
    thread.join(timeout=10)

    assert not thread.is_alive()
    return next(iter(result.items()))


def test_token_expiring_while_waiting_for_the_lock_is_rejected(db_path, monkeypatch):
    raw_token = db.create_token(db_path).raw_token
    time_jump = timedelta(minutes=config.TOKEN_VALIDITY_MINUTES + 1)

    outcome, value = redeem_while_lock_is_held(
        db_path, monkeypatch, raw_token, time_jump
    )

    assert (outcome, value) == ("rejected", "expired")
    assert db.list_permits(db_path) == []


def test_permit_times_are_taken_after_acquiring_the_lock(db_path, monkeypatch):
    raw_token = db.create_token(db_path).raw_token
    before_wait = db.utc_now()
    time_jump = timedelta(minutes=5)  # token is still valid afterwards

    outcome, permit = redeem_while_lock_is_held(
        db_path, monkeypatch, raw_token, time_jump
    )

    assert outcome == "ok"
    valid_from = datetime.fromisoformat(permit["valid_from"])
    valid_until = datetime.fromisoformat(permit["valid_until"])
    assert valid_from >= (before_wait + time_jump).replace(microsecond=0)
    assert valid_until - valid_from == timedelta(hours=24)


def test_simultaneous_redemption_creates_exactly_one_permit(db_path):
    raw_token = db.create_token(db_path).raw_token
    thread_count = 10
    start = threading.Barrier(thread_count)
    successes = []
    rejections = []

    def redeem(plate):
        start.wait()  # all threads try at the same moment
        try:
            # Each call opens its own connection inside db.transaction().
            successes.append(db.redeem_token_and_create_permit(raw_token, plate, db_path))
        except db.TokenRejectedError as error:
            rejections.append(error.reason)

    threads = [
        threading.Thread(target=redeem, args=(f"M-AB {i}",)) for i in range(thread_count)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(successes) == 1
    assert rejections == ["used"] * (thread_count - 1)
    assert len(db.list_permits(db_path)) == 1
