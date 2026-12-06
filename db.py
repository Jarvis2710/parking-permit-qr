"""Database layer: SQLite schema and helper functions (no ORM)."""

import hashlib
import secrets
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

import config

# A permit is always valid for exactly 24 hours (not configurable).
PERMIT_VALIDITY = timedelta(hours=24)

SCHEMA = """
CREATE TABLE IF NOT EXISTS qr_tokens (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash  TEXT    NOT NULL UNIQUE,
    created_at  TEXT    NOT NULL,
    expires_at  TEXT    NOT NULL,
    used_at     TEXT
);

CREATE TABLE IF NOT EXISTS permits (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    license_plate  TEXT    NOT NULL,
    token_id       INTEGER NOT NULL UNIQUE REFERENCES qr_tokens (id),
    valid_from     TEXT    NOT NULL,
    valid_until    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS access_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp  TEXT    NOT NULL,
    event      TEXT    NOT NULL,
    result     TEXT    NOT NULL
);
"""


class NewToken(NamedTuple):
    """Result of create_token(): the raw token (shown once) and its expiry."""

    raw_token: str
    expires_at: str


class TokenRejectedError(Exception):
    """Raised when a token cannot be redeemed.

    `reason` is one of: "unknown", "used", "expired".
    """

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def utc_now():
    """Return the current time in UTC."""
    return datetime.now(timezone.utc)


def to_iso(moment):
    """Convert a datetime to a UTC ISO string, e.g. 2026-12-05T18:00:00+00:00."""
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def hash_token(raw_token):
    """Return the SHA-256 hash of a raw token as a hex string."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def get_connection(db_path=None):
    """Open a new connection with foreign keys enabled.

    isolation_level=None means Python does not open transactions on its own;
    we start them explicitly in transaction().
    """
    conn = sqlite3.connect(
        db_path or config.DATABASE_PATH, timeout=10, isolation_level=None
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction(db_path=None):
    """Run a block of writes as one atomic transaction.

    BEGIN IMMEDIATE takes the write lock at the start, so two connections
    cannot change the same data at the same time. Everything is committed
    together, or rolled back together if an error happens.
    """
    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")
    finally:
        conn.close()


def init_db(db_path=None):
    """Create all tables if they do not exist yet."""
    with closing(get_connection(db_path)) as conn:
        conn.executescript(SCHEMA)


def log_event(conn, event, result):
    """Write one entry to access_log (never raw tokens or IP addresses)."""
    conn.execute(
        "INSERT INTO access_log (timestamp, event, result) VALUES (?, ?, ?)",
        (to_iso(utc_now()), event, result),
    )


def create_token(db_path=None):
    """Create a new single-use token and return it as a NewToken.

    Only the hash is stored. The raw token is returned here once and
    can never be read from the database again.
    """
    raw_token = secrets.token_urlsafe(32)
    now = utc_now()
    expires_at = to_iso(now + timedelta(minutes=config.TOKEN_VALIDITY_MINUTES))
    with transaction(db_path) as conn:
        conn.execute(
            "INSERT INTO qr_tokens (token_hash, created_at, expires_at) "
            "VALUES (?, ?, ?)",
            (hash_token(raw_token), to_iso(now), expires_at),
        )
        log_event(conn, "token_created", "success")
    return NewToken(raw_token, expires_at)


def _rejection_reason(conn, token_hash):
    """Explain why a token could not be redeemed."""
    row = conn.execute(
        "SELECT used_at FROM qr_tokens WHERE token_hash = ?", (token_hash,)
    ).fetchone()
    if row is None:
        return "unknown"
    if row["used_at"] is not None:
        return "used"
    return "expired"


def check_token(raw_token, db_path=None):
    """Return True if the token exists, is unused and not expired.

    Only reads the token (it is NOT used up), so showing the plate form is
    safe. The check is written to access_log; for rejections the internal
    reason is logged, but never the raw token.
    """
    token_hash = hash_token(raw_token)
    now = to_iso(utc_now())
    with transaction(db_path) as conn:
        row = conn.execute(
            "SELECT id FROM qr_tokens "
            "WHERE token_hash = ? AND used_at IS NULL AND expires_at > ?",
            (token_hash, now),
        ).fetchone()
        if row is not None:
            log_event(conn, "token_checked", "valid")
        else:
            reason = _rejection_reason(conn, token_hash)
            log_event(conn, "token_checked", f"rejected_{reason}")
    return row is not None


def log_invalid_plate(db_path=None):
    """Record that a submitted plate was invalid (the plate itself is not stored)."""
    with transaction(db_path) as conn:
        log_event(conn, "plate_submitted", "rejected_invalid_plate")


def redeem_token_and_create_permit(raw_token, license_plate, db_path=None):
    """Mark the token as used and create a 24-hour permit, atomically.

    The UPDATE only succeeds if the token exists, is unused and not expired.
    If it changed exactly one row, the permit is inserted in the same
    transaction. Returns the new permit as a dict, or raises
    TokenRejectedError.

    The current time is read only after the write lock is acquired, so a
    request that had to wait for another one still checks expiry and
    calculates the permit's validity with the correct time.
    """
    plate = license_plate.strip().upper()
    if not plate:
        raise ValueError("license_plate must not be empty")

    token_hash = hash_token(raw_token)
    reason = None

    with transaction(db_path) as conn:
        now = utc_now()  # write lock is held from here on
        valid_from = to_iso(now)
        valid_until = to_iso(now + PERMIT_VALIDITY)
        cursor = conn.execute(
            "UPDATE qr_tokens SET used_at = ? "
            "WHERE token_hash = ? AND used_at IS NULL AND expires_at > ?",
            (valid_from, token_hash, valid_from),
        )
        if cursor.rowcount == 1:
            token_id = conn.execute(
                "SELECT id FROM qr_tokens WHERE token_hash = ?", (token_hash,)
            ).fetchone()["id"]
            cursor = conn.execute(
                "INSERT INTO permits "
                "(license_plate, token_id, valid_from, valid_until) "
                "VALUES (?, ?, ?, ?)",
                (plate, token_id, valid_from, valid_until),
            )
            permit_id = cursor.lastrowid
            log_event(conn, "token_redeemed", "success")
        else:
            reason = _rejection_reason(conn, token_hash)
            log_event(conn, "token_redeemed", f"rejected_{reason}")

    if reason is not None:
        raise TokenRejectedError(reason)

    return {
        "id": permit_id,
        "license_plate": plate,
        "token_id": token_id,
        "valid_from": valid_from,
        "valid_until": valid_until,
    }


def list_permits(db_path=None):
    """Return all permits as a list of dicts, newest first."""
    with closing(get_connection(db_path)) as conn:
        rows = conn.execute(
            "SELECT id, license_plate, token_id, valid_from, valid_until "
            "FROM permits ORDER BY valid_from DESC, id DESC"
        ).fetchall()
    return [dict(row) for row in rows]
