"""
Przypisanie dywizji przy imporcie: szablony (DivId → dywizja) i wyniki wklejone
jako tekst (Ctrl+A, Ctrl+C ze strony z pełnymi wynikami).

Plik .cab przechowuje tylko numer dywizji (DivId), a ten sam numer oznacza co
innego w zależności od rodzaju broni i organizatora. Pierwszeństwo ma dywizja
z wklejonych wyników, potem wybór z podglądu, potem szablon, a na końcu nazwa
nadana przez parser.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

from ranking import recompute_division_points

FIREARM_LABELS = {1: "pistolet / PCC / mini rifle", 3: "strzelba"}
# Dwa starty tej samej osoby rozróżnia łączny czas (w sekundach)
TIME_TOLERANCE = 0.015
MAX_DIVISION_LENGTH = 50

_ROW_RE = re.compile(r"^(?:\d+|DQ|DNF)\s*[-–]\s*(.+)$")
_EDIT_COUNT_RE = re.compile(r"\s+\d+$")
_MINI_RIFLE_RE = re.compile(r"^mini[ -]?rifle(?: (?:standard|open))?$")


def firearm_label(firearm_id) -> str:
    if firearm_id is None:
        return "nieznany rodzaj broni"
    return FIREARM_LABELS.get(firearm_id, f"rodzaj broni {firearm_id}")


def source_key(name: str) -> str:
    """Nazwa dywizji bez różnic w wielkości liter i odstępach."""
    return " ".join(str(name).split()).casefold()


def name_key(name: str) -> str:
    """Imię i nazwisko niezależne od kolejności, wielkości liter i znaków diakrytycznych."""
    text = unicodedata.normalize("NFC", str(name)).casefold().replace("ł", "l")
    text = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return " ".join(sorted(re.findall(r"[^\W\d_]+", text)))


def _number(text: str) -> float | None:
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


def parse_results(text: str) -> list[dict]:
    """
    Wiersze {name, division, time} z wklejonej strony wyników. Liczą się tylko
    wiersze pod nagłówkiem z kolumnami „Name” i „Div…”; reszta to menu strony.
    """
    rows: list[dict] = []
    header: list[str] | None = None
    for line in str(text or "").lstrip("\ufeff").splitlines():
        cells = [cell.strip() for cell in line.split("\t")]
        if len(cells) < 5:
            continue
        if "Name" in cells and any(cell.startswith("Div") for cell in cells):
            header = cells
            continue
        if header is None:
            continue
        match = _ROW_RE.match(cells[0])
        if not match:
            continue
        row = dict(zip(header, cells))
        division = next((value for key, value in row.items() if key.startswith("Div")), "")
        if not division:
            continue
        rows.append({
            "name": _EDIT_COUNT_RE.sub("", match.group(1)).strip(),
            "division": " ".join(division.split())[:MAX_DIVISION_LENGTH],
            "time": _number(row.get("Time", "")),
        })
    return rows


def _same_time(competitor: dict, row: dict) -> bool:
    time = competitor.get("total_time") or 0
    return row["time"] is not None and time > 0 and abs(time - row["time"]) < TIME_TOLERANCE


def match_results(competitors: list[dict], rows: list[dict]) -> tuple[dict[int, int], list[int]]:
    """
    Łączy zawodników z wierszami wyników: po imieniu i nazwisku, a imienników
    i różnice w pisowni rozstrzyga czas. Zwraca (indeks zawodnika → indeks
    wiersza, indeksy niewykorzystanych wierszy).
    """
    matched: dict[int, int] = {}
    free = set(range(len(rows)))

    by_name: dict[str, list[int]] = {}
    for r, row in enumerate(rows):
        by_name.setdefault(name_key(row["name"]), []).append(r)
    names = Counter(name_key(c.get("name", "")) for c in competitors)

    for i, competitor in enumerate(competitors):
        key = name_key(competitor.get("name", ""))
        candidates = [r for r in by_name.get(key, []) if r in free]
        if len(candidates) != 1 or names[key] > 1:
            candidates = [r for r in candidates if _same_time(competitor, rows[r])]
        if len(candidates) == 1:
            matched[i] = candidates[0]
            free.discard(candidates[0])

    for i, competitor in enumerate(competitors):
        if i in matched:
            continue
        candidates = [r for r in free if _same_time(competitor, rows[r])]
        if len(candidates) == 1:
            matched[i] = candidates[0]
            free.discard(candidates[0])

    return matched, sorted(free)


def resolve_names(sources: set[str], aliases: dict[str, str], standard: list[str]) -> dict[str, str]:
    """
    Nazwa dywizji z wyników → nazwa dywizji w aplikacji.

    Kolejność: zapamiętany wybór (alias), połączenie wariantów Mini Rifle (tylko
    gdy w meczu występuje jeden z nich), dywizja standardowa o tej nazwie.
    """
    canonical = {source_key(name): name for name in standard}
    mini_variants = {source_key(s) for s in sources if _MINI_RIFLE_RE.match(source_key(s))}
    resolved = {}
    for source in sources:
        key = source_key(source)
        if key in aliases:
            resolved[source] = aliases[key]
        elif key in mini_variants and len(mini_variants) == 1:
            resolved[source] = canonical.get("mini rifle", "Mini Rifle")
        else:
            resolved[source] = canonical.get(key, source)
    return resolved


def _div_order(div_id: str):
    return (0, int(div_id), "") if div_id.isdigit() else (1, 0, div_id)


def build_plan(data: dict, template: dict | None, results_text: str, choices: dict,
               aliases: dict[str, str], standard: list[str]) -> dict:
    """
    Ustala dywizję każdego zawodnika i opisuje to do podglądu. Niczego nie zmienia.

    `choices` to wybory z podglądu: {"names": {nazwa z wyników: dywizja},
    "div_ids": {DivId: dywizja}}.
    """
    competitors = data.get("competitors", [])
    firearm_id = data.get("match", {}).get("firearm_id")
    entries = {e["div_id"]: e for e in (template or {}).get("divisions", [])}
    name_choices = choices.get("names", {})
    div_choices = choices.get("div_ids", {})
    warnings: list[str] = []

    has_text = bool(str(results_text or "").strip())
    rows = parse_results(results_text) if has_text else []
    matched, unused = match_results(competitors, rows) if rows else ({}, [])
    if has_text and not rows:
        warnings.append("We wklejonym tekście nie znaleziono tabeli wyników "
                        "(potrzebny nagłówek z kolumnami „Name” i „Div”).")
    elif rows and len(matched) * 2 < len(competitors):
        warnings.append(f"Dopasowano tylko {len(matched)} z {len(competitors)} zawodników — "
                        "czy to wyniki tych samych zawodów?")

    defaults = resolve_names({row["division"] for row in rows}, aliases, standard)
    names = {source: name_choices.get(source) or default for source, default in defaults.items()}

    # DivId → rozkład dywizji według dopasowanych wyników
    from_results: dict[str, Counter] = {}
    for i, r in matched.items():
        div_id = str(competitors[i].get("div_id"))
        from_results.setdefault(div_id, Counter())[names[rows[r]["division"]]] += 1

    assignment: list[str] = []
    for i, competitor in enumerate(competitors):
        div_id = str(competitor.get("div_id"))
        known = from_results.get(div_id, {})
        if i in matched:
            division = names[rows[matched[i]]["division"]]
        elif div_choices.get(div_id):
            division = div_choices[div_id]
        elif len(known) == 1:
            division = next(iter(known))
        elif div_id in entries:
            division = entries[div_id]["division"]
        else:
            division = competitor.get("division")
        assignment.append(division)

    divisions = []
    for div_id in sorted({str(c.get("div_id")) for c in competitors}, key=_div_order):
        members = [i for i, c in enumerate(competitors) if str(c.get("div_id")) == div_id]
        unmatched = [i for i in members if i not in matched]
        assigned = Counter(assignment[i] for i in members)
        ambiguous = len(assigned) > 1
        source = "results"
        if unmatched:
            if div_choices.get(div_id):
                source = "choice"
            elif div_id in from_results:
                source = "results"
            elif div_id in entries:
                source = "template"
                ambiguous = ambiguous or entries[div_id]["ambiguous"]
            else:
                source = "parser"
        divisions.append({
            "div_id": div_id,
            "current": competitors[members[0]].get("division"),
            "count": len(members),
            "assigned": dict(assigned),
            "selected": assignment[unmatched[0]] if unmatched else assigned.most_common(1)[0][0],
            "choosable": bool(unmatched),
            "ambiguous": ambiguous,
            "source": source,
        })

    if template:
        expected = template.get("firearm_id")
        if expected is not None and firearm_id is not None and expected != firearm_id and not rows:
            warnings.append(f"Plik to {firearm_label(firearm_id)}, a wybrany szablon "
                            f"„{template['name']}” to {firearm_label(expected)}. Wybierz inny "
                            "szablon albo wklej wyniki.")
    missing = [e for e in divisions if e["source"] == "parser" and (template or firearm_id != 3)]
    if missing:
        listed = ", ".join(f"{e['div_id']} → „{e['current']}” ({e['count']} zaw.)" for e in missing)
        reason = "Brak w szablonie" if template else "Nie wybrano szablonu"
        warnings.append(f"{reason}, zostaną nazwy domyślne dla DivId: {listed}.")
    for entry in divisions:
        if entry["source"] == "template" and entry["ambiguous"]:
            warnings.append(f"DivId {entry['div_id']} bywa różnymi dywizjami — przyjęto "
                            f"„{entry['selected']}”. Wklej wyniki albo wybierz ręcznie.")

    unmatched_names = [c.get("name", "") for i, c in enumerate(competitors) if i not in matched]
    if rows and unmatched_names:
        warnings.append(f"Nie znaleziono w wynikach {len(unmatched_names)} zawodników.")

    return {
        "firearm_id": firearm_id,
        "firearm": firearm_label(firearm_id),
        "divisions": divisions,
        "names": [
            {"source": source, "division": names[source], "default": defaults[source],
             "count": sum(1 for r in matched.values() if rows[r]["division"] == source)}
            for source in sorted(names)
        ],
        "results": None if not has_text else {
            "rows": len(rows),
            "matched": len(matched),
            "total": len(competitors),
            "unmatched_competitors": unmatched_names if rows else [],
            "unknown_rows": [rows[r]["name"] for r in unused],
        },
        "warnings": warnings,
        "assignment": assignment,
    }


def apply_assignment(data: dict, assignment: list[str]) -> int:
    """
    Wpisuje dywizje (w miejscu) i przelicza punkty tam, gdzie zmienił się skład
    dywizji. Nazwa z parsera zostaje w `parser_division`. Zwraca liczbę zmian.
    """
    competitors = data.get("competitors", [])
    before: dict[str, set[int]] = {}
    after: dict[str, set[int]] = {}
    previous = [c.get("division") for c in competitors]
    changes = 0

    for i, (competitor, division) in enumerate(zip(competitors, assignment)):
        competitor.setdefault("parser_division", competitor.get("division"))
        before.setdefault(previous[i], set()).add(i)
        after.setdefault(division, set()).add(i)
        changes += division != previous[i]
        competitor["division"] = division

    if not changes:
        return 0

    renamed: dict[str, str] = {}
    recompute = set()
    for target, members in after.items():
        origin = previous[next(iter(members))]
        if before[origin] == members:
            renamed[origin] = target  # sama zmiana nazwy (albo nic)
        else:
            recompute.add(target)

    for stage in data.get("stages", []):
        best = stage.get("max_hf_by_div") or {}
        stage["max_hf_by_div"] = {renamed[div]: hf for div, hf in best.items() if div in renamed}
    recompute_division_points(data, recompute)
    return changes


def template_entries(plan: dict) -> list[dict]:
    """Wpisy szablonu z podglądu; DivId o kilku dywizjach dostaje znacznik niejednoznaczności."""
    entries = []
    for entry in plan["divisions"]:
        if not entry["div_id"].isdigit():
            continue
        entries.append({
            "div_id": entry["div_id"],
            "division": Counter(entry["assigned"]).most_common(1)[0][0],
            "ambiguous": entry["ambiguous"],
        })
    return entries


def new_aliases(plan: dict) -> dict[str, str]:
    """Wybory z podglądu różne od domyślnych — do zapamiętania na przyszłość."""
    return {
        source_key(n["source"]): n["division"]
        for n in plan["names"] if n["division"] != n["default"]
    }
