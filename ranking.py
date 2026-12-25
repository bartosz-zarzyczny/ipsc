#!/usr/bin/env python3
"""
Obliczenia na zapisanych wynikach: punkty w dywizji i klasyfikacja rankingu.

Moduł nie korzysta z bazy ani z Flaska — operuje na słownikach w formacie
spec/schemas/match.json. Opis reguł: spec/flows/ranking-calculation.md.
"""

from __future__ import annotations

from collections import Counter

# Sumy procentów to liczby zmiennoprzecinkowe — remis porównujemy po zaokrągleniu.
_TIE_DIGITS = 6

# Nazwy broni dla FirearmId sprawdzonych na plikach WinMSS. Innych nie zgadujemy.
_FIREARM_LABELS = {3: "shotgun"}

# Ta sama dywizja pod dwiema nazwami: parser daje "Revolver", lista standardowa
# ma "Rewolwer"; organizatorzy piszą "PC Optic" i "PCC Optics". Scalane tylko
# w rankingu, w którym występują obie.
_DIVISION_ALIASES = {"Revolver": "Rewolwer", "PC Optic": "PCC Optics"}


# ---------------------------------------------------------------------------
# Punkty w dywizji (w obrębie jednych zawodów)
# ---------------------------------------------------------------------------

def max_hf_by_division(competitors: list[dict], stage_index: int) -> dict[str, float]:
    """Najlepszy HF na torze w każdej dywizji. Zdyskwalifikowani nie są liderami."""
    best: dict[str, float] = {}
    for comp in competitors:
        scores = comp["stage_scores"]
        score = scores[stage_index] if stage_index < len(scores) else None
        if comp["is_disq"] or not score or score["disq"] or score["hf"] <= 0:
            continue
        division = comp["division"]
        best[division] = max(best.get(division, 0.0), round(score["hf"], 4))
    return best


def recompute_division_points(match_data: dict, divisions: set[str]) -> None:
    """
    Przelicza (w miejscu) punkty w wybranych dywizjach: stage_scores[].pts,
    total_points_in_division i stages[].max_hf_by_div.

    Potrzebne, gdy mapowanie połączyło kilka dywizji w jedną. Punkty ogólne
    (total_points, total_points_overall) się nie zmieniają.
    """
    if not divisions:
        return

    stages = match_data.get("stages", [])
    competitors = match_data.get("competitors", [])
    best_per_stage = [max_hf_by_division(competitors, i) for i in range(len(stages))]

    for i, stage in enumerate(stages):
        stage["max_hf_by_div"] = best_per_stage[i]

    for comp in competitors:
        if comp["division"] not in divisions:
            continue
        total = 0.0
        for i, score in enumerate(comp["stage_scores"]):
            if i >= len(stages) or not score or score["disq"]:
                continue
            best = best_per_stage[i].get(comp["division"], 0.0)
            points = score["hf"] / best * stages[i]["max_points"] if best > 0 else 0.0
            score["pts"] = round(points, 4)
            total += points
        comp["total_points_in_division"] = round(total, 4)


# ---------------------------------------------------------------------------
# Ranking z wielu zawodów
# ---------------------------------------------------------------------------

def _name_key(name: str) -> str:
    """Nazwisko bez różnic w wielkości liter i odstępach."""
    return " ".join(name.split()).casefold()


def _division_labels(matches: list[dict]):
    """
    Zwraca funkcję (zawody, zawodnik) → nazwa dywizji w rankingu.

    Jeśli pod jedną nazwą spotykają się różne rodzaje broni (FirearmId), dywizje
    dostają dopisek i nie są łączone. Start z zawodów bez FirearmId (starszy
    import) dołącza do tej broni, w której występuje ten sam DivId; gdy nie da
    się tego rozstrzygnąć, zostaje pod samą nazwą.
    """
    names = {c["division"] for m in matches for c in m["competitors"]}
    aliases = {a: b for a, b in _DIVISION_ALIASES.items() if a in names and b in names}

    firearms: dict[str, dict[int, set]] = {}  # nazwa → FirearmId → DivId
    for match in matches:
        firearm = match["match"].get("firearm_id")
        if firearm is None:
            continue
        for comp in match["competitors"]:
            name = aliases.get(comp["division"], comp["division"])
            firearms.setdefault(name, {}).setdefault(firearm, set()).add(comp.get("div_id"))

    def label(match: dict, comp: dict) -> str:
        name = aliases.get(comp["division"], comp["division"])
        known = firearms.get(name, {})
        if len(known) < 2:
            return name
        firearm = match["match"].get("firearm_id")
        if firearm is None:
            candidates = [f for f, div_ids in known.items() if comp.get("div_id") in div_ids]
            if len(candidates) != 1:
                return name
            firearm = candidates[0]
        return f"{name} ({_FIREARM_LABELS.get(firearm, f'broń {firearm}')})"

    return label


def _keyed_competitors(competitors: list[dict], division_of):
    """
    Zwraca pary (klucz, zawodnik). WinMSS nie daje stałego identyfikatora, więc
    klucz to nazwisko + dywizja. Dwie osoby o tym samym kluczu w jednych
    zawodach to na pewno różni ludzie — dostają kolejne numery.
    """
    ordered = sorted(
        competitors,
        key=lambda c: (c.get("category", ""), bool(c.get("female")), str(c.get("comp_id", "")).zfill(8)),
    )
    seen: dict[tuple, int] = {}
    for comp in ordered:
        base = (_name_key(comp["name"]), division_of(comp))
        seen[base] = seen.get(base, 0) + 1
        yield (*base, seen[base]), comp


def _entry_id(match_id: int, comp: dict) -> tuple[int, str]:
    """Identyfikator startu: zawodnik w konkretnych zawodach."""
    return match_id, str(comp.get("comp_id"))


def group_persons(matches: list[dict], overrides: dict[tuple, int] | None = None) -> list[dict]:
    """
    Dzieli starty z zawodów rankingu na osoby.

    Bez ręcznych ustawień osobę wyznacza klucz (nazwisko, dywizja, numer imiennika).
    `overrides` to decyzje administratora: (match_id, comp_id) → numer grupy.
    Starty z jedną grupą to jedna osoba, różne grupy to różne osoby.

    Start bez decyzji (np. z nowo wgranych zawodów) dołącza do grupy tylko przy
    identycznym kluczu i tylko wtedy, gdy pasuje dokładnie jedna grupa. W innym
    przypadku zostaje osobno z `needs_review` — nie zgadujemy.
    """
    overrides = overrides or {}
    label = _division_labels(matches)

    entries = []
    for match in matches:
        def division_of(comp, match=match):
            return label(match, comp)

        for key, comp in _keyed_competitors(match["competitors"], division_of):
            entries.append({
                "order": len(entries),
                "id": _entry_id(match["match"]["id"], comp),
                "key": key,
                "division": key[1],
                "match": match["match"],
                "comp": comp,
            })

    groups: dict[int, list] = {}
    key_groups: dict[tuple, set] = {}
    for entry in entries:
        group = overrides.get(entry["id"])
        if group is not None:
            groups.setdefault(group, []).append(entry)
            key_groups.setdefault(entry["key"], set()).add(group)

    automatic: dict[tuple, list] = {}
    claims: dict[tuple, list] = {}  # (grupa, match_id) → pasujące starty
    unsure: list = []
    for entry in entries:
        if entry["id"] in overrides:
            continue
        matching = key_groups.get(entry["key"])
        if matching is None:
            automatic.setdefault(entry["key"], []).append(entry)
        elif len(matching) == 1:
            claims.setdefault((next(iter(matching)), entry["id"][0]), []).append(entry)
        else:
            unsure.append(entry)

    for (group, match_id), candidates in claims.items():
        if len(candidates) == 1 and all(e["id"][0] != match_id for e in groups[group]):
            groups[group].append(candidates[0])
        else:
            unsure.extend(candidates)

    persons = [{"group_id": group, "needs_review": False, "entries": found}
               for group, found in groups.items()]
    persons += [{"group_id": None, "needs_review": False, "entries": found}
                for found in automatic.values()]
    persons += [{"group_id": None, "needs_review": True, "entries": [entry]} for entry in unsure]
    for person in persons:
        person["entries"].sort(key=lambda e: e["order"])
        # Najczęstsza pisownia i dywizja; przy remisie pisownia z pierwszego
        # startu, a dywizja z ostatniego
        person["name"] = Counter(e["comp"]["name"] for e in person["entries"]).most_common(1)[0][0]
        person["division"] = Counter(
            e["division"] for e in reversed(person["entries"])
        ).most_common(1)[0][0]
    persons.sort(key=lambda p: p["entries"][0]["order"])
    return persons


def plan_identity(persons: list[dict], selected: set[tuple]) -> tuple[set, list]:
    """
    Plan zapisu decyzji „zaznaczone starty to jedna osoba i nikt poza nimi”.

    Zwraca (grupy_wchłaniane_w_całości, pozostałości), gdzie pozostałość to
    (dotychczasowa grupa lub None, starty niezaznaczone z rozdzielanej osoby).
    Pozostałości trzeba zapisać, inaczej identyczne nazwisko złączyłoby je
    z powrotem z zaznaczonymi.
    """
    absorbed, remainders = set(), []
    for person in persons:
        ids = [e["id"] for e in person["entries"]]
        rest = [i for i in ids if i not in selected]
        if len(rest) == len(ids):
            continue
        if rest:
            remainders.append((person["group_id"], rest))
        elif person["group_id"] is not None:
            absorbed.add(person["group_id"])
    return absorbed, remainders


def _merge_competitors(matches: list[dict], overrides: dict[tuple, int] | None = None) -> list[dict]:
    """Łączy wyniki tych samych zawodników z kolejnych zawodów."""
    persons = group_persons(matches, overrides)

    best_in_div: dict[tuple, float] = {}
    for person in persons:
        for entry in person["entries"]:
            if not entry["comp"]["is_disq"]:
                key = (entry["id"][0], entry["division"])
                best_in_div[key] = max(
                    best_in_div.get(key, 0.0), entry["comp"]["total_points_in_division"]
                )

    rows = []
    for person in persons:
        first = person["entries"][0]["comp"]
        row = {
            "comp_id": first.get("comp_id"),
            "name": person["name"],
            "division": person["division"],
            "category": "",
            "female": bool(first.get("female")),
            "categories": [],
            "match_results": [],
        }
        for entry in person["entries"]:
            comp = entry["comp"]
            category = comp.get("category", "")
            if category:
                row["category"] = category  # ostatnia znana
                if category not in row["categories"]:
                    row["categories"].append(category)

            multiplier = entry["match"].get("multiplier")
            if multiplier is None:
                multiplier = 1.0
            best = best_in_div.get((entry["id"][0], entry["division"]), 0.0)
            is_disq = bool(comp["is_disq"])
            points = 0.0 if is_disq else comp["total_points_in_division"]
            row["match_results"].append({
                "match_id": entry["id"][0],
                "category": category,
                "is_disq": is_disq,
                "points": points,
                "multiplier": multiplier,
                "pct_in_div": points / best * 100 if best > 0 else 0.0,
            })
        rows.append(row)
    return rows


def _sum_best(results: list[dict], top_matches_count: int) -> float:
    """Suma najlepszych wyników; 0 oznacza „wszystkie zawody”."""
    values = sorted((r["multiplied_pct"] for r in results if not r["is_disq"]), reverse=True)
    if top_matches_count > 0:
        values = values[:top_matches_count]
    return sum(values)


def _assign_places(rows: list[dict], field: str) -> None:
    """Miejsca dla listy posortowanej malejąco. Remis: to samo miejsce (1, 1, 3)."""
    previous, place = None, 0
    for position, row in enumerate(rows, 1):
        total = round(row["total_pct"], _TIE_DIGITS)
        if total != previous:
            previous, place = total, position
        row[field] = place


def build_standings(
    matches: list[dict],
    top_matches_count: int = 0,
    divisions: list[str] | None = None,
    category: str = "",
    overrides: dict[tuple, int] | None = None,
) -> list[dict]:
    """
    Klasyfikacja rankingu.

    DSQ dotyczy tylko zawodów, w których wystąpiło. Z klasyfikacji wypada tylko
    zawodnik bez ani jednego ważnego wyniku.

    Filtr kategorii przelicza procenty względem najlepszego w tej kategorii
    (w obrębie wybranych dywizji; bez filtra dywizji — ze wszystkich).
    """
    rows = _merge_competitors(matches, overrides)
    if divisions:
        rows = [r for r in rows if r["division"] in divisions]
    if category:
        rows = [r for r in rows if category in r["categories"]]
        for row in rows:
            row["match_results"] = [m for m in row["match_results"] if m["category"] == category]

        best: dict[int, float] = {}
        for row in rows:
            for result in row["match_results"]:
                if not result["is_disq"]:
                    best[result["match_id"]] = max(best.get(result["match_id"], 0.0), result["points"])
        for row in rows:
            for result in row["match_results"]:
                top = best.get(result["match_id"], 0.0)
                result["pct_in_div"] = result["points"] / top * 100 if top > 0 else 0.0

    rows = [r for r in rows if any(not m["is_disq"] for m in r["match_results"])]

    for row in rows:
        for result in row["match_results"]:
            result["multiplied_pct"] = result["pct_in_div"] * result["multiplier"]
        row["total_pct"] = _sum_best(row["match_results"], top_matches_count)

    rows.sort(key=lambda r: (-r["total_pct"], _name_key(r["name"])))
    _assign_places(rows, "rank")
    for division in {r["division"] for r in rows}:
        _assign_places([r for r in rows if r["division"] == division], "division_rank")
    return rows
