"""Parking permit QR application: app factory and shared setup."""

import logging
import os
import re
import secrets
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import Flask, render_template
from flask_wtf.csrf import CSRFError, CSRFProtect

import admin
import config
import db
import driver

csrf = CSRFProtect()

# Matches the token part of /p/<token> paths, e.g. "/p/abc123" -> "/p/[REDACTED]".
TOKEN_PATH_PATTERN = re.compile(r"(/p/)[^\s/?#\"]+")


class RedactTokenFilter(logging.Filter):
    """Logging filter that hides raw tokens in /p/<token> request paths."""

    def filter(self, record):
        message = record.getMessage()
        redacted = TOKEN_PATH_PATTERN.sub(r"\1[REDACTED]", message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True  # keep the record, just with the token hidden


def install_log_filter():
    """Add the redaction filter to the dev server's request logger (once)."""
    logger = logging.getLogger("werkzeug")
    if not any(isinstance(f, RedactTokenFilter) for f in logger.filters):
        logger.addFilter(RedactTokenFilter())


def env_or_generated(name, show_value):
    """Read a secret from the environment, or generate one for local use.

    A generated value is stored in os.environ, so the debug reloader's child
    process reuses it instead of making a new one. The value itself is only
    printed if show_value is True (the admin password, which a person must
    type). SECRET_KEY is never printed or logged.
    """
    value = os.environ.get(name)
    if value:
        return value
    value = secrets.token_urlsafe(32)
    os.environ[name] = value
    if show_value:
        print(f"[parking-permit-qr] {name} not set, generated for this run: {value}")
    else:
        print(f"[parking-permit-qr] {name} not set, generated a random value for this run.")
    return value


LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def run_settings(environ):
    """Read host, port and debug mode for `python app.py` from the environment.

    Debug mode is off unless APP_DEBUG is explicitly set to 1/true/yes/on.
    It is refused when the server listens on anything other than this
    computer: Flask's debugger lets anyone who reaches it run Python code.
    """
    host = environ.get("APP_HOST", "127.0.0.1").strip()
    port = int(environ.get("APP_PORT", "5000"))
    debug = environ.get("APP_DEBUG", "").strip().lower() in {"1", "true", "yes", "on"}
    if debug and host not in LOCAL_HOSTS:
        raise ValueError(
            f"APP_DEBUG is set, but APP_HOST={host} would expose the debugger to "
            "the network. Remove APP_DEBUG or use APP_HOST=127.0.0.1."
        )
    return host, port, debug


def format_local_time(iso_string):
    """Turn a stored UTC ISO string into German local time, e.g. 05.12.2026 19:00."""
    moment = datetime.fromisoformat(iso_string)
    local = moment.astimezone(ZoneInfo(config.DISPLAY_TIMEZONE))
    return local.strftime("%d.%m.%Y %H:%M")


def create_app(test_config=None):
    """Create and configure the Flask app.

    Tests pass test_config to use a temporary database and fixed credentials.
    """
    app = Flask(__name__)
    app.config.update(
        DATABASE_PATH=config.DATABASE_PATH,
        BASE_URL=config.BASE_URL,
        ADMIN_USER=os.environ.get("ADMIN_USER") or "admin",
    )
    if test_config is not None:
        app.config.update(test_config)
    else:
        app.config["ADMIN_PASSWORD"] = env_or_generated("ADMIN_PASSWORD", show_value=True)
        app.config["SECRET_KEY"] = env_or_generated("SECRET_KEY", show_value=False)

    # Order matters: the Basic Auth check must run before the CSRF check,
    # so that unauthenticated requests get 401 instead of a CSRF error.
    app.before_request(admin.require_basic_auth)
    csrf.init_app(app)
    app.after_request(admin.add_no_store_header)
    app.after_request(driver.add_token_page_headers)

    app.register_blueprint(admin.bp)
    app.register_blueprint(driver.bp)
    app.add_template_filter(format_local_time, "local_time")
    install_log_filter()
    db.init_db(app.config["DATABASE_PATH"])

    @app.route("/")
    def index():
        """Show a simple German welcome page."""
        return render_template("index.html")

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        """Show a German message instead of the default English CSRF error."""
        return render_template("csrf_error.html"), 400

    return app


if __name__ == "__main__":
    try:
        run_host, run_port, run_debug = run_settings(os.environ)
    except ValueError as error:
        raise SystemExit(f"[parking-permit-qr] Refusing to start: {error}")
    create_app().run(host=run_host, port=run_port, debug=run_debug)
