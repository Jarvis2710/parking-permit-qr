# parking-permit-qr

Kleine Webanwendung (Flask + SQLite) für die Park & Pay Management GmbH.

Lieferanten scannen einen QR-Code, geben ihr Kfz-Kennzeichen ein und erhalten
eine Parkberechtigung, die 24 Stunden gültig ist. Die QR-Tokens sind nur einmal
verwendbar und laufen ab.

> **Stand:** Grundgerüst des Projekts. QR-Codes, Datenbank, Parkberechtigungen
> und Admin-Seite folgen in späteren Schritten.

## Voraussetzungen

- Python 3.10 oder neuer (entwickelt und getestet mit Python 3.14)
- Windows PowerShell

## Installation (Windows PowerShell)

```powershell
# 1. In den Projektordner wechseln
cd parking-permit-qr

# 2. Virtuelle Umgebung anlegen
python -m venv .venv

# 3. Virtuelle Umgebung aktivieren
.\.venv\Scripts\Activate.ps1

# 4. Abhängigkeiten installieren
pip install -r requirements.txt
```

Falls PowerShell das Aktivierungsskript blockiert, einmalig ausführen:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## Anwendung starten

```powershell
python app.py
```

Danach im Browser öffnen: <http://127.0.0.1:5000>

## Tests ausführen

Bei aktivierter virtueller Umgebung:

```powershell
python -m pytest
```

Die Tests verwenden jeweils eine eigene temporäre Datenbank. Die echte
Datenbankdatei (`parking.db`) wird dabei nicht verändert.
