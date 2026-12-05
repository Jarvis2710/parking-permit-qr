# parking-permit-qr

Kleine Webanwendung (Flask + SQLite) für die Park & Pay Management GmbH.

Lieferanten scannen einen QR-Code, geben ihr Kfz-Kennzeichen ein und erhalten
eine Parkberechtigung, die 24 Stunden gültig ist. Die QR-Tokens sind nur einmal
verwendbar und laufen ab.

> **Stand:** Der gesamte Ablauf funktioniert: QR-Code erstellen (Verwaltung),
> Kennzeichen eingeben und Parkerlaubnis erhalten (Lieferant).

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

## Gesamten Ablauf ausprobieren

1. Anwendung starten (siehe oben) und <http://127.0.0.1:5000/admin> öffnen,
   mit `ADMIN_USER` und `ADMIN_PASSWORD` anmelden.
2. Auf **„QR-Code erstellen“** klicken. QR-Code und Link werden nur einmal
   angezeigt und sind 30 Minuten gültig.
3. QR-Code mit dem Smartphone scannen (dafür `APP_HOST` und `BASE_URL` wie
   unter „Zugriff vom Smartphone“ setzen) oder den Link in einem anderen
   Browserfenster öffnen.
4. Kennzeichen eingeben, z. B. `M-AB 123`. Kleinschreibung, Leerzeichen statt
   Bindestrich und die Endungen `E` (Elektro) bzw. `H` (Oldtimer) sind
   erlaubt. Ohne Trennzeichen (z. B. `MAB123`) wird die Eingabe abgelehnt, da
   nicht eindeutig ist, wo das Ortskürzel endet.
5. Die Seite **„Parkerlaubnis erteilt“** erscheint mit Kennzeichen sowie
   Beginn und Ende der Berechtigung (genau 24 Stunden). Sie simuliert die
   Freigabe an der Schranke.
6. In der Verwaltung die Seite neu laden: Die neue Parkberechtigung steht
   mit Status „aktiv“ in der Tabelle.
7. Den Link ein zweites Mal öffnen: Es erscheint die Meldung „Dieser QR-Code
   ist ungültig, abgelaufen oder wurde bereits verwendet.“

Ein falsch eingegebenes Kennzeichen verbraucht den QR-Code nicht; das
Formular erscheint mit einem Hinweis erneut.

## Begrenzung von Fehlversuchen (Rate Limiting)

Um das Durchprobieren von QR-Codes und Passwörtern zu erschweren, werden
Fehlversuche pro IP-Adresse gezählt:

| Was                                                   | Grenze (Standard)      |
|-------------------------------------------------------|------------------------|
| Ungültige, abgelaufene oder verwendete QR-Codes (`/p/…`) | 10 Fehlversuche in 10 Minuten |
| Falsche Anmeldedaten in der Verwaltung (`/admin`)      | 5 Fehlversuche in 10 Minuten  |

Ist die Grenze erreicht, antwortet die Anwendung mit **HTTP 429** („Zu viele
Versuche“) und dem Header `Retry-After` (Wartezeit in Sekunden). Erfolgreiche
Anfragen werden nicht gezählt; ein gesperrter Client wird aber auch mit einem
gültigen QR-Code oder dem richtigen Passwort abgewiesen, bis die Wartezeit
vorbei ist. Die Grenzen sind in `config.py` einstellbar.

Datenschutz: IP-Adressen werden nur im Arbeitsspeicher gehalten, nach Ablauf
des Zeitfensters vergessen und weder in der Datenbank noch in Logs
gespeichert (auch im Server-Log erscheint statt der IP `[client]`).

Einschränkungen dieser einfachen Lösung:

- Die Zähler liegen im Arbeitsspeicher: Sie werden bei jedem **Neustart
  zurückgesetzt** und gelten nur **pro Prozess** (mehrere Server-Prozesse
  zählen getrennt).
- Es wird die direkte Verbindungsadresse (`request.remote_addr`) verwendet.
  Der Header `X-Forwarded-For` wird bewusst ignoriert, da er von jedem
  Client gefälscht werden kann. **Hinter einem Reverse Proxy** würden daher
  alle Anfragen die Adresse des Proxys tragen und sich eine gemeinsame
  Grenze teilen – dafür ist diese Lösung nicht geeignet.
- **Geteilte IP-Adressen:** Nutzer hinter derselben IP-Adresse (z. B. im
  selben Firmen-WLAN oder Mobilfunknetz mit Carrier-Grade-NAT) teilen sich
  die Grenze und können sich gegenseitig sperren.
- Im Produktivbetrieb würde man die Begrenzung über einen Reverse Proxy
  (z. B. nginx), eine Web Application Firewall (WAF) oder einen gemeinsamen
  Speicher wie Redis umsetzen.

## Bekannte Einschränkungen (Prototyp)

- **Neuladen der Erfolgsseite:** Wird die Seite „Parkerlaubnis erteilt“ im
  Browser neu geladen, sendet der Browser das Formular erneut. Da der QR-Code
  bereits verwendet wurde, erscheint dann die Meldung „Dieser QR-Code ist
  ungültig, abgelaufen oder wurde bereits verwendet.“ Die Parkberechtigung
  bleibt trotzdem gültig und ist in der Verwaltung sichtbar. Eine
  Weiterleitung auf eine eigene Bestätigungsseite würde das beheben.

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
