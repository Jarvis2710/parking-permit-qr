# parking-permit-qr

Kleine Webanwendung (Flask + SQLite) für die Park & Pay Management GmbH.

Lieferanten scannen einen QR-Code, geben ihr Kfz-Kennzeichen ein und erhalten
eine Parkberechtigung, die 24 Stunden gültig ist. Die QR-Tokens sind nur einmal
verwendbar und laufen ab.

> **Stand:** Datenbank und Verwaltungsseite mit QR-Code-Erstellung sind fertig.
> Die Seite zum Eingeben des Kennzeichens (`/p/<token>`) folgt im nächsten Schritt.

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

## Konfiguration (Umgebungsvariablen)

Zugangsdaten und Schlüssel werden **nie** im Code gespeichert, sondern über
Umgebungsvariablen gesetzt. Die Datei `.env.example` listet alle Namen auf.

| Variable         | Bedeutung                                               |
|------------------|---------------------------------------------------------|
| `ADMIN_USER`     | Benutzername für die Verwaltung (Standard: `admin`)     |
| `ADMIN_PASSWORD` | Passwort für die Verwaltung                             |
| `SECRET_KEY`     | Geheimer Schlüssel für Sitzungen und CSRF-Schutz        |
| `BASE_URL`       | Adresse, auf die der QR-Code zeigt (Standard: `http://127.0.0.1:5000`) |
| `APP_HOST`       | Netzwerkadresse, auf der der Server lauscht (Standard: `127.0.0.1`, nur dieser Computer) |
| `APP_PORT`       | Port des Servers (Standard: `5000`)                     |
| `APP_DEBUG`      | Debug-Modus, nur für die Entwicklung (Standard: aus)    |

In PowerShell setzen (gilt für das aktuelle Fenster):

```powershell
$env:ADMIN_USER="admin"
$env:ADMIN_PASSWORD="ein-langes-sicheres-passwort"
$env:SECRET_KEY="ein-langer-zufaelliger-schluessel"
```

Einen zufälligen Schlüssel erzeugen:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Ist `ADMIN_PASSWORD` nicht gesetzt, erzeugt die Anwendung beim Start ein
zufälliges Passwort und zeigt es einmal in der Konsole an. Ist `SECRET_KEY`
nicht gesetzt, wird ebenfalls ein zufälliger Schlüssel erzeugt (er wird nicht
angezeigt). Beides gilt nur für den aktuellen Start.

### Zugriff vom Smartphone (lokales Netzwerk)

Damit ein Smartphone im selben WLAN den QR-Code öffnen kann, muss der Server
im Netzwerk erreichbar sein und der QR-Code auf die Netzwerkadresse zeigen
(eigene IP-Adresse mit `ipconfig` herausfinden):

```powershell
$env:APP_HOST="0.0.0.0"
$env:BASE_URL="http://192.168.1.20:5000"
python app.py
```

Windows fragt dabei eventuell nach einer Firewall-Freigabe.

### Debug-Modus

Der Debug-Modus ist standardmäßig **aus**. Für die Entwicklung kann er mit
`$env:APP_DEBUG="1"` eingeschaltet werden – aber nur, wenn der Server lokal
lauscht (`APP_HOST` = `127.0.0.1`). Zusammen mit einer Netzwerkadresse
verweigert die Anwendung den Start, weil über den Debugger beliebiger Code
ausgeführt werden könnte. Bitte die Anwendung mit `python app.py` starten,
nicht mit `flask run --debug`.

## Anwendung starten

```powershell
python app.py
```

Danach im Browser öffnen:

- Startseite: <http://127.0.0.1:5000>
- Verwaltung: <http://127.0.0.1:5000/admin> (Anmeldung mit `ADMIN_USER` und `ADMIN_PASSWORD`)

## Hinweis zum Produktivbetrieb

Diese Anwendung ist für die lokale Nutzung gedacht. Für den Produktivbetrieb
wären mindestens erforderlich:

- **HTTPS**, da HTTP-Basic-Auth das Passwort sonst unverschlüsselt überträgt
- eine stärkere Zugangsverwaltung (z. B. eigene Konten, Rollen, Sperre nach
  Fehlversuchen) statt eines einzigen gemeinsamen Passworts
- ein produktiver WSGI-Server statt des Flask-Entwicklungsservers

## Tests ausführen

Bei aktivierter virtueller Umgebung:

```powershell
python -m pytest
```

Die Tests verwenden jeweils eine eigene temporäre Datenbank. Die echte
Datenbankdatei (`parking.db`) wird dabei nicht verändert.
