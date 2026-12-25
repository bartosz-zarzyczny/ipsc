"""Testy poprawek z PLAN.md, część P2 (niezawodność)."""
import io
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import database as db
import winmss_results as wr
from cab_builder import build_cab, winmss_files

ROOT = Path(__file__).resolve().parent.parent

needs_extractor = pytest.mark.skipif(
    not (shutil.which("cabextract") or wr._find_expand()),
    reason="brak cabextract i expand.exe",
)


def _run_redirected(args, cwd):
    """Proces z przekierowanym wyjściem w stronie kodowej Windows."""
    env = {**os.environ, "PYTHONIOENCODING": "cp1252:strict"}
    env.pop("SECRET_KEY", None)
    env.pop("FLASK_ENV", None)
    return subprocess.run([sys.executable, *args], cwd=cwd, env=env, capture_output=True, timeout=120)


def _copy_sources(target: Path) -> None:
    for source in ROOT.glob("*.py"):
        shutil.copy(source, target / source.name)


def _upload(client, content: bytes, ranking_id):
    return client.post(
        "/admin/upload",
        data={"file": (io.BytesIO(content), "match.cab"), "ranking_id": str(ranking_id)},
        content_type="multipart/form-data",
    )


def _flashes(client) -> list[str]:
    with client.session_transaction() as sess:
        return [message for _, message in sess.pop("_flashes", [])]


# --- P2.12 -------------------------------------------------------------------

class TestStartOnWindows:
    def test_app_starts_with_redirected_cp1252_output(self, tmp_path):
        _copy_sources(tmp_path)
        result = _run_redirected(["-c", "import app"], tmp_path)

        assert result.returncode == 0, result.stderr.decode("cp1252", "replace")
        # Hasło pierwszego użytkownika musi być widoczne w logu
        assert b"startowe" in result.stderr

    @needs_extractor
    def test_cli_works_with_redirected_cp1252_output(self, tmp_path):
        _copy_sources(tmp_path)
        (tmp_path / "match.cab").write_bytes(build_cab(winmss_files()))
        result = _run_redirected(["winmss_results.py", "match.cab"], tmp_path)

        assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
        assert "Testowy" in result.stdout.decode("utf-8")

    @pytest.mark.skipif(sys.platform != "win32", reason="dotyczy Windows")
    def test_system_expand_is_used_even_if_path_has_another_one(self, tmp_path, monkeypatch):
        (tmp_path / "expand.exe").write_bytes(b"MZ")
        monkeypatch.setenv("PATH", str(tmp_path))

        found = wr._find_expand()
        assert found.lower().endswith(os.path.join("system32", "expand.exe"))

    def test_expand_is_not_used_outside_windows(self, monkeypatch):
        monkeypatch.setattr(wr.sys, "platform", "linux")
        assert wr._find_expand() is None


# --- P2.2 --------------------------------------------------------------------

def _write_cab(tmp_path: Path, content: bytes) -> str:
    path = tmp_path / "match.cab"
    path.write_bytes(content)
    return str(path)


class TestInvalidCab:
    def test_junk_file_is_rejected_before_any_tool_runs(self, tmp_path, monkeypatch):
        monkeypatch.setattr(wr.subprocess, "run", lambda *a, **k: pytest.fail("uruchomiono proces"))
        with pytest.raises(wr.CabError):
            wr.load_data(_write_cab(tmp_path, b"to nie jest archiwum" * 10))

    def test_truncated_header_is_rejected(self, tmp_path):
        with pytest.raises(wr.CabError):
            wr.check_cab(_write_cab(tmp_path, build_cab(winmss_files())[:50]))

    def test_declared_size_over_limit_is_rejected(self, tmp_path, monkeypatch):
        monkeypatch.setattr(wr, "MAX_UNPACKED_BYTES", 100)
        with pytest.raises(wr.CabError, match="zbyt duża"):
            wr.check_cab(_write_cab(tmp_path, build_cab(winmss_files())))

    def test_too_many_files_are_rejected(self, tmp_path, monkeypatch):
        monkeypatch.setattr(wr, "MAX_CAB_FILES", 2)
        with pytest.raises(wr.CabError, match="zbyt wiele"):
            wr.check_cab(_write_cab(tmp_path, build_cab(winmss_files())))

    def test_slow_extraction_is_reported(self, tmp_path, monkeypatch):
        def timeout(*args, **kwargs):
            assert kwargs["timeout"] == wr.EXTRACT_TIMEOUT_SECONDS
            raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

        monkeypatch.setattr(wr.subprocess, "run", timeout)
        monkeypatch.setattr(wr.shutil, "which", lambda name: "cabextract")
        with pytest.raises(wr.CabError, match="zbyt długo"):
            wr.load_data(_write_cab(tmp_path, build_cab(winmss_files())))

    @needs_extractor
    def test_valid_cab_is_loaded(self, tmp_path):
        data = wr.load_data(_write_cab(tmp_path, build_cab(winmss_files())))
        assert data["members"][0]["Lastname"] == "Testowy"
        assert len(data["scores"]) == 1

    @needs_extractor
    @pytest.mark.parametrize("name", wr.REQUIRED_FILES)
    def test_cab_without_required_file_is_rejected(self, tmp_path, name):
        files = winmss_files()
        del files[name]
        with pytest.raises(wr.CabError, match=name):
            wr.load_data(_write_cab(tmp_path, build_cab(files)))

    @needs_extractor
    def test_cab_with_no_competitors_is_rejected(self, tmp_path):
        files = winmss_files()
        files["ENROLLED.XML"] = b"<xml></xml>"
        with pytest.raises(wr.CabError, match="ENROLLED"):
            wr.load_data(_write_cab(tmp_path, build_cab(files)))

    def test_upload_of_junk_saves_nothing(self, admin_client):
        ranking_id = db.add_ranking("Liga")
        response = _upload(admin_client, b"junk", ranking_id)

        assert response.status_code == 302
        assert db.list_matches() == []
        assert any("Nie zaimportowano" in message for message in _flashes(admin_client))

    def test_analyze_of_junk_returns_400(self, admin_client):
        response = admin_client.post("/api/analyze", data={"file": (io.BytesIO(b"junk"), "x.cab")},
                                     content_type="multipart/form-data")

        assert response.status_code == 400
        assert response.get_json()["code"] == "invalid_cab"
        assert db.list_matches() == []


# --- P2.1, P2.4 --------------------------------------------------------------

def _sample_match():
    return {"match": {"name": "M", "date": "2026-01-01", "level": 2}, "stages": [], "competitors": []}


def _state():
    return [(m["level"], m["multiplier"], m["ranking_ids"]) for m in db.list_matches()]


class TestFailuresAreNotReportedAsSuccess:
    def test_upload_to_missing_ranking_saves_nothing(self, admin_client, monkeypatch):
        import app as app_module
        monkeypatch.setattr(app_module, "_prepare", lambda path: _sample_match())

        _upload(admin_client, b"MSCF", 999)

        assert db.list_matches() == []
        assert _flashes(admin_client) == ["Wybrany ranking nie istnieje. Zawody nie zostały zaimportowane."]

    def test_upload_with_failing_assignment_is_rolled_back(self, admin_client, monkeypatch):
        import app as app_module
        monkeypatch.setattr(app_module, "_prepare", lambda path: _sample_match())
        ranking_id = db.add_ranking("Liga")

        def fail(*args):
            raise RuntimeError("błąd zapisu")

        monkeypatch.setattr(db, "_assign", fail)
        _upload(admin_client, b"MSCF", ranking_id)

        assert db.list_matches() == []
        assert "Nie udało się" in _flashes(admin_client)[0]

    @pytest.mark.parametrize("url", ["/admin/matches/update", "/admin/matches/assign-rankings"])
    @pytest.mark.parametrize("changes", [
        {"ranking_ids": "999"},
        {"ranking_ids": "abc"},
        {"multiplier": "dużo"},
        {"multiplier": "nan"},
    ])
    def test_bad_update_changes_nothing(self, admin_client, url, changes):
        ranking_id = db.add_ranking("Liga")
        match_id = db.save_match(_sample_match(), ranking_id=ranking_id)
        before = _state()

        form = {"match_id": match_id, "level": "3", "multiplier": "2.0",
                "ranking_ids": str(ranking_id), **changes}
        admin_client.post(url, data=form)

        assert _state() == before
        assert _flashes(admin_client) != ["Zawody zaktualizowane"]

    def test_good_update_is_saved(self, admin_client):
        ranking_id = db.add_ranking("Liga")
        match_id = db.save_match(_sample_match())

        admin_client.post("/admin/matches/update", data={
            "match_id": match_id, "level": "3", "multiplier": "0", "ranking_ids": str(ranking_id)})

        assert _state() == [(3, 0.0, [ranking_id])]
        assert _flashes(admin_client) == ["Zawody zaktualizowane"]

    @pytest.mark.parametrize("url", ["/admin/matches/update", "/admin/delete/999"])
    def test_missing_match(self, admin_client, url):
        admin_client.post(url, data={"match_id": "999"})
        assert _flashes(admin_client) == ["Nie znaleziono zawodów"]

    @pytest.mark.parametrize("call", [
        lambda: db.update_match_level(999, 2),
        lambda: db.update_match_multiplier(999, 2.0),
        lambda: db.update_match_rankings(999, []),
        lambda: db.add_match_to_ranking(999, 999),
    ])
    def test_database_functions_report_missing_match(self, app, call):
        assert call() is False


class TestUserCreationErrors:
    def _create(self, client, username, password="dlugie-haslo"):
        client.post("/admin/users", data={"username": username, "password": password})
        return _flashes(client)

    def test_success_and_taken_login(self, admin_client):
        assert self._create(admin_client, "nowy") == ["Użytkownik dodany"]
        assert self._create(admin_client, "nowy") == ["Użytkownik o takim loginie już istnieje"]

    def test_empty_login(self, admin_client):
        assert self._create(admin_client, "  ") == ["Podaj login i hasło"]

    def test_unexpected_error_is_shown_without_details(self, admin_client, monkeypatch):
        import app as app_module

        def fail(*args):
            raise RuntimeError("tajne szczegóły")

        monkeypatch.setattr(app_module, "add_user", fail)
        messages = self._create(admin_client, "nowy")

        assert messages == ["Nie udało się dodać użytkownika. Szczegóły w logu serwera."]

    def test_deleting_missing_user_reports_error(self, admin_client):
        admin_client.post("/admin/users/999")
        assert "Nie usunięto" in _flashes(admin_client)[0]


# --- P2.3 --------------------------------------------------------------------

_HUGE = 10**30

_BAD_JSON = [
    ("post", "/admin/api/standard-divisions", {"id": 50, "name": None}),
    ("post", "/admin/api/standard-divisions", {"id": 50, "name": 7}),
    ("post", "/admin/api/standard-divisions", {"id": 50, "name": "X", "description": ["a"]}),
    ("post", "/admin/api/standard-divisions", {"id": _HUGE, "name": "X"}),
    ("post", "/admin/api/standard-divisions", {"id": True, "name": "X"}),
    ("post", "/admin/api/standard-divisions", {"id": -1, "name": "X"}),
    ("post", "/admin/api/standard-divisions", {"id": 50, "name": "\ud800"}),
    ("put", "/admin/api/standard-divisions/2", {"name": None}),
    ("post", "/admin/api/divisions-mapping", {"match_id": 1, "source_division": 5}),
    ("post", "/admin/api/divisions-mapping", {"match_id": 1, "source_division": None}),
    ("post", "/admin/api/divisions-mapping", {"match_id": _HUGE, "source_division": "Open"}),
    ("post", "/admin/api/divisions-mapping", {"match_id": 1, "source_division": "Open", "mapped_division_id": 999}),
    ("post", "/admin/api/divisions-mapping", {"match_id": 1, "source_division": "Open", "mapped_division_id": 2.5}),
    ("post", "/admin/api/divisions-mapping", {"match_id": 1, "source_division": "Open", "mapped_division_color": 5}),
    ("post", "/admin/api/divisions-mapping/copy", {"source_match_id": _HUGE, "target_match_id": 1}),
    ("post", "/admin/api/competitors/1", {"comp_id": 1, "firstname": None, "lastname": "X"}),
    ("post", "/admin/api/competitors/1", {"comp_id": 1, "firstname": 3, "lastname": "X"}),
    ("post", "/admin/api/competitors/1", {"comp_id": [1], "firstname": "A", "lastname": "X"}),
    ("post", "/admin/api/competitors/1", {"comp_id": 1, "firstname": "A", "lastname": "X", "category": {}}),
]

_JSON_ENDPOINTS = [
    ("post", "/api/set-language"),
    ("post", "/admin/api/standard-divisions"),
    ("put", "/admin/api/standard-divisions/2"),
    ("post", "/admin/api/divisions-mapping"),
    ("post", "/admin/api/divisions-mapping/copy"),
    ("post", "/admin/api/competitors/1"),
]


def _assert_error(response, status):
    assert response.status_code == status, response.get_data(as_text=True)
    assert response.get_json()["error"]


class TestAdminApiValidation:
    @pytest.fixture(autouse=True)
    def match(self, app):
        db.save_match(_sample_match())

    @pytest.mark.parametrize("method,url,payload", _BAD_JSON)
    def test_wrong_types_give_400(self, admin_client, method, url, payload):
        _assert_error(getattr(admin_client, method)(url, json=payload), 400)

    @pytest.mark.parametrize("method,url", _JSON_ENDPOINTS)
    @pytest.mark.parametrize("body", ["[1, 2]", '"tekst"', "nie json", ""])
    def test_body_that_is_not_an_object_gives_400(self, admin_client, method, url, body):
        response = getattr(admin_client, method)(url, data=body, content_type="application/json")
        _assert_error(response, 400)

    @pytest.mark.parametrize("method,url,payload", [
        ("post", "/admin/api/divisions-mapping", {"match_id": 999, "source_division": "Open", "mapped_division_id": 2}),
        ("post", "/admin/api/divisions-mapping/copy", {"source_match_id": 1, "target_match_id": 999}),
        ("put", "/admin/api/standard-divisions/999", {"name": "Nowa"}),
        ("delete", "/admin/api/standard-divisions/999", None),
    ])
    def test_missing_resource_gives_404(self, admin_client, method, url, payload):
        _assert_error(getattr(admin_client, method)(url, json=payload), 404)

    def test_huge_id_in_url_gives_400(self, client):
        _assert_error(client.get(f"/api/matches/{_HUGE}"), 400)

    def test_null_description_is_accepted(self, admin_client):
        response = admin_client.post("/admin/api/standard-divisions",
                                     json={"id": "50", "name": "Nowa", "description": None})
        assert response.status_code == 200
