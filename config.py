"""Application settings."""

import os

# Path of the SQLite database file (ignored by git).
DATABASE_PATH = "parking.db"

# How long a QR token can be redeemed after it was created.
TOKEN_VALIDITY_MINUTES = 30

# Address that QR codes point to. Set it to the computer's network address
# (e.g. http://192.168.1.20:5000) so a phone on the same network can open it.
BASE_URL = os.environ.get("BASE_URL", "http://127.0.0.1:5000")

# Time zone used to display times in the UI (times are stored in UTC).
DISPLAY_TIMEZONE = "Europe/Berlin"
