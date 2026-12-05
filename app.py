"""Parking permit QR application (initial setup)."""

from flask import Flask

app = Flask(__name__)


@app.route("/")
def index():
    """Show a simple German welcome page."""
    return """<!DOCTYPE html>
<html lang="de">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Parkberechtigung</title>
</head>
<body>
    <h1>Parkberechtigung für Lieferanten</h1>
    <p>Willkommen! Die Anwendung läuft.</p>
</body>
</html>"""


if __name__ == "__main__":
    app.run(debug=True)
