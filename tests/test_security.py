"""Testy zabezpieczeń (PLAN.md P1)."""
import pytest

import database as db

BAD_COLORS = [
    'red;" onmouseover="alert(1)',
    "#fff",
    "#12345g",
    "url(http://example.com/x)",
    123,
]


def _match(competitors=None, name="M"):
    return {
        "match": {"name": name, "date": "2026-01-01", "level": 1},
        "stages": [],
        "competitors": competitors or [],
    }


# --- P1.1 / P1.2 ------------------------------------------------------------

@pytest.mark.parametrize("color", BAD_COLORS)
def test_invalid_division_color_is_rejected(admin_client, color):
    match_id = db.save_match(_match())
    r = admin_client.post("/admin/api/divisions-mapping", json={
        "match_id": match_id, "source_division": "Open",
        "mapped_division_color": color,
    })

    assert r.status_code == 400
    assert db.get_all_division_mappings(match_id) == {}


def test_valid_division_color_is_saved(admin_client):
    match_id = db.save_match(_match())
    r = admin_client.post("/admin/api/divisions-mapping", json={
        "match_id": match_id, "source_division": "Open",
        "mapped_division_color": "#A1b2C3",
    })

    assert r.status_code == 200
    assert db.get_all_division_mappings(match_id)["Open"]["color"] == "#A1b2C3"


def test_bad_color_stored_earlier_is_not_served(app, client):
    match_id = db.save_match(_match([{"comp_id": 1, "division": "Open"}]))
    conn = db.get_db()
    conn.execute(
        "INSERT INTO division_mappings (match_id, source_division, color) VALUES (?, ?, ?)",
        (match_id, "Open", 'red" onmouseover="alert(1)'),
    )
    conn.commit()
    conn.close()

    assert "onmouseover" not in client.get(f"/api/matches/{match_id}").get_data(as_text=True)


def test_non_numeric_division_id_does_not_reach_division_name():
    from winmss_results import build_results

    payload = '"><img src=x onerror=alert(1)>'
    data = {
        "match": [], "members": [], "stages": [], "scores": [],
        "enrolled": [{"MemberId": "1", "CompId": "1", "DivId": payload, "CatId": payload}],
    }

    competitor = build_results(data)[2][0]

    assert competitor["division"] == "Div?"
    assert competitor["category"] == "Cat?"
