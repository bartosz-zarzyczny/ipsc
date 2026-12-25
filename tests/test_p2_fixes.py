"""Testy poprawek z PLAN.md, część P2 (niezawodność)."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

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
