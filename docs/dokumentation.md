# Technische Dokumentation – parking-permit-qr

Prototyp für die Park & Pay Management GmbH: Das Personal erstellt in einer
geschützten Verwaltung einen QR-Code. Der Lieferant scannt ihn mit dem
Smartphone, gibt sein Kfz-Kennzeichen ein und erhält eine Parkberechtigung,
die genau 24 Stunden gültig ist. Jeder QR-Code ist nur einmal verwendbar und
läuft nach 30 Minuten ab.

Die Testergebnisse sind in [testing.md](testing.md) dokumentiert.

---

## 1. Welche Technologien und KI-Tools hast du verwendet?

### Technologien

| Bereich | Technologie | Verwendung |
|---------|-------------|------------|
| Sprache | Python 3.12 oder neuer (getestet mit 3.12.3 und 3.14.3) | gesamte Anwendung |
| Web-Framework | Flask 3.1.3 mit Jinja2-Templates | Routen, HTML-Seiten (deutsche Oberfläche) |
| Datenbank | SQLite über das Python-Modul `sqlite3` (ohne ORM) | Tokens, Parkberechtigungen, Zugriffsprotokoll |
| CSRF-Schutz | Flask-WTF 1.3.0 | Schutz aller Formulare |
| QR-Codes | qrcode 8.2 mit pypng | PNG-Erzeugung im Arbeitsspeicher, ohne Pillow und ohne kompilierte Abhängigkeiten |
| Zeitzonen | `zoneinfo` mit tzdata | Speicherung in UTC, Anzeige in Europe/Berlin |
| Sicherheit (Standardbibliothek) | `secrets`, `hashlib`, `hmac` | Token-Erzeugung, SHA-256-Hash, zeitkonstanter Passwortvergleich |
| Tests | pytest 9.2.0 | 98 automatisierte Tests |
| Versionsverwaltung | Git, GitHub | kleine, einzeln freigegebene Commits |

### KI-Tools

**KI-Tools:**
- Claude Code (Claude Pro): Implementierung,
  automatisierte Tests und Git-Workflow, jeweils in
  kleinen Schritten mit Freigabe vor jedem Commit.
- Claude (Chat): Planung, Anforderungsanalyse und
  Review technischer Entscheidungen.
- ChatGPT: Anforderungsanalyse, Architekturplanung,
  Sicherheitskonzept, Review der Implementierungsschritte
  und Unterstützung bei manuellen Tests.

**Eigener Anteil:**
Analyse der Anforderungen, Auswahl und Bewertung
technischer Lösungsansätze, Steuerung der KI-gestützten
Entwicklung, Freigabe der einzelnen Commits sowie
eigenständige manuelle Funktions-, Smartphone- und
Installationstests.

---

## 2. Wie hast du verhindert, dass QR-Codes missbräuchlich verwendet werden?

### Im Prototyp umgesetzt

**Token und Speicherung**
- Jeder QR-Code enthält einen zufälligen Token aus `secrets.token_urlsafe(32)`
  (256 Bit Zufall). Das Erraten eines gültigen Tokens ist damit praktisch
  nicht durchführbar, zumal Fehlversuche zusätzlich begrenzt werden.
- In der Datenbank wird nur der **SHA-256-Hash** des Tokens gespeichert. Der
  Token selbst wird nur einmal auf der Verwaltungsseite angezeigt und kann
  danach weder aus der Anwendung noch aus der Datenbank abgerufen werden.
- Außerhalb der Anwendung kann der Token jedoch weiter existieren, z. B. in
  Screenshots, kopierten Links, ausgedruckten QR-Codes oder im Browserverlauf
  des Smartphones. Wer den Token besitzt, kann ihn bis zum Einlösen oder
  Ablauf (höchstens 30 Minuten) verwenden; danach ist er wertlos.

**Einmalige Verwendung und Ablauf**
- Ein Token ist **30 Minuten** gültig (`TOKEN_VALIDITY_MINUTES` in
  `config.py`).
- Das Einlösen erfolgt in **einer atomaren Datenbanktransaktion**
  (`BEGIN IMMEDIATE`): Ein `UPDATE … WHERE used_at IS NULL AND expires_at > jetzt`
  markiert den Token als verwendet; nur wenn genau eine Zeile geändert wurde,
  wird die Parkberechtigung im selben Schritt angelegt. Schlägt etwas fehl,
  wird alles zurückgerollt und der Token bleibt gültig.
- Der Zeitpunkt für die Ablaufprüfung und die Gültigkeit der Berechtigung
  wird erst **nach Erhalt der Schreibsperre** bestimmt. Ein Token, der
  abläuft, während die Anfrage auf die Sperre wartet, wird abgelehnt
  (durch einen Regressionstest abgesichert).
- Zusätzlich verhindert eine `UNIQUE`-Bedingung in der Datenbank eine zweite
  Berechtigung für denselben Token.
- Ein automatisierter Test lässt 10 Threads gleichzeitig denselben Token
  einlösen: Es entsteht genau eine Berechtigung.
- Das Anzeigen des Formulars verbraucht den Token nicht; ein falsch
  eingegebenes Kennzeichen ebenfalls nicht (es wird vor dem Einlösen geprüft).

**Keine Hinweise für Angreifer**
- Unbekannte, abgelaufene und bereits verwendete Tokens erhalten dieselbe
  Meldung („Dieser QR-Code ist ungültig, abgelaufen oder wurde bereits
  verwendet.“) mit demselben HTTP-Status 404. Ein Test prüft, dass die drei
  Antworten identisch sind.

**Begrenzung von Fehlversuchen (pro IP-Adresse, im Arbeitsspeicher)**
- Höchstens 10 fehlgeschlagene Token-Abfragen in 10 Minuten, danach HTTP 429
  mit `Retry-After`.
- Prüfung und Zählung erfolgen in einem gesperrten Schritt, sodass auch
  gleichzeitige Anfragen die Grenze nicht überschreiten. Gesperrte Anfragen
  greifen nicht auf die Datenbank zu.

**Schutz der Verwaltung (Erstellung der QR-Codes)**
- HTTP-Basic-Auth für alle `/admin`-Seiten; Zugangsdaten nur aus
  Umgebungsvariablen, Vergleich mit `hmac.compare_digest`.
- Höchstens 5 falsche Anmeldungen in 10 Minuten pro IP-Adresse, danach HTTP 429.
- Ist kein Passwort gesetzt, wird beim Start ein zufälliges erzeugt und
  einmal in der Konsole angezeigt. `SECRET_KEY` wird von der Anwendung weder
  ausgegeben noch protokolliert.

**Weitere Schutzmaßnahmen**
- CSRF-Schutz für alle Formulare (QR-Code-Erstellung und
  Kennzeichen-Eingabe).
- `Cache-Control: no-store` auf allen Verwaltungsseiten und allen Seiten mit
  Token; `Referrer-Policy: no-referrer` auf allen Seiten, deren Adresse oder
  Inhalt einen Token enthält.
- Im Server-Log werden Tokens als `/p/[REDACTED]` und IP-Adressen als
  `[client]` ausgegeben. Das Zugriffsprotokoll in der Datenbank enthält nur
  Zeitpunkt, Ereignis und Ergebnis – keine Tokens, keine IP-Adressen und
  keine Kennzeichen.
- Prüfung des Kennzeichens nach deutschem Format; alle SQL-Abfragen sind
  parametrisiert; Eingaben werden in den Templates automatisch maskiert.
- Debug-Modus standardmäßig aus; zusammen mit einer Netzwerkadresse
  verweigert die Anwendung den Start (gilt für den Start mit `python app.py`).

### Für den Produktivbetrieb erforderlich (nicht umgesetzt)

- **HTTPS** für alle Seiten, damit Token und Passwort nicht unverschlüsselt
  übertragen werden; danach zusätzlich HSTS und das `Secure`-Attribut für
  Cookies.
- **Benutzerverwaltung** mit persönlichen Konten, Rollen und
  Zwei-Faktor-Anmeldung oder Anbindung an ein bestehendes Single Sign-On
  statt eines gemeinsamen Basic-Auth-Zugangs.
- **Produktiver Betrieb** mit WSGI-Server (z. B. Waitress oder Gunicorn) hinter
  einem Reverse Proxy statt des Flask-Entwicklungsservers.
- **Rate Limiting** zentral (Reverse Proxy, WAF oder Redis) mit korrekter
  Ermittlung der Client-IP hinter dem Proxy; die aktuelle Lösung gilt nur pro
  Prozess, wird beim Neustart zurückgesetzt und betrifft alle Nutzer hinter
  derselben IP-Adresse gemeinsam.
- **Weitere Sicherheits-Header** wie eine Content Security Policy.
- **Überwachung und Alarmierung** auf Basis des Zugriffsprotokolls (z. B. bei
  vielen Fehlversuchen).
- **Datenschutz:** Löschfristen für Kennzeichen und Protokolle,
  Datenschutzhinweis für Lieferanten; ggf. Widerruf von Berechtigungen
  durch das Personal.
- **Datensicherung** der Datenbank.

---

## 3. Welche Annahmen hast du bei der Umsetzung getroffen?

- Annahme: Park & Pay erzeugt die QR-Codes im Admin-Bereich. Wie der Code
  den Fahrer erreicht, ist nicht Teil des Prototyps und wird in Abschnitt 4
  als offene Frage behandelt.
- **Ein QR-Code = eine Berechtigung = ein Fahrzeug.**
- **Gültigkeit:** Die Berechtigung beginnt beim Einlösen und gilt genau
  24 Stunden. Verlängerung, vorzeitiges Beenden oder Widerruf sind nicht
  vorgesehen.
- **QR-Code-Gültigkeit:** 30 Minuten bis zum Einlösen gelten als
  ausreichend (in `config.py` änderbar).
- **Kennzeichen:** Nur deutsche Standardkennzeichen inkl. E- und
  H-Kennzeichen. Ausländische und Sonderkennzeichen werden nicht unterstützt.
  Eingaben ohne Trennzeichen (z. B. `MAB123`) werden abgelehnt, da nicht
  eindeutig ist, wo das Ortskürzel endet.
- **Schranke:** Es ist keine echte Schranke angebunden. Die Freigabe wird
  nur in der Anwendung gespeichert; die Erfolgsseite weist darauf hin.
- **Nutzer und Umfang:** Ein gemeinsamer Verwaltungszugang, ein Standort,
  geringes Datenaufkommen – dafür ist SQLite ausreichend.
- **Betrieb:** Lokales Netzwerk ohne Reverse Proxy; ein einzelner
  Server-Prozess, daher Rate Limiting im Arbeitsspeicher.
- **Zeit:** Speicherung in UTC, Anzeige in deutscher Zeit (Europe/Berlin).
- **Daten:** Außer dem Kennzeichen werden keine personenbezogenen Daten der
  Lieferanten erfasst.

---

## 4. Welche Fragen würdest du vor einer produktiven Einführung mit uns klären?

**Ablauf und Regeln**
1. Wie erhalten Lieferanten den QR-Code – am Bildschirm vor Ort, ausgedruckt
   oder vorab per E-Mail/SMS? Wer erstellt ihn?
2. Gilt die Berechtigung immer 24 Stunden? Sind mehrfache Ein- und
   Ausfahrten erlaubt? Werden Verlängerung oder Widerruf benötigt?
3. Müssen ausländische Kennzeichen unterstützt werden?
4. Gibt es mehrere Standorte oder Parkflächen mit unterschiedlichen Regeln?

**Schranke und Systeme**
5. Welches Schranken- oder Parksystem soll angebunden werden
   (z. B. Kennzeichenerkennung), und über welche Schnittstelle?
6. Was passiert bei einem Ausfall der Anwendung oder des Netzwerks – gibt es
   einen manuellen Ersatzprozess?

**Betrieb und Sicherheit**
7. Wo soll die Anwendung betrieben werden (eigene Server oder Cloud), und
   welche Vorgaben gibt es für HTTPS, Zertifikate und Updates?
8. Wie viele Mitarbeitende benötigen Zugriff, mit welchen Rollen? Gibt es ein
   bestehendes Single Sign-On?
9. Welches Aufkommen wird erwartet, und welche Verfügbarkeit ist nötig?

**Datenschutz und Auswertung**
10. Wie lange dürfen Kennzeichen und Protokolle gespeichert werden, und wer
    ist datenschutzrechtlich verantwortlich?
11. Werden Auswertungen, Exporte oder Nachweise (z. B. für Abrechnung oder
    Audits) benötigt?
12. Wird die Oberfläche in weiteren Sprachen benötigt?
