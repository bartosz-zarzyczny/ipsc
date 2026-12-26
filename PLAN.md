# PLAN.md — lista poprawek projektu IPSC

Stan na 2026-12-25, na podstawie analizy kodu i dokumentacji. Numery linii dotyczą tego stanu.

**Priorytety:** P0 — błędne wyniki · P1 — bezpieczeństwo · P2 — niezawodność i wdrożenie · P3 — jakość, testy, dokumentacja

**Oznaczenia:**
- ✅ potwierdzone uruchomieniem (na kopii projektu)
- 🔍 wynika z lektury kodu lub dokumentów, nieuruchamiane

Zasada z [README_SSD.md](README_SSD.md): spec → test → kod. Każda poprawka błędu dostaje test, który bez niej nie przechodzi.

---

## P0 — Poprawność wyników

- [x] **P0.1 DSQ w rankingu zależy od kolejności meczów** ✅
  - **Zrobione:** DSQ liczone per mecz (`ranking.py`). Regułę trzeba jeszcze potwierdzić z organizatorem.
  - Gdzie: [templates/index.html](templates/index.html#L1002), `initRankingResults()`
  - Problem: `is_disq` jest brany tylko z pierwszego meczu zawodnika. DSQ w meczu 1 wyklucza z całego rankingu mimo poprawnych startów w meczach 2 i 3.
  - Poprawka: DSQ traktować per mecz; z rankingu wykluczać tylko tego, kto nie ma żadnego ważnego wyniku (regułę potwierdzić z organizatorem).

- [x] **P0.2 Mapowanie dywizji nie przelicza wyników** ✅ (procenty w meczu), 🔍 (widok torów)
  - **Zrobione:** punkty w dywizji i liderzy torów są przeliczani po połączeniu dywizji.
  - Gdzie: [winmss_results.py](winmss_results.py#L253), [database.py](database.py#L981), [app.py](app.py#L149)
  - Problem: punkty w dywizji i `max_hf_by_div` są liczone przy imporcie, pod starymi nazwami. Po połączeniu dwóch dywizji jest dwóch liderów po 100%. `apply_division_mappings()` nie zmienia kluczy w `stages[].max_hf_by_div`, więc procenty na torach mogą nie znaleźć lidera.
  - Poprawka: po nałożeniu mapowania przeliczać `total_points_in_division`, `stage_scores[].pts` i `max_hf_by_div`. Zaktualizować [ADR 002](spec/adr/002-division-mapping.md).

- [x] **P0.3 Mnożnik 0 zamienia się w 1.0** ✅ (zapis), 🔍 (odczyt i JS)
  - **Zrobione:** poprawione w `app.py`, `database.py` i obu szablonach.
  - Gdzie: [app.py](app.py#L491), [app.py](app.py#L516), [database.py](database.py#L293), [templates/index.html](templates/index.html#L982) (także linia 999)
  - Poprawka: zamiast `or 1.0` / `|| 1.0` sprawdzać `None` / `??`.

- [x] **P0.4 Parser nie dekoduje encji i gubi dane** ✅
  - **Zrobione:** nowe wyrażenie i `html.unescape`; wynik dla pliku z historii gita bez zmian. Wcześniejsze importy z encjami trzeba powtórzyć.
  - Gdzie: [winmss_results.py](winmss_results.py#L61), `parse_winmss_xml()`
  - Problem: `O&apos;Neil` i `&amp;` zostają dosłownie; `>` w wartości atrybutu powoduje utratę rekordu zawodnika (puste nazwisko).
  - Poprawka: dopasowywać atrybuty z uwzględnieniem cudzysłowów i użyć `html.unescape()`. Sprawdzić kodowanie plików z prawdziwego WinMSS (dziś wymuszone UTF-8 z `errors="replace"`).
  - Uwaga: wcześniej zaimportowane mecze trzeba będzie wgrać ponownie.

- [x] **P0.5 Ranking scala zawodników po „nazwisko + dywizja”** 🔍
  - **Zrobione:** imiennicy z jednych zawodów są rozdzieleni, wielkość liter i odstępy nie mają znaczenia. Literówki, zmienione nazwiska i imienników z różnych zawodów rozstrzyga administrator w zakładce „Ranking” (łączenie i rozdzielanie startów, `/admin/api/rankings/{id}/identities`, migracja schematu 2). Automatycznie nie da się tego zrobić: WinMSS nie daje stałego identyfikatora (`IcsAlias` w sprawdzonym pliku jest pusty), więc imienników trzeba wskazać ręcznie.
  - Gdzie: [templates/index.html](templates/index.html#L1002)
  - Problem: dwie osoby o tym samym nazwisku w jednej dywizji stają się jedną; literówka lub edycja nazwiska w jednym meczu rozbija zawodnika na dwóch.
  - Poprawka: stały identyfikator zawodnika (sprawdzić, czy WinMSS go daje) albo ręczne łączenie w panelu.

- [x] **P0.6 Brak miejsc ex aequo w rankingu** 🔍
  - **Zrobione:** remis daje to samo miejsce, w tabeli, CSV i PDF rankingu.
  - Gdzie: [templates/index.html](templates/index.html#L1068) (także linie 1341 i 1501)
  - Problem: równe wyniki dostają kolejne miejsca, a w meczu to samo miejsce ([winmss_results.py](winmss_results.py#L312)).

- [x] **P0.7 Poziom zawodów liczony niespójnie** 🔍
  - **Ponownie otwarte (8 nowych plików):** wszystkie pliki mają `MatchLevel=1`, także te z „L1” i „L2” w nazwie, więc pole nie niesie informacji o poziomie. Wniosek o liczeniu od zera opierał się na jednym pliku i był przedwczesny. Dziś zawody bez poziomu w nazwie dostają L2 (w web i CLI). Potrzebna decyzja, jaki ma być poziom domyślny; poziom można poprawić w panelu.
  - **Zrobione:** plik z historii gita (zawody „L2”, `MatchLevel=1`) potwierdza CLI; web dodaje teraz 1. Poziom poprawiony w panelu jest też widoczny w wynikach. Stare importy z błędnym poziomem trzeba poprawić w panelu.
  - Gdzie: CLI [winmss_results.py](winmss_results.py#L647) (`MatchLevel + 1`), web [app.py](app.py#L211) (bez `+1`)
  - Poprawka: ustalić na prawdziwym pliku, która wersja jest poprawna.
  - **Zrobione 2026-12-26 (decyzja właściciela):** bez poziomu w nazwie przyjmowane jest L1, w panelu i w CLI; pole `MatchLevel` jest pomijane.

- [x] **P0.8 Kolizje i niespójne nazwy dywizji** 🔍
  - **Dane z 8 nowych plików:** 6 to shotgun (`FirearmId=3`, `DivId` 10–13, zgodne z parserem). `liga-legion` i `tas` mają `FirearmId=1` i `DivId` 1, 2, 4, 18, 24, 29, 31, 50. Parser pokazuje 4 jako „Modified” (nazwa z shotguna), a 18–50 jako „DivNN”. Pliki nie zawierają słownika nazw, więc potrzebne są nazwy tych dywizji z oficjalnych wyników.
  - **Częściowo:** import zapisuje `FirearmId`; w rankingu dywizje o tej samej nazwie, ale różnej broni, nie są już łączone (starsze importy bez `FirearmId` nie są przez to rozdzielane, dopóki da się je dopasować po `DivId`); „Revolver” i „Rewolwer” w jednym rankingu to jedna dywizja. Nazwy w parserze bez zmian. Nadal potrzebne: pliki WinMSS z innych broni niż shotgun, żeby sprawdzić ich `FirearmId` i `DivId` i nazwać je (dziś dopisek „broń N”; `DivId` 1–9 w parserze są niezweryfikowane), oraz decyzja organizatora, czy zmieniać istniejące nazwy (dotknie mapowań).
  - Gdzie: [winmss_results.py](winmss_results.py#L31), [app.py](app.py#L88)
  - Problem: `DivId` 1 i 10 to „Open”, 2 i 11 to „Standard” (pistolet i shotgun się mieszają); parser zwraca „Revolver”, a lista standardowa ma „Rewolwer”.
  - Poprawka: mapować `DivId` razem z rodzajem broni (`FirearmId`), ujednolicić nazwy.
  - **Zrobione 2026-12-26:** dywizje ustalają szablony importu i wklejone wyniki (P3.25).

- [x] **P0.9 Przenieść liczenie rankingu na serwer** (zalecane przy P0.1, P0.5, P0.6)
  - **Zrobione:** `ranking.py` i `GET /api/rankings/{id}/standings`.
  - Dziś logika jest tylko w JS i nie ma testów. Po stronie Pythona da się ją testować i udostępnić w API.

- [x] **P0.10 Nie można usunąć kategorii zawodnika** ✅
  - Gdzie: [app.py](app.py), `admin_update_competitor()`
  - Problem: pusta kategoria w edycji zawodnika oznaczała „bez zmian”, choć `openapi.yaml` mówi, że brak kategorii.
  - **Zrobione:** pusty tekst usuwa kategorię; pominięcie pola lub `null` zostawia ją bez zmian.

- [x] **P0.11 Lista poziomów w panelu oferowała „Level 0”, który zapisywał się jako 1** ✅
  - **Zrobione:** opcja usunięta (kontrakt dopuszcza 1–5), serwer odrzuca wartości spoza zakresu.

---

## P1 — Bezpieczeństwo

- [x] **P1.1 Stored XSS z nazwy dywizji** ✅ (serwer przepuszcza ładunek; w przeglądarce nieuruchamiane)
  - **Zrobione:** wartości z pliku są escapowane (także `'`), kolory w `style` przechodzą przez `safeColor()`, nienumeryczne `DivId`/`CatId` dają `Div?`/`Cat?`. Test w przeglądarce: `tests/test_frontend.py`.
  - Gdzie: [templates/index.html](templates/index.html#L914) i linia 1110 — `value="${div}"`
  - Poprawka: `esc(div)` (dodać też escapowanie `'`), walidować `DivId` jako liczbę.

- [x] **P1.2 Kolor dywizji bez walidacji trafia do `style`** ✅ (API przyjmuje ładunek)
  - **Zrobione:** API przyjmuje tylko `#RRGGBB` (400 `invalid_color`); błędne kolory zapisane wcześniej są ignorowane przy odczycie.
  - Gdzie: [app.py](app.py#L788), `divBadge()` w [templates/index.html](templates/index.html#L2290)
  - Poprawka: przyjmować tylko `#RRGGBB`.

- [x] **P1.3 Usunięty użytkownik zachowuje dostęp** ✅
  - **Zrobione:** każde żądanie sprawdza użytkownika w bazie; usunięcie konta i zmiana hasła unieważniają sesje. Po wdrożeniu trzeba zalogować się ponownie.
  - Gdzie: [app.py](app.py#L115), `admin_required`
  - Poprawka: przy każdym żądaniu sprawdzać użytkownika w bazie. Zmiana hasła powinna unieważniać pozostałe sesje.

- [ ] **P1.4 Stare dane logowania w dokumentacji** 🔍
  - Gdzie: README.md i wersje CZ, DE, ENG, FR (stałe konto domyślne z hasłem)
  - Poprawka: usunąć; na działających instancjach sprawdzić, czy to hasło nadal działa, i je zmienić. Hasło zostaje w historii gita, więc traktować je jako ujawnione.
  - **Częściowo:** dane logowania usunięte ze wszystkich pięciu README i z tego planu; README i [SECURITY.md](SECURITY.md) każą zmienić hasło na starych instancjach. Sprawdzenie działających instancji należy do właściciela — z repozytorium nie da się tego zrobić. Hasło zostaje w historii gita.

- [x] **P1.5 Podatne zależności** ✅ (`pip-audit`)
  - Gdzie: [requirements.txt](requirements.txt) — Flask 2.3.3 i Werkzeug 2.3.7 mają zgłoszone podatności
  - Poprawka: Flask ≥ 3.1.3, Werkzeug ≥ 3.1.9; sprawdzić zgodność Flask-WTF i Flask-Limiter, uruchomić testy. Dodać `pip-audit` do CI.
  - **Zrobione:** Flask 3.1.3, Werkzeug 3.1.9, pytest 9.0.3, schemathesis 4.36.5 (wersja 3.x wymagała podatnego `starlette`); Flask-WTF i Flask-Limiter bez zmian, testy przechodzą na Pythonie 3.11 i 3.13. `pip-audit` przed: 17 zgłoszeń w produkcji, po: brak. CI uruchamia `pip-audit` i blokuje przy nowym zgłoszeniu.

- [x] **P1.6 `confirm()` psuje się na apostrofie** 🔍
  - **Zrobione:** nazwa zawodów, rankingu i użytkownika idzie przez `data-name`.
  - Gdzie: [templates/admin.html](templates/admin.html#L161) (także linie 294 i 421)
  - Problem: nazwa rankingu lub użytkownika z `'` psuje skrypt i usunięcie przechodzi bez pytania.
  - Poprawka: nazwę przekazywać przez atrybut `data-*`.

- [x] **P1.7 Ciasteczka i sesja** 🔍
  - **Zrobione:** `HttpOnly`, `SameSite=Lax`, sesja 12 h (`SESSION_LIFETIME_HOURS`); `Secure` włączane przez `SESSION_COOKIE_SECURE=1`; przy `FLASK_ENV=production` brak `SECRET_KEY` przerywa start.
  - Ustawić `SESSION_COOKIE_SAMESITE`, `SESSION_COOKIE_SECURE` (za HTTPS), czas życia sesji. Przy braku `SECRET_KEY` w produkcji przerywać start ([app.py](app.py#L64)).

- [x] **P1.8 Limit logowania za reverse proxy** 🔍
  - **Zrobione:** limit tylko dla `POST`; `ProxyFix` włączany przez `TRUSTED_PROXY_COUNT`.
  - Gdzie: [app.py](app.py#L67), [app.py](app.py#L415)
  - Problem: za proxy wszyscy mają ten sam adres i wspólny limit; limit obejmuje też `GET`.
  - Poprawka: `ProxyFix` (tylko gdy proxy istnieje), `methods=["POST"]`.

- [x] **P1.9 Brak zasad dla haseł** 🔍
  - **Zrobione:** nowe hasło w panelu ma co najmniej 8 znaków; hasło nie jest już obcinane przy tworzeniu konta. Istniejące krótsze hasła nadal działają.
  - Gdzie: [app.py](app.py#L598) i [app.py](app.py#L624) — dodać minimalną długość.

- [x] **P1.10 Treść wyjątku w adresie URL** 🔍
  - **Zrobione:** komunikaty przez `flash`, wyjątki tylko w logu; `?error=`/`?success=` nie są już obsługiwane.
  - Gdzie: [app.py](app.py#L478) (także linie 504 i 525)
  - Poprawka: logować wyjątek, użytkownikowi pokazać ogólny komunikat (`flash`). Parametry `?error=` i `?success=` pozwalają też podrzucić dowolny komunikat w linku.

- [x] **P1.11 Formuły w eksporcie CSV** 🔍
  - **Zrobione:** teksty zaczynające się od `= + - @` (oraz tabulacji i CR) dostają apostrof; liczby bez zmian.
  - Gdzie: [templates/index.html](templates/index.html#L1916), `downloadCSV()`
  - Poprawka: wartości tekstowe zaczynające się od `= + - @` poprzedzać apostrofem.

- [x] **P1.12 Skrypty z CDN bez SRI** 🔍
  - **Zrobione:** `integrity`/`crossorigin` (skróty z pobranych plików, zgodne z publikowanymi przez CDN), CSP, `X-Frame-Options`, `nosniff`, `Referrer-Policy`. `'unsafe-inline'` w `script-src` usunięte przy P3.6.
  - Gdzie: szablony HTML (Bootstrap, Bootstrap Icons, html2pdf). Dodać `integrity` i `crossorigin` albo serwować lokalnie; rozważyć nagłówki CSP i `X-Frame-Options`.

---

## P2 — Niezawodność i wdrożenie

### Import i obsługa błędów

- [x] **P2.1 Błąd importu lub przypisania raportowany jako sukces** ✅
  - Gdzie: [app.py](app.py#L474), [app.py](app.py#L501), [database.py](database.py#L437)
  - Problem: nieistniejący ranking daje komunikat o sukcesie; wynik `add_match_to_ranking()`, `update_match_rankings()` i pozostałych `update_*` jest ignorowany.
  - Poprawka: import i przypisanie w jednej transakcji, sprawdzać wynik.
  - **Zrobione:** zawody i przypisanie do rankingu to jedna transakcja; edycja zawodów zapisuje wszystko albo nic; błędy (brak rankingu, zawodów, niepoprawne liczby, odmowa usunięcia) są zgłaszane przez `flash`.

- [x] **P2.2 Zapisywane są puste mecze** ✅ (śmieciowy plik na Windows), 🔍 (CAB bez XML)
  - Gdzie: [winmss_results.py](winmss_results.py#L76), [winmss_results.py](winmss_results.py#L108)
  - Poprawka: sprawdzać nagłówek `MSCF`; wymagać `THEMATCH.XML`, `ENROLLED.XML`, `STAGE.XML`, `SCORE.XML`; ograniczyć rozmiar po rozpakowaniu i czas działania procesu (`timeout`).
  - **Zrobione:** sprawdzane są nagłówek `MSCF`, liczba plików (200) i rozmiar po rozpakowaniu (100 MB), czas działania (120 s) oraz obecność `THEMATCH`, `MEMBER`, `ENROLLED`, `STAGE`, `SCORE`. Prawdziwy plik z zawodów (142 zawodników) nadal się wczytuje; sprawdzone z `expand.exe`, z `cabextract` nie (brak na tym komputerze). Wcześniej zapisane puste mecze trzeba usunąć ręcznie.

- [x] **P2.3 Błędy 500 w API administratora** ✅
  - `name: null` przy dodawaniu dywizji ([app.py](app.py#L849)); mapowanie na nieistniejącą dywizję ([app.py](app.py#L801)). Zwracać 400 i walidować typy we wszystkich endpointach JSON.
  - **Zrobione:** złe typy, brak obiektu JSON i liczby poza zakresem dają 400 (`invalid_input`), brakujące zawody i dywizje 404.

- [x] **P2.4 Błąd tworzenia użytkownika jest połykany** 🔍
  - Gdzie: [app.py](app.py#L608) — pokazać komunikat (np. zajęty login).
  - **Zrobione:** panel pokazuje komunikat (zajęty login, puste pola, inny błąd) oraz potwierdzenie dodania.

### Baza danych

- [x] **P2.5 Równoległe edycje mogą się nadpisać** 🔍
  - Gdzie: [database.py](database.py#L609), [database.py](database.py#L655) — odczyt i zapis JSON bez transakcji. Użyć `BEGIN IMMEDIATE`.
  - **Zrobione:** zapisy i odczyt-zapis JSON w transakcji `BEGIN IMMEDIATE`.

- [x] **P2.6 Połączenia nie zawsze są zamykane** 🔍
  - Gdzie: np. `add_ranking()`, `add_user()`, `copy_division_mappings()`. Wprowadzić jeden context manager z commit/rollback/close.
  - **Zrobione:** jeden context manager `_db()` (commit, rollback, close) dla wszystkich operacji.

- [x] **P2.7 Migracje schematu** 🔍
  - Gdzie: [database.py](database.py#L50). `DROP TABLE IF EXISTS division_mappings_legacy` przy każdym starcie może skasować dane po przerwanej migracji. Wprowadzić `PRAGMA user_version`.
  - **Zrobione:** `PRAGMA user_version`, migracja w jednej transakcji, odzyskiwanie danych z `division_mappings_legacy`; stare mapowania globalne przypisywane do zawodów (oryginał w `*_global_backup`). Sprawdzone na bazach odtworzonych ze starych schematów z historii gita.

### Docker i uruchamianie

- [x] **P2.8 Healthcheck używa `curl`, którego nie ma w obrazie** 🔍
  - Gdzie: [docker-compose.yml](docker-compose.yml), [Dockerfile](Dockerfile) — doinstalować `curl` albo sprawdzać przez `python -c`.
  - **Zrobione:** healthcheck przez `python -c` na `/api/matches`. Polecenie sprawdzone testem na działającej aplikacji; w kontenerze jeszcze nie (brak Dockera na tym komputerze) — sprawdzi to smoke test w CI.

- [x] **P2.9 Serwer deweloperski w produkcji** 🔍
  - Uruchamiać przez `gunicorn` (przy wielu workerach limiter `memory://` liczy osobno w każdym).
  - **Zrobione:** `gunicorn` 27.0.1, jeden proces i 4 wątki (limiter liczy wtedy poprawnie), limit czasu 180 s; `FLASK_ENV=production` ustawione w obrazie, więc `SECRET_KEY` jest wymagany także przy `docker run`. Równoległy start procesów nie tworzy już różnych `instance_id`. Gunicorn nie działa na Windows: sprawdzone tylko parsowanie opcji, uruchomienie zweryfikuje smoke test w CI.

- [x] **P2.10 Kontener działa jako root** 🔍 — dodać `USER` i prawa do `/app/data`.
  - **Zrobione:** użytkownik `ipsc` (UID 10001). `ENTRYPOINT` jako root tylko przejmuje `/app/data` (`chown`), potem uruchamia aplikację jako `ipsc` — dzięki temu działają też katalogi utworzone przez starszy obraz. Na Linuksie właścicielem plików w `./data` na hoście staje się UID 10001. Niesprawdzone w kontenerze (brak Dockera); sprawdzi to smoke test w CI.

- [x] **P2.11 Montowanie `./WinMSS.cab`** 🔍
  - Gdy pliku brak, Docker tworzy katalog o tej nazwie. Usunąć montowanie albo przenieść je do opcjonalnego pliku override.
  - **Zrobione:** montowanie usunięte; plik override dodany wtedy usunięto przy P3.2 razem z endpointami, które z niego korzystały. `data/` i `*.cab` wykluczone z kontekstu budowania. Niesprawdzone z Dockerem.

- [x] **P2.12 Start na Windows** ✅
  - `print("✓ …")` wywraca aplikację przy przekierowanym wyjściu (cp1250/cp1252). Użyć `logging` i znaków ASCII lub wymusić UTF-8.
  - W Git Bash znajdowane jest GNU `expand` zamiast systemowego. Na Windows wskazywać `%SystemRoot%\System32\expand.exe`.
  - **Zrobione:** `logging` zamiast `print`, CLI wymusza UTF-8 przy przekierowanym wyjściu, na Windows zawsze `System32\expand.exe`. Hasło startowe jest teraz w logu w linii „Hasło startowe: …” na stderr.

---

## P3 — Jakość kodu, testy, dokumentacja

### Kod

- [x] **P3.1** Używać `_error_response()` zgodnie z [ADR 004](spec/adr/004-error-contracts.md) — funkcja w [app.py](app.py#L131) nie jest nigdzie wywoływana. 🔍
  - **Zrobione:** wszystkie błędy JSON idą przez `_error_response()` (teraz w `routes/common.py`) i mają `code` (`not_found`, `auth_required` dopisane tam, gdzie go brakowało). Strony HTML błędów z CSRF i limitu logowania bez zmian.
- [x] **P3.2** Endpointy nieużywane przez szablony: `/api/set-language`, `/api/translations`, `/api/analyze`, `/api/analyze-local`, `/api/check-local`. Usunąć albo udokumentować zewnętrzne użycie. 🔍
  - **Zrobione:** usunięte wszystkie pięć (z `openapi.yaml`, testami i `docker-compose.override.example.yml`, który służył tylko do dwóch z nich). Nic w repozytorium od nich nie zależało; tłumaczenia są pod `/static/i18n/{lang}.json`, import przez `/admin/upload`. `/api/analyze-local` zapisywał zawody żądaniem GET, bez ochrony CSRF. Zewnętrznych użytkowników nie da się sprawdzić — jeśli ktoś używał tych adresów, dostanie 404.
- [x] **P3.3** Zduplikowane pola `csrf_token` w [templates/admin.html](templates/admin.html). 🔍
  - **Zrobione:** po jednym polu w każdym formularzu.
- [x] **P3.4** Lista domyślnych dywizji powtórzona w [app.py](app.py#L88) i [tests/conftest.py](tests/conftest.py) — jedno źródło. 🔍
  - **Zrobione:** `DEFAULT_DIVISIONS` w `database.py`, używane przez aplikację i testy.
- [x] **P3.5** `print()` zamiast `logging`; importy wewnątrz funkcji (`re`, `json`, `os`, `hashlib`). 🔍
  - **Zrobione:** importy na początku modułów; `print()` został tylko w `winmss_results.py`, gdzie jest wynikiem programu CLI.
- [x] **P3.6** Rozdzielić duże pliki: JS z [templates/index.html](templates/index.html) i [templates/admin.html](templates/admin.html) do `static/`, trasy z `app.py` do blueprintów, `_prepare()` do osobnego modułu. 🔍
  - **Zrobione:** JS w `static/js/`, trasy w blueprintach `routes/` (adresy bez zmian), przetwarzanie `.cab` w `match_import.py` (`prepare_match()`). `script-src` nie ma już `'unsafe-inline'` (`style-src` nadal je ma — style są w szablonach i atrybutach). Widoki, CSV, PDF i akcje panelu przeszły w Edge bez błędów w konsoli; teksty tabel i CSV takie same jak przed zmianami. CSS został w szablonach.
- [ ] **P3.7** Wycofać obsługę starych hashy SHA-256 po migracji wszystkich instancji ([ADR 003](spec/adr/003-auth-strategy.md)). 🔍
  - **Częściowo:** obsługa starych hashy zostaje — nie wiadomo, czy wszystkie instancje przeszły na PBKDF2, a usunięcie zablokowałoby logowanie. Panel (zakładka „Użytkownicy”) pokazuje konta, które jeszcze mają stary hash, a aktualizacja przy logowaniu trafia do logu. Gdy na żadnej instancji nie ma ostrzeżenia, można usunąć obsługę SHA-256 z `verify_user()`.

### Testy i CI

- [x] **P3.8** Testy `_prepare()`, `extract_cab()`, `load_data()` na małym syntetycznym `.cab`. Pokrycie dziś: `app.py` 50%, parser 44%. ✅
  - **Zrobione:** `tests/test_pipeline.py` (rozpakowanie, `prepare_match()`, CLI) oraz wcześniejsze testy w `tests/test_p2_fixes.py`; parser ma 96% pokrycia. Ścieżka z `cabextract` uruchomi się dopiero w CI (na tym komputerze testy używają `expand.exe`).
- [x] **P3.9** Testy logiki rankingu (po P0.9 w Pythonie) — `tests/test_ranking.py`. ✅
- [x] **P3.10** Wykluczyć `tests/` z pomiaru pokrycia i ustawić próg dla kodu produkcyjnego ([ci.yml](.github/workflows/ci.yml)). 🔍
  - **Zrobione:** `.coveragerc` wyklucza `tests/`, próg 85% (dziś 91,7% na Windows). CI na Linuksie jeszcze nie uruchomione.
- [x] **P3.11** Schemathesis ma `|| true` i `continue-on-error` — zdecydować, czy ma blokować. 🔍
  - **Zrobione:** blokuje CI. Tryb deterministyczny, tylko publiczne endpointy (5 z 33), sprawdzane kody, schematy i błędy 500. Wykryty brak odpowiedzi 400 w `openapi.yaml` uzupełniony; lokalnie przechodzi 289/289. Endpointy administratora nie są fuzzowane (wymagają sesji).
- [x] **P3.12** Zastąpić przestarzały `jsonschema.RefResolver`. ✅
  - **Zrobione:** biblioteka `referencing` we wspólnym `tests/schema_validation.py`.
- [x] **P3.13** `flask[testing]` w [requirements-dev.txt](requirements-dev.txt) to nieistniejący dodatek — usunąć. 🔍
  - **Zrobione:** usunięte.

### Dokumentacja

- [x] **P3.14** [README.md](README.md) i wersje językowe: usunąć sklejone duplikaty sekcji; jedna aktualna treść we wszystkich językach. 🔍
  - **Zrobione:** pięć README napisanych od nowa na podstawie kodu, o tym samym układzie i treści, bez sklejonych wersji.
- [x] **P3.15** Poprawić w README: port domyślny (compose: 3000, README.md: 3001), trasę `/api/match/<id>` → `/api/matches/<id>`, nazwę bazy (`ipsc.db` → `{instance_id}.db`), opis hashowania (PBKDF2), schemat `division_mappings`, tabelę `DivId`, domyślny `SECRET_KEY` w wersji DE, wymaganie `SECRET_KEY` i instalację z `requirements.txt`. 🔍
  - **Zrobione:** port 3000 (lokalnie 5000), `/api/matches/{id}`, `{instance_id}.db`, PBKDF2, schemat `division_mappings`, tabela `DivId` z parsera, `SECRET_KEY`, `requirements.txt`, Python 3.10+ (wymaga go `gunicorn`).
- [x] **P3.16** [MULTILINGUALITY.md](MULTILINGUALITY.md) i wersje językowe: usunąć opis Flask-Babel i i18next, których aplikacja nie używa; sprawdzić `babel.cfg`. 🔍
  - **Zrobione:** pięć plików MULTILINGUALITY opisuje `static/i18n/*.json` i `data-i18n`; `babel.cfg` usunięty (nic z niego nie korzystało).
- [x] **P3.17** [spec/flows/division-mapping.md](spec/flows/division-mapping.md): schemat tabeli niezgodny z kodem (klucz złożony, bez kolumny `id`). 🔍
  - **Zrobione:** schemat z kodu (klucz złożony, bez `id`), poprawione też zapytanie o dywizje, semantyka kopiowania i przykład.
- [x] **P3.18** [spec/flows/cab-parsing.md](spec/flows/cab-parsing.md): zaktualizować po P0.4 i P2.2. 🔍
  - **Zrobione:** limity, błędy, usunięte `/api/analyze*`, `FirearmId`, testy na syntetycznych archiwach i `prepare_match()`; zaktualizowane także ADR 001–004 i `ranking-calculation.md`.
- [x] **P3.19** [spec/openapi.yaml](spec/openapi.yaml): brakuje tras `/` i `/admin`; po zmianach kodów błędów zaktualizować. 🔍
  - **Zrobione:** dodane `/` i `/admin`; lista tras i metod w specyfikacji zgadza się z kodem.
- [x] **P3.20** [SECURITY.md](SECURITY.md): wypełnić szablon (wersje, sposób zgłaszania). 🔍
  - **Zrobione:** wspierana tylko bieżąca gałąź `main`, zgłoszenia przez prywatne raporty GitHub. Właściciel musi włączyć „Private vulnerability reporting” w ustawieniach repozytorium i potwierdzić tę politykę.
- [x] **P3.21** [README_SSD.md](README_SSD.md): oznaczyć wykonane fazy i rozstrzygnąć otwarte pytania. 🔍
  - **Zrobione:** tabela stanu faz (faza 4 prawie cała: brak `sample_ranking.json` i testu przywracania `?div=`), otwarte pytania rozstrzygnięte zgodnie z tym, co jest w repozytorium.


### Znalezione w trakcie prac

- [x] **P3.22** Strona publiczna ustawiała `<html lang="cz">` zamiast `cs`. 🔍
  - **Zrobione:** poprawione w `static/js/index.js`.
- [ ] **P3.23** Część tekstów strony publicznej (np. nagłówki CSV) i cały panel są tylko po polsku. 🔍
  - **Niezrobione:** to brakujące tłumaczenia, do zaplanowania osobno; opisane w README i MULTILINGUALITY.
- [x] **P3.24** Z pliku `CLUB.XML` w prawdziwym `.cab` parser odczytuje 0 wierszy. ✅
  - **To nie błąd:** w sprawdzonych plikach `CLUB.XML` zawiera sam schemat, bez żadnego wiersza.
- [x] **P3.25 Szablony importu i dywizje z wklejonych wyników** (nowa funkcja)
  - Podgląd przed zapisem, ostrzeżenia bez blokowania importu („Importuj mimo to”).
  - Szablony `DivId` → dywizja („Strzelba” domyślny, „Pistolet / PCC / Mini Rifle”) z edytorem w panelu.
  - Przypisanie z pełnych wyników wklejonych jako tekst, także dla zapisanych zawodów.
  - „PC Optic” = „PCC Optics”, nowa dywizja „PC Iron”. Decyzja: [ADR 005](spec/adr/005-import-templates.md).
- [x] **P3.26 Nowy wygląd strony z wynikami** (nowa funkcja)
  - Tabela z wynikami z zawodów, wykres porównujący do 3 zawodników, jasny i ciemny motyw, widok na telefon.
  - Poprzednia strona zostaje pod `/klasyczny`; usunąć ją razem z `index.html` i `index.js`, gdy nie będzie potrzebna.
  - Na nowej stronie wybiera się jedną dywizję albo wszystkie (kilka naraz tylko przez parametr `div` w linku).
  - Bez zmian w bazie i API.
- [x] **P3.27 Lista zawodników regionu po przebudowie ipsc-pl.org**
  - Funkcja istniała tylko na niescalonej gałęzi `sprawdzanie-zawodnika-na-liscie-regionu`; przeniesiona do `region_list.py`.
  - Nowy adres `https://ipsc-pl.org/zawodnicy` i nowy układ tabeli; stary adres zapisany w `data/lista.json` jest zastępowany.
  - Gdy strony nie da się pobrać lub zmieni układ, panel to zgłasza i nikogo nie oznacza (stary parser zwracał wtedy przypadkowe słowa).
  - Certyfikat strony jest sprawdzany; dozwolone tylko adresy `http(s)`.
- [x] **P3.28 Nowy panel administracyjny i nazwy zawodów w kolumnach**
  - Menu boczne (na telefonie u góry), tabele zawodów, rankingów i zawodników jako karty na telefonie.
  - Import w 3 krokach: plik → dywizje → publikacja; bez JavaScriptu formularz wysyła się jak dotąd.
  - Kolumny rankingu (i PDF) zamiast `Z1`, `Z2` mają nazwy zawodów: do 3 linii, pełna nazwa w podpowiedzi.

---

## Proponowana kolejność

| Etap | Zakres | Uwagi |
|---|---|---|
| 1 | P1.4 | szybkie, nie wymaga zmian w kodzie |
| 2 | P0.1, P0.3, P1.1, P1.2, P1.3 | małe, punktowe poprawki |
| 3 | P0.2, P0.4, P0.9, P0.5, P0.6, P3.8, P3.9 | przebudowa liczenia wyników z testami |
| 4 | P0.7, P0.8 | zrobione: decyzja o L1 oraz szablony i wklejone wyniki |
| 5 | P1.5–P1.12 | utwardzenie |
| 6 | P2 | niezawodność i Docker |
| 7 | reszta P3 | porządki |

---

## Podsumowanie: co się udało, a co nie

Prace wykonane na gałęzi `fix/plan-poprawki` (bez pusha). Ostatni przebieg: **409 testów przechodzi** (Windows, Python 3.11, z testami w przeglądarce Edge).

### Zrobione

| Obszar | Punkty | Najważniejsze |
|---|---|---|
| Poprawność wyników | P0.1–P0.6, P0.9–P0.11 | ranking liczony na serwerze, DSQ per mecz, łączenie dywizji i zawodników, parser, poziom zawodów |
| Bezpieczeństwo | P1.1–P1.3, P1.5–P1.12 | XSS, sesje, nowe wersje zależności, CSP i SRI |
| Niezawodność | P2.1–P2.12 | walidacja importu, transakcje i migracje, Docker z gunicornem, start na Windows |
| Kod i testy | P3.1–P3.6, P3.8–P3.13 | podział na moduły i blueprinty, JS w `static/`, progi pokrycia |
| Nowy wygląd | P3.26 | nowa strona z wynikami, poprzednia pod `/klasyczny` |
| Dywizje i poziom | P0.7, P0.8, P3.25 | domyślnie L1, szablony importu, dywizje z wklejonych wyników |
| Dokumentacja | P3.14–P3.22, P3.24 | README i MULTILINGUALITY w pięciu językach, `spec/`, SECURITY.md |

### Nie zrobione lub zrobione częściowo

| Punkt | Czego brakuje | Kto / co jest potrzebne |
|---|---|---|
| P1.4 | zmiana starego hasła na działających instancjach (zostaje w historii gita) | właściciel |
| P3.7 | usunięcie obsługi haseł SHA-256 | potwierdzenie, że wszystkie instancje przeszły na PBKDF2 |
| P3.23 | tłumaczenia panelu (także nowych okien importu) i części strony publicznej | osobne zadanie |

### Niezweryfikowane

- Budowa obrazu Dockera, kontener, gunicorn i healthcheck w kontenerze (na tym komputerze nie ma Dockera ani WSL).
- Rozpakowywanie przez `cabextract` (ścieżka Linux i Docker).
- CI w GitHub Actions dla tej gałęzi.
- Migracja prawdziwej starej bazy (sprawdzona na bazach odtworzonych ze schematów z historii gita).
- Treść PDF po podziale JS na pliki (PDF się generuje, zawartości nie porównywano).
- Merytoryczna poprawność tłumaczeń dokumentacji (CZ, DE, FR).
- Wklejanie wyników sprawdzone tylko na trzech stronach w układzie Practiscore; inny układ może wymagać poprawki parsera.
- Nazwy dla rodzaju broni 2 (`FirearmId=2`) — brak przykładowego pliku.

### Przed wdrożeniem

1. Zrobić kopię katalogu `data/` — schemat bazy migruje się przy starcie.
2. Ustawić `SECRET_KEY` (w obrazie wymagany); za HTTPS także `SESSION_COOKIE_SECURE=1`.
3. Po aktualizacji wszyscy logują się ponownie.
4. Na Linuksie pliki w `./data` przejdą na UID 10001.
5. Zawody pistoletowe zaimportowane wcześniej: zakładka **Mapowanie Dywizji** → „Szablon i wklejone wyniki”.
6. Stare mecze z encjami w nazwiskach lub błędnym poziomem poprawić albo zaimportować ponownie; usunąć puste.
7. Potwierdzić z organizatorem regułę DSQ (zawodnik zostaje w rankingu z pozostałymi wynikami).
8. Włączyć „Private vulnerability reporting” w ustawieniach repozytorium (opisane w SECURITY.md).

### Sprawy spoza planu

- W historii gita leży `WinMSS.cab` z danymi 142 zawodników (commit `a1ad783`). Jeśli repozytorium jest publiczne, warto usunąć go z historii.
- Usunięte endpointy `/api/set-language`, `/api/translations`, `/api/analyze`, `/api/analyze-local`, `/api/check-local`: w repozytorium nic ich nie używało, ale zewnętrznych klientów nie dało się sprawdzić.

### Sprawdzenie na 8 plikach z `winmss/`

Wszystkie importują się bez błędów (13–205 zawodników). Pliki nie są w repozytorium.

`IcsAlias` (uzupełnienie do P0.5) jest wypełniony w części plików, ale raz numerem, a raz pseudonimem. 36 z 248 nazwisk ma więcej niż jeden alias, więc nie nadaje się na klucz zawodnika. Mógłby najwyżej łączyć starty o identycznym aliasie (w tych plikach 2 przypadki różnej pisowni nazwiska).

Po dodaniu szablonów: po wklejeniu wyników dopasowani są wszyscy zawodnicy w `jsd-final` (82/82), `liga-legion` (64/64) i `tas` (98/98). `DivId 1` rozdziela się na Mini Rifle i Open (liga: 5 i 1, TAS: 5 i 2). Pliki `.cab` strzelbowe z domyślnym szablonem nie dają ostrzeżeń.
