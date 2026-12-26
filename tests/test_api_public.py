"""
test_api_public.py — testy kontraktowe publicznych endpointów API

Weryfikuje że:
  - kształt odpowiedzi jest zgodny ze spec/schemas/match.json i ranking.json
  - kody HTTP są poprawne (200, 400, 404)
  - endpointy są dostępne bez autentykacji
"""
import pytest

from schema_validation import validate as _validate


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SAMPLE_MATCH = {
    "match": {"name": "Public Test Match", "date": "2026-02-10", "level": 2},
    "stages": [
        {"id": "1", "name": "Stage Alpha", "max_points": 60, "max_hf_by_div": {"Open": 7.5}},
    ],
    "competitors": [
        {
            "rank": 1, "comp_id": "201",
            "firstname": "Marek", "lastname": "Zieliński", "name": "Zieliński Marek",
            "division": "Open", "div_id": "1", "category": "", "female": False,
            "squad": "A", "is_disq": False,
            "total_points": 60.0, "total_points_overall": 60.0, "total_points_in_division": 60.0,
            "total_time": 8.0, "overall_hf": 7.5, "pct": 100.0,
            "stage_scores": [{"pts": 60.0, "time": 8.0, "hf": 7.5,
                               "A": 6, "B": 0, "C": 0, "D": 0, "M": 0, "PE": 0, "NS": 0, "disq": False}],
        },
    ],
}


@pytest.fixture()
def seeded_match_id(app):
    """Zapisuje SAMPLE_MATCH w DB i zwraca jego id."""
    from database import save_match
    with app.app_context():
        return save_match(SAMPLE_MATCH)


@pytest.fixture()
def seeded_ranking_id(app, seeded_match_id):
    """Tworzy ranking z jednym przypisanym meczem."""
    from database import add_ranking, add_match_to_ranking
    with app.app_context():
        rid = add_ranking("Public Ranking", top_matches_count=0)
        add_match_to_ranking(rid, seeded_match_id)
        return rid


# ---------------------------------------------------------------------------
# GET /api/matches
# ---------------------------------------------------------------------------

class TestListMatches:
    def test_returns_200(self, client):
        r = client.get("/api/matches")
        assert r.status_code == 200

    def test_returns_list(self, client):
        data = r = client.get("/api/matches")
        assert isinstance(client.get("/api/matches").get_json(), list)

    def test_saved_match_in_list(self, client, seeded_match_id):
        data = client.get("/api/matches").get_json()
        assert any(m["id"] == seeded_match_id for m in data)

    def test_empty_when_no_matches(self, client):
        assert client.get("/api/matches").get_json() == []

    def test_match_summary_has_required_fields(self, client, seeded_match_id):
        data = client.get("/api/matches").get_json()
        m = next(x for x in data if x["id"] == seeded_match_id)
        for field in ("id", "name", "date", "level", "multiplier", "created_at", "ranking_ids"):
            assert field in m, f"Brak pola '{field}'"


# ---------------------------------------------------------------------------
# GET /api/matches/<id>
# ---------------------------------------------------------------------------

class TestGetMatch:
    def test_returns_200_for_existing(self, client, seeded_match_id):
        r = client.get(f"/api/matches/{seeded_match_id}")
        assert r.status_code == 200

    def test_returns_404_for_nonexistent(self, client):
        r = client.get("/api/matches/99999")
        assert r.status_code == 404

    def test_404_body_conforms_to_error_schema(self, client):
        data = client.get("/api/matches/99999").get_json()
        _validate(data, "error.json")

    def test_response_conforms_to_match_schema(self, client, seeded_match_id):
        data = client.get(f"/api/matches/{seeded_match_id}").get_json()
        _validate(data, "match.json")

    def test_id_injected_in_response(self, client, seeded_match_id):
        data = client.get(f"/api/matches/{seeded_match_id}").get_json()
        assert data["match"]["id"] == seeded_match_id

    def test_stages_present(self, client, seeded_match_id):
        data = client.get(f"/api/matches/{seeded_match_id}").get_json()
        assert len(data["stages"]) == 1
        assert data["stages"][0]["name"] == "Stage Alpha"

    def test_competitors_present(self, client, seeded_match_id):
        data = client.get(f"/api/matches/{seeded_match_id}").get_json()
        assert len(data["competitors"]) == 1
        assert data["competitors"][0]["comp_id"] == "201"

    def test_stage_score_fields_present(self, client, seeded_match_id):
        data = client.get(f"/api/matches/{seeded_match_id}").get_json()
        sc = data["competitors"][0]["stage_scores"][0]
        for field in ("pts", "time", "hf", "A", "B", "C", "D", "M", "PE", "NS", "disq"):
            assert field in sc, f"Brak pola '{field}' w stage_score"


# ---------------------------------------------------------------------------
# GET /api/rankings
# ---------------------------------------------------------------------------

class TestListRankings:
    def test_returns_200(self, client):
        r = client.get("/api/rankings")
        assert r.status_code == 200

    def test_returns_list(self, client):
        assert isinstance(client.get("/api/rankings").get_json(), list)

    def test_saved_ranking_in_list(self, client, seeded_ranking_id):
        data = client.get("/api/rankings").get_json()
        assert any(r["id"] == seeded_ranking_id for r in data)

    def test_ranking_summary_has_required_fields(self, client, seeded_ranking_id):
        data = client.get("/api/rankings").get_json()
        r = next(x for x in data if x["id"] == seeded_ranking_id)
        for field in ("id", "name", "top_matches_count", "created_at", "updated_at", "match_count"):
            assert field in r, f"Brak pola '{field}'"


# ---------------------------------------------------------------------------
# GET /api/rankings/<id>
# ---------------------------------------------------------------------------

class TestGetRanking:
    def test_returns_200_for_existing(self, client, seeded_ranking_id):
        r = client.get(f"/api/rankings/{seeded_ranking_id}")
        assert r.status_code == 200

    def test_returns_404_for_nonexistent(self, client):
        r = client.get("/api/rankings/99999")
        assert r.status_code == 404

    def test_404_body_conforms_to_error_schema(self, client):
        data = client.get("/api/rankings/99999").get_json()
        _validate(data, "error.json")

    def test_response_conforms_to_ranking_schema(self, client, seeded_ranking_id):
        data = client.get(f"/api/rankings/{seeded_ranking_id}").get_json()
        _validate(data, "ranking.json")

    def test_matches_embedded(self, client, seeded_ranking_id, seeded_match_id):
        data = client.get(f"/api/rankings/{seeded_ranking_id}").get_json()
        assert len(data["matches"]) == 1
        assert data["matches"][0]["match"]["id"] == seeded_match_id

    def test_match_ids_list_correct(self, client, seeded_ranking_id, seeded_match_id):
        data = client.get(f"/api/rankings/{seeded_ranking_id}").get_json()
        assert seeded_match_id in data["match_ids"]


@pytest.mark.parametrize("url", [
    "/api/matches/{}", "/api/rankings/{}", "/api/rankings/{}/standings",
])
def test_id_out_of_range_returns_documented_400(client, url):
    """Liczba spoza zakresu SQLite: 400 (opisane w openapi.yaml), nie 500."""
    r = client.get(url.format(2 ** 63))

    assert r.status_code == 400
    _validate(r.get_json(), "error.json")


# ---------------------------------------------------------------------------
# Usunięte endpointy (PLAN.md P3.2)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("method,url", [
    ("get", "/api/translations"),
    ("post", "/api/set-language"),
    ("get", "/api/check-local"),
    ("post", "/api/analyze"),
    ("get", "/api/analyze-local"),
])
def test_removed_endpoints_return_404(admin_client, method, url):
    assert getattr(admin_client, method)(url).status_code == 404


@pytest.mark.parametrize("lang", ["pl", "en", "de", "fr", "cz"])
def test_translations_are_served_as_static_files(client, lang):
    response = client.get(f"/static/i18n/{lang}.json")

    assert response.status_code == 200
    assert isinstance(response.get_json(), dict)
    response.close()


# ---------------------------------------------------------------------------
# Kontrakt błędów (PLAN.md P3.1, ADR 004)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("method,url", [
    ("get", "/api/matches/999"),
    ("delete", "/api/matches/999"),
    ("get", "/api/rankings/999"),
    ("get", "/api/rankings/999/standings"),
    ("get", "/admin/api/competitors/999"),
    ("delete", "/admin/api/competitors/999/1"),
])
def test_missing_resource_error_has_code(admin_client, method, url):
    response = getattr(admin_client, method)(url)

    assert response.status_code == 404
    _validate(response.get_json(), "error.json")
    assert response.get_json()["code"] == "not_found"


def test_unauthenticated_ajax_error_has_code(client):
    response = client.delete("/api/matches/1", headers={"X-Requested-With": "XMLHttpRequest"})

    assert response.status_code == 401
    _validate(response.get_json(), "error.json")
    assert response.get_json()["code"] == "auth_required"
