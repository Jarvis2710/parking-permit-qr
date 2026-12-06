# parking-permit-qr

Kleine Webanwendung (Flask + SQLite) für die Park & Pay Management GmbH.

Lieferanten scannen einen QR-Code, geben ihr Kfz-Kennzeichen ein und erhalten
eine Parkberechtigung, die 24 Stunden gültig ist. Die QR-Tokens sind nur einmal
verwendbar und laufen ab.

> **Stand:** Der gesamte Ablauf funktioniert: QR-Code erstellen (Verwaltung),
> Kennzeichen eingeben und Parkerlaubnis erhalten (Lieferant).

## Dokumentation

- [Technische Dokumentation](docs/dokumentation.md) – Technologien und
  KI-Tools, Schutz vor Missbrauch, Annahmen, offene Fragen
- [Testdokumentation](docs/testing.md) – manuelle Tests, Installationstest
  und automatisierte Tests

## Voraussetzungen

- Python 3.12 oder neuer (getestet mit 3.12.3 und 3.14.3)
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

Falls PowerShell das Aktivierungsskript blockiert, die Ausführungsrichtlinie
nur vorübergehend für das aktuelle PowerShell-Fenster ändern (empfohlen; die
dauerhafte Systemeinstellung bleibt unverändert):

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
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

Für den Zugriff vom Smartphone siehe [Test mit dem Smartphone](#test-mit-dem-smartphone).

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
3. QR-Code mit dem Smartphone scannen (siehe „Test mit dem Smartphone“)
   oder den Link in einem anderen Browserfenster öffnen.
4. Kennzeichen eingeben, z. B. `M-AB 123`. Kleinschreibung, Leerzeichen statt
   Bindestrich und die Endungen `E` (Elektro) bzw. `H` (Oldtimer) sind
   erlaubt. Ohne Trennzeichen (z. B. `MAB123`) wird die Eingabe abgelehnt, da
   nicht eindeutig ist, wo das Ortskürzel endet.
5. Die Seite **„Parkerlaubnis erteilt“** erscheint mit Kennzeichen sowie
   Beginn und Ende der Berechtigung (genau 24 Stunden). Sie simuliert die
   Freigabe an der Schranke: Die Freigabe wird nur in der Anwendung
   gespeichert, eine echte Schranke ist nicht angebunden. Ein Hinweis auf der
   Seite weist darauf hin.
6. In der Verwaltung die Seite neu laden: Die neue Parkberechtigung steht
   mit Status „aktiv“ in der Tabelle.
7. Den Link ein zweites Mal öffnen: Es erscheint die Meldung „Dieser QR-Code
   ist ungültig, abgelaufen oder wurde bereits verwendet.“

Ein falsch eingegebenes Kennzeichen verbraucht den QR-Code nicht; das
Formular erscheint mit einem Hinweis erneut.

## Test mit dem Smartphone

Voraussetzung: Computer und Smartphone sind im **selben WLAN** (kein
Gast-WLAN, kein VPN auf einem der Geräte).

**1. Eigene IP-Adresse herausfinden**

```powershell
ipconfig
```

Im Abschnitt **„Drahtlos-LAN-Adapter WLAN“** die **IPv4-Adresse** ablesen,
z. B. `192.168.178.50`. Andere Adapter wie „vEthernet (WSL)“, „Ethernet“
(z. B. von VirtualBox) oder „LAN-Verbindung*“ (mobiler Hotspot) ignorieren.

**2. WLAN als privates Netzwerk einstufen**

```powershell
Get-NetConnectionProfile
```

Steht beim WLAN `NetworkCategory : Public`, blockiert die Windows-Firewall
eingehende Verbindungen. Nur im eigenen, vertrauenswürdigen WLAN umstellen:
*Einstellungen → Netzwerk und Internet → WLAN → (Netzwerkname) →
Netzwerkprofiltyp → Privates Netzwerk*.

**3. Umgebungsvariablen setzen** (im Projektordner, virtuelle Umgebung aktiv)

```powershell
$env:APP_HOST = "0.0.0.0"
$env:APP_PORT = "5000"
$env:BASE_URL = "http://192.168.178.50:5000"   # eigene IPv4-Adresse aus Schritt 1
$env:ADMIN_USER = "admin"
$env:ADMIN_PASSWORD = python -c "import secrets; print(secrets.token_urlsafe(16))"
$env:SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"
Remove-Item Env:APP_DEBUG -ErrorAction SilentlyContinue   # Debug-Modus sicher aus
$env:ADMIN_PASSWORD   # Passwort anzeigen und merken
```

`SECRET_KEY` wird nicht angezeigt und muss nicht bekannt sein. Die Variablen
gelten nur für dieses PowerShell-Fenster.

**4. Anwendung starten**

```powershell
python app.py
```

In der Ausgabe muss stehen: `Debug mode: off`, `Running on all addresses
(0.0.0.0)` und `Running on http://192.168.178.50:5000`. (Wäre `APP_DEBUG`
gesetzt, würde die Anwendung mit `APP_HOST=0.0.0.0` den Start verweigern.)

**5. Firewall-Abfrage beantworten**

Beim ersten Start fragt die Windows-Firewall, ob `python.exe` im Netzwerk
kommunizieren darf: nur **„Private Netzwerke“** anhaken, **nicht**
„Öffentliche Netzwerke“, dann „Zugriff zulassen“. Erscheint keine Abfrage
(z. B. weil sie früher abgelehnt wurde), unter *Windows-Sicherheit →
Firewall- und Netzwerkschutz → Zugriff von App durch Firewall zulassen*
den Eintrag `python.exe` für „Privat“ erlauben.

**6. Verbindung prüfen**

Auf dem Smartphone im Browser `http://192.168.178.50:5000` öffnen. Die
Startseite „Parkberechtigung für Lieferanten“ muss erscheinen.

**7. Ablauf testen**

1. Am **Computer** <http://127.0.0.1:5000/admin> öffnen und anmelden (über
   `127.0.0.1` wird das Passwort nicht unverschlüsselt durchs WLAN gesendet).
2. „QR-Code erstellen“ klicken.
3. QR-Code mit der Smartphone-Kamera scannen und den Link öffnen.
4. Kennzeichen eingeben → „Parkerlaubnis erteilt“ erscheint.
5. Am Computer die Verwaltung neu laden: Die Berechtigung steht in der Tabelle.

**8. Beenden**

`Strg+C` im PowerShell-Fenster. Danach ggf. den WLAN-Netzwerkprofiltyp
wieder zurückstellen.

**Wenn es nicht klappt**

- Startseite lädt auf dem Smartphone nicht: IP-Adresse prüfen, WLAN-Profil
  „Privat“?, Firewall-Freigabe, Gast-WLAN oder VPN deaktivieren.
- QR-Code führt zu `127.0.0.1`: `BASE_URL` war beim Start nicht gesetzt –
  Anwendung beenden, `BASE_URL` setzen, neu starten, neuen QR-Code erstellen.
- „QR-Code ungültig“: Der Code ist nach 30 Minuten abgelaufen oder wurde
  bereits verwendet – einen neuen erstellen.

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
