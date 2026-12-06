"""Tests for the public driver pages: plate form, success page, invalid tokens."""

import re
import sqlite3
from datetime import datetime, timedelta

import pytest

import app as app_module
import config
import db

ADMIN = ("admin", "test-password")
GENERIC_MESSAGE = "Dieser QR-Code ist ungültig, abgelaufen oder wurde bereits verwendet."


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
            "BASE_URL": "http://example.test",
        }
    )


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def raw_token(app):
    """A fresh, valid token in the test database."""
    return db.create_token(app.config["DATABASE_PATH"]).raw_token


def csrf_from(response):
    html = response.get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', html).group(1)


def submit_plate(client, raw_token, plate):
    """Open the form like a browser, then submit the plate."""
    form_page = client.get(f"/p/{raw_token}")
    return client.post(
        f"/p/{raw_token}",
        data={"csrf_token": csrf_from(form_page), "license_plate": plate},
    )


def token_used_at(app, raw_token):
    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    try:
        return conn.execute(
            "SELECT used_at FROM qr_tokens WHERE token_hash = ?",
            (db.hash_token(raw_token),),
        ).fetchone()[0]
    finally:
        conn.close()


def access_log(app):
    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    try:
        return conn.execute("SELECT timestamp, event, result FROM access_log").fetchall()
    finally:
        conn.close()


# --- Valid flow -----------------------------------------------------------


def test_full_flow_from_admin_qr_code_to_permit(client, app):
    # 1. Admin creates a QR code.
    admin_page = client.get("/admin", auth=ADMIN)
    token_page = client.post(
        "/admin/tokens", auth=ADMIN, data={"csrf_token": csrf_from(admin_page)}
    )
    raw = re.search(
        r"http://example\.test/p/([A-Za-z0-9_-]+)", token_page.get_data(as_text=True)
    ).group(1)

    # 2. Driver opens the link (no login) and sees the form.
    form_page = client.get(f"/p/{raw}")
    assert form_page.status_code == 200
    assert 'name="license_plate"' in form_page.get_data(as_text=True)

    # 3. Driver submits the plate (lower case and spaces are fine).
    success = client.post(
        f"/p/{raw}",
        data={"csrf_token": csrf_from(form_page), "license_plate": " m ab 123 "},
    )
    html = success.get_data(as_text=True)
    assert success.status_code == 200
    assert "Parkerlaubnis erteilt" in html
    assert "M-AB 123" in html

    # 4. The permit exists and lasts exactly 24 hours.
    permits = db.list_permits(app.config["DATABASE_PATH"])
    assert len(permits) == 1
    permit = permits[0]
    assert permit["license_plate"] == "M-AB 123"
    valid_from = datetime.fromisoformat(permit["valid_from"])
    valid_until = datetime.fromisoformat(permit["valid_until"])
    assert valid_until - valid_from == timedelta(hours=24)

    # 5. The success page shows both times in Berlin time.
    assert f"{app_module.format_local_time(permit['valid_from'])} Uhr" in html
    assert f"{app_module.format_local_time(permit['valid_until'])} Uhr" in html

    # 6. The permit appears on the admin page as active.
    admin_html = client.get("/admin", auth=ADMIN).get_data(as_text=True)
    assert "M-AB 123" in admin_html
    assert "status-active" in admin_html


def test_success_page_says_the_barrier_release_is_only_simulated(client, raw_token):
    html = submit_plate(client, raw_token, "B-AB 123").get_data(as_text=True)

    assert "Parkerlaubnis erteilt" in html
    assert "B-AB 123" in html
    assert "Gültig ab" in html and "Gültig bis" in html
    assert "Simulation:" in html
    assert (
        "Die Freigabe wird nur in dieser Anwendung gespeichert, "
        "es ist keine echte Schranke angebunden."
    ) in " ".join(html.split())  # ignore line breaks in the template
    assert "Die Schranke wird geöffnet" not in html


def test_showing_the_form_does_not_use_up_the_token(client, app, raw_token):
    for _ in range(3):
        assert client.get(f"/p/{raw_token}").status_code == 200
    assert token_used_at(app, raw_token) is None


def test_driver_pages_need_no_admin_login(client, raw_token):
    response = client.get(f"/p/{raw_token}")
    assert response.status_code == 200
    assert "WWW-Authenticate" not in response.headers


# --- Invalid plate --------------------------------------------------------


@pytest.mark.parametrize("plate", ["", "   ", "MAB123", "M-ABC 12345", "<script>"])
def test_invalid_plate_shows_form_again_and_token_stays_usable(
    client, app, raw_token, plate
):
    response = submit_plate(client, raw_token, plate)
    html = response.get_data(as_text=True)

    assert response.status_code == 400
    assert "gültiges deutsches Kennzeichen" in html
    assert 'name="license_plate"' in html
    assert "<script>" not in html  # entered value is escaped
    assert token_used_at(app, raw_token) is None
    assert db.list_permits(app.config["DATABASE_PATH"]) == []

    # The same token still works with a correct plate.
    assert submit_plate(client, raw_token, "M-AB 123").status_code == 200


# --- Rejected tokens ------------------------------------------------------


def test_second_submit_with_same_token_is_rejected(client, app, raw_token):
    form_page = client.get(f"/p/{raw_token}")
    csrf = csrf_from(form_page)
    first = client.post(
        f"/p/{raw_token}", data={"csrf_token": csrf, "license_plate": "M-AB 123"}
    )
    second = client.post(
        f"/p/{raw_token}", data={"csrf_token": csrf, "license_plate": "B-XY 999"}
    )

    assert first.status_code == 200
    assert second.status_code == 404
    assert GENERIC_MESSAGE in second.get_data(as_text=True)
    assert client.get(f"/p/{raw_token}").status_code == 404  # form is gone too
    assert len(db.list_permits(app.config["DATABASE_PATH"])) == 1


def test_expired_token_is_rejected(client, app, raw_token, monkeypatch):
    form_page = client.get(f"/p/{raw_token}")  # still valid here
    later = db.utc_now() + timedelta(minutes=config.TOKEN_VALIDITY_MINUTES + 1)
    monkeypatch.setattr(db, "utc_now", lambda: later)

    get_response = client.get(f"/p/{raw_token}")
    post_response = client.post(
        f"/p/{raw_token}",
        data={"csrf_token": csrf_from(form_page), "license_plate": "M-AB 123"},
    )

    for response in (get_response, post_response):
        assert response.status_code == 404
        assert GENERIC_MESSAGE in response.get_data(as_text=True)
    assert db.list_permits(app.config["DATABASE_PATH"]) == []


def test_unknown_token_shows_generic_message(client, raw_token):
    get_response = client.get("/p/this-token-does-not-exist")

    # A POST with a valid CSRF token (taken from a real form page).
    csrf = csrf_from(client.get(f"/p/{raw_token}"))
    post_response = client.post(
        "/p/this-token-does-not-exist",
        data={"csrf_token": csrf, "license_plate": "M-AB 123"},
    )

    for response in (get_response, post_response):
        assert response.status_code == 404
        assert GENERIC_MESSAGE in response.get_data(as_text=True)


def test_unknown_used_and_expired_look_identical(client, app, monkeypatch):
    db_path = app.config["DATABASE_PATH"]
    used = db.create_token(db_path).raw_token
    db.redeem_token_and_create_permit(used, "M-AB 1", db_path)
    expired = db.create_token(db_path).raw_token

    unknown_page = client.get("/p/unknown-token")
    used_page = client.get(f"/p/{used}")
    later = db.utc_now() + timedelta(minutes=config.TOKEN_VALIDITY_MINUTES + 1)
    monkeypatch.setattr(db, "utc_now", lambda: later)
    expired_page = client.get(f"/p/{expired}")

    pages = [unknown_page, used_page, expired_page]
    assert {page.status_code for page in pages} == {404}
    assert len({page.get_data() for page in pages}) == 1  # byte-identical


def test_rejected_attempts_are_logged_without_raw_token(client, app, raw_token):
    client.get("/p/unknown-token-value")
    submit_plate(client, raw_token, "M-AB 123")
    client.get(f"/p/{raw_token}")  # now used

    rows = access_log(app)
    results = [(event, result) for _, event, result in rows]
    assert ("token_checked", "rejected_unknown") in results
    assert ("token_redeemed", "success") in results
    assert ("token_checked", "rejected_used") in results

    logged_text = " ".join(" ".join(row) for row in rows)
    assert raw_token not in logged_text
    assert "unknown-token-value" not in logged_text


def test_invalid_plate_is_logged_without_the_plate(client, app, raw_token):
    submit_plate(client, raw_token, "XYZ-NOT-A-PLATE")
    rows = access_log(app)
    assert ("plate_submitted", "rejected_invalid_plate") in [
        (event, result) for _, event, result in rows
    ]
    assert "XYZ-NOT-A-PLATE" not in " ".join(" ".join(row) for row in rows)


# --- CSRF -----------------------------------------------------------------


def test_plate_submit_without_csrf_is_rejected(client, app, raw_token):
    client.get(f"/p/{raw_token}")
    response = client.post(f"/p/{raw_token}", data={"license_plate": "M-AB 123"})
    assert response.status_code == 400
    assert "Anfrage abgelehnt" in response.get_data(as_text=True)
    assert token_used_at(app, raw_token) is None


def test_plate_submit_with_invalid_csrf_is_rejected(client, app, raw_token):
    client.get(f"/p/{raw_token}")
    response = client.post(
        f"/p/{raw_token}",
        data={"csrf_token": "forged-value", "license_plate": "M-AB 123"},
    )
    assert response.status_code == 400
    assert token_used_at(app, raw_token) is None
    assert db.list_permits(app.config["DATABASE_PATH"]) == []


# --- Headers --------------------------------------------------------------


def test_all_token_pages_send_no_store_and_no_referrer(client, raw_token):
    responses = [
        client.get(f"/p/{raw_token}"),  # form
        client.get("/p/unknown"),  # generic error
        client.post(f"/p/{raw_token}", data={"license_plate": "x"}),  # CSRF error
        submit_plate(client, raw_token, "M-AB 123"),  # success
    ]
    for response in responses:
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["Referrer-Policy"] == "no-referrer"
