# Flow: Obliczanie wyników i rankingu

**Źródłowe funkcje:** `winmss_results.build_results()`, `rank_competitors()`,
`add_percent_of_best()`, `match_import.prepare_match()`, `ranking.build_standings()`  
**Dane wejściowe:** plik `.cab` (ścieżka) lub słownik `data` (w testach)  
**Dane wyjściowe:** słownik `{ match, stages[], competitors[] }` gotowy do serializacji JSON

---

## Diagram przepływu

```
.cab plik
    │
    ▼
load_data()
    │  ─ rozpakowuje .cab → tmpdir
    │  ─ parsuje 7 plików XML (parse_winmss_xml)
    │  ─ zwraca dict: match / members / enrolled / stages / scores / clubs / squads
    │
    ▼
build_results()
    │
    ├─[1] Wczytaj match_info (pierwszy wiersz THEMATCH.XML)
    │
    ├─[2] Zindeksuj members: MemberId → {Lastname, Firstname, Female, …}
    │
    ├─[3] Zindeksuj enrolled: MemberId → {CompId, DivId, CatId, IsDisq, SquadId}
    │
    ├─[4] Posortuj stages po StageId (int)
    │
    ├─[5] Zindeksuj scores: (MemberId, StageId) → {ScoreA…ScoreD, Misses, ProcError,
    │      Penalties, ShootTime, FinalScore, IsDisq}
    │
    ├─[6] Dla każdego zawodnika w enrolled:
    │       ├─ Przetłumacz DivId → nazwa dywizji (DIVISION_NAMES)
    │       ├─ Przetłumacz CatId → kategoria (CATEGORY_NAMES)
    │       ├─ Dla każdego etapu:
    │       │    ─ Jeśli brak score → stage_score = None
    │       │    ─ Oblicz HF = FinalScore / ShootTime
    │       │    ─ Zbierz {A, B, C, D, M, PE, NS, time, hf, pts, disq}
    │       └─ Suma total_points / total_time (z pominięciem dyskwalifikowanych torów)
    │
    ├─[7] Oblicz best_hf_per_stage_global[i] — max HF na torze i spośród WSZYSTKICH,
    │      z pominięciem zawodników zdyskwalifikowanych
    │
    ├─[8] Oblicz best_hf_per_stage_div[division][i] — max HF per dywizja per tor
    │
    └─[9] Dla każdego zawodnika:
           Dla każdego toru i:
             stage_pts_overall  = (hf / best_global_hf[i])   × MaxPoints[i]
             stage_pts_in_div   = (hf / best_div_hf[div][i]) × MaxPoints[i]
             sc["pts"]          = round(stage_pts_in_div, 4)

           total_points         = Σ stage_pts_overall  (ranking ogólny)
           total_points_overall = Σ stage_pts_overall  (zakładka Overall)
           total_points_in_div  = Σ stage_pts_in_div   (zakładka Dywizje)
    │
    ▼
rank_competitors()
    │  ─ Rozdziela na active (not is_disq) i disq
    │  ─ active.sort(by total_points DESC)
    │  ─ Remis → ten sam rank (ex aequo)
    │  ─ Dyskwalifikowani sortowani po nazwisku, rank = "DSQ"
    │
    ▼
add_percent_of_best()
    │  ─ best_pts = max(total_points) spośród active
    │  ─ pct = (total_points / best_pts) × 100  (0.0 dla DSQ)
    │
    ▼
prepare_match() — finalna serializacja (match_import.py)
    │
    ├─ Oblicz max_hf_by_div per tor per dywizja (ranking.max_hf_by_division)
    │    stage_div_max_hf[i][division] = max HF (bez DSQ na torze i DSQ zawodnika)
    │    Służy do wyświetlania % per tor w zakładce dywizji
    │
    ├─ Wyłuś level z nazwy (kaskadowe regex):
    │    1. "LEVEL N"  (arabski)
    │    2. "LEVEL III" (rzymski → roman_to_int)
    │    3. "L2" (litera + cyfra, bez kolizji z "LEVEL")
    │    4. "L II"
    │    5. Fallback: L1 (pole MatchLevel z pliku jest jednakowe dla L1 i L2)
    │
    └─ Zwróć { match, stages[], competitors[] }
```

---

## Ranking z wielu zawodów (`ranking.build_standings()`)

Endpoint: `GET /api/rankings/{id}/standings?div=…&category=…`. Frontend niczego nie liczy —
pokazuje i eksportuje to, co zwróci serwer.

1. **Łączenie zawodników:** klucz to nazwisko (bez różnic w wielkości liter i odstępach)
   oraz dywizja po mapowaniu. Imiennicy w jednych zawodach to osobne pozycje; między
   zawodami są parowani po kategorii, płci i numerze — to przybliżenie, bo WinMSS
   nie daje stałego identyfikatora. Resztę rozstrzyga administrator (punkt niżej).
   **Ręczne ustawienia** (tabela `ranking_identities`, osobno dla każdego rankingu;
   klucz startu to `match_id` + `comp_id`):
   - starty zaznaczone razem to jedna osoba, także przy innej pisowni nazwiska czy
     innej dywizji; najwyżej jeden start z danych zawodów;
   - niezaznaczone starty z tych samych wierszy są zapisywane jako inne osoby
     (tak rozdziela się imienników z różnych zawodów);
   - nowy start dołącza do ustawionej osoby tylko przy identycznym kluczu i gdy pasuje
     dokładnie jedna; inaczej stoi osobno (`needs_review` w panelu). Dopasowań
     przybliżonych nie ma;
   - nazwisko i dywizja wiersza to najczęstsze wśród startów (dywizja przy remisie:
     z ostatniego).
   **Rodzaj broni:** import zapisuje `match.firearm_id` (`FirearmId` z `THEMATCH.XML`).
   Gdy w rankingu ta sama nazwa dywizji występuje dla różnych rodzajów broni, dywizje
   są rozdzielane i dostają dopisek („Open (shotgun)”, „Open (broń N)”). Starty bez
   `firearm_id` (starsze importy) dołączają do broni, w której występuje ten sam `DivId`,
   a gdy to niejednoznaczne — zostają pod samą nazwą. Przy jednym rodzaju broni nazwy
   się nie zmieniają. „Revolver” i „Rewolwer” obecne w jednym rankingu to jedna
   dywizja „Rewolwer”.
2. **Procent w zawodach:** `total_points_in_division / najlepszy w dywizji × 100`,
   następnie × mnożnik zawodów (0 jest poprawną wartością).
3. **Suma:** N najlepszych wyników (`top_matches_count`, 0 = wszystkie).
4. **DSQ:** dotyczy tylko zawodów, w których wystąpiło. Zawodnik wypada z klasyfikacji
   dopiero, gdy nie ma ani jednego ważnego wyniku.
5. **Filtr kategorii:** liczą się tylko starty w tej kategorii, a 100% to najlepszy z niej
   (w obrębie wybranych dywizji; bez filtra dywizji — ze wszystkich).
6. **Miejsca:** remis daje to samo miejsce (1, 1, 3); `rank` dotyczy zwróconej listy,
   `division_rank` — dywizji.

---

## Szczegóły algorytmu IPSC

### Kalkulacja punktów IPSC

IPSC stosuje **Hit Factor (HF)** jako podstawę oceny:

$$HF = \frac{\text{suma punktów za strefy trafień}}{\text{czas strzelania [s]}}$$

Punkty procentowe na torze:

$$pts\_stage = \frac{HF_{zawodnik}}{HF_{lider\_w\_dyw}} \times MaxPoints_{tor}$$

Zawodnik z najwyższym HF w dywizji otrzymuje 100% punktów toru. Pozostali proporcjonalnie mniej.

### Dwa systemy punktów

| Pole | Opis | Zastosowanie |
|------|------|--------------|
| `total_points_overall` | Lider = zawodnik z best HF **globalnie** | Zakładka Overall, ranking ogólny |
| `total_points_in_division` | Lider = zawodnik z best HF **w dywizji** | Zakładka Dywizje |
| `total_points` | Alias dla `total_points_overall` | Podstawa rankingu i `pct` |

### Dyskwalifikacja

| Poziom | Pole | Skutek |
|--------|------|--------|
| Zawodnik (cały mecz) | `enrolled.IsDisq = True` → `c["is_disq"] = True` | Rank = `"DSQ"`, nie wlicza się do best HF, `pct = 0.0` |
| Zawodnik na torze | `score.IsDisq = True` → `sc["disq"] = True` | Tor nie wlicza się do total_points / total_time |

### Remisy

Dwóch zawodników z identycznym `total_points` (zmiennoprzecinkowym) otrzymuje **ten sam rank**. Następny zawodnik otrzymuje rank **n+2** (nie n+1). Jest to standardowe zachowanie IPSC.

---

## Niezmienniki (ważne dla testów)

1. `len(c["stage_scores"]) == len(stages)` dla każdego zawodnika — brakujący wynik to `None`, nie pominięcie.
2. Zawodnik z `is_disq=True` ma `rank == "DSQ"` i zawsze pojawia się **po** sklasyfikowanych.
3. Lider aktywnych zawodników ma `pct == 100.0`.
4. `total_points == total_points_overall` — są to aliasy (oba przechowywane oddzielnie).
5. `sc["pts"]` po `build_results` zawiera `stage_pts_in_div` (per-dywizja), **nie** surowy `FinalScore`.
6. `stage_div_max_hf` w odpowiedzi API jest obliczany w `prepare_match()`, **nie** w `build_results()`.
