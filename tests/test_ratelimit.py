"""Tests for in-memory rate limiting (fake clock, no real waiting)."""

import re
import sqlite3
import threading

import pytest

import app as app_module
import config
import db
from ratelimit import RateLimitExceeded, SlidingWindowLimiter

ADMIN = ("admin", "test-password")
IP_A = "10.0.0.1"
IP_B = "10.0.0.2"
TOKEN_LIMIT = config.TOKEN_FAILURE_LIMIT  # 10
ADMIN_LIMIT = config.ADMIN_LOGIN_FAILURE_LIMIT  # 5
WINDOW = config.TOKEN_FAILURE_WINDOW_SECONDS  # 600


class FakeClock:
    """A clock that only moves when the test says so."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def app(tmp_path, clock):
    """App with default limits from config.py, but a fake clock."""
    return app_module.create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": tmp_path / "test.db",
            "ADMIN_USER": ADMIN[0],
            "ADMIN_PASSWORD": ADMIN[1],
            "SECRET_KEY": "test-secret-key",
            "BASE_URL": "http://example.test",
            "RATE_LIMIT_CLOCK": clock,
        }
    )


@pytest.fixture
def client(app):
    return app.test_client()


def get_from(client, url, ip, **kwargs):
    return client.get(url, environ_base={"REMOTE_ADDR": ip}, **kwargs)


def access_log_count(app):
    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    try:
        return conn.execute("SELECT COUNT(*) FROM access_log").fetchone()[0]
    finally:
        conn.close()


def use_up_token_limit(client, ip):
    for i in range(TOKEN_LIMIT):
        assert get_from(client, f"/p/unknown-{i}", ip).status_code == 404


# --- The limiter on its own -----------------------------------------------


def test_limiter_blocks_after_max_failures(clock):
    limiter = SlidingWindowLimiter(3, 60, clock=clock)
    for _ in range(3):
        limiter.attempt("a")
    with pytest.raises(RateLimitExceeded) as error:
        limiter.attempt("a")
    assert error.value.retry_after == 60


def test_limiter_successes_are_not_counted(clock):
    limiter = SlidingWindowLimiter(3, 60, clock=clock)
    for _ in range(10):
        limiter.attempt("a").succeeded()
    limiter.attempt("a")  # still allowed


def test_limiter_window_slides(clock):
    limiter = SlidingWindowLimiter(2, 60, clock=clock)
    limiter.attempt("a")
    clock.advance(30)
    limiter.attempt("a")
    with pytest.raises(RateLimitExceeded) as error:
        limiter.attempt("a")
    assert error.value.retry_after == 30  # until the first failure expires
    clock.advance(30)
    limiter.attempt("a")  # first failure expired, one slot free again


def test_limiter_forgets_old_entries(clock):
    limiter = SlidingWindowLimiter(5, 60, clock=clock)
    for i in range(100):
        limiter.attempt(f"ip-{i}")
    assert limiter.tracked_keys() == 100
    clock.advance(61)
    limiter.attempt("new-ip")  # triggers the cleanup
    assert limiter.tracked_keys() == 1


def test_limiter_is_exact_under_simultaneous_attempts(clock):
    limiter = SlidingWindowLimiter(10, 60, clock=clock)
    thread_count = 50
    start = threading.Barrier(thread_count)
    allowed = []
    blocked = []

    def try_once():
        start.wait()
        try:
            limiter.attempt("same-ip")
            allowed.append(1)
        except RateLimitExceeded:
            blocked.append(1)

    threads = [threading.Thread(target=try_once) for _ in range(thread_count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(allowed) == 10
    assert len(blocked) == 40


# --- Token lookups on /p/<token> ------------------------------------------


def test_token_limit_triggers_after_n_failures(client):
    use_up_token_limit(client, IP_A)
    response = get_from(client, "/p/another-unknown", IP_A)

    assert response.status_code == 429
    assert response.headers["Retry-After"] == str(WINDOW)
    assert "Zu viele Versuche" in response.get_data(as_text=True)
    assert "10 Minuten" in response.get_data(as_text=True)


def test_429_keeps_token_page_protections(client):
    use_up_token_limit(client, IP_A)
    response = get_from(client, "/p/some-token", IP_A)
    assert response.status_code == 429
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Referrer-Policy"] == "no-referrer"


def test_blocked_requests_create_no_access_log_entries(client, app):
    use_up_token_limit(client, IP_A)
    before = access_log_count(app)
    for _ in range(5):
        assert get_from(client, "/p/unknown", IP_A).status_code == 429
    assert access_log_count(app) == before


def test_blocked_ip_is_blocked_even_with_a_valid_token(client, app):
    raw = db.create_token(app.config["DATABASE_PATH"]).raw_token
    use_up_token_limit(client, IP_A)
    assert get_from(client, f"/p/{raw}", IP_A).status_code == 429


def test_other_ip_is_unaffected(client, app):
    use_up_token_limit(client, IP_A)
    raw = db.create_token(app.config["DATABASE_PATH"]).raw_token

    assert get_from(client, f"/p/{raw}", IP_B).status_code == 200
    assert get_from(client, "/p/unknown", IP_B).status_code == 404  # not 429


def test_token_window_expires(client, clock):
    use_up_token_limit(client, IP_A)
    assert get_from(client, "/p/unknown", IP_A).status_code == 429
    clock.advance(WINDOW)
    assert get_from(client, "/p/unknown", IP_A).status_code == 404


def test_successful_lookups_are_not_counted(client, app):
    raw = db.create_token(app.config["DATABASE_PATH"]).raw_token
    for _ in range(TOKEN_LIMIT * 2):
        assert get_from(client, f"/p/{raw}", IP_A).status_code == 200


def test_valid_driver_flow_still_works_after_some_failures(client, app):
    for i in range(TOKEN_LIMIT - 1):
        get_from(client, f"/p/unknown-{i}", IP_A)

    raw = db.create_token(app.config["DATABASE_PATH"]).raw_token
    form_page = get_from(client, f"/p/{raw}", IP_A)
    csrf = re.search(r'name="csrf_token" value="([^"]+)"', form_page.get_data(as_text=True))
    response = client.post(
        f"/p/{raw}",
        data={"csrf_token": csrf.group(1), "license_plate": "M-AB 123"},
        environ_base={"REMOTE_ADDR": IP_A},
    )

    assert response.status_code == 200
    assert "Parkerlaubnis erteilt" in response.get_data(as_text=True)


def test_simultaneous_failed_lookups_never_exceed_the_limit(app):
    thread_count = 20
    start = threading.Barrier(thread_count)
    statuses = []

    def lookup(i):
        client = app.test_client()  # each thread has its own client
        start.wait()
        statuses.append(get_from(client, f"/p/unknown-{i}", IP_A).status_code)

    threads = [threading.Thread(target=lookup, args=(i,)) for i in range(thread_count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert statuses.count(404) == TOKEN_LIMIT
    assert statuses.count(429) == thread_count - TOKEN_LIMIT


# --- Admin login ----------------------------------------------------------


def test_admin_brute_force_is_blocked(client):
    for i in range(ADMIN_LIMIT):
        response = get_from(client, "/admin", IP_A, auth=("admin", f"guess-{i}"))
        assert response.status_code == 401

    blocked = get_from(client, "/admin", IP_A, auth=ADMIN)  # even the right password
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"] == str(config.ADMIN_LOGIN_FAILURE_WINDOW_SECONDS)
    assert blocked.headers["Cache-Control"] == "no-store"
    assert "Zu viele Versuche" in blocked.get_data(as_text=True)


def test_admin_block_does_not_affect_other_ip(client):
    for i in range(ADMIN_LIMIT):
        get_from(client, "/admin", IP_A, auth=("admin", f"guess-{i}"))
    assert get_from(client, "/admin", IP_B, auth=ADMIN).status_code == 200


def test_admin_window_expires(client, clock):
    for i in range(ADMIN_LIMIT):
        get_from(client, "/admin", IP_A, auth=("admin", f"guess-{i}"))
    assert get_from(client, "/admin", IP_A, auth=ADMIN).status_code == 429
    clock.advance(config.ADMIN_LOGIN_FAILURE_WINDOW_SECONDS)
    assert get_from(client, "/admin", IP_A, auth=ADMIN).status_code == 200


def test_requests_without_credentials_are_not_failed_logins(client):
    # A browser first asks without credentials, then shows the login box.
    for _ in range(ADMIN_LIMIT * 2):
        assert get_from(client, "/admin", IP_A).status_code == 401
    assert get_from(client, "/admin", IP_A, auth=ADMIN).status_code == 200


def test_successful_admin_requests_are_not_counted(client):
    for _ in range(ADMIN_LIMIT * 2):
        assert get_from(client, "/admin", IP_A, auth=ADMIN).status_code == 200


# --- Privacy --------------------------------------------------------------


def test_ip_addresses_are_never_stored_in_the_database(client, app):
    use_up_token_limit(client, IP_A)
    get_from(client, "/admin", IP_B, auth=("admin", "wrong"))

    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    try:
        stored = [
            str(value)
            for table in ("qr_tokens", "permits", "access_log")
            for row in conn.execute(f"SELECT * FROM {table}")  # fixed table names
            for value in row
        ]
    finally:
        conn.close()
    assert not any("10.0.0." in value for value in stored)


def test_x_forwarded_for_is_ignored(client):
    use_up_token_limit(client, IP_A)
    response = client.get(
        "/p/unknown",
        environ_base={"REMOTE_ADDR": IP_A},
        headers={"X-Forwarded-For": "203.0.113.9"},
    )
    assert response.status_code == 429  # a fake header does not reset the limit
