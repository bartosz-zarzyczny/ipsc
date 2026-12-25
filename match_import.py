"""
Przetworzenie pliku .cab z WinMSS w słownik zapisywany w bazie.
"""

from __future__ import annotations

import re

from ranking import max_hf_by_division
from winmss_results import load_data, build_results, rank_competitors, add_percent_of_best


def roman_to_int(roman):
    """Konwertuj cyfry rzymskie na arabskie"""
    roman_vals = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}
    total = 0
    prev_val = 0
    for char in reversed(roman.upper()):
        val = roman_vals.get(char, 0)
        if val < prev_val:
            total -= val
        else:
            total += val
        prev_val = val
    return total if total > 0 else None


def prepare_match(cab_path: str) -> dict:
    """Przetwarza plik .cab i zwraca słownik gotowy do serializacji JSON."""
    data = load_data(cab_path)
    match_info, stages, competitors = build_results(data)
    ranked = rank_competitors(competitors)
    ranked = add_percent_of_best(ranked)

    # Max HF per stage per division (potrzebne do % w torze w ramach dywizji)
    stage_div_max_hf = [max_hf_by_division(ranked, i) for i in range(len(stages))]

    # Wyodrębnij level z nazwy (szukaj różnych formatów)
    match_name = match_info.get("MatchName", "")
    level = None
    
    # Spróbuj znaleźć wzory w tej kolejności (od Most specific do least specific):
    
    # 1. LEVEL 1, LEVEL 2, itd. (słowo + cyfra arabska)
    m = re.search(r'\bLEVEL\s+(\d+)\b', match_name, re.IGNORECASE)
    if m:
        level = int(m.group(1))
    
    # 2. LEVEL I, LEVEL II, itd. (słowo + cyfra rzymska)
    if not level:
        m = re.search(r'\bLEVEL\s+([IVX]+)\b', match_name, re.IGNORECASE)
        if m:
            roman_level = roman_to_int(m.group(1))
            if roman_level:
                level = roman_level
    
    # 3. L1, L2, L3, itd. (litera L + cyfra, unikając LEVEL)
    if not level:
        m = re.search(r'\bL\s*(\d+)(?!\w)', match_name, re.IGNORECASE)
        if m and not match_name[m.start():m.start()+5].upper().startswith('LEVEL'):
            level = int(m.group(1))
    
    # 4. L I, L II, L III, itd. (litera + cyfra rzymska)
    if not level:
        m = re.search(r'\bL\s+([IVX]+)\b', match_name, re.IGNORECASE)
        if m and not match_name[m.start():m.start()+5].upper().startswith('LEVEL'):
            roman_level = roman_to_int(m.group(1))
            if roman_level:
                level = roman_level
    
    # 5. Jeśli nie znalazł w nazwie, użyj wartości z danych
    if not level:
        # MatchLevel w WinMSS liczony jest od zera (0 = L1)
        level = int(match_info.get("MatchLevel", 0)) + 1
    
    match_meta = {
        "name":  match_name if match_name else "(brak nazwy)",
        "date":  match_info.get("MatchDt", "")[:10],
        "level": level,
    }
    # Rodzaj broni rozróżnia w rankingu dywizje o tej samej nazwie (ranking.py)
    firearm_id = str(match_info.get("FirearmId", "")).strip()
    if firearm_id.isascii() and firearm_id.isdigit():
        match_meta["firearm_id"] = int(firearm_id[:9])

    return {
        "match": match_meta,
        "stages": [
            {
                "id":         s.get("StageId"),
                "name":       s.get("StageName", f"Stage {s.get('StageId')}"),
                "max_points": int(s.get("MaxPoints", 0)),
                "max_hf_by_div": stage_div_max_hf[i],
            }
            for i, s in enumerate(stages)
        ],
        "competitors": [
            {
                "rank":         c["rank"],
                "comp_id":      c["comp_id"],
                "firstname":    c["firstname"],
                "lastname":     c["lastname"],
                "name":         f"{c['lastname']} {c['firstname']}",
                "division":     c["division"],
                "div_id":       c["div_id"],
                "category":     c["category"],
                "female":       c["female"],
                "squad":        c["squad"],
                "is_disq":      c["is_disq"],
                "total_points": c["total_points"],
                "total_points_overall": c.get("total_points_overall", c["total_points"]),
                "total_points_in_division": c.get("total_points_in_division", c["total_points"]),
                "total_time":   round(c["total_time"], 2),
                "overall_hf":   round(c["overall_hf"], 4),
                "pct":          round(c.get("pct", 0.0), 2),
                "stage_scores": [
                    {
                        "pts":  sc["pts"],
                        "time": round(sc["time"], 2),
                        "hf":   round(sc["hf"], 4),
                        "A": sc["A"], "B": sc["B"],
                        "C": sc["C"], "D": sc["D"],
                        "M": sc["M"], "PE": sc["PE"],
                        "NS": sc.get("NS", 0),
                        "disq": sc["disq"],
                    } if sc else None
                    for sc in c["stage_scores"]
                ],
            }
            for c in ranked
        ],
    }
