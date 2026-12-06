# Testdokumentation – parking-permit-qr

Diese Dokumentation unterscheidet zwischen **manuellen Tests** (echter Ablauf
mit Smartphone im WLAN), dem **Installationstest** und **automatisierten
Tests** (pytest, ohne Smartphone). Die technische Dokumentation steht in
[dokumentation.md](dokumentation.md).

## Testumgebung (manueller Test)

| Bereich        | Angabe                                                        |
|----------------|---------------------------------------------------------------|
| Testdatum      | 05.12.2026                                                    |
| Server         | Windows-Laptop, Python 3.14                                   |
| Client         | iPhone                                                        |
| Netzwerk       | Laptop und iPhone im selben privaten WLAN (Heimnetz)          |
| Webserver      | Flask-Entwicklungsserver, gestartet mit `python app.py`       |
| Konfiguration  | `APP_HOST=0.0.0.0`, `BASE_URL` = lokale IP-Adresse des Laptops, Debug-Modus **aus** |
| Testkennzeichen | `B-AB 123`                                                   |

Zugangsdaten, IP-Adressen und QR-Codes bzw. Links werden in dieser
Dokumentation bewusst nicht aufgeführt.

## Manuelle Tests (Smartphone)

| Nr. | Testfall | Schritte | Erwartetes Ergebnis | Tatsächliches Ergebnis | Status |
|-----|----------|----------|---------------------|------------------------|--------|
| MT-01 | Start der Flask-Anwendung | Umgebungsvariablen setzen, `python app.py` ausführen | Server startet, lauscht im WLAN, Debug-Modus aus | Server gestartet, `Debug mode: off` | bestanden |
| MT-02 | Anmeldung Administrator | Am Laptop `/admin` öffnen, `ADMIN_USER` und `ADMIN_PASSWORD` eingeben | Zugriff nur mit gültigen Zugangsdaten | Wie erwartet | bestanden |
| MT-03 | Verwaltungsseite | Nach der Anmeldung die Verwaltungsseite ansehen | Button „QR-Code erstellen“ und Tabelle der Parkberechtigungen | Wie erwartet | bestanden |
| MT-04 | QR-Code erstellen | „QR-Code erstellen“ klicken | QR-Code, Link und Ablaufzeit werden einmalig angezeigt | Wie erwartet | bestanden |
| MT-05 | QR-Code mit iPhone-Kamera scannen | QR-Code mit der Kamera-App scannen, Link öffnen | Link öffnet sich im Browser des iPhones | Wie erwartet | bestanden |
| MT-06 | Formular auf dem Smartphone | Seite nach dem Scannen ansehen | Formular zur Eingabe des Kennzeichens | Wie erwartet | bestanden |
| MT-07 | Ungültiges Kennzeichen | Ungültiges Kennzeichen eingeben und absenden | Fehlermeldung, Formular erscheint erneut, QR-Code bleibt gültig | Wie erwartet | bestanden |
| MT-08 | Erfolgreiche Registrierung | Kennzeichen `B-AB 123` eingeben und absenden | Seite „Parkerlaubnis erteilt“ mit Kennzeichen | „Parkerlaubnis erteilt“ für `B-AB 123` | bestanden |
| MT-09 | Parkerlaubnis genau 24 Stunden | Gültigkeit auf der Erfolgsseite prüfen | Gültig bis = gültig ab + 24 Stunden (deutsche Zeit) | Gültig von 05.12.2026, 21:08 Uhr bis 06.12.2026, 21:08 Uhr | bestanden |
| MT-10 | Wiederverwendeter QR-Code abgelehnt | Denselben QR-Code erneut scannen | Meldung „Dieser QR-Code ist ungültig, abgelaufen oder wurde bereits verwendet.“ | Allgemeine Fehlermeldung angezeigt | bestanden |
| MT-11 | Anzeige in der Verwaltung | Verwaltungsseite am Laptop neu laden | Neue Parkberechtigung in der Tabelle | Wie erwartet | bestanden |
| MT-12 | SQLite-Daten nach Neustart | Server mit `Strg+C` beenden, mit `python app.py` neu starten, Verwaltung öffnen | Parkberechtigung ist weiterhin vorhanden | Berechtigung nach Neustart weiterhin sichtbar | bestanden |
| – | Anzeige einer abgelaufenen Berechtigung („abgelaufen“) | Nicht durchgeführt (erfordert 24 Stunden Wartezeit) | Status „abgelaufen“ in der Verwaltung | Nicht manuell geprüft; automatisiert abgedeckt durch `tests/test_admin.py::test_permit_table_shows_berlin_time_and_status` | nicht manuell getestet |

**Weitere Beobachtung:** Im Server-Log erschienen statt der Tokens
`/p/[REDACTED]` und statt der IP-Adressen `[client]`.

**Hinweis zum automatisierten Test der abgelaufenen Berechtigung:** Der Test
legt eine Berechtigung vom 15.01.2026 an und prüft, dass die Verwaltungsseite
den Status „abgelaufen“ anzeigt. Er prüft das Vorkommen des Status auf der
Seite, nicht die genaue Tabellenzeile; da im Test nur eine abgelaufene
Berechtigung existiert, kann der Status nur von dieser stammen.

### Weitere nur automatisiert geprüfte Fälle

Diese Fälle wurden nicht mit dem Smartphone geprüft, weil sie lange
Wartezeiten oder gezielte Manipulation erfordern.

| Testfall | Automatisierter Test | Status |
|----------|----------------------|--------|
| Abgelaufener QR-Code (nach 30 Minuten) | `tests/test_driver.py::test_expired_token_is_rejected` | nicht manuell getestet |
| Sperre nach 10 ungültigen QR-Codes (HTTP 429) | `tests/test_ratelimit.py::test_token_limit_triggers_after_n_failures` | nicht manuell getestet |
| Sperre nach 5 falschen Passwörtern (HTTP 429) | `tests/test_ratelimit.py::test_admin_brute_force_is_blocked` | nicht manuell getestet |
| Manipuliertes CSRF-Token | `tests/test_driver.py::test_plate_submit_with_invalid_csrf_is_rejected` | nicht manuell getestet |
| Gleichzeitiges Einlösen desselben QR-Codes | `tests/test_db.py::test_simultaneous_redemption_creates_exactly_one_permit` | nicht manuell getestet |

## Installationstest (saubere Installation)

| Bereich | Angabe |
|---------|--------|
| Testdatum | 06.12.2026 |
| Python | Standard-Windows-Python 3.12.3 |
| Ablauf | Neue virtuelle Umgebung anlegen, `pip install -r requirements.txt`, `python -m pytest` |
| Ergebnis (erste Installation) | **96 Tests bestanden in 4,76 Sekunden** |
| Ergebnis (erneuter Lauf am 06.12.2026 nach den finalen Änderungen) | **98 Tests bestanden in 5,75 Sekunden**, Standard-Windows-Python 3.12.3 |
| Status | bestanden |

## Automatisierte Tests (pytest)

Aktueller Stand: **98 Tests, letzter Lauf 98 bestanden, 0 fehlgeschlagen in
5,40 Sekunden** (`python -m pytest`, Windows, Python 3.14.3, pytest 9.2.0).
Voraussetzung: Python 3.12 oder neuer (getestet mit 3.12.3 und 3.14.3).

| Python-Version | Umgebung | Ergebnis |
|----------------|----------|----------|
| 3.12.3 | Standard-Windows-Python, saubere Installation (06.12.2026) | 98 von 98 bestanden (erneuter Lauf am 06.12.2026 nach den finalen Änderungen) |
| 3.14.3 | Entwicklungsumgebung (06.12.2026) | 98 von 98 bestanden |

Jeder Test verwendet eine eigene temporäre Datenbank; für Zeitabläufe wird
eine simulierte Uhr verwendet.

| Datei | Anzahl | Abgedeckte Bereiche |
|-------|-------:|---------------------|
| `tests/test_db.py` | 10 | Token nur als Hash gespeichert, abgelaufene/verwendete/unbekannte Tokens abgelehnt, Berechtigung genau 24 Stunden, Rollback bei Fehler, gleichzeitiges Einlösen erzeugt genau eine Berechtigung, Ablauf während des Wartens auf die Schreibsperre wird erkannt, Gültigkeit wird nach Erhalt der Sperre berechnet |
| `tests/test_admin.py` | 22 | HTTP-Basic-Auth (401), QR-Code als eingebettetes PNG, Roh-Token nicht in der Datenbank, CSRF-Schutz, `no-store`/`no-referrer`, Tabelle mit deutscher Zeit und Status „aktiv“/„abgelaufen“, `SECRET_KEY` nicht ausgegeben, Debug-Modus nicht im Netzwerk aktivierbar, Log-Filter |
| `tests/test_driver.py` | 18 | Gesamter Ablauf vom QR-Code bis zur Berechtigung, Hinweis auf simulierte Freigabe, Formular verbraucht Token nicht, ungültiges Kennzeichen, zweite Einlösung abgelehnt, abgelaufener/unbekannter Token mit einheitlicher Meldung, CSRF, Protokollierung ohne Roh-Token |
| `tests/test_plates.py` | 27 | Gültige deutsche Kennzeichen inkl. Kleinschreibung, Leerzeichen, E/H-Kennzeichen, Umlaute; ungültige Formate werden abgelehnt |
| `tests/test_ratelimit.py` | 21 | Sperre nach N Fehlversuchen, Retry-After, andere IP nicht betroffen, Zeitfenster läuft ab, exakte Grenze bei gleichzeitigen Anfragen, keine Log-Einträge bei Sperre, IP nicht gespeichert, X-Forwarded-For ignoriert |
| **Summe** | **98** | |

## Bekannte Einschränkungen

- **HTTP-Warnung auf dem Smartphone:** Die Anwendung läuft lokal über HTTP
  ohne Verschlüsselung. Der Browser kann die Verbindung deshalb als „nicht
  sicher“ kennzeichnen. Für den Produktivbetrieb ist HTTPS erforderlich.
- **Rate Limiting im Arbeitsspeicher:** Die Zähler für Fehlversuche werden bei
  jedem Neustart zurückgesetzt, gelten nur pro Prozess und sind hinter einem
  Reverse Proxy nicht geeignet. Nutzer mit derselben IP-Adresse teilen sich
  die Grenze.
- **Neuladen der Erfolgsseite:** Wird „Parkerlaubnis erteilt“ neu geladen,
  sendet der Browser das Formular erneut und es erscheint die Meldung, dass
  der QR-Code bereits verwendet wurde. Die Berechtigung bleibt gültig.
