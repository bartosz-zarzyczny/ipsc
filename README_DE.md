# IPSC — IPSC-Ergebnisse

Eine Webanwendung, die Ergebnisse von IPSC-Schießwettkämpfen aus WinMSS-`.cab`-Dateien veröffentlicht: Wettkampfergebnisse, eine Rangliste über mehrere Wettkämpfe, CSV- und PDF-Export. Sie ist für Veranstalter gedacht, die die WinMSS-Datei hochladen und den Teilnehmern einen Link geben möchten.

Andere Sprachen: [Polski](README.md) · [English](README_ENG.md) · [Čeština](README_CZ.md) · [Français](README_FR.md)

## Schnellstart (Docker)

```bash
cp .env_copy .env
python3 -c "import secrets; print(secrets.token_hex(32))"   # Ergebnis in .env hinter SECRET_KEY= eintragen
docker compose up -d --build
docker compose logs | grep "Hasło startowe"                 # Passwort des Benutzers admin
```

1. Öffnen Sie `http://localhost:3000/admin` und melden Sie sich als `admin` an.
2. Ändern Sie das Passwort (Tab **Użytkownicy** / Benutzer).
3. Legen Sie eine Rangliste an (Tab **Ranking**) und laden Sie dann die `.cab`-Datei hoch (Tab **Zawody** / Wettkämpfe).
4. Die Ergebnisse sind öffentlich unter `http://localhost:3000/`.

## Anforderungen

| Betriebsart | Anforderungen |
|---|---|
| Docker (empfohlen) | Docker mit Docker Compose |
| Lokal | Python 3.10+ und ein Werkzeug zum Entpacken von `.cab`: unter Windows genügt das vorhandene `expand.exe`, unter Linux und macOS wird `cabextract` benötigt (`sudo apt install cabextract`, `brew install cabextract`) |

Der Browser lädt Bootstrap, Icons und html2pdf von einem CDN (cdn.jsdelivr.net, cdnjs.cloudflare.com) und benötigt daher Internetzugang.

## Lokal starten

```bash
pip install -r requirements.txt
python3 app.py          # Windows: python app.py
```

Die Anwendung lauscht auf Port **5000** auf allen Schnittstellen (ist also im lokalen Netz sichtbar) und öffnet den Browser. Dies ist der Entwicklungsserver von Flask; für die Veröffentlichung im Internet verwenden Sie Docker.

Die Datei `.env` wird hier nicht gelesen. Ohne die Variable `SECRET_KEY` erzeugt die Anwendung beim Start einen zufälligen Schlüssel, nach einem Neustart müssen Sie sich also erneut anmelden. Das Startpasswort wird im Terminal in einer Zeile mit „Hasło startowe“ ausgegeben.

## Mit Docker betreiben

Im Container läuft `gunicorn` (1 Prozess, 4 Threads) als Benutzer ohne Root-Rechte (UID 10001). Erhöhen Sie die Zahl der Prozesse nicht: Das Limit für Anmeldeversuche wird im Speicher eines einzigen Prozesses gezählt.

### Docker Compose

```bash
docker compose up -d --build   # Start im Hintergrund
docker compose logs -f         # Protokolle
docker compose down            # Stoppen
```

Die Anwendung ist auf Port **3000** erreichbar. Die Daten landen in `./data` auf dem Host. Unter Linux gehören diese Dateien anschließend der UID 10001 — wenn Sie die Anwendung später ohne Docker mit denselben Daten starten möchten, stellen Sie den Besitzer wieder her (`sudo chown -R "$USER" data`).

### Ohne Compose

```bash
docker build -t ipsc:latest .
docker run -d --name ipsc-app -p 3000:5000 \
  -v "$(pwd)/data:/app/data" --env-file .env ipsc:latest
docker logs ipsc-app 2>&1 | grep "Hasło startowe"
```

Im Image ist `FLASK_ENV=production` gesetzt, ohne `SECRET_KEY` startet es daher nicht.

### Mehrere Instanzen auf einem Server

Jede Instanz braucht ein **eigenes Datenverzeichnis**, einen eigenen Port, Container-Namen und Projektnamen (`-p`). Ohne eigenes `DATA_DIR` würden die Instanzen dieselbe Datenbank verwenden.

```bash
CONTAINER_NAME=ipsc-app-1 PORT=3001 DATA_DIR=./data-1 docker compose -p ipsc1 up -d
CONTAINER_NAME=ipsc-app-2 PORT=3002 DATA_DIR=./data-2 docker compose -p ipsc2 up -d
docker compose -p ipsc1 logs -f
```

Browser trennen Cookies nicht nach Ports: Unter demselben Hostnamen meldet die Anmeldung an einer Instanz Sie von der anderen ab.

## Umgebungsvariablen

| Variable | Standard | Beschreibung |
|---|---|---|
| `SECRET_KEY` | keiner | Schlüssel zum Signieren der Sitzung. **Erforderlich** bei `FLASK_ENV=production` (Docker). |
| `FLASK_ENV` | `production` in Docker | `production` macht `SECRET_KEY` zur Pflicht. |
| `SESSION_COOKIE_SECURE` | `0` | `1` nur, wenn die Anwendung ausschließlich über HTTPS erreichbar ist. |
| `SESSION_LIFETIME_HOURS` | `12` | Nach so vielen Stunden ohne Aktivität läuft die Sitzung ab. |
| `TRUSTED_PROXY_COUNT` | `0` | Anzahl der Reverse-Proxys vor der Anwendung. |
| `PORT` | `3000` | Nur Compose: Port auf dem Host. |
| `DATA_DIR` | `./data` | Nur Compose: Host-Verzeichnis, das als `/app/data` eingebunden wird. |
| `CONTAINER_NAME` | `ipsc-app` | Nur Compose: Container-Name. |
| `GUNICORN_CMD_ARGS` | keiner | Nur Image: zusätzliche gunicorn-Optionen (überschreiben die Optionen aus `CMD` im `Dockerfile` nicht). Compose reicht diese Variable nicht durch. |

Compose liest Variablen aus der Datei `.env` neben `docker-compose.yml`. Committen Sie diese Datei nicht.

### Reverse-Proxy

Setzen Sie `TRUSTED_PROXY_COUNT=1` (bzw. die Anzahl der Proxys); der Proxy muss die Header `Host`, `X-Forwarded-For` und `X-Forwarded-Proto` weiterleiten. Andernfalls teilen sich alle Benutzer ein Anmeldelimit. Bei HTTPS setzen Sie außerdem `SESSION_COOKIE_SECURE=1`. Die Anwendung nimmt Dateien bis 100 MB an — der Proxy benötigt eventuell ein höheres eigenes Limit.

## Öffentliche Oberfläche (`/`)

- Tabs **Ranking** (Standard) und **Wettkämpfe**. Helles und dunkles Design (standardmäßig nach Geräteeinstellung).
- Divisionen als Tabs (die größte zuerst) oder „Alle Divisionen“; Suche und Kategoriefilter. Bei gewählter Kategorie werden die Prozente bezogen auf den Besten dieser Kategorie berechnet.
- Ranglistenansicht: Tabelle mit dem Ergebnis jedes Wettkampfs und der Summe; nicht gewertete Ergebnisse sind durchgestrichen.
- Wettkampfansicht: Ergebnistabelle (▸ zeigt die Stages eines Teilnehmers) und eine Ansicht je Stage.
- Ein Klick auf einen Teilnehmer fügt ihn dem Vergleichsdiagramm hinzu (höchstens 3).
- **URL kopieren** — Link mit den Parametern `match` oder `ranking`, `div` (`*` = alle), `cat`, `search`, `view`.
- **CSV**-Export (UTF-8 mit BOM) und **PDF**-Export (A4 Hochformat, eine Tabelle je Division); beide berücksichtigen die Filter.
- Das bisherige Aussehen der Seite bleibt übergangsweise unter `/klasyczny`.
- Sprachen der Oberfläche: PL, EN, DE, CZ, FR — siehe [MULTILINGUALITY_DE.md](MULTILINGUALITY_DE.md). Admin-Panel und Servermeldungen sind auf Polnisch.

## Admin-Panel (`/admin`)

Das Panel hat ein Seitenmenü (auf dem Telefon oben). Der Import hat drei Schritte: **1. Plik** (Datei) → **2. Dywizje** (Divisionen: Vorschau und eingefügte Ergebnisse) → **3. Publikacja** (Zusammenfassung und **Importuj**). Die Spalten der Ranglistentabelle tragen die Wettkampfnamen (bis zu 3 Zeilen, voller Name beim Überfahren mit der Maus).

### Anmeldung und Konten

Beim ersten Start wird das Konto `admin` mit einem zufälligen Passwort angelegt, das einmalig in einer Zeile mit „Hasło startowe“ im Protokoll steht. Neue Passwörter haben mindestens 8 Zeichen. Die Anmeldung ist auf 10 Versuche pro Minute je Adresse begrenzt. Alle Konten haben dieselben Rechte.

> **Stammt Ihre Instanz aus der Zeit der alten Dokumentation?** Frühere READMEs nannten ein festes Standardkonto mit Passwort. Wenn dieses Konto noch existiert, ändern Sie das Passwort oder löschen Sie das Konto — es steht weiterhin in der Git-Historie und gilt damit als offengelegt.

### Tabs

Das Panel ist auf Polnisch; der polnische Tab-Name steht zuerst.

| Tab | Möglichkeiten |
|---|---|
| **Zawody** (Wettkämpfe) | Eine `.cab`-Datei in eine gewählte Rangliste hochladen (die Rangliste muss vorher existieren); Level, Multiplikator und Ranglistenzuordnung bearbeiten; Wettkampf löschen. |
| **Ranking** (Ranglisten) | Rangliste anlegen, bearbeiten und löschen (nur leere können gelöscht werden); Anzahl der besten Wettkämpfe festlegen (0 = alle); Teilnehmer zusammenführen und trennen. |
| **Zawodnicy** (Teilnehmer) | Vorname, Nachname und Kategorie korrigieren (die Kategorie kann auch geleert werden); Teilnehmer aus einem Wettkampf entfernen. |
| **Użytkownicy** (Benutzer) | Eigenes Passwort ändern, Konten anlegen und löschen (nicht das letzte); Konten sehen, deren Passwort noch als SHA-256 gespeichert ist. |
| **Mapowanie Dywizji** (Divisions-Zuordnung) | Für einen Wettkampf Divisionen aus der Datei den Standarddivisionen zuordnen, eine Farbe `#RRGGBB` setzen, Zuordnungen aus einem anderen Wettkampf kopieren. |
| **Edytowanie Dywizji** (Divisionen bearbeiten) | Standarddivisionen anlegen, ändern und löschen (in Zuordnungen verwendete nicht). |

### Divisionen beim Import

Eine `.cab`-Datei enthält nur eine Divisionsnummer (`DivId`), und bei Pistolen-, PCC- und Mini-Rifle-Wettkämpfen kann dieselbe Nummer für verschiedene Divisionen stehen. Nach **Dalej** (hochladen) zeigt das Panel eine Vorschau; gespeichert wird erst mit **Importuj**.

- **Szablon dywizji** (Divisionsvorlage) übersetzt `DivId` in eine Division. Standard ist „Strzelba“ (Flinte), die zweite ist „Pistolet / PCC / Mini Rifle“.
- **Wklej wyniki** (Ergebnisse einfügen, optional): auf der Seite mit den vollständigen Ergebnissen Strg+A, Strg+C, dann Strg+V im Feld. Jeder Teilnehmer erhält die Division nach Vor- und Nachnamen (Namensvetter unterscheidet die Zeit). Nötig ist eine Kopfzeile mit den Spalten `Name` und `Div`. Der Text wird nicht gespeichert.
- Vorrang: Ergebnisse → Wahl in der Vorschau → Vorlage → Standardname.
- Warnungen (andere Waffenart, `DivId` fehlt in der Vorlage) blockieren den Import nicht — die Schaltfläche heißt dann **Importuj mimo to** (trotzdem importieren).
- **Zapisz jako szablon** (als Vorlage speichern) legt aus der aktuellen Zuordnung eine Vorlage an oder ergänzt die gleichnamige.
- „PC Optic“ bedeutet „PCC Optics“. Mini-Rifle-Varianten werden zu „Mini Rifle“ zusammengefasst, wenn im Wettkampf nur eine davon vorkommt. Eine eigene Namenswahl wird gemerkt.
- Bereits importierte Wettkämpfe: **Mapowanie Dywizji** → Wettkampf wählen → „Szablon i wklejone wyniki“. Speichern entfernt die manuellen Divisionszuordnungen dieses Wettkampfs (Farben bleiben).
- Vorlagen werden im selben Tab in der Karte „Szablony importu“ bearbeitet.

### Teilnehmer zusammenführen und trennen

WinMSS liefert keine dauerhafte Teilnehmerkennung, daher verbindet die Rangliste Starts nach Name und Division. Korrekturen nehmen Sie im Tab **Ranking** im Abschnitt „Łączenie i rozdzielanie zawodników“ (Zusammenführen und Trennen) vor:

- angehakte Starts sind eine Person (z. B. Tippfehler oder geänderter Nachname);
- nicht angehakte Starts aus derselben Zeile sind jemand anderes (z. B. Namensvetter);
- **Cofnij** (Rückgängig) stellt die automatische Zuordnung wieder her;
- **Do rozstrzygnięcia** (Zu klären) kennzeichnet einen neuen Start, der zu mehreren manuell festgelegten Personen passt oder mit einem anderen Start desselben Wettkampfs kollidiert.

### Einstellungen der Regionsliste

In der Teilnehmerliste eines Wettkampfs (Tab **Zawodnicy**) sind Personen, die nicht auf der [Regionsliste](https://ipsc-pl.org/zawodnicy) stehen, violett markiert. Verglichen werden Vor- und Nachname (ohne Diakritika und Reihenfolge). Adresse und Schalter: „Lista zawodników regionu“ in diesem Tab; die Einstellungen liegen in `data/lista.json`. Der Server braucht Zugriff auf diese Seite.

## Wie die Rangliste berechnet wird

- Ergebnis im Wettkampf = Punkte in der Division ÷ Bester der Division × 100 × Multiplikator des Wettkampfs (Multiplikator 0 ist gültig).
- Die Summe umfasst die N besten Ergebnisse (0 = alle).
- Eine DSQ gilt nur für den Wettkampf, in dem sie erfolgt ist. Wer kein gültiges Ergebnis hat, fällt aus der Rangliste.
- Gleiche Ergebnisse ergeben denselben Platz (1, 1, 3).
- Treffen unter einem Divisionsnamen verschiedene Waffenarten aufeinander, erhält der Name einen Zusatz, z. B. „Open (shotgun)“.

Details (auf Polnisch): [spec/flows/ranking-calculation.md](spec/flows/ranking-calculation.md).

## Import aus WinMSS

Das Archiv muss `THEMATCH.XML`, `MEMBER.XML`, `ENROLLED.XML`, `STAGE.XML`, `SCORE.XML` enthalten. Optional: `CLUB.XML`, `SQUAD.XML`. Andere Dateien werden ignoriert. Limits: 100 MB hochgeladene Datei, 200 Dateien und 100 MB nach dem Entpacken, 120 s für das Entpacken. Details (auf Polnisch): [spec/flows/cab-parsing.md](spec/flows/cab-parsing.md).

Das Level des Wettkampfs wird aus dem Namen gelesen (z. B. „Level 2“, „L3“); steht es dort nicht, wird L1 angenommen.

### Divisionen (`DivId`)

| DivId | Name | DivId | Name |
|---|---|---|---|
| 1 | Open | 8 | Classic |
| 2 | Standard | 9 | Revolver |
| 3 | Standard S2 | 10 | Open |
| 4 | Modified | 11 | Standard |
| 5 | Production | 12 | Standard Manual |
| 6 | Production Optics | 13 | Modified |
| 7 | Prod. Optics Carry | andere | `Div<id>` |

An einer echten Datei wurden nur die Flinten-Divisionen (10–13) geprüft. Die Namen 1–9 sind nicht verifiziert. Wörterbuch: `DIVISION_NAMES` in `winmss_results.py`.

### Kategorien (`CatId`)

`0` keine · `1` Lady · `2` Junior · `3` Senior · `4` Super Senior · `5` Super Junior · andere `Cat<id>`. Im Panel lassen sich auch Grand Senior und Senior Lady setzen.

## CLI-Skript

```bash
python3 winmss_results.py                            # WinMSS.cab aus dem aktuellen Verzeichnis
python3 winmss_results.py wettkampf.cab --overall    # nur Gesamtübersicht
python3 winmss_results.py --stages                   # mit Stationsdetails
python3 winmss_results.py --stage-detail             # Rangfolge je Station
python3 winmss_results.py --csv ergebnisse.csv       # CSV-Export
```

Die CLI verwendet weder die Datenbank noch die Zuordnungen und liest das Level nicht aus dem Namen (sie zeigt immer L1).

## API

Öffentlich (ohne Anmeldung):

| Methode und Pfad | Beschreibung |
|---|---|
| `GET /api/matches` | Liste der Wettkämpfe |
| `GET /api/matches/{id}` | Ergebnisse eines Wettkampfs |
| `GET /api/rankings` | Liste der Ranglisten |
| `GET /api/rankings/{id}` | Rangliste mit Wettkampfdaten |
| `GET /api/rankings/{id}/standings?div=…&category=…` | Vom Server berechnete Wertung (`div` wiederholbar) |

Erfordern eine Administratorsitzung (ändernde Anfragen zusätzlich ein CSRF-Token):

| Methode und Pfad | Beschreibung |
|---|---|
| `DELETE /api/matches/{id}` | Wettkampf löschen |
| `GET`, `POST /admin/api/competitors/{matchId}` | Teilnehmer auflisten und bearbeiten |
| `DELETE /admin/api/competitors/{matchId}/{compId}` | Teilnehmer entfernen |
| `GET`, `POST /admin/api/rankings/{id}/identities` | Personen einer Rangliste und ihr Zusammenführen |
| `DELETE /admin/api/rankings/{id}/identities/{groupId}` | Zusammenführung aufheben |
| `GET`, `POST /admin/api/divisions-mapping` | Divisions-Zuordnungen |
| `POST /admin/api/divisions-mapping/copy` | Zuordnungen kopieren |
| `GET`, `POST /admin/api/standard-divisions` | Standarddivisionen |
| `PUT`, `DELETE /admin/api/standard-divisions/{id}` | Division ändern und löschen |
| `POST /admin/api/import/preview` | Importvorschau (speichert nichts) |
| `POST /admin/api/matches/{id}/divisions` | Vorlage und eingefügte Ergebnisse für gespeicherten Wettkampf |
| `GET`, `POST /admin/api/import-templates` | Importvorlagen |
| `PUT`, `DELETE /admin/api/import-templates/{id}` | Vorlage ändern und löschen |
| `DELETE /admin/api/division-aliases` | Gemerkten Divisionsnamen löschen |
| `POST /admin/config/region-list` | Einstellungen der Regionsliste |

Die Formulare des Panels (`/admin/...`) und die vollständigen Verträge beschreibt [spec/openapi.yaml](spec/openapi.yaml). JSON-Fehler haben die Form `{"error": "…", "code": "…"}`.

## Daten und Sicherung

```
data/
├── config.json          # beim ersten Start erzeugte instance_id
└── {instance_id}.db     # SQLite-Datenbank (WAL-Modus)
```

Sichern Sie das gesamte Datenverzeichnis bei gestoppter Anwendung (im WAL-Modus liegen neben der Datenbank `-wal`- und `-shm`-Dateien). Datenbank und `.cab`-Dateien enthalten personenbezogene Daten.

| Tabelle | Inhalt |
|---|---|
| `users` | Konten; Passwörter als PBKDF2-SHA256 (alte SHA-256-Hashes werden bei der Anmeldung ersetzt) |
| `matches` | Metadaten (`name`, `date`, `level`, `multiplier`) und Ergebnisse in `data_json` |
| `rankings`, `ranking_matches` | Ranglisten und zugeordnete Wettkämpfe |
| `ranking_identities` | Manuelles Zusammenführen: Schlüssel (`ranking_id`, `match_id`, `comp_id`), `group_id` |
| `standard_divisions` | Standarddivisionen |
| `division_mappings` | Schlüssel (`match_id`, `source_division`), `mapped_division_id`, `color` |
| `import_templates`, `template_divisions` | Importvorlagen (`DivId` → Division) |
| `division_aliases` | Aus eingefügten Ergebnissen gemerkte Divisionsnamen |

Die Schemaversion (derzeit 3) steht in `PRAGMA user_version`; Migrationen laufen beim Start automatisch. Eine neue Datenbank erhält diese Divisionen: Modified, Open, Standard, Standard Manual, Classic, Rewolwer, Mini Rifle, Optics, Production, Production Optics, Mini Rifle Open, Mini Rifle Standard, PCC Optics, PCC Standard, Karabin Open, Karabin Standard, PC Iron.

## Aktualisierung von einer älteren Version

1. Sichern Sie das Verzeichnis `data/`.
2. Setzen Sie `SECRET_KEY` (in Docker Pflicht) und bauen Sie das Image neu: `docker compose up -d --build`. Der Standardport von Compose ist 3000.
3. Die Datenbank wird automatisch migriert. Alle müssen sich neu anmelden.
4. Prüfen Sie alte Importe: Namen mit Entities (z. B. `&apos;`) — Datei erneut hochladen; falsches Level — im Panel korrigieren; leere Wettkämpfe — löschen. Ein erneuter Import erzeugt einen neuen Wettkampf: Er muss zugeordnet, die Divisionen gemappt und das manuelle Zusammenführen wiederholt werden.
5. Ändern Sie das Passwort, falls die Instanz die Anmeldedaten aus der alten Dokumentation verwendet.

Entfernte Pfade: `/api/set-language`, `/api/translations`, `/api/analyze`, `/api/analyze-local`, `/api/check-local`. Die Übersetzungen liegen unter `/static/i18n/{lang}.json`, Dateien werden im Panel hochgeladen; die Anwendung sucht nicht mehr selbst nach `WinMSS.cab`.

## Entwicklung und Tests

```bash
pip install -r requirements-dev.txt        # benötigt Python 3.11+
python3 -m pytest tests/ --cov             # Abdeckungsschwelle 85 % (.coveragerc)
```

Die Browsertests verwenden unter Windows Edge; unter Linux installieren Sie `cabextract` und führen `python -m playwright install --with-deps chromium` aus. Projektregel: spec → test → Code ([README_SSD.md](README_SSD.md), auf Polnisch).

```
app.py                 # Flask-Konfiguration, Sicherheits-Header
routes/                # public.py, admin.py, admin_api.py, common.py
database.py            # SQLite, Migrationen, Benutzer
ranking.py             # Rangliste und Zusammenführen
match_import.py        # prepare_match(): .cab → Wettkampfdaten
winmss_results.py      # .cab-Parser und CLI
templates/  static/    # HTML, JavaScript (static/js/), Übersetzungen (static/i18n/)
spec/                  # openapi.yaml, Schemata, ADRs, Ablaufbeschreibungen
tests/
```

Die Content-Security-Policy erlaubt keine in HTML eingebetteten Skripte: Verwenden Sie statt `onclick` die Attribute `data-action` und `data-confirm`.

## Sicherheit

So melden Sie eine Schwachstelle: [SECURITY.md](SECURITY.md).

## Lizenz

Die Software wird **kostenlos** und „wie besehen“ bereitgestellt — vollständige Bedingungen in [LICENSE_DE.md](LICENSE_DE.md).

- **Keine Gewährleistung** — der Autor haftet nicht für Fehler oder Schäden.
- Die Nutzung erfolgt **auf eigene Gefahr**.
- **Pflicht zur Beibehaltung** — der Abschnitt „Folgen Sie uns in den sozialen Medien“ mit den Links des Autors muss sichtbar auf der Hauptseite der Anwendung bleiben.
