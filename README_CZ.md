# IPSC — Výsledky IPSC

Webová aplikace pro zveřejňování výsledků střeleckých závodů IPSC ze souborů WinMSS `.cab`: výsledky závodu, žebříček z více závodů, export do CSV a PDF. Je určena pořadatelům, kteří chtějí nahrát soubor z WinMSS a poslat závodníkům odkaz.

Jiné jazyky: [Polski](README.md) · [English](README_ENG.md) · [Deutsch](README_DE.md) · [Français](README_FR.md)

## Rychlý start (Docker)

```bash
cp .env_copy .env
python3 -c "import secrets; print(secrets.token_hex(32))"   # výsledek vložte do .env za SECRET_KEY=
docker compose up -d --build
docker compose logs | grep "Hasło startowe"                 # heslo uživatele admin
```

1. Otevřete `http://localhost:3000/admin` a přihlaste se jako `admin`.
2. Změňte heslo (záložka **Użytkownicy** / Uživatelé).
3. Vytvořte žebříček (záložka **Ranking**), potom nahrajte soubor `.cab` (záložka **Zawody** / Závody).
4. Výsledky jsou veřejně na `http://localhost:3000/`.

## Požadavky

| Způsob spuštění | Požadavky |
|---|---|
| Docker (doporučeno) | Docker s Docker Compose |
| Lokálně | Python 3.10+ a nástroj na rozbalení `.cab`: ve Windows stačí systémový `expand.exe`, v Linuxu a macOS je potřeba `cabextract` (`sudo apt install cabextract`, `brew install cabextract`) |

Prohlížeč stahuje Bootstrap, ikony a html2pdf z CDN (cdn.jsdelivr.net, cdnjs.cloudflare.com), potřebuje tedy přístup k internetu.

## Lokální spuštění

```bash
pip install -r requirements.txt
python3 app.py          # Windows: python app.py
```

Aplikace naslouchá na portu **5000** na všech rozhraních (je tedy viditelná v místní síti) a otevře prohlížeč. Jde o vývojový server Flasku; pro zveřejnění na internetu použijte Docker.

Soubor `.env` se zde nenačítá. Bez proměnné `SECRET_KEY` aplikace při startu vygeneruje náhodný klíč, po restartu se tedy musíte znovu přihlásit. Počáteční heslo se vypíše v terminálu na řádku s textem „Hasło startowe“.

## Spuštění v Dockeru

V kontejneru běží `gunicorn` (1 proces, 4 vlákna) pod uživatelem bez práv roota (UID 10001). Nepřidávejte procesy: limit pokusů o přihlášení se počítá v paměti jednoho procesu.

### Docker Compose

```bash
docker compose up -d --build   # spuštění na pozadí
docker compose logs -f         # logy
docker compose down            # zastavení
```

Aplikace je dostupná na portu **3000**. Data se ukládají do `./data` na hostiteli. V Linuxu bude vlastníkem těchto souborů UID 10001 — pokud chcete aplikaci později spustit nad stejnými daty bez Dockeru, vraťte vlastníka (`sudo chown -R "$USER" data`).

### Bez Compose

```bash
docker build -t ipsc:latest .
docker run -d --name ipsc-app -p 3000:5000 \
  -v "$(pwd)/data:/app/data" --env-file .env ipsc:latest
docker logs ipsc-app 2>&1 | grep "Hasło startowe"
```

Obraz má nastaveno `FLASK_ENV=production`, bez `SECRET_KEY` se tedy nespustí.

### Více instancí na jednom serveru

Každá instance potřebuje **vlastní adresář s daty**, port, název kontejneru a název projektu (`-p`). Bez samostatného `DATA_DIR` by instance sdílely stejnou databázi.

```bash
CONTAINER_NAME=ipsc-app-1 PORT=3001 DATA_DIR=./data-1 docker compose -p ipsc1 up -d
CONTAINER_NAME=ipsc-app-2 PORT=3002 DATA_DIR=./data-2 docker compose -p ipsc2 up -d
docker compose -p ipsc1 logs -f
```

Prohlížeč nerozlišuje cookies podle portu: na stejném názvu hostitele vás přihlášení do jedné instance odhlásí z druhé.

## Proměnné prostředí

| Proměnná | Výchozí | Popis |
|---|---|---|
| `SECRET_KEY` | není | Klíč podepisující relaci. **Povinný** při `FLASK_ENV=production` (Docker). |
| `FLASK_ENV` | `production` v Dockeru | `production` vyžaduje nastavení `SECRET_KEY`. |
| `SESSION_COOKIE_SECURE` | `0` | `1` pouze pokud je aplikace dostupná jen přes HTTPS. |
| `SESSION_LIFETIME_HOURS` | `12` | Po tolika hodinách nečinnosti relace vyprší. |
| `TRUSTED_PROXY_COUNT` | `0` | Počet reverzních proxy před aplikací. |
| `PORT` | `3000` | Jen Compose: port na hostiteli. |
| `DATA_DIR` | `./data` | Jen Compose: adresář hostitele připojený jako `/app/data`. |
| `CONTAINER_NAME` | `ipsc-app` | Jen Compose: název kontejneru. |
| `GUNICORN_CMD_ARGS` | není | Jen obraz: další volby gunicornu (nepřepisují volby z `CMD` v `Dockerfile`). Compose tuto proměnnou nepředává. |

Compose čte proměnné ze souboru `.env` vedle `docker-compose.yml`. Tento soubor nepřidávejte do repozitáře.

### Reverzní proxy

Nastavte `TRUSTED_PROXY_COUNT=1` (nebo počet proxy) a proxy musí předávat hlavičky `Host`, `X-Forwarded-For` a `X-Forwarded-Proto`. Bez toho sdílejí všichni uživatelé jeden limit přihlášení. Při HTTPS nastavte také `SESSION_COOKIE_SECURE=1`. Aplikace přijímá soubory do 100 MB — proxy může vyžadovat zvýšení vlastního limitu.

## Veřejné rozhraní (`/`)

- Záložky **Žebříček** (výchozí) a **Závody**. Světlý a tmavý motiv (výchozí podle nastavení zařízení).
- Divize jako záložky (první je nejpočetnější) nebo „Všechny divize“; vyhledávání a filtr kategorie. Po výběru kategorie se procenta počítají vůči nejlepšímu v této kategorii.
- Zobrazení žebříčku: tabulka s výsledkem z každého závodu a součtem; nezapočítané starty jsou přeškrtnuté.
- Zobrazení závodu: tabulka výsledků (▸ ukáže stanoviště závodníka) a pohled po jednotlivých stanovištích.
- Kliknutí na závodníka ho přidá do srovnávacího grafu (nejvýše 3).
- **Kopírovat URL** — odkaz s parametry `match` nebo `ranking`, `div` (`*` = všechny), `cat`, `search`, `view`.
- Export **CSV** (UTF-8 s BOM) a **PDF** (A4 na výšku, tabulky po divizích); obojí respektuje filtry.
- Předchozí vzhled stránky zůstává po přechodnou dobu na `/klasyczny`.
- Jazyky rozhraní: PL, EN, DE, CZ, FR — viz [MULTILINGUALITY_CZ.md](MULTILINGUALITY_CZ.md). Administrační panel a zprávy serveru jsou v polštině.

## Administrační panel (`/admin`)

Panel má boční nabídku (na telefonu nahoře). Import má tři kroky: **1. Plik** (soubor) → **2. Dywizje** (divize: náhled a vložené výsledky) → **3. Publikacja** (shrnutí a **Importuj**). Sloupce tabulky žebříčku nesou názvy závodů (do 3 řádků, celý název po najetí myší).

### Přihlášení a účty

Při prvním spuštění vznikne účet `admin` s náhodným heslem, které se jednou vypíše do logu na řádku s textem „Hasło startowe“. Nová hesla mají alespoň 8 znaků. Přihlášení je omezeno na 10 pokusů za minutu z jedné adresy. Všechny účty mají stejná oprávnění.

> **Vznikla vaše instance podle staré dokumentace?** Dřívější README uváděla pevný výchozí účet s heslem. Pokud tento účet stále existuje, změňte heslo nebo účet smažte — zůstává v historii gitu, považujte ho tedy za prozrazené.

### Záložky

Panel je v polštině; polský název záložky je uveden jako první.

| Záložka | Co můžete dělat |
|---|---|
| **Zawody** (Závody) | Nahrát soubor `.cab` do vybraného žebříčku (žebříček musí nejprve existovat); upravit úroveň, násobitel a přiřazení k žebříčkům; smazat závod. |
| **Ranking** (Žebříček) | Přidat, upravit a smazat žebříček (smazat lze jen prázdný); nastavit počet nejlepších závodů (0 = všechny); spojovat a rozdělovat závodníky. |
| **Zawodnicy** (Závodníci) | Opravit jméno, příjmení a kategorii (kategorii lze i vymazat); odebrat závodníka ze závodu. |
| **Użytkownicy** (Uživatelé) | Změnit své heslo, přidat a smazat účet (poslední nelze); zobrazit účty s hesly stále uloženými jako SHA-256. |
| **Mapowanie Dywizji** (Mapování divizí) | Pro vybraný závod přiřadit divize ze souboru ke standardním, nastavit barvu `#RRGGBB`, zkopírovat mapování z jiného závodu. |
| **Edytowanie Dywizji** (Úprava divizí) | Přidat, změnit a smazat standardní divize (divizi použitou v mapování smazat nelze). |

### Divize při importu

Soubor `.cab` obsahuje jen číslo divize (`DivId`) a u pistolových, PCC a mini rifle závodů může stejné číslo znamenat různé divize. Po kliknutí na **Dalej** (nahrát) panel zobrazí náhled; uloží se až po **Importuj**.

- **Szablon dywizji** (šablona divizí) překládá `DivId` na divizi. Výchozí je „Strzelba“ (brokovnice), druhá je „Pistolet / PCC / Mini Rifle“.
- **Wklej wyniki** (vložit výsledky, nepovinné): na stránce s úplnými výsledky Ctrl+A, Ctrl+C a v poli Ctrl+V. Divize se přiřadí každému závodníkovi podle jména a příjmení (jmenovce rozliší čas). Je potřeba záhlaví se sloupci `Name` a `Div`. Text se neukládá.
- Přednost: výsledky → volba v náhledu → šablona → výchozí název.
- Upozornění (jiný druh zbraně, `DivId` mimo šablonu) import neblokují — tlačítko se změní na **Importuj mimo to** (přesto importovat).
- **Zapisz jako szablon** (uložit jako šablonu) vytvoří šablonu z aktuálního přiřazení, nebo doplní šablonu téhož názvu.
- „PC Optic“ znamená „PCC Optics“. Varianty Mini Rifle se sloučí do „Mini Rifle“, pokud je v závodě jen jedna z nich. Vlastní volba názvu se zapamatuje.
- Již importované závody: **Mapowanie Dywizji** → vyberte závod → „Szablon i wklejone wyniki“. Uložení odstraní ruční přiřazení divizí tohoto závodu (barvy zůstanou).
- Šablony se upravují na téže záložce v kartě „Szablony importu“.

### Spojování a rozdělování závodníků

WinMSS neposkytuje trvalý identifikátor závodníka, žebříček proto spojuje starty podle jména a divize. Opravy provedete v záložce **Ranking**, v sekci „Łączenie i rozdzielanie zawodników“ (spojování a rozdělování závodníků):

- zaškrtnuté starty jsou jedna osoba (například překlep nebo změněné příjmení);
- nezaškrtnuté starty ze stejného řádku jsou někdo jiný (například jmenovec);
- **Cofnij** (Zpět) obnoví automatické spojování;
- **Do rozstrzygnięcia** (K rozhodnutí) označuje nový start, který odpovídá několika ručně nastaveným osobám nebo koliduje s jiným startem v tomtéž závodě.

### Nastavení regionálního seznamu závodníků

V seznamu závodníků závodu (záložka **Zawodnicy**) jsou osoby, které nejsou na [regionálním seznamu](https://ipsc-pl.org/zawodnicy), označeny fialově. Porovnává se jméno a příjmení (bez diakritiky a pořadí). Adresa a přepínač: „Lista zawodników regionu“ na této záložce; nastavení je v `data/lista.json`. Server potřebuje přístup k této stránce.

## Jak se počítá žebříček

- Výsledek v závodě = body v divizi ÷ nejlepší v divizi × 100 × násobitel závodu (násobitel 0 je platný).
- Součet zahrnuje N nejlepších výsledků (0 = všechny).
- DSQ se týká jen závodu, ve kterém nastala. Ze žebříčku vypadne závodník bez jediného platného výsledku.
- Stejné výsledky znamenají stejné umístění (1, 1, 3).
- Pokud se pod jedním názvem divize sejdou různé druhy zbraní, název dostane dodatek, například „Open (shotgun)“.

Podrobnosti (polsky): [spec/flows/ranking-calculation.md](spec/flows/ranking-calculation.md).

## Import z WinMSS

Archiv musí obsahovat `THEMATCH.XML`, `MEMBER.XML`, `ENROLLED.XML`, `STAGE.XML`, `SCORE.XML`. Volitelné: `CLUB.XML`, `SQUAD.XML`. Ostatní soubory se ignorují. Limity: nahrávaný soubor 100 MB, 200 souborů a 100 MB po rozbalení, 120 s na rozbalení. Podrobnosti (polsky): [spec/flows/cab-parsing.md](spec/flows/cab-parsing.md).

Úroveň závodu se čte z názvu (například „Level 2“, „L3“); pokud tam není, použije se L1.

### Divize (`DivId`)

| DivId | Název | DivId | Název |
|---|---|---|---|
| 1 | Open | 8 | Classic |
| 2 | Standard | 9 | Revolver |
| 3 | Standard S2 | 10 | Open |
| 4 | Modified | 11 | Standard |
| 5 | Production | 12 | Standard Manual |
| 6 | Production Optics | 13 | Modified |
| 7 | Prod. Optics Carry | jiné | `Div<id>` |

Na skutečném souboru byly ověřeny jen brokové divize (10–13). Názvy 1–9 ověřeny nejsou. Slovník: `DIVISION_NAMES` v `winmss_results.py`.

### Kategorie (`CatId`)

`0` žádná · `1` Lady · `2` Junior · `3` Senior · `4` Super Senior · `5` Super Junior · jiné `Cat<id>`. V panelu lze nastavit také Grand Senior a Senior Lady.

## Skript CLI

```bash
python3 winmss_results.py                        # WinMSS.cab z aktuálního adresáře
python3 winmss_results.py zavod.cab --overall    # jen celkové pořadí
python3 winmss_results.py --stages               # s detaily stanovišť
python3 winmss_results.py --stage-detail         # pořadí na každém stanovišti
python3 winmss_results.py --csv vysledky.csv     # export CSV
```

CLI nepoužívá databázi ani mapování a úroveň neurčuje z názvu závodu (vždy ukazuje L1).

## API

Veřejné (bez přihlášení):

| Metoda a adresa | Popis |
|---|---|
| `GET /api/matches` | Seznam závodů |
| `GET /api/matches/{id}` | Výsledky závodu |
| `GET /api/rankings` | Seznam žebříčků |
| `GET /api/rankings/{id}` | Žebříček s daty závodů |
| `GET /api/rankings/{id}/standings?div=…&category=…` | Pořadí spočítané serverem (`div` lze opakovat) |

Vyžadují relaci administrátora (požadavky měnící data také token CSRF):

| Metoda a adresa | Popis |
|---|---|
| `DELETE /api/matches/{id}` | Smazání závodu |
| `GET`, `POST /admin/api/competitors/{matchId}` | Seznam a úprava závodníků |
| `DELETE /admin/api/competitors/{matchId}/{compId}` | Odebrání závodníka |
| `GET`, `POST /admin/api/rankings/{id}/identities` | Osoby v žebříčku a jejich spojování |
| `DELETE /admin/api/rankings/{id}/identities/{groupId}` | Zrušení spojení |
| `GET`, `POST /admin/api/divisions-mapping` | Mapování divizí |
| `POST /admin/api/divisions-mapping/copy` | Kopírování mapování |
| `GET`, `POST /admin/api/standard-divisions` | Standardní divize |
| `PUT`, `DELETE /admin/api/standard-divisions/{id}` | Změna a smazání divize |
| `POST /admin/api/import/preview` | Náhled importu (nic neukládá) |
| `POST /admin/api/matches/{id}/divisions` | Šablona a vložené výsledky pro uložený závod |
| `GET`, `POST /admin/api/import-templates` | Šablony importu |
| `PUT`, `DELETE /admin/api/import-templates/{id}` | Změna a smazání šablony |
| `DELETE /admin/api/division-aliases` | Zapomenutí názvu divize |
| `POST /admin/config/region-list` | Nastavení regionálního seznamu závodníků |

Formuláře panelu (`/admin/...`) a úplné kontrakty popisuje [spec/openapi.yaml](spec/openapi.yaml). Chyby JSON mají tvar `{"error": "…", "code": "…"}`.

## Data a zálohování

```
data/
├── config.json          # instance_id vygenerované při prvním startu
└── {instance_id}.db     # databáze SQLite (režim WAL)
```

Zálohujte celý datový adresář při zastavené aplikaci (v režimu WAL leží vedle databáze soubory `-wal` a `-shm`). Databáze a soubory `.cab` obsahují osobní údaje.

| Tabulka | Obsah |
|---|---|
| `users` | Účty; hesla jako PBKDF2-SHA256 (staré hashe SHA-256 se při přihlášení nahradí) |
| `matches` | Metadata (`name`, `date`, `level`, `multiplier`) a výsledky v `data_json` |
| `rankings`, `ranking_matches` | Žebříčky a přiřazené závody |
| `ranking_identities` | Ruční spojování závodníků: klíč (`ranking_id`, `match_id`, `comp_id`), `group_id` |
| `standard_divisions` | Standardní divize |
| `division_mappings` | Klíč (`match_id`, `source_division`), `mapped_division_id`, `color` |
| `import_templates`, `template_divisions` | Šablony importu (`DivId` → divize) |
| `division_aliases` | Názvy divizí zapamatované z vložených výsledků |

Verze schématu (aktuálně 3) je v `PRAGMA user_version`; migrace se spouštějí automaticky při startu. Nová databáze dostane divize: Modified, Open, Standard, Standard Manual, Classic, Rewolwer, Mini Rifle, Optics, Production, Production Optics, Mini Rifle Open, Mini Rifle Standard, PCC Optics, PCC Standard, Karabin Open, Karabin Standard, PC Iron.

## Aktualizace ze starší verze

1. Zazálohujte adresář `data/`.
2. Nastavte `SECRET_KEY` (v Dockeru povinný) a znovu sestavte obraz: `docker compose up -d --build`. Výchozí port Compose je 3000.
3. Databáze se zmigruje sama. Všichni se musí znovu přihlásit.
4. Zkontrolujte staré importy: jména s entitami (např. `&apos;`) — nahrajte soubor znovu; chybnou úroveň opravte v panelu; prázdné závody smažte. Nový import vytvoří nový závod: je třeba ho přiřadit, namapovat divize a zopakovat ruční spojování závodníků.
5. Změňte heslo, pokud instance používá přihlašovací údaje ze staré dokumentace.

Odstraněné adresy: `/api/set-language`, `/api/translations`, `/api/analyze`, `/api/analyze-local`, `/api/check-local`. Překlady jsou na `/static/i18n/{lang}.json`, soubory se nahrávají v panelu; aplikace už sama nevyhledává `WinMSS.cab`.

## Vývoj a testy

```bash
pip install -r requirements-dev.txt        # vyžaduje Python 3.11+
python3 -m pytest tests/ --cov             # práh pokrytí 85 % (.coveragerc)
```

Testy v prohlížeči používají ve Windows Edge; v Linuxu nainstalujte `cabextract` a spusťte `python -m playwright install --with-deps chromium`. Pravidlo projektu: spec → test → kód ([README_SSD.md](README_SSD.md), polsky).

```
app.py                 # konfigurace Flasku, bezpečnostní hlavičky
routes/                # public.py, admin.py, admin_api.py, common.py
database.py            # SQLite, migrace, uživatelé
ranking.py             # žebříček a spojování závodníků
match_import.py        # prepare_match(): .cab → data závodu
winmss_results.py      # parser .cab a CLI
templates/  static/    # HTML, JavaScript (static/js/), překlady (static/i18n/)
spec/                  # openapi.yaml, schémata, ADR, popisy toků
tests/
```

Content-Security-Policy nepovoluje skripty vložené do HTML: místo `onclick` používejte atributy `data-action` a `data-confirm`.

## Bezpečnost

Jak nahlásit zranitelnost: [SECURITY.md](SECURITY.md).

## Licence

Software je poskytován **zdarma**, „tak jak je“ — úplné podmínky v [LICENSE_CZ.md](LICENSE_CZ.md).

- **Bez záruky** — autor neodpovídá za chyby ani škody.
- Používáte jej **na vlastní odpovědnost**.
- **Povinnost zachovat** — sekce „Sledujte nás na sociálních sítích“ s odkazy autora musí zůstat na viditelném místě hlavní stránky aplikace.
