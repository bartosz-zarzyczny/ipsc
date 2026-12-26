"""
test_ranking.py — testy jednostkowe ranking.py i endpointu klasyfikacji.
"""
import json
import pathlib

import jsonschema
import pytest

import database as db
from cab_builder import build_cab, winmss_files
from ranking import build_standings, recompute_division_points

SCHEMA = json.loads(
    (pathlib.Path(__file__).parent.parent / "spec" / "schemas" / "standings.json").read_text(encoding="utf-8")
)

MATCH_SCHEMA = json.loads(
    (pathlib.Path(__file__).parent.parent / "spec" / "schemas" / "match.json").read_text(encoding="utf-8")
)


def _comp(name, points, division="Open", *, comp_id="1", is_disq=False, category="", female=False):
    return {"comp_id": comp_id, "name": name, "division": division, "category": category,
            "female": female, "is_disq": is_disq, "total_points_in_division": points}


def _match(match_id, *competitors, multiplier=1.0):
    return {"match": {"id": match_id, "multiplier": multiplier}, "competitors": list(competitors)}


def _summary(rows):
    return [(r["name"], r["rank"], round(r["total_pct"], 2)) for r in rows]


def test_percentages_are_relative_to_division_leader():
    rows = build_standings([_match(
        1,
        _comp("A", 200), _comp("B", 100, comp_id="2"),
        _comp("C", 50, "Standard", comp_id="3"),
    )])

    assert _summary(rows) == [("A", 1, 100.0), ("C", 1, 100.0), ("B", 3, 50.0)]
    assert [r["division_rank"] for r in rows] == [1, 1, 2]


def test_only_best_matches_count_and_multiplier_applies():
    matches = [
        _match(1, _comp("A", 100)),
        _match(2, _comp("A", 50), _comp("B", 100, comp_id="2")),
        _match(3, _comp("A", 100), multiplier=2.0),
    ]

    rows = build_standings(matches, top_matches_count=2)

    assert _summary(rows) == [("A", 1, 300.0), ("B", 2, 100.0)]


def test_dsq_result_is_skipped_but_kept_in_match_results():
    rows = build_standings([
        _match(1, _comp("A", 0, is_disq=True)),
        _match(2, _comp("A", 100)),
    ])

    assert _summary(rows) == [("A", 1, 100.0)]
    assert [r["is_disq"] for r in rows[0]["match_results"]] == [True, False]


def test_name_case_and_spacing_do_not_split_competitor():
    rows = build_standings([
        _match(1, _comp("Kowalski  Jan", 100)),
        _match(2, _comp("KOWALSKI Jan", 100)),
    ])

    assert [r["total_pct"] for r in rows] == [200.0]


def test_namesakes_within_one_match_stay_separate():
    match = _match(
        1,
        _comp("Nowak Jan", 100, comp_id="1", category="Senior"),
        _comp("Nowak Jan", 50, comp_id="2"),
    )
    second = _match(
        2,
        _comp("Nowak Jan", 100, comp_id="7"),
        _comp("Nowak Jan", 80, comp_id="3", category="Senior"),
    )

    rows = build_standings([match, second])

    assert len(rows) == 2
    by_category = {r["category"]: round(r["total_pct"]) for r in rows}
    assert by_category == {"Senior": 180, "": 150}


def test_category_filter_recomputes_percentages():
    matches = [_match(
        1,
        _comp("A", 200),
        _comp("B", 100, comp_id="2", category="Lady"),
        _comp("C", 50, comp_id="3", category="Lady"),
    )]

    rows = build_standings(matches, category="Lady")

    assert _summary(rows) == [("B", 1, 100.0), ("C", 2, 50.0)]


def test_division_filter_renumbers_places():
    matches = [_match(1, _comp("A", 100), _comp("B", 100, "Standard", comp_id="2"),
                      _comp("C", 50, "Standard", comp_id="3"))]

    rows = build_standings(matches, divisions=["Standard"])

    assert _summary(rows) == [("B", 1, 100.0), ("C", 2, 50.0)]


def test_recompute_without_merged_divisions_changes_nothing():
    data = {"stages": [{"max_points": 100, "max_hf_by_div": {"Open": 1.0}}], "competitors": []}

    recompute_division_points(data, set())

    assert data["stages"][0]["max_hf_by_div"] == {"Open": 1.0}


def test_standings_endpoint_matches_schema_and_applies_filters(client):
    competitor = {
        "rank": 1, "comp_id": "1", "firstname": "A", "lastname": "A", "name": "A A",
        "division": "Standard Manual", "div_id": "12", "category": "Senior", "female": False,
        "squad": "1", "is_disq": False, "total_points": 10.0, "total_points_overall": 10.0,
        "total_points_in_division": 10.0, "total_time": 1.0, "overall_hf": 10.0, "pct": 100.0,
        "stage_scores": [],
    }
    match_id = db.save_match({
        "match": {"name": "M", "date": "2026-01-01", "level": 2},
        "stages": [], "competitors": [competitor],
    })
    ranking_id = db.add_ranking("R", [match_id])
    url = f"/api/rankings/{ranking_id}/standings"

    res = client.get(url, query_string={"div": "Standard Manual", "category": "Senior"})

    jsonschema.validate(res.get_json(), SCHEMA)
    assert len(res.get_json()["standings"]) == 1
    assert client.get(url, query_string={"div": "Open"}).get_json() == {"standings": []}


def test_standings_endpoint_unknown_ranking_returns_404(client):
    res = client.get("/api/rankings/999/standings")

    assert res.status_code == 404
    assert res.get_json()["code"] == "not_found"


# --- P0.8: rodzaj broni -----------------------------------------------------

def _gun_match(match_id, firearm_id, *competitors):
    match = _match(match_id, *competitors)
    if firearm_id is not None:
        match["match"]["firearm_id"] = firearm_id
    return match


def _gun(name, div_id, division="Open", points=100, comp_id="1"):
    return {**_comp(name, points, division, comp_id=comp_id), "div_id": div_id}


def _divisions(rows):
    return sorted((r["name"], r["division"], len(r["match_results"])) for r in rows)


def test_same_division_name_of_different_firearms_is_not_merged():
    rows = build_standings([
        _gun_match(1, 3, _gun("A", "10")),
        _gun_match(2, 1, _gun("A", "1")),
    ])

    assert _divisions(rows) == [("A", "Open (broń 1)", 1), ("A", "Open (shotgun)", 1)]
    assert [r["division_rank"] for r in rows] == [1, 1]


def test_old_import_without_firearm_is_not_split_from_new_one():
    rows = build_standings([
        _gun_match(1, None, _gun("A", "10")),
        _gun_match(2, 3, _gun("A", "10")),
    ])

    assert _divisions(rows) == [("A", "Open", 2)]


def test_old_import_joins_firearm_with_the_same_div_id():
    rows = build_standings([
        _gun_match(1, None, _gun("A", "10")),
        _gun_match(2, 3, _gun("A", "10")),
        _gun_match(3, 1, _gun("B", "1")),
    ])

    assert _divisions(rows) == [("A", "Open (shotgun)", 2), ("B", "Open (broń 1)", 1)]


def test_revolver_and_rewolwer_are_one_division_when_both_present():
    rows = build_standings([
        _gun_match(1, 3, _gun("A", "9", "Revolver")),
        _gun_match(2, 3, _gun("A", "9", "Rewolwer")),
    ])

    assert _divisions(rows) == [("A", "Rewolwer", 2)]
    # Sama nazwa "Revolver" zostaje bez zmian — mapowania jej używają
    assert build_standings([_gun_match(1, 3, _gun("A", "9", "Revolver"))])[0]["division"] == "Revolver"


@pytest.mark.parametrize("attribute, expected", [(" FirearmId='3'", 3), ("", None)])
def test_import_stores_firearm_id(client, tmp_path, attribute, expected):
    from match_import import prepare_match

    files = winmss_files()
    files["THEMATCH.XML"] = files["THEMATCH.XML"].replace(
        b"MatchLevel='1'", b"MatchLevel='1'" + attribute.encode()
    )
    cab = tmp_path / "m.cab"
    cab.write_bytes(build_cab(files))

    match_id = db.save_match(prepare_match(str(cab)))

    stored = client.get(f"/api/matches/{match_id}").get_json()
    assert stored["match"].get("firearm_id") == expected
    jsonschema.Draft202012Validator(
        MATCH_SCHEMA["properties"]["match"]
    ).validate({k: v for k, v in stored["match"].items() if k != "id"})


def test_ranking_of_match_imported_before_division_points(client):
    """Stare zawody nie mają total_points_in_division — punkty liczone są z HF."""
    def shooter(comp_id, division, hf):
        return {"comp_id": comp_id, "name": f"Zawodnik {comp_id}", "division": division,
                "category": "", "is_disq": False, "total_points": 1.0,
                "stage_scores": [{"pts": 1.0, "time": 10.0, "hf": hf, "disq": False}]}

    match_id = db.save_match({
        "match": {"name": "Stare", "date": "2026-03-01", "level": 1},
        "stages": [{"id": "1", "name": "Tor 1", "max_points": 60}],
        "competitors": [shooter(1, "Open", 6.0), shooter(2, "Open", 3.0), shooter(3, "Standard", 2.0)],
    })
    ranking_id = db.add_ranking("Liga", [match_id])

    response = client.get(f"/api/rankings/{ranking_id}/standings")

    assert response.status_code == 200
    points = {r["comp_id"]: r["match_results"][0]["points"] for r in response.get_json()["standings"]}
    assert points == {1: 60.0, 2: 30.0, 3: 60.0}
    assert client.get(f"/api/matches/{match_id}").get_json()["stages"][0]["max_hf_by_div"] == {"Open": 6.0, "Standard": 2.0}

