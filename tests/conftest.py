"""
Shared pytest fixtures for the ipsc test suite.

Strategy: monkeypatch database.DB_PATH to a per-test temp file so each test
runs against a fresh, isolated SQLite database. The Flask app instance is
reused across tests (module-level import), but every get_db() call resolves
database.DB_PATH at call-time, so the patch is sufficient.
"""
import pytest
import database as db_module
from database import DEFAULT_DIVISIONS, init_db, init_standard_divisions_from_json


@pytest.fixture()
def app(tmp_path, monkeypatch):
    """
    Flask application configured for testing.

    - Uses a fresh SQLite file under pytest's tmp_path (isolated per test).
    - CSRF protection disabled so test clients can POST without tokens.
    - SECRET_KEY fixed for deterministic session behaviour.
    """
    test_db = str(tmp_path / "test.db")
    monkeypatch.setattr(db_module, "DB_PATH", test_db)

    # Initialise schema and seed reference data in the test DB.
    init_db()
    init_standard_divisions_from_json(DEFAULT_DIVISIONS)

    # Lista regionu domyślnie wyłączona — testy nie sięgają do sieci
    import region_list
    monkeypatch.setattr(region_list, "CONFIG_PATH", str(tmp_path / "lista.json"))
    region_list.save_config(region_list.DEFAULT_URL, False)

    from app import app as flask_app

    flask_app.config.update(
        {
            "TESTING": True,
            "WTF_CSRF_ENABLED": False,
            "SECRET_KEY": "test-secret-key",
            "RATELIMIT_ENABLED": False,
        }
    )

    yield flask_app


@pytest.fixture()
def client(app):
    """Unauthenticated test client."""
    return app.test_client()


@pytest.fixture()
def admin_client(app):
    """
    Test client with an active admin session.

    Creates a temporary admin user and logs in so that admin-only endpoints
    can be exercised without manual session manipulation.
    """
    from database import add_user, get_session_token

    uid = add_user("test_admin", "test_password_123")

    with app.test_client() as c:
        # Ustaw sesję bezpośrednio — omijamy endpoint /admin/login
        # żeby nie wyczerpać rate-limitu (10 request/min) w trakcie suite.
        with c.session_transaction() as sess:
            sess["admin"] = True
            sess["username"] = "test_admin"
            sess["user_id"] = uid
            sess["token"] = get_session_token(uid)
        yield c
