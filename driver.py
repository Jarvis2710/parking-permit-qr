"""Public driver pages: license plate form and success page (/p/<token>)."""

from flask import Blueprint, current_app, render_template, request

import db
from plates import normalize_plate

bp = Blueprint("driver", __name__, url_prefix="/p")

INVALID_TOKEN_STATUS = 404  # same status for unknown, used and expired


def is_token_path():
    """True for every page whose address contains a raw token."""
    return request.path.startswith("/p/")


def add_token_page_headers(response):
    """Token pages must not be cached or leak their address to other sites."""
    if is_token_path():
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
    return response


def invalid_token_page():
    """One generic page for unknown, used and expired tokens."""
    return render_template("invalid_token.html"), INVALID_TOKEN_STATUS


@bp.get("/<token>")
def plate_form(token):
    """Show the plate form if the token can still be used (does not use it up)."""
    if not db.check_token(token, current_app.config["DATABASE_PATH"]):
        return invalid_token_page()
    return render_template("plate_form.html")


@bp.post("/<token>")
def submit_plate(token):
    """Validate the plate, then redeem the token and show the permit."""
    db_path = current_app.config["DATABASE_PATH"]
    entered = request.form.get("license_plate", "")
    plate = normalize_plate(entered)

    if plate is None:
        db.log_invalid_plate(db_path)
        # Only offer the form again if the token can still be used.
        if not db.check_token(token, db_path):
            return invalid_token_page()
        error = (
            "Bitte geben Sie ein gültiges deutsches Kennzeichen ein, "
            "z. B. M-AB 123."
        )
        return render_template("plate_form.html", error=error, entered=entered), 400

    try:
        permit = db.redeem_token_and_create_permit(token, plate, db_path)
    except db.TokenRejectedError:
        return invalid_token_page()
    return render_template("permit_granted.html", permit=permit)
