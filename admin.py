"""Admin area: permit overview and QR code generation (Basic Auth protected)."""

import base64
import hmac
import io

import qrcode
from flask import Blueprint, Response, current_app, render_template, request
from qrcode.image.pure import PyPNGImage

import db
from ratelimit import client_ip

bp = Blueprint("admin", __name__, url_prefix="/admin")


def credentials_match(username, password):
    """Compare login data in constant time (hmac.compare_digest).

    Both checks always run, so the response time does not reveal
    whether the username or the password was wrong.
    """
    expected_user = current_app.config["ADMIN_USER"].encode("utf-8")
    expected_password = current_app.config["ADMIN_PASSWORD"].encode("utf-8")
    user_ok = hmac.compare_digest(username.encode("utf-8"), expected_user)
    password_ok = hmac.compare_digest(password.encode("utf-8"), expected_password)
    return user_ok and password_ok


def is_admin_path():
    """True for /admin and everything below it."""
    return request.path == "/admin" or request.path.startswith("/admin/")


def require_basic_auth():
    """Ask for HTTP Basic Auth on every /admin path; runs before each request.

    Wrong credentials count as a failed login for the client's IP. After too
    many, attempt() raises RateLimitExceeded (HTTP 429) before the password
    is even checked, also for the correct password.
    """
    if not is_admin_path():
        return None
    attempt = current_app.extensions["admin_login_limiter"].attempt(client_ip())
    auth = request.authorization
    if auth is None or auth.type != "basic":
        # No credentials sent yet (the browser will now ask): not a failure.
        attempt.succeeded()
    elif credentials_match(auth.username or "", auth.password or ""):
        attempt.succeeded()
        return None
    return Response(
        "Anmeldung erforderlich.",
        401,
        {"WWW-Authenticate": 'Basic realm="Admin", charset="UTF-8"'},
    )


def add_no_store_header(response):
    """Tell browsers and proxies not to store any /admin response.

    Runs after each request, including 401 and error responses.
    """
    if is_admin_path():
        response.headers["Cache-Control"] = "no-store"
    return response


def make_qr_data_uri(text):
    """Create a QR code PNG in memory and return it as a base64 data URI."""
    image = qrcode.make(text, image_factory=PyPNGImage)
    buffer = io.BytesIO()
    image.save(buffer)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


@bp.get("")
def overview():
    """Show the 'create QR code' button and a table of all permits."""
    now = db.to_iso(db.utc_now())
    permits = [
        dict(permit, active=permit["valid_until"] > now)
        for permit in db.list_permits(current_app.config["DATABASE_PATH"])
    ]
    return render_template("admin.html", permits=permits)


@bp.post("/tokens")
def create_token():
    """Create a token and show its QR code and link exactly once."""
    token = db.create_token(current_app.config["DATABASE_PATH"])
    link = f"{current_app.config['BASE_URL'].rstrip('/')}/p/{token.raw_token}"
    response = Response(
        render_template(
            "token.html",
            link=link,
            qr_data_uri=make_qr_data_uri(link),
            expires_at=token.expires_at,
        )
    )
    # The page contains the raw token: browsers and proxies must not store it,
    # and links on it must not send this page's address to other sites.
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response
