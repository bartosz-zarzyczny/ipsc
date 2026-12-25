"""
test_identities.py — ręczne łączenie i rozdzielanie zawodników w rankingu (PLAN.md P0.5).
"""
import pytest

import database as db


def _comp(comp_id, name, division="Open", points=100.0):
    lastname, _, firstname = name.partition(" ")
    return {"comp_id": comp_id, "firstname": firstname, "lastname": lastname, "name": name,
            "division": division, "div_id": "1", "category": "", "female": False,
            "is_disq": False, "total_points_in_division": points, "stage_scores": []}


def _save(*competitors):
    return db.save_match({"match": {"name": "M", "date": "2026-01-01", "level": 2},
                          "stages": [], "competitors": list(competitors)})


def _ranking(*matches):
    ids = [_save(*competitors) for competitors in matches]
    return db.add_ranking("R", ids), ids


def _url(ranking_id):
    return f"/admin/api/rankings/{ranking_id}/identities"


def _link(client, ranking_id, *entries):
    return client.post(_url(ranking_id), json={
        "entries": [{"match_id": m, "comp_id": c} for m, c in entries]
    })


def _rows(client, ranking_id):
    res = client.get(f"/api/rankings/{ranking_id}/standings")
    assert res.status_code == 200
    return sorted(
        (r["name"], r["division"], sorted(m["match_id"] for m in r["match_results"]))
        for r in res.get_json()["standings"]
    )


def test_linking_a_typo_gives_one_person_and_new_imports_join(admin_client):
    ranking_id, (first, second) = _ranking(
        [_comp(1, "Kowalski Jan")], [_comp(7, "Kowalsky Jan")]
    )
    assert len(_rows(admin_client, ranking_id)) == 2

    assert _link(admin_client, ranking_id, (first, 1), (second, 7)).status_code == 200

    assert _rows(admin_client, ranking_id) == [("Kowalski Jan", "Open", [first, second])]
    third = _save(_comp(3, "Kowalsky Jan"))
    db.update_match(third, [ranking_id])
    # Wiersz pokazuje najczęstszą pisownię
    assert _rows(admin_client, ranking_id) == [("Kowalsky Jan", "Open", [first, second, third])]


def test_linking_across_divisions_only_when_asked(admin_client):
    ranking_id, (first, second) = _ranking(
        [_comp(1, "Kowalski Jan", "Open")], [_comp(1, "Kowalski Jan", "Standard")]
    )
    assert len(_rows(admin_client, ranking_id)) == 2

    _link(admin_client, ranking_id, (first, 1), (second, 1))

    assert _rows(admin_client, ranking_id) == [("Kowalski Jan", "Standard", [first, second])]


def test_separating_a_namesake_and_undoing_it(admin_client):
    ranking_id, (first, second, third) = _ranking(
        [_comp(1, "Nowak Jan")], [_comp(2, "Nowak Jan")], [_comp(3, "Nowak Jan")]
    )

    group_id = _link(admin_client, ranking_id, (second, 2)).get_json()["group_id"]

    assert _rows(admin_client, ranking_id) == [
        ("Nowak Jan", "Open", [first, third]), ("Nowak Jan", "Open", [second])
    ]
    # Nowy start pasuje do dwóch osób — nie zgadujemy
    fourth = _save(_comp(4, "Nowak Jan"))
    db.update_match(fourth, [ranking_id])
    assert ("Nowak Jan", "Open", [fourth]) in _rows(admin_client, ranking_id)
    persons = admin_client.get(_url(ranking_id)).get_json()["persons"]
    assert [p["entries"][0]["match_id"] for p in persons if p["needs_review"]] == [fourth]

    assert admin_client.delete(f"{_url(ranking_id)}/{group_id}").status_code == 200
    assert _rows(admin_client, ranking_id) == [
        ("Nowak Jan", "Open", [first, second, third, fourth])
    ]
    assert admin_client.delete(f"{_url(ranking_id)}/{group_id}").status_code == 404


def test_splitting_a_linked_person(admin_client):
    ranking_id, (first, second, third) = _ranking(
        [_comp(1, "Nowak Jan")], [_comp(1, "Novak Jan")], [_comp(1, "Nowak Jan")]
    )
    _link(admin_client, ranking_id, (first, 1), (second, 1), (third, 1))

    _link(admin_client, ranking_id, (first, 1), (second, 1))

    assert _rows(admin_client, ranking_id) == [
        ("Nowak Jan", "Open", [first, second]), ("Nowak Jan", "Open", [third])
    ]


def test_identities_are_per_ranking_and_removed_with_match(admin_client):
    ranking_id, (first, second) = _ranking([_comp(1, "A A")], [_comp(1, "B B")])
    other = db.add_ranking("Inny", [first, second])

    _link(admin_client, ranking_id, (first, 1), (second, 1))

    assert len(_rows(admin_client, ranking_id)) == 1
    assert len(_rows(admin_client, other)) == 2
    db.delete_match(first)
    assert db.get_ranking_identities(ranking_id) == {(second, "1"): 1}


@pytest.mark.parametrize("entries", [
    None, [], "x", [1], [{"match_id": 1}], [{"match_id": "x", "comp_id": 1}],
    [{"match_id": 1, "comp_id": 99}],
    [{"match_id": 1, "comp_id": 1}, {"match_id": 1, "comp_id": 2}],
])
def test_invalid_identity_requests_change_nothing(admin_client, entries):
    ranking_id, _ = _ranking([_comp(1, "A A"), _comp(2, "B B")])

    res = admin_client.post(_url(ranking_id), json={"entries": entries})

    assert res.status_code == 400
    assert res.get_json()["code"] == "invalid_input"
    assert db.get_ranking_identities(ranking_id) == {}


def test_identities_require_login_csrf_and_existing_ranking(app, client, admin_client):
    ranking_id, (first,) = _ranking([_comp(1, "A A")])
    anonymous = app.test_client()
    assert anonymous.post(_url(ranking_id), json={}).status_code == 401
    assert anonymous.get(_url(ranking_id)).status_code in (302, 401)
    assert anonymous.delete(f"{_url(ranking_id)}/1", json={}).status_code == 401

    assert _link(admin_client, 999, (first, 1)).status_code == 404
    assert admin_client.get(_url(999)).status_code == 404

    app.config["WTF_CSRF_ENABLED"] = True
    try:
        assert _link(admin_client, ranking_id, (first, 1)).status_code == 400
        assert db.get_ranking_identities(ranking_id) == {}
    finally:
        app.config["WTF_CSRF_ENABLED"] = False
