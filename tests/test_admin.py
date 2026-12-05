"""Tests for the admin area: Basic Auth, CSRF, QR code page, headers, logging."""

import base64
import logging
import re
import sqlite3
from datetime import datetime, timezone

import pytest

import app as app_module
import db

ADMIN = ("admin", "test-password")
LINK_PATTERN = re.compile(r"http://example\.test/p/([A-Za-z0-9_-]+)")


@pytest.fixture
def app(tmp_path):
    """App with a temporary database and fixed test credentials."""
    return app_module.create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": tmp_path / "test.db",
            "ADMIN_USER": ADMIN[0],
            "ADMIN_PASSWORD": ADMIN[1],
            "SECRET_KEY": "test-secret-key",
            "BASE_URL": "http://example.test/",
        }
    )


@pytest.fixture
def client(app):
    return app.test_client()


def get_csrf_token(client):
    """Load /admin and read the CSRF token from the form."""
    html = client.get("/admin", auth=ADMIN).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def create_token_page(client):
    """Submit the 'QR-Code erstellen' form like a browser would."""
    return client.post(
        "/admin/tokens", auth=ADMIN, data={"csrf_token": get_csrf_token(client)}
    )


def count_tokens(app):
    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    try:
        return conn.execute("SELECT COUNT(*) FROM qr_tokens").fetchone()[0]
    finally:
        conn.close()


# --- Authentication -------------------------------------------------------


def test_admin_without_login_returns_401(client):
    response = client.get("/admin")
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Basic")


def test_admin_with_wrong_password_returns_401(client):
    response = client.get("/admin", auth=("admin", "wrong"))
    assert response.status_code == 401


def test_create_token_without_login_returns_401(client, app):
    response = client.post("/admin/tokens")
    assert response.status_code == 401
    assert count_tokens(app) == 0


def test_unknown_admin_path_also_requires_login(client):
    assert client.get("/admin/does-not-exist").status_code == 401


def test_start_page_needs_no_login(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Parkberechtigung für Lieferanten" in response.get_data(as_text=True)


def test_admin_page_loads_with_login(client):
    response = client.get("/admin", auth=ADMIN)
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "QR-Code erstellen" in html
    assert "Noch keine Parkberechtigungen vorhanden." in html


# --- Token creation and QR code -------------------------------------------


def test_create_token_shows_qr_image_link_and_expiry(client, app):
    response = create_token_page(client)
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "nur" in html and "einmal" in html  # one-time warning
    assert "Gültig bis:" in html
    assert count_tokens(app) == 1

    # The QR code is an embedded PNG image, not a file on disk.
    match = re.search(r'<img class="qr" src="data:image/png;base64,([^"]+)"', html)
    assert match is not None
    assert base64.b64decode(match.group(1)).startswith(b"\x89PNG\r\n\x1a\n")

    # The link uses BASE_URL (trailing slash removed) and /p/<token>.
    assert LINK_PATTERN.search(html) is not None


def test_raw_token_is_not_stored_in_database(client, app):
    html = create_token_page(client).get_data(as_text=True)
    raw_token = LINK_PATTERN.search(html).group(1)

    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    try:
        rows = conn.execute("SELECT * FROM qr_tokens").fetchall()
        log_rows = conn.execute("SELECT * FROM access_log").fetchall()
    finally:
        conn.close()

    stored_text = " ".join(str(value) for row in rows + log_rows for value in row)
    assert raw_token not in stored_text
    assert db.hash_token(raw_token) in stored_text


# --- CSRF -----------------------------------------------------------------


def test_create_token_without_csrf_token_is_rejected(client, app):
    response = client.post("/admin/tokens", auth=ADMIN)
    assert response.status_code == 400
    assert count_tokens(app) == 0


def test_create_token_with_invalid_csrf_token_is_rejected(client, app):
    get_csrf_token(client)  # starts a session, like a real browser visit
    response = client.post(
        "/admin/tokens", auth=ADMIN, data={"csrf_token": "forged-value"}
    )
    assert response.status_code == 400
    assert count_tokens(app) == 0


# --- Security headers -----------------------------------------------------


def test_token_page_is_not_cached_and_sends_no_referrer(client):
    response = create_token_page(client)
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Referrer-Policy"] == "no-referrer"


def test_all_admin_responses_are_not_cached(client):
    assert client.get("/admin", auth=ADMIN).headers["Cache-Control"] == "no-store"
    assert client.get("/admin").headers["Cache-Control"] == "no-store"  # 401


# --- Permit table ---------------------------------------------------------


def test_permit_table_shows_berlin_time_and_status(client, app, monkeypatch):
    db_path = app.config["DATABASE_PATH"]

    # A permit from January 2026 (long expired). 12:00 UTC = 13:00 in Berlin (CET).
    old_time = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(db, "utc_now", lambda: old_time)
    old_token = db.create_token(db_path).raw_token
    db.redeem_token_and_create_permit(old_token, "M-OLD 1", db_path)
    monkeypatch.undo()

    # A permit created now (active).
    new_token = db.create_token(db_path).raw_token
    db.redeem_token_and_create_permit(new_token, "B-NEW 2", db_path)

    html = client.get("/admin", auth=ADMIN).get_data(as_text=True)
    assert "M-OLD 1" in html and "B-NEW 2" in html
    assert "15.01.2026 13:00" in html  # valid from, Berlin time
    assert "16.01.2026 13:00" in html  # valid until, exactly 24 h later
    assert "abgelaufen" in html
    assert "aktiv" in html


# --- Secrets and logging --------------------------------------------------


def test_generated_secret_key_is_never_printed_or_logged(
    monkeypatch, tmp_path, capsys, caplog
):
    # setenv + delenv: the variables are unset during the test, and monkeypatch
    # restores the original state afterwards (create_app writes to os.environ).
    for name in ("SECRET_KEY", "ADMIN_PASSWORD"):
        monkeypatch.setenv(name, "placeholder")
        monkeypatch.delenv(name)
    monkeypatch.setattr(app_module.config, "DATABASE_PATH", str(tmp_path / "x.db"))

    with caplog.at_level(logging.DEBUG):  # capture every log message
        created = app_module.create_app()
        created.test_client().get("/admin")  # also one request
    printed = capsys.readouterr()
    everything = printed.out + printed.err + caplog.text
    secret_key = created.config["SECRET_KEY"]

    assert secret_key not in everything
    assert "SECRET_KEY not set, generated a random value" in printed.out
    assert created.config["ADMIN_PASSWORD"] in printed.out  # needed to log in


def test_existing_secret_key_is_never_printed(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("SECRET_KEY", "my-real-secret-key-value")
    monkeypatch.setenv("ADMIN_PASSWORD", "my-real-password")
    monkeypatch.setattr(app_module.config, "DATABASE_PATH", str(tmp_path / "x.db"))

    app_module.create_app()
    printed = capsys.readouterr()

    assert "my-real-secret-key-value" not in printed.out + printed.err
    assert "my-real-password" not in printed.out + printed.err


# --- Debug mode -----------------------------------------------------------


def test_debug_is_off_by_default():
    assert app_module.run_settings({}) == ("127.0.0.1", 5000, False)


def test_debug_can_be_enabled_on_this_computer_only():
    assert app_module.run_settings({"APP_DEBUG": "1"}) == ("127.0.0.1", 5000, True)


def test_network_mode_without_debug_is_allowed():
    settings = app_module.run_settings({"APP_HOST": "0.0.0.0", "APP_PORT": "8000"})
    assert settings == ("0.0.0.0", 8000, False)


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.20", "::"])
def test_debug_is_refused_on_network_hosts(host):
    with pytest.raises(ValueError, match="debugger"):
        app_module.run_settings({"APP_HOST": host, "APP_DEBUG": "true"})


def test_log_filter_hides_token_and_client_ip_in_request_line(app, caplog):
    raw_token = "AbC123-secret_token"
    with caplog.at_level(logging.INFO, logger="werkzeug"):
        # Same call shape as the Werkzeug dev server's request log.
        logging.getLogger("werkzeug").info(
            '192.168.1.57 - - [05/Dec/2026 18:00:00] "%s" %s %s',
            f"GET /p/{raw_token} HTTP/1.1",
            404,
            "-",
        )

    assert raw_token not in caplog.text
    assert "/p/[REDACTED]" in caplog.text
    assert "192.168.1.57" not in caplog.text
    assert "[client] - - [05/Dec/2026 18:00:00]" in caplog.text
