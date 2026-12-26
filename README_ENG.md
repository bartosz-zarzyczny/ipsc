# IPSC — IPSC Results

A web application that publishes IPSC shooting match results from WinMSS `.cab` files: match results, a ranking across several matches, CSV and PDF export. It is for organizers who want to upload the WinMSS file and give competitors a link.

Other languages: [Polski](README.md) · [Čeština](README_CZ.md) · [Deutsch](README_DE.md) · [Français](README_FR.md)

## Quick start (Docker)

```bash
cp .env_copy .env
python3 -c "import secrets; print(secrets.token_hex(32))"   # paste the result into .env after SECRET_KEY=
docker compose up -d --build
docker compose logs | grep "Hasło startowe"                 # password of the admin user
```

1. Open `http://localhost:3000/admin` and log in as `admin`.
2. Change the password (**Użytkownicy** / Users tab).
3. Create a ranking (**Ranking** tab), then upload the `.cab` file (**Zawody** / Matches tab).
4. Results are public at `http://localhost:3000/`.

## Requirements

| How you run it | Requirements |
|---|---|
| Docker (recommended) | Docker with Docker Compose |
| Locally | Python 3.10+ and a `.cab` extraction tool: on Windows the built-in `expand.exe` is enough, on Linux and macOS you need `cabextract` (`sudo apt install cabextract`, `brew install cabextract`) |

The browser loads Bootstrap, icons and html2pdf from a CDN (cdn.jsdelivr.net, cdnjs.cloudflare.com), so it needs internet access.

## Running locally

```bash
pip install -r requirements.txt
python3 app.py          # Windows: python app.py
```

The application listens on port **5000** on all interfaces (so it is visible on your local network) and opens the browser. This is the Flask development server; use Docker to publish the application on the internet.

The `.env` file is not read here. Without the `SECRET_KEY` variable the application generates a random key at startup, so you have to log in again after a restart. The initial password is printed in the terminal in a line containing "Hasło startowe".

## Running in Docker

The container runs `gunicorn` (1 worker, 4 threads) as a non-root user (UID 10001). Do not add workers: the login attempt limit is counted in the memory of a single process.

### Docker Compose

```bash
docker compose up -d --build   # start in the background
docker compose logs -f         # logs
docker compose down            # stop
```

The application is available on port **3000**. Data goes to `./data` on the host. On Linux these files end up owned by UID 10001 — if you later want to run the application without Docker on the same data, restore the owner (`sudo chown -R "$USER" data`).

### Without Compose

```bash
docker build -t ipsc:latest .
docker run -d --name ipsc-app -p 3000:5000 \
  -v "$(pwd)/data:/app/data" --env-file .env ipsc:latest
docker logs ipsc-app 2>&1 | grep "Hasło startowe"
```

The image sets `FLASK_ENV=production`, so it does not start without `SECRET_KEY`.

### Several instances on one server

Each instance needs its **own data directory**, port, container name and project name (`-p`). Without a separate `DATA_DIR` the instances would share one database.

```bash
CONTAINER_NAME=ipsc-app-1 PORT=3001 DATA_DIR=./data-1 docker compose -p ipsc1 up -d
CONTAINER_NAME=ipsc-app-2 PORT=3002 DATA_DIR=./data-2 docker compose -p ipsc2 up -d
docker compose -p ipsc1 logs -f
```

Browsers do not separate cookies by port: on the same host name, logging in to one instance logs you out of the other.

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | none | Key that signs the session. **Required** with `FLASK_ENV=production` (Docker). |
| `FLASK_ENV` | `production` in Docker | `production` makes `SECRET_KEY` mandatory. |
| `SESSION_COOKIE_SECURE` | `0` | `1` only if the application is reachable over HTTPS only. |
| `SESSION_LIFETIME_HOURS` | `12` | The session expires after this many hours without activity. |
| `TRUSTED_PROXY_COUNT` | `0` | Number of reverse proxies in front of the application. |
| `PORT` | `3000` | Compose only: host port. |
| `DATA_DIR` | `./data` | Compose only: host directory mounted as `/app/data`. |
| `CONTAINER_NAME` | `ipsc-app` | Compose only: container name. |
| `GUNICORN_CMD_ARGS` | none | Image only: extra gunicorn options (they do not override the options in the `Dockerfile` `CMD`). Compose does not pass this variable. |

Compose reads variables from the `.env` file next to `docker-compose.yml`. Do not commit that file.

### Reverse proxy

Set `TRUSTED_PROXY_COUNT=1` (or the number of proxies) and make the proxy pass the `Host`, `X-Forwarded-For` and `X-Forwarded-Proto` headers. Without it all users share one login limit. With HTTPS also set `SESSION_COOKIE_SECURE=1`. The application accepts files up to 100 MB — the proxy may need a higher limit of its own.

## Public interface (`/`)

- **Ranking** (default) and **Matches** tabs. Light and dark theme (follows the device setting by default).
- Divisions as tabs (the largest one first) or "All divisions"; search box and category filter. With a category selected, percentages are calculated against the best in that category.
- Ranking view: a table with the result of each match and the total; results not counted in the total are struck through.
- Match view: results table (▸ shows a competitor's stages) and a per-stage view.
- Clicking a competitor adds them to the comparison chart (up to 3).
- **Copy URL** — a link with the parameters `match` or `ranking`, `div` (`*` = all), `cat`, `search`, `view`.
- **CSV** export (UTF-8 with BOM) and **PDF** export (A4 portrait, a table per division); both respect the filters.
- The previous look of the page stays at `/klasyczny` for a transition period.
- Interface languages: PL, EN, DE, CZ, FR — see [MULTILINGUALITY_ENG.md](MULTILINGUALITY_ENG.md). The admin panel and server messages are in Polish.

## Admin panel (`/admin`)

The panel has a side menu (at the top on phones). Import has three steps: **1. Plik** (file) → **2. Dywizje** (divisions: preview and pasted results) → **3. Publikacja** (summary and **Importuj**). Ranking table columns carry the match names (up to 3 lines, full name on mouse over).

### Login and accounts

On first start an `admin` account with a random password is created; the password is printed once in the log in a line containing "Hasło startowe". New passwords need at least 8 characters. Logging in is limited to 10 attempts per minute from one address. All accounts have the same permissions.

> **Is your instance based on the old documentation?** Earlier READMEs listed a fixed default account with a password. If that account still exists, change the password or delete the account — it remains in the git history, so treat it as disclosed.

### Tabs

The panel is in Polish; the Polish tab name is given first.

| Tab | What you can do |
|---|---|
| **Zawody** (Matches) | Upload a `.cab` file into a selected ranking (a ranking must exist first); edit the level, multiplier and ranking assignments; delete a match. |
| **Ranking** | Add, edit and delete a ranking (only an empty one can be deleted); set the number of best matches (0 = all); merge and split competitors. |
| **Zawodnicy** (Competitors) | Correct first name, last name and category (the category can also be cleared); remove a competitor from a match. |
| **Użytkownicy** (Users) | Change your password, add and delete accounts (not the last one); see accounts that still store a SHA-256 password hash. |
| **Mapowanie Dywizji** (Division mapping) | For a selected match, assign divisions from the file to standard ones, set a `#RRGGBB` colour, copy mappings from another match. |
| **Edytowanie Dywizji** (Division editing) | Add, change and delete standard divisions (one used in a mapping cannot be deleted). |

### Divisions on import

A `.cab` file holds only a division number (`DivId`), and in pistol, PCC and mini rifle matches the same number may stand for different divisions. After **Dalej** (next) the panel shows a preview; nothing is saved until **Importuj** (import).

- **Szablon dywizji** (division template) translates `DivId` into a division. The default is "Strzelba" (shotgun); the other one is "Pistolet / PCC / Mini Rifle".
- **Wklej wyniki** (paste results, optional): on the full results page press Ctrl+A, Ctrl+C, then Ctrl+V in the field. Each competitor gets a division by first and last name (namesakes are told apart by time). A header with `Name` and `Div` columns is required. The text is not stored.
- Priority: results → choice in the preview → template → default name.
- Warnings (different firearm type, `DivId` missing from the template) do not block the import — the button changes to **Importuj mimo to** (import anyway).
- **Zapisz jako szablon** (save as template) creates a template from the current assignment, or extends the one with that name.
- "PC Optic" means "PCC Optics". Mini Rifle variants are merged into "Mini Rifle" when the match has only one of them. Your own choice of name is remembered.
- Matches already imported: **Mapowanie Dywizji** → pick the match → "Szablon i wklejone wyniki". Saving removes that match's manual division assignments (colours stay).
- Templates are edited on the same tab, in the "Szablony importu" card.

### Merging and splitting competitors

WinMSS provides no permanent competitor identifier, so the ranking joins starts by name and division. You correct it in the **Ranking** tab, section "Łączenie i rozdzielanie zawodników" (merging and splitting competitors):

- ticked starts are one person (for example a typo or a changed surname);
- unticked starts from the same row are someone else (for example a namesake);
- **Cofnij** (Undo) restores automatic matching;
- **Do rozstrzygnięcia** (Needs review) marks a new start that matches several manually set persons or collides with another start in the same match.

### Regional competitor list settings

In a match's competitor list (**Zawodnicy** tab), people who are not on the [regional list](https://ipsc-pl.org/zawodnicy) are marked in violet. First and last names are compared (ignoring diacritics and order). Address and switch: "Lista zawodników regionu" on that tab; the settings are kept in `data/lista.json`. The server needs access to that site.

## How the ranking is calculated

- Match score = points in division ÷ best in division × 100 × match multiplier (a multiplier of 0 is valid).
- The total includes the N best results (0 = all).
- A DSQ applies only to the match in which it happened. A competitor without any valid result drops out of the ranking.
- Equal results share a place (1, 1, 3).
- If different firearm types appear under one division name, the name gets a suffix, for example "Open (shotgun)".

Details (in Polish): [spec/flows/ranking-calculation.md](spec/flows/ranking-calculation.md).

## Importing from WinMSS

The archive must contain `THEMATCH.XML`, `MEMBER.XML`, `ENROLLED.XML`, `STAGE.XML`, `SCORE.XML`. Optional: `CLUB.XML`, `SQUAD.XML`. Other files are ignored. Limits: 100 MB uploaded file, 200 files and 100 MB after extraction, 120 s for extraction. Details (in Polish): [spec/flows/cab-parsing.md](spec/flows/cab-parsing.md).

The match level is read from the name (for example "Level 2", "L3"); if it is not there, L1 is assumed.

### Divisions (`DivId`)

| DivId | Name | DivId | Name |
|---|---|---|---|
| 1 | Open | 8 | Classic |
| 2 | Standard | 9 | Revolver |
| 3 | Standard S2 | 10 | Open |
| 4 | Modified | 11 | Standard |
| 5 | Production | 12 | Standard Manual |
| 6 | Production Optics | 13 | Modified |
| 7 | Prod. Optics Carry | other | `Div<id>` |

Only the shotgun divisions (10–13) have been checked against a real file. Names 1–9 are unverified. Dictionary: `DIVISION_NAMES` in `winmss_results.py`.

### Categories (`CatId`)

`0` none · `1` Lady · `2` Junior · `3` Senior · `4` Super Senior · `5` Super Junior · other `Cat<id>`. In the panel you can also set Grand Senior and Senior Lady.

## CLI script

```bash
python3 winmss_results.py                        # WinMSS.cab from the current directory
python3 winmss_results.py match.cab --overall    # overall standings only
python3 winmss_results.py --stages               # with stage details
python3 winmss_results.py --stage-detail         # ranking on each stage
python3 winmss_results.py --csv results.csv      # CSV export
```

The CLI uses neither the database nor the mappings, and it does not use the match name to determine the level (it always shows L1).

## API

Public (no login):

| Method and path | Description |
|---|---|
| `GET /api/matches` | List of matches |
| `GET /api/matches/{id}` | Match results |
| `GET /api/rankings` | List of rankings |
| `GET /api/rankings/{id}` | Ranking with match data |
| `GET /api/rankings/{id}/standings?div=…&category=…` | Standings calculated by the server (`div` can be repeated) |

Require an administrator session (requests that change data also need a CSRF token):

| Method and path | Description |
|---|---|
| `DELETE /api/matches/{id}` | Delete a match |
| `GET`, `POST /admin/api/competitors/{matchId}` | List and edit competitors |
| `DELETE /admin/api/competitors/{matchId}/{compId}` | Remove a competitor |
| `GET`, `POST /admin/api/rankings/{id}/identities` | Persons in a ranking and merging them |
| `DELETE /admin/api/rankings/{id}/identities/{groupId}` | Undo a merge |
| `GET`, `POST /admin/api/divisions-mapping` | Division mappings |
| `POST /admin/api/divisions-mapping/copy` | Copy mappings |
| `GET`, `POST /admin/api/standard-divisions` | Standard divisions |
| `PUT`, `DELETE /admin/api/standard-divisions/{id}` | Change and delete a division |
| `POST /admin/api/import/preview` | Import preview (saves nothing) |
| `POST /admin/api/matches/{id}/divisions` | Template and pasted results for a saved match |
| `GET`, `POST /admin/api/import-templates` | Import templates |
| `PUT`, `DELETE /admin/api/import-templates/{id}` | Change and delete a template |
| `DELETE /admin/api/division-aliases` | Forget a remembered division name |
| `POST /admin/config/region-list` | Regional competitor list settings |

Panel forms (`/admin/...`) and the full contracts are described in [spec/openapi.yaml](spec/openapi.yaml). JSON errors have the form `{"error": "…", "code": "…"}`.

## Data and backups

```
data/
├── config.json          # instance_id generated on first start
└── {instance_id}.db     # SQLite database (WAL mode)
```

Back up the whole data directory while the application is stopped (in WAL mode `-wal` and `-shm` files sit next to the database). The database and `.cab` files contain personal data.

| Table | Contents |
|---|---|
| `users` | Accounts; passwords as PBKDF2-SHA256 (old SHA-256 hashes are replaced at login) |
| `matches` | Metadata (`name`, `date`, `level`, `multiplier`) and results in `data_json` |
| `rankings`, `ranking_matches` | Rankings and their matches |
| `ranking_identities` | Manual merging of competitors: key (`ranking_id`, `match_id`, `comp_id`), `group_id` |
| `standard_divisions` | Standard divisions |
| `division_mappings` | Key (`match_id`, `source_division`), `mapped_division_id`, `color` |
| `import_templates`, `template_divisions` | Import templates (`DivId` → division) |
| `division_aliases` | Division names remembered from pasted results |

The schema version (currently 3) is stored in `PRAGMA user_version`; migrations run automatically at startup. A new database gets these divisions: Modified, Open, Standard, Standard Manual, Classic, Rewolwer, Mini Rifle, Optics, Production, Production Optics, Mini Rifle Open, Mini Rifle Standard, PCC Optics, PCC Standard, Karabin Open, Karabin Standard, PC Iron.

## Upgrading from an older version

1. Back up the `data/` directory.
2. Set `SECRET_KEY` (required in Docker) and rebuild the image: `docker compose up -d --build`. The default Compose port is 3000.
3. The database migrates automatically. Everyone has to log in again.
4. Check old imports: names with entities (such as `&apos;`) — upload the file again; wrong level — fix it in the panel; empty matches — delete them. A re-import creates a new match: you have to assign it, map its divisions and repeat manual competitor merging.
5. Change the password if the instance uses the login data from the old documentation.

Removed paths: `/api/set-language`, `/api/translations`, `/api/analyze`, `/api/analyze-local`, `/api/check-local`. Translations are at `/static/i18n/{lang}.json`, files are uploaded in the panel; the application no longer detects `WinMSS.cab` by itself.

## Development and tests

```bash
pip install -r requirements-dev.txt        # needs Python 3.11+
python3 -m pytest tests/ --cov             # coverage threshold 85% (.coveragerc)
```

Browser tests use Edge on Windows; on Linux install `cabextract` and run `python -m playwright install --with-deps chromium`. Project rule: spec → test → code ([README_SSD.md](README_SSD.md), in Polish).

```
app.py                 # Flask configuration, security headers
routes/                # public.py, admin.py, admin_api.py, common.py
database.py            # SQLite, migrations, users
ranking.py             # ranking and competitor merging
match_import.py        # prepare_match(): .cab → match data
winmss_results.py      # .cab parser and CLI
templates/  static/    # HTML, JavaScript (static/js/), translations (static/i18n/)
spec/                  # openapi.yaml, schemas, ADRs, flow descriptions
tests/
```

The Content-Security-Policy does not allow scripts embedded in HTML: use the `data-action` and `data-confirm` attributes instead of `onclick`.

## Security

How to report a vulnerability: [SECURITY.md](SECURITY.md).

## License

The software is provided **free of charge**, "as is" — full terms in [LICENSE_EN.md](LICENSE_EN.md).

- **No warranty** — the author is not liable for errors or damage.
- You use it **at your own risk**.
- **Attribution requirement** — the "Follow us on social media" section with the author's links must stay visibly on the main page of the application.
