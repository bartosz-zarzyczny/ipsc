"""
test_p0_fixes.py — regresje błędów poprawności wyników (PLAN.md, priorytet P0).

Testy przechodzą przez bazę i API, bez importowania modułu ranking
(testy jednostkowe rankingu są w test_ranking.py).
"""
import pytest

import database as db


def _score(hf, disq=False, pts=0.0):
    return {"pts": pts, "time": 10.0, "hf": hf, "A": 0, "B": 0, "C": 0, "D": 0,
            "M": 0, "PE": 0, "NS": 0, "disq": disq}


def _competitor(comp_id, name, division, hf, *, is_disq=False, points=None, category=""):
    lastname, _, firstname = name.partition(" ")
    points = hf * 10 if points is None else points
    return {
        "rank": 1, "comp_id": comp_id, "firstname": firstname, "lastname": lastname,
        "name": name, "division": division, "div_id": "1", "category": category,
        "female": False, "squad": "1", "is_disq": is_disq,
        "total_points": points, "total_points_overall": points,
        "total_points_in_division": points,
        "total_time": 10.0, "overall_hf": hf, "pct": 100.0,
        "stage_scores": [_score(hf, pts=points)],
    }


def _match(competitors, max_hf_by_div, level=2):
    return {
        "match": {"name": "M", "date": "2026-01-01", "level": level},
        "stages": [{"id": "1", "name": "S1", "max_points": 100,
                    "max_hf_by_div": max_hf_by_div}],
        "competitors": competitors,
    }


def _ranking_of(matches, top_matches_count=0):
    ids = [db.save_match(m) for m in matches]
    return db.add_ranking("R", ids, top_matches_count), ids


def _standings(client, ranking_id, query=""):
    res = client.get(f"/api/rankings/{ranking_id}/standings{query}")
    assert res.status_code == 200
    return res.get_json()["standings"]


# --- P0.1 ------------------------------------------------------------------

def test_dsq_in_first_match_does_not_remove_competitor_from_ranking(client):
    dsq = _match([_competitor("1", "Kowalski Jan", "Open", 5.0, is_disq=True)], {})
    ok = _match([_competitor("1", "Kowalski Jan", "Open", 5.0)], {"Open": 5.0})
    ranking_id, _ = _ranking_of([dsq, ok, ok])

    rows = _standings(client, ranking_id)

    assert [(r["name"], r["rank"], r["total_pct"]) for r in rows] == [("Kowalski Jan", 1, 200.0)]


def test_competitor_with_only_dsq_results_is_not_ranked(client):
    dsq = _match([_competitor("1", "Kowalski Jan", "Open", 5.0, is_disq=True)], {})
    ranking_id, _ = _ranking_of([dsq])

    assert _standings(client, ranking_id) == []


# --- P0.2 ------------------------------------------------------------------

def test_merged_divisions_share_one_leader(client):
    match_id = db.save_match(_match(
        [_competitor("1", "A A", "Standard", 10.0, points=100.0),
         _competitor("2", "B B", "Standard S2", 5.0, points=100.0)],
        {"Standard": 10.0, "Standard S2": 5.0},
    ))
    db.set_division_mapping(match_id, "Standard S2", 3)  # 3 = "Standard"

    data = client.get(f"/api/matches/{match_id}").get_json()

    assert [c["total_points_in_division"] for c in data["competitors"]] == [100.0, 50.0]
    assert [c["stage_scores"][0]["pts"] for c in data["competitors"]] == [100.0, 50.0]
    assert data["stages"][0]["max_hf_by_div"] == {"Standard": 10.0}
    # punkty ogólne nie zależą od mapowania
    assert [c["total_points"] for c in data["competitors"]] == [100.0, 100.0]


def test_renamed_division_keeps_points_and_stage_leader(client):
    match_id = db.save_match(_match(
        [_competitor("1", "A A", "STD", 10.0, points=100.0)], {"STD": 10.0},
    ))
    db.set_division_mapping(match_id, "STD", 3)

    data = client.get(f"/api/matches/{match_id}").get_json()

    assert data["stages"][0]["max_hf_by_div"] == {"Standard": 10.0}
    assert data["competitors"][0]["total_points_in_division"] == 100.0


# --- P0.3 ------------------------------------------------------------------

@pytest.mark.parametrize("endpoint", ["/admin/matches/update", "/admin/matches/assign-rankings"])
def test_multiplier_zero_is_saved_and_read_back(admin_client, endpoint):
    match_id = db.save_match(_match([_competitor("1", "A A", "Open", 5.0)], {"Open": 5.0}))
    ranking_id = db.add_ranking("R", [match_id])

    admin_client.post(endpoint, data={
        "match_id": match_id, "level": 2, "multiplier": "0", "ranking_ids": [ranking_id],
    })

    assert db.get_match_with_multiplier(match_id)["match"]["multiplier"] == 0.0
    assert _standings(admin_client, ranking_id)[0]["total_pct"] == 0.0


# --- P0.6 ------------------------------------------------------------------

def test_equal_totals_share_place(client):
    ranking_id, _ = _ranking_of([_match(
        [_competitor("1", "A A", "Open", 5.0),
         _competitor("2", "B B", "Open", 5.0),
         _competitor("3", "C C", "Open", 4.0)],
        {"Open": 5.0},
    )])

    assert [r["rank"] for r in _standings(client, ranking_id)] == [1, 1, 3]


# --- P0.7 ------------------------------------------------------------------

@pytest.mark.parametrize("name,match_level,expected", [
    ("Zawody", "1", 1),       # MatchLevel z pliku nic nie mówi: domyślnie L1
    ("Zawody", "2", 1),
    ("Zawody L3", "0", 3),    # poziom z nazwy ma pierwszeństwo
])
def test_level_without_name_hint_defaults_to_l1(app, monkeypatch, name, match_level, expected):
    import match_import

    data = {"match": [{"MatchName": name, "MatchLevel": match_level}],
            "members": [], "enrolled": [], "stages": [], "scores": []}
    monkeypatch.setattr(match_import, "load_data", lambda path: data)

    assert match_import.prepare_match("x.cab")["match"]["level"] == expected


def test_level_edited_in_admin_is_shown_in_results(admin_client):
    match_id = db.save_match(_match([], {}, level=1))

    admin_client.post("/admin/matches/update", data={"match_id": match_id, "level": 3})

    assert admin_client.get(f"/api/matches/{match_id}").get_json()["match"]["level"] == 3


def test_stage_leader_ignores_disqualified_competitor(app, monkeypatch):
    import match_import

    data = {
        "match": [{"MatchName": "M", "MatchLevel": "1"}],
        "members": [{"MemberId": "1", "Lastname": "A"}, {"MemberId": "2", "Lastname": "B"}],
        "enrolled": [{"MemberId": "1", "CompId": "1", "DivId": "1", "IsDisq": "True"},
                     {"MemberId": "2", "CompId": "2", "DivId": "1"}],
        "stages": [{"StageId": "1", "MaxPoints": "100"}],
        "scores": [{"MemberId": "1", "StageId": "1", "FinalScore": "100", "ShootTime": "10"},
                   {"MemberId": "2", "StageId": "1", "FinalScore": "50", "ShootTime": "10"}],
    }
    monkeypatch.setattr(match_import, "load_data", lambda path: data)

    assert match_import.prepare_match("x.cab")["stages"][0]["max_hf_by_div"] == {"Open": 5.0}


# --- apostrofy w nazwach (po P0.4 mogą pochodzić z pliku .cab) --------------

def test_match_name_is_not_placed_inside_inline_script(admin_client):
    data = _match([], {})
    data["match"]["name"] = "Men's Cup');alert(1);//"
    db.save_match(data)

    page = admin_client.get("/admin").get_data(as_text=True)

    # Nazwa jest tylko w atrybucie, z apostrofem zapisanym jako encja
    assert 'data-confirm="Usunąć zawody „Men&#39;s Cup&#39;);alert(1);//”?"' in page
    assert "onsubmit" not in page


# --- P0.10 -----------------------------------------------------------------

@pytest.mark.parametrize("sent, expected", [
    ({"category": ""}, ""),
    ({"category": "Lady"}, "Lady"),
    ({"category": None}, "Senior"),
    ({}, "Senior"),
])
def test_competitor_edit_can_clear_category(admin_client, sent, expected):
    match_id = db.save_match(_match(
        [_competitor("1", "Kowalski Jan", "Open", 5.0, category="Senior")], {"Open": 5.0}
    ))

    res = admin_client.post(f"/admin/api/competitors/{match_id}",
                            json={"comp_id": "1", "firstname": "Jan", "lastname": "Kowalski", **sent})

    assert res.status_code == 200
    assert db.get_match(match_id)["competitors"][0]["category"] == expected


@pytest.mark.parametrize("level", ["0", "6"])
def test_level_outside_1_5_is_rejected(admin_client, level):
    match_id = db.save_match(_match([], {}, level=2))

    admin_client.post("/admin/matches/update", data={"match_id": match_id, "level": level})

    assert db.get_match(match_id)["match"]["level"] == 2
    assert f'value="{level}">Level' not in admin_client.get("/admin").get_data(as_text=True)
