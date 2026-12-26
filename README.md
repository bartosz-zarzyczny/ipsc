# IPSC — Wyniki IPSC

Aplikacja WWW do publikowania wyników zawodów strzeleckich IPSC z plików WinMSS `.cab`: wyniki meczu, ranking z wielu zawodów, eksport CSV i PDF. Dla organizatorów, którzy chcą wgrać plik z WinMSS i udostępnić zawodnikom link.

Inne języki: [English](README_ENG.md) · [Čeština](README_CZ.md) · [Deutsch](README_DE.md) · [Français](README_FR.md)

## Szybki start (Docker)

```bash
cp .env_copy .env
python3 -c "import secrets; print(secrets.token_hex(32))"   # wynik wpisz w .env po SECRET_KEY=
docker compose up -d --build
docker compose logs | grep "Hasło startowe"                 # hasło użytkownika admin
```

1. Otwórz `http://localhost:3000/admin` i zaloguj się jako `admin`.
2. Zmień hasło (zakładka **Użytkownicy**).
3. Utwórz ranking (zakładka **Ranking**), potem wgraj plik `.cab` (zakładka **Zawody**).
4. Wyniki są publiczne pod `http://localhost:3000/`.

## Wymagania

| Sposób uruchomienia | Wymagania |
|---|---|
| Docker (zalecany) | Docker z Docker Compose |
| Lokalnie | Python 3.10+ oraz narzędzie do rozpakowania `.cab`: na Windows wystarcza systemowy `expand.exe`, na Linux i macOS potrzebny jest `cabextract` (`sudo apt install cabextract`, `brew install cabextract`) |

Przeglądarka pobiera Bootstrap, ikony i html2pdf z CDN (cdn.jsdelivr.net, cdnjs.cloudflare.com), więc potrzebuje dostępu do internetu.

## Uruchomienie lokalne

```bash
pip install -r requirements.txt
python3 app.py          # Windows: python app.py
```

Aplikacja nasłuchuje na porcie **5000** na wszystkich interfejsach (jest więc widoczna w sieci lokalnej) i otwiera przeglądarkę. To serwer deweloperski Flaska; do publikacji w internecie użyj Dockera.

Plik `.env` nie jest tu czytany. Bez zmiennej `SECRET_KEY` aplikacja losuje klucz przy starcie, więc po restarcie trzeba zalogować się ponownie. Hasło startowe wypisuje się w terminalu w linii „Hasło startowe”.

## Uruchomienie w Dockerze

W kontenerze działa `gunicorn` (1 proces, 4 wątki) jako użytkownik bez praw roota (UID 10001). Nie zwiększaj liczby procesów: limit prób logowania jest liczony w pamięci jednego procesu.

### Docker Compose

```bash
docker compose up -d --build   # start w tle
docker compose logs -f         # logi
docker compose down            # zatrzymanie
```

Aplikacja jest dostępna na porcie **3000**. Dane trafiają do `./data` na hoście. Na Linuksie właścicielem tych plików zostaje UID 10001 — jeśli chcesz potem uruchomić aplikację bez Dockera na tych samych danych, przywróć właściciela (`sudo chown -R "$USER" data`).

### Bez Compose

```bash
docker build -t ipsc:latest .
docker run -d --name ipsc-app -p 3000:5000 \
  -v "$(pwd)/data:/app/data" --env-file .env ipsc:latest
docker logs ipsc-app 2>&1 | grep "Hasło startowe"
```

Obraz ma ustawione `FLASK_ENV=production`, więc bez `SECRET_KEY` nie wystartuje.

### Kilka instancji na jednym serwerze

Każda instancja potrzebuje **własnego katalogu danych**, portu, nazwy kontenera i nazwy projektu (`-p`). Bez osobnego `DATA_DIR` instancje używałyby tej samej bazy.

```bash
CONTAINER_NAME=ipsc-app-1 PORT=3001 DATA_DIR=./data-1 docker compose -p ipsc1 up -d
CONTAINER_NAME=ipsc-app-2 PORT=3002 DATA_DIR=./data-2 docker compose -p ipsc2 up -d
docker compose -p ipsc1 logs -f
```

Przeglądarka nie rozdziela ciasteczek według portów: przy tym samym adresie hosta zalogowanie do jednej instancji wylogowuje z drugiej.

## Zmienne środowiskowe

| Zmienna | Domyślnie | Opis |
|---|---|---|
| `SECRET_KEY` | brak | Klucz podpisujący sesję. **Wymagany** przy `FLASK_ENV=production` (Docker). |
| `FLASK_ENV` | `production` w Dockerze | `production` wymusza ustawienie `SECRET_KEY`. |
| `SESSION_COOKIE_SECURE` | `0` | `1` tylko gdy aplikacja jest dostępna wyłącznie przez HTTPS. |
| `SESSION_LIFETIME_HOURS` | `12` | Po tylu godzinach bez aktywności sesja wygasa. |
| `TRUSTED_PROXY_COUNT` | `0` | Liczba reverse proxy przed aplikacją. |
| `PORT` | `3000` | Tylko Compose: port na hoście. |
| `DATA_DIR` | `./data` | Tylko Compose: katalog hosta montowany jako `/app/data`. |
| `CONTAINER_NAME` | `ipsc-app` | Tylko Compose: nazwa kontenera. |
| `GUNICORN_CMD_ARGS` | brak | Tylko obraz: dodatkowe opcje gunicorn (nie nadpisują opcji z `CMD` w `Dockerfile`). Compose nie przekazuje tej zmiennej. |

Compose czyta zmienne z pliku `.env` obok `docker-compose.yml`. Nie dodawaj tego pliku do repozytorium.

### Reverse proxy

Ustaw `TRUSTED_PROXY_COUNT=1` (lub liczbę proxy), a proxy niech przekazuje nagłówki `Host`, `X-Forwarded-For` i `X-Forwarded-Proto`. Bez tego wszyscy użytkownicy dzielą jeden limit logowania. Przy HTTPS ustaw też `SESSION_COOKIE_SECURE=1`. Aplikacja przyjmuje pliki do 100 MB — proxy może wymagać podniesienia własnego limitu.

## Interfejs publiczny (`/`)

- Zakładki **Ranking** (domyślna) i **Zawody**. Jasny i ciemny motyw (domyślnie według ustawień urządzenia).
- Dywizje jako zakładki (pierwsza to najliczniejsza) albo „Wszystkie dywizje”; wyszukiwarka i filtr kategorii. Po wyborze kategorii procenty liczone są względem najlepszego w tej kategorii.
- Widok rankingu: tabela z wynikiem z każdych zawodów i sumą; starty nieliczone do sumy są przekreślone.
- Widok zawodów: tabela wyników (▸ pokazuje tory zawodnika) oraz widok poszczególnych torów.
- Kliknięcie zawodnika dodaje go do wykresu porównawczego (najwyżej 3).
- **Kopiuj URL** — link z parametrami `match` lub `ranking`, `div` (`*` = wszystkie), `cat`, `search`, `view`.
- Eksport **CSV** (UTF-8 z BOM) i **PDF** (A4 pionowo, tabele per dywizja); oba uwzględniają filtry.
- Poprzedni wygląd strony jest przez czas przejściowy pod `/klasyczny`.
- Języki interfejsu: PL, EN, DE, CZ, FR — patrz [MULTILINGUALITY.md](MULTILINGUALITY.md). Panel administracyjny i komunikaty serwera są po polsku.

## Panel administracyjny (`/admin`)

Panel ma menu boczne (na telefonie u góry). Import ma trzy kroki: **1. Plik** → **2. Dywizje** (podgląd i wklejone wyniki) → **3. Publikacja** (podsumowanie i **Importuj**). W tabeli rankingu kolumny noszą nazwy zawodów (do 3 linii, pełna nazwa po najechaniu myszą).

### Logowanie i konta

Przy pierwszym uruchomieniu powstaje konto `admin` z losowym hasłem, wypisanym raz w logu w linii „Hasło startowe”. Nowe hasła mają co najmniej 8 znaków. Logowanie jest ograniczone do 10 prób na minutę z jednego adresu. Wszystkie konta mają te same uprawnienia.

> **Instancja założona na starej wersji dokumentacji?** Wcześniejsze README podawały stałe konto domyślne z hasłem. Jeśli takie konto nadal istnieje, zmień to hasło albo usuń konto — dane pozostają w historii gita, więc traktuj je jako ujawnione.

### Zakładki

| Zakładka | Co możesz zrobić |
|---|---|
| **Zawody** | Wgrać plik `.cab` do wybranego rankingu (najpierw musi istnieć ranking); edytować poziom, mnożnik i przypisanie do rankingów; usunąć zawody. |
| **Ranking** | Dodać, edytować i usunąć ranking (usunąć można tylko pusty); ustawić liczbę najlepszych zawodów (0 = wszystkie); łączyć i rozdzielać zawodników. |
| **Zawodnicy** | Poprawić imię, nazwisko i kategorię (kategorię można też wyczyścić); usunąć zawodnika z zawodów. |
| **Użytkownicy** | Zmienić swoje hasło, dodać i usunąć konto (ostatniego nie można); zobaczyć konta ze starym zapisem hasła SHA-256. |
| **Mapowanie Dywizji** | Dla wybranych zawodów przypisać dywizje z pliku do standardowych, nadać kolor `#RRGGBB`, skopiować mapowania z innych zawodów. |
| **Edytowanie Dywizji** | Dodać, zmienić i usunąć dywizje standardowe (używanej w mapowaniu nie można usunąć). |

### Dywizje przy imporcie

Plik `.cab` zawiera tylko numer dywizji (`DivId`), a w zawodach pistoletowych, PCC i mini rifle ten sam numer bywa różnymi dywizjami. Po kliknięciu **Dalej** panel pokazuje podgląd; zapis następuje po **Importuj**.

- **Szablon dywizji** tłumaczy `DivId` na dywizję. Domyślny to „Strzelba”; drugi to „Pistolet / PCC / Mini Rifle”.
- **Wklej wyniki** (opcjonalnie): na stronie z pełnymi wynikami Ctrl+A, Ctrl+C, potem Ctrl+V w polu. Dywizja jest przypisywana każdemu zawodnikowi po imieniu i nazwisku (imienników rozróżnia czas). Wymagany nagłówek z kolumnami `Name` i `Div`. Tekst nie jest zapisywany.
- Pierwszeństwo: wyniki → wybór w podglądzie → szablon → nazwa domyślna.
- Ostrzeżenia (inny rodzaj broni, `DivId` spoza szablonu) nie blokują importu — przycisk zmienia się na **Importuj mimo to**.
- **Zapisz jako szablon** tworzy szablon z bieżącego przypisania (albo uzupełnia istniejący o tej nazwie).
- „PC Optic” to „PCC Optics”. Warianty Mini Rifle są łączone w „Mini Rifle”, gdy w meczu występuje tylko jeden z nich. Własny wybór nazwy jest zapamiętywany.
- Zawody już zaimportowane: **Mapowanie Dywizji** → wybierz zawody → „Szablon i wklejone wyniki”. Zapis usuwa ręczne przypisania dywizji tych zawodów (kolory zostają).
- Szablony edytujesz w tej samej zakładce, w karcie „Szablony importu”.

### Łączenie i rozdzielanie zawodników

WinMSS nie daje stałego identyfikatora zawodnika, więc ranking łączy starty po nazwisku i dywizji. Poprawki robisz w zakładce **Ranking**, sekcja „Łączenie i rozdzielanie zawodników”:

- zaznaczone starty to jedna osoba (np. literówka lub zmienione nazwisko);
- niezaznaczone starty z tego samego wiersza to ktoś inny (np. imiennik);
- **Cofnij** przywraca łączenie automatyczne;
- **Do rozstrzygnięcia** oznacza nowy start, który pasuje do kilku ręcznie ustawionych osób albo koliduje z innym startem w tych samych zawodach.

### Ustawienia listy zawodników regionu

Na liście zawodników zawodów (zakładka **Zawodnicy**) osoby spoza [listy regionu](https://ipsc-pl.org/zawodnicy) są oznaczone na fioletowo. Porównywane są imię i nazwisko (bez znaków diakrytycznych i kolejności). Adres i włącznik: „Lista zawodników regionu” w tej zakładce; ustawienia leżą w `data/lista.json`. Serwer potrzebuje dostępu do tej strony.

## Jak liczony jest ranking

- Wynik w zawodach = punkty w dywizji ÷ najlepszy w dywizji × 100 × mnożnik zawodów (mnożnik 0 jest poprawny).
- Suma obejmuje N najlepszych wyników (0 = wszystkie).
- DSQ dotyczy tylko zawodów, w których wystąpiło. Z rankingu wypada zawodnik bez żadnego ważnego wyniku.
- Równe wyniki dają to samo miejsce (1, 1, 3).
- Jeśli pod jedną nazwą dywizji spotykają się różne rodzaje broni, nazwa dostaje dopisek, np. „Open (shotgun)”.

Szczegóły: [spec/flows/ranking-calculation.md](spec/flows/ranking-calculation.md).

## Import z WinMSS

Wymagane w archiwum: `THEMATCH.XML`, `MEMBER.XML`, `ENROLLED.XML`, `STAGE.XML`, `SCORE.XML`. Opcjonalne: `CLUB.XML`, `SQUAD.XML`. Inne pliki są pomijane. Limity: 100 MB przesyłanego pliku, 200 plików i 100 MB po rozpakowaniu, 120 s na rozpakowanie. Szczegóły: [spec/flows/cab-parsing.md](spec/flows/cab-parsing.md).

Poziom zawodów jest czytany z nazwy (np. „Level 2”, „L3”), a gdy go tam nie ma — przyjmowany jest L1.

### Dywizje (`DivId`)

| DivId | Nazwa | DivId | Nazwa |
|---|---|---|---|
| 1 | Open | 8 | Classic |
| 2 | Standard | 9 | Revolver |
| 3 | Standard S2 | 10 | Open |
| 4 | Modified | 11 | Standard |
| 5 | Production | 12 | Standard Manual |
| 6 | Production Optics | 13 | Modified |
| 7 | Prod. Optics Carry | inne | `Div<id>` |

Na prawdziwym pliku sprawdzono tylko dywizje shotgun (10–13). Nazwy 1–9 są niezweryfikowane. Słownik: `DIVISION_NAMES` w `winmss_results.py`.

### Kategorie (`CatId`)

`0` brak · `1` Lady · `2` Junior · `3` Senior · `4` Super Senior · `5` Super Junior · inne `Cat<id>`. W panelu można też ustawić Grand Senior i Senior Lady.

## Skrypt CLI

```bash
python3 winmss_results.py                        # WinMSS.cab z bieżącego katalogu
python3 winmss_results.py mecz.cab --overall     # tylko zestawienie ogólne
python3 winmss_results.py --stages               # ze szczegółami torów
python3 winmss_results.py --stage-detail         # ranking na każdym torze
python3 winmss_results.py --csv wyniki.csv       # eksport CSV
```

CLI nie korzysta z bazy, mapowań ani nazwy zawodów przy ustalaniu poziomu (zawsze pokazuje L1).

## API

Publiczne (bez logowania):

| Metoda i adres | Opis |
|---|---|
| `GET /api/matches` | Lista zawodów |
| `GET /api/matches/{id}` | Wyniki zawodów |
| `GET /api/rankings` | Lista rankingów |
| `GET /api/rankings/{id}` | Ranking z danymi zawodów |
| `GET /api/rankings/{id}/standings?div=…&category=…` | Klasyfikacja policzona przez serwer (`div` można powtarzać) |

Wymagają sesji administratora (żądania zmieniające dane także tokenu CSRF):

| Metoda i adres | Opis |
|---|---|
| `DELETE /api/matches/{id}` | Usunięcie zawodów |
| `GET`, `POST /admin/api/competitors/{matchId}` | Lista i edycja zawodników |
| `DELETE /admin/api/competitors/{matchId}/{compId}` | Usunięcie zawodnika |
| `GET`, `POST /admin/api/rankings/{id}/identities` | Osoby w rankingu i ich łączenie |
| `DELETE /admin/api/rankings/{id}/identities/{groupId}` | Cofnięcie łączenia |
| `GET`, `POST /admin/api/divisions-mapping` | Mapowania dywizji |
| `POST /admin/api/divisions-mapping/copy` | Kopiowanie mapowań |
| `GET`, `POST /admin/api/standard-divisions` | Dywizje standardowe |
| `PUT`, `DELETE /admin/api/standard-divisions/{id}` | Zmiana i usunięcie dywizji |
| `POST /admin/api/import/preview` | Podgląd importu (niczego nie zapisuje) |
| `POST /admin/api/matches/{id}/divisions` | Szablon i wklejone wyniki dla zapisanych zawodów |
| `GET`, `POST /admin/api/import-templates` | Szablony importu |
| `PUT`, `DELETE /admin/api/import-templates/{id}` | Zmiana i usunięcie szablonu |
| `DELETE /admin/api/division-aliases` | Usunięcie zapamiętanej nazwy dywizji |
| `POST /admin/config/region-list` | Ustawienia listy zawodników regionu |

Formularze panelu (`/admin/...`) i pełne kontrakty opisuje [spec/openapi.yaml](spec/openapi.yaml). Błędy JSON mają postać `{"error": "…", "code": "…"}`.

## Dane i kopia zapasowa

```
data/
├── config.json          # instance_id wygenerowany przy pierwszym starcie
└── {instance_id}.db     # baza SQLite (tryb WAL)
```

Kopię rób z całego katalogu danych przy zatrzymanej aplikacji (w trybie WAL obok bazy leżą pliki `-wal` i `-shm`). Baza i pliki `.cab` zawierają dane osobowe.

| Tabela | Zawartość |
|---|---|
| `users` | Konta; hasła jako PBKDF2-SHA256 (stare skróty SHA-256 są zamieniane przy logowaniu) |
| `matches` | Metadane (`name`, `date`, `level`, `multiplier`) i wyniki w `data_json` |
| `rankings`, `ranking_matches` | Rankingi i przypisane zawody |
| `ranking_identities` | Ręczne łączenie zawodników: klucz (`ranking_id`, `match_id`, `comp_id`), `group_id` |
| `standard_divisions` | Dywizje standardowe |
| `division_mappings` | Klucz (`match_id`, `source_division`), `mapped_division_id`, `color` |
| `import_templates`, `template_divisions` | Szablony importu (`DivId` → dywizja) |
| `division_aliases` | Zapamiętane nazwy dywizji z wklejonych wyników |

Wersja schematu (obecnie 3) jest w `PRAGMA user_version`; migracje uruchamiają się same przy starcie. Nowa baza dostaje dywizje: Modified, Open, Standard, Standard Manual, Classic, Rewolwer, Mini Rifle, Optics, Production, Production Optics, Mini Rifle Open, Mini Rifle Standard, PCC Optics, PCC Standard, Karabin Open, Karabin Standard, PC Iron.

## Aktualizacja ze starszej wersji

1. Zrób kopię katalogu `data/`.
2. Ustaw `SECRET_KEY` (w Dockerze wymagany) i zbuduj obraz od nowa: `docker compose up -d --build`. Domyślny port Compose to 3000.
3. Baza zmigruje się sama. Wszyscy muszą zalogować się ponownie.
4. Sprawdź stare importy: nazwiska z encjami (np. `&apos;`) — wgraj plik ponownie; błędny poziom — popraw w panelu; puste zawody — usuń. Ponowny import to nowe zawody: trzeba je przypisać, zmapować dywizje i powtórzyć ręczne łączenie zawodników.
5. Zmień hasło, jeśli instancja używa danych logowania ze starej dokumentacji.

Usunięte adresy: `/api/set-language`, `/api/translations`, `/api/analyze`, `/api/analyze-local`, `/api/check-local`. Tłumaczenia są pod `/static/i18n/{lang}.json`, a pliki wgrywa się w panelu; aplikacja nie wykrywa już sama `WinMSS.cab`.

## Rozwój i testy

```bash
pip install -r requirements-dev.txt        # wymaga Pythona 3.11+
python3 -m pytest tests/ --cov             # próg pokrycia 85% (.coveragerc)
```

Testy w przeglądarce używają na Windows Edge; na Linuksie zainstaluj `cabextract` i uruchom `python -m playwright install --with-deps chromium`. Zasada projektu: spec → test → kod ([README_SSD.md](README_SSD.md)).

```
app.py                 # konfiguracja Flaska, nagłówki bezpieczeństwa
routes/                # public.py, admin.py, admin_api.py, common.py
database.py            # SQLite, migracje, użytkownicy
ranking.py             # ranking i łączenie zawodników
match_import.py        # prepare_match(): .cab → dane zawodów
winmss_results.py      # parser .cab i CLI
templates/  static/    # HTML, JavaScript (static/js/), tłumaczenia (static/i18n/)
spec/                  # openapi.yaml, schematy, ADR, opisy przepływów
tests/
```

Content-Security-Policy nie dopuszcza skryptów wbudowanych w HTML: zamiast `onclick` używaj atrybutów `data-action` i `data-confirm`.

## Bezpieczeństwo

Jak zgłosić podatność: [SECURITY.md](SECURITY.md).

## Licencja

Oprogramowanie jest udostępniane **za darmo**, „jak jest” — pełne warunki w [LICENSE.md](LICENSE.md).

- **Brak gwarancji** — autor nie odpowiada za błędy ani szkody.
- Korzystasz **na własną odpowiedzialność**.
- **Wymóg zachowania** — sekcja „Śledź nas w mediach społecznych” z linkami autora musi pozostać w widocznym miejscu na głównej stronie aplikacji.
