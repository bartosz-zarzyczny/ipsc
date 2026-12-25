# Flow: Parsowanie pliku .cab WinMSS

**Źródłowe funkcje:** `winmss_results.extract_cab()`, `parse_winmss_xml()`, `load_data()`  
**Dane wejściowe:** ścieżka do pliku `.cab` wyprodukowanego przez oprogramowanie WinMSS  
**Dane wyjściowe:** słownik `data` z kluczami: `match`, `members`, `enrolled`, `stages`, `scores`, `clubs`, `squads`  
**Wywołujący:** `match_import.prepare_match()` (import w panelu) i `winmss_results.main()` (CLI)

---

## Diagram przepływu

```
plik .cab
    │
    ▼
extract_cab(cab_path, out_dir)
    │
    ├─ check_cab(): sygnatura MSCF, najwyżej 200 plików i 100 MB po rozpakowaniu
    │   (rozmiary ze spisu plików w nagłówku, przed rozpakowaniem)
    │
    ├─ Sprawdź dostępność narzędzia:
    │    1. cabextract  (preferowane: cross-platform, brew install cabextract)
    │       └─ cabextract -d <out_dir> <cab_path>
    │    2. expand.exe  (tylko Windows, zawsze %SystemRoot%\System32\expand.exe —
    │       │            nie GNU `expand` z PATH, np. w Git Bash)
    │       └─ expand.exe <cab_path> -F:* <out_dir>
    │    3. Żadne nie znalezione → RuntimeError z instrukcją instalacji
    │    Proces jest przerywany po 120 s.
    │
    ▼
Folder tymczasowy tmpdir (tempfile.mkdtemp)
zawiera pliki XML po rozpakowaniu
    │
    ▼
load_data()
    │
    ├─ Buduje file_map: {NAZWA_UPPERCASE → bezwzględna ścieżka}
    │   (case-insensitive lookup — WinMSS czasem zmienia wielkość liter)
    │
    ├─ Wczytuje 7 plików przez parse_winmss_xml():
    │    ┌─────────────────┬───────────────────────────────────────────────┐
    │    │ Plik XML        │ Zawartość                                    │
    │    ├─────────────────┼───────────────────────────────────────────────┤
    │    │ THEMATCH.XML    │ MatchName, MatchDt, MatchLevel, FirearmId    │
    │    │ MEMBER.XML      │ Zawodnicy: MemberId, Lastname, Firstname,     │
    │    │                 │   Female, RegionId                            │
    │    │ ENROLLED.XML    │ Rejestracja: MemberId, CompId, DivId, CatId, │
    │    │                 │   IsDisq, SquadId                             │
    │    │ STAGE.XML       │ Tory: StageId, StageName, MaxPoints           │
    │    │ SCORE.XML       │ Wyniki: MemberId, StageId, ScoreA–D, Misses,  │
    │    │                 │   ProcError, Penalties, ShootTime, FinalScore,│
    │    │                 │   IsDisq                                      │
    │    │ CLUB.XML        │ Kluby (używane tylko do wyświetlania)         │
    │    │ SQUAD.XML       │ Grupy (używane tylko do wyświetlania)         │
    │    └─────────────────┴───────────────────────────────────────────────┘
    │
    ├─ Wymagane: THEMATCH, MEMBER, ENROLLED, STAGE, SCORE — brak któregoś → CabError;
    │   THEMATCH, ENROLLED i STAGE muszą zawierać co najmniej jeden wiersz
    ├─ CLUB i SQUAD są opcjonalne (brak → [])
    │
    └─ Usuwa tmpdir (finally: shutil.rmtree)
    │
    ▼
dict data = {
    "match":    [ {MatchName, MatchDt, MatchLevel, FirearmId} ],
    "members":  [ {MemberId, Lastname, …}, … ],
    "enrolled": [ {MemberId, CompId, DivId, …}, … ],
    "stages":   [ {StageId, StageName, MaxPoints}, … ],
    "scores":   [ {MemberId, StageId, ScoreA, …}, … ],
    "clubs":    [ … ],
    "squads":   [ … ],
}
```

---

## Format XML WinMSS (rowset ADO)

WinMSS używa formatu **XML rowset** wywodzącego się z ADO (ActiveX Data Objects). Jest to **niestandardowy** format — stdlib `xml.etree` zwraca błędy na przestrzeni nazw `z:`, dlatego używamy parsera **regex**.

### Przykładowy plik MEMBER.XML

```xml
<xml xmlns:z='#RowsetSchema'>
  <z:row MemberId='1042' Lastname='Kowalski' Firstname='Jan' Female='false' RegionId='PL'/>
  <z:row MemberId='2031' Lastname='Nowak'    Firstname='Anna' Female='true' RegionId='PL'/>
</xml>
```

### Strategia parsowania (`parse_winmss_xml`)

Wiersz `<z:row … />` dopasowywany jest atrybut po atrybucie, więc wartość może zawierać
`>` i `/`. Obsługiwane są oba rodzaje cudzysłowów, a encje XML są dekodowane
(`html.unescape`).

**Ograniczenia parsera regex:**
- Parser pomija elementy inne niż `<z:row … />` (np. deklaracje schematu `<z:Schema>`).
- Wszystkie wartości są **stringami** — konwersja typów (int, float, bool) odbywa się
  w `build_results()`.

---

## Mapowania wartości XML → model domenowy

### DivId → nazwa dywizji (`DIVISION_NAMES`)

| DivId | Nazwa         | Uwaga                          |
|-------|---------------|--------------------------------|
| `"1"` | Open          | Pistolet                       |
| `"2"` | Standard      | Pistolet                       |
| `"3"` | Standard S2   | Pistolet                       |
| `"4"` | Modified      | Pistolet                       |
| `"5"` | Production    | Pistolet                       |
| `"6"` | Production Optics | Pistolet                   |
| `"7"` | Prod. Optics Carry | Pistolet                  |
| `"8"` | Classic       | Pistolet                       |
| `"9"` | Revolver      | Pistolet                       |
| `"10"` | Open         | Shotgun (ten sam DivId, inny FirearmId) |
| `"11"` | Standard     | Shotgun                        |
| `"12"` | Standard Manual | Shotgun                     |
| `"13"` | Modified     | Shotgun                        |
| inne  | `Div<id>`     | Fallback — nieznane dywizje    |

> **Uwaga:** na prawdziwym pliku sprawdzono tylko DivId 10–13 (shotgun); nazwy 1–9 są
> niezweryfikowane. DivId `"1"` i `"10"` mają tę samą nazwę `"Open"`. W rankingu dywizje
> o tej samej nazwie, ale różnym `FirearmId`, nie są łączone
> (patrz [ranking-calculation.md](ranking-calculation.md)).

### CatId → kategoria (`CATEGORY_NAMES`)

| CatId | Kategoria    |
|-------|--------------|
| `"0"` | *(brak)*     |
| `"1"` | Lady         |
| `"2"` | Junior       |
| `"3"` | Senior       |
| `"4"` | Super Senior |
| `"5"` | Super Junior |

### Boolean w XML

`"true"` / `"false"` (case-insensitive) → Python `bool` przez `.lower() == "true"`.  
Pola: `Female`, `IsDisq` (w enrolled i scores).

---

## Obsługa błędów

| Sytuacja | Zachowanie |
|----------|-----------|
| Brak narzędzia `cabextract` / `expand` | `RuntimeError` z komunikatem + instrukcją `brew install cabextract` |
| Brak sygnatury `MSCF`, uszkodzony spis plików, przekroczone limity | `CabError`, nic nie jest rozpakowywane |
| Brak wymaganego pliku XML lub brak wierszy w THEMATCH / ENROLLED / STAGE | `CabError`, mecz nie jest zapisywany |
| Brak CLUB.XML / SQUAD.XML | `load()` zwraca `[]` |
| Rozpakowywanie dłuższe niż 120 s | `CabError` |
| Błąd wypakowania (returncode ≠ 0) | `CabError` z komunikatem narzędzia |
| `CabError` w panelu (`/admin/upload`) | przekierowanie z komunikatem (`flash`), nic nie jest zapisywane |
| `CabError` w CLI | komunikat na stderr, kod wyjścia 1 |
| Przesyłany plik większy niż 100 MB | `413` (`MAX_CONTENT_LENGTH`) |
| Błąd odczytu XML (encoding) | `errors="replace"` — znak zastępczy `\ufffd`, parsowanie kontynuowane |
| Zawodnik bez wyników na torze | `stage_scores[i] = None` |
| ShootTime = 0 | HF = 0.0 (dzielenie przez zero zabezpieczone) |

---

## Środowisko wykonania

`extract_cab()` wywołuje **zewnętrzny proces** (`subprocess.run`). W środowisku
produkcyjnym Docker (patrz [Dockerfile](../../Dockerfile)) `cabextract` musi być
zainstalowany w obrazie. Testy budują małe syntetyczne archiwa (`tests/cab_builder.py`)
i rozpakowują je prawdziwym narzędziem; gdy go brakuje, te testy są pomijane.

---

## Po parsowaniu: `prepare_match()`

`match_import.py` zamienia dane w słownik zapisywany w `matches.data_json`:

- poziom zawodów: z nazwy (`LEVEL 2`, `LEVEL II`, `L2`, `L II`), a gdy brak — L1 (pole `MatchLevel` jest pomijane);
- `match.firearm_id` z `FirearmId`, gdy jest liczbą;
- `max_hf_by_div` dla każdego toru (`ranking.max_hf_by_division()`).

CLI zawsze pokazuje L1.
