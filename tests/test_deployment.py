"""Testy konfiguracji wdrożenia (PLAN.md P2.8-P2.11) i startu kilku procesów."""
import json
import re
import subprocess
import sys
import threading
from pathlib import Path

import pytest
import yaml
from werkzeug.serving import make_server

import database as db

ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")


def _compose(name: str = "docker-compose.yml") -> dict:
    return yaml.safe_load((ROOT / name).read_text(encoding="utf-8"))["services"]["ipsc"]


def test_dockerfile_copies_every_application_module():
    copied = " ".join(re.findall(r"^COPY (.+) \S+$", DOCKERFILE, re.MULTILINE)).split()
    modules = [p.name for p in ROOT.glob("*.py")]
    modules += [f"{p.parent.name}/" for p in ROOT.glob("*/__init__.py") if p.parent.name != "tests"]

    missing = [m for m in modules if m not in copied and m.rstrip("/") not in copied]
    assert not missing, f"Dockerfile nie kopiuje: {missing}"


def test_container_runs_gunicorn_as_unprivileged_user():
    assert 'CMD ["gunicorn"' in DOCKERFILE
    assert "setpriv --reuid=ipsc" in DOCKERFILE
    assert "FLASK_ENV=production" in DOCKERFILE


def test_compose_does_not_mount_the_cab_file():
    assert not any("WinMSS" in str(v) for v in _compose()["volumes"])
    override = _compose("docker-compose.override.example.yml")["volumes"][0]
    assert override["bind"]["create_host_path"] is False


def test_healthcheck_command_succeeds_against_running_app(app):
    """Polecenie z docker-compose.yml, z podmienionym portem."""
    kind, executable, flag, code = _compose()["healthcheck"]["test"]
    assert (kind, executable, flag) == ("CMD", "python", "-c")

    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    command = [sys.executable, "-c", code.replace(":5000/", f":{server.server_port}/")]
    try:
        assert subprocess.run(command, timeout=60).returncode == 0
    finally:
        server.shutdown()
        thread.join()
        server.server_close()

    assert subprocess.run(command, capture_output=True, timeout=60).returncode != 0


@pytest.mark.parametrize("hardlinks", [True, False])
def test_new_config_is_created_once(tmp_path, monkeypatch, hardlinks):
    path = tmp_path / "config.json"
    monkeypatch.setattr(db, "CONFIG_PATH", str(path))
    if not hardlinks:
        def no_link(*args):
            raise OSError("brak obsługi dowiązań")

        monkeypatch.setattr(db.os, "link", no_link)

    first = db._load_or_create_config()

    assert db._load_or_create_config() == first
    assert [p.name for p in tmp_path.iterdir()] == ["config.json"]


def test_config_created_meanwhile_by_another_process_wins(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    monkeypatch.setattr(db, "CONFIG_PATH", str(path))
    real_uuid4 = db.uuid.uuid4

    def other_process_is_faster():
        path.write_text(json.dumps({"instance_id": "pierwszy"}), encoding="utf-8")
        return real_uuid4()

    monkeypatch.setattr(db.uuid, "uuid4", other_process_is_faster)

    assert db._load_or_create_config()["instance_id"] == "pierwszy"
    assert [p.name for p in tmp_path.iterdir()] == ["config.json"]
