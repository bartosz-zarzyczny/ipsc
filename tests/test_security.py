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


# --- P1.3 -------------------------------------------------------------------

@pytest.fixture()
def no_login_limit():
    from app import limiter
    limiter.reset()


def _login(app, username, password):
    client = app.test_client()
    r = client.post("/admin/login", data={"username": username, "password": password})
    assert r.status_code == 302
    return client


def _is_logged_in(client):
    return client.get("/admin/users").status_code == 200


def test_deleted_user_loses_access(app, no_login_limit):
    db.add_user("pierwszy", "haslo-pierwszego")
    second = db.add_user("drugi", "haslo-drugiego")
    client = _login(app, "drugi", "haslo-drugiego")
    assert _is_logged_in(client)

    db.delete_user(second)

    assert not _is_logged_in(client)
    assert client.get("/admin").status_code == 302
    r = client.get("/admin/users", headers={"X-Requested-With": "XMLHttpRequest"})
    assert r.status_code == 401


def test_password_change_ends_other_sessions(app, no_login_limit):
    db.add_user("zmieniajacy", "stare-haslo-1")
    mine = _login(app, "zmieniajacy", "stare-haslo-1")
    other = _login(app, "zmieniajacy", "stare-haslo-1")

    mine.post("/admin/change-password", data={
        "current_password": "stare-haslo-1",
        "new_password": "nowe-haslo-2",
        "confirm_password": "nowe-haslo-2",
    })

    assert _is_logged_in(mine)
    assert not _is_logged_in(other)


def test_session_without_token_is_rejected(app, client):
    user_id = db.add_user("bez_tokenu", "haslo-testowe")
    with client.session_transaction() as sess:
        sess.update(admin=True, username="bez_tokenu", user_id=user_id)

    assert not _is_logged_in(client)
