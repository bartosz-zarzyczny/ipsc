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
