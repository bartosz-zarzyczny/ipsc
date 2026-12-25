"""Testy zabezpieczeń (PLAN.md P1)."""
import hashlib
import re
from pathlib import Path

import pytest

import database as db

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"

BAD_COLORS = [
    'red;" onmouseover="alert(1)',
    "#fff",
    "#12345g",
    "url(http://example.com/x)",
    123,
]


def _messages(client):
    """Komunikaty czekające w sesji (flash)."""
    with client.session_transaction() as sess:
        return [message for _, message in sess.pop("_flashes", [])]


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


# --- P1.7 -------------------------------------------------------------------

def test_session_cookie_flags_and_lifetime(app, no_login_limit):
    db.add_user("ciastko", "haslo-testowe")
    r = app.test_client().post("/admin/login", data={"username": "ciastko", "password": "haslo-testowe"})

    cookie = r.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Expires=" in cookie
    assert "Secure" not in cookie  # domyślnie działa po zwykłym HTTP


def test_secure_cookie_is_opt_in():
    from app import _security_config

    assert _security_config({})["SESSION_COOKIE_SECURE"] is False
    assert _security_config({"SESSION_COOKIE_SECURE": "1"})["SESSION_COOKIE_SECURE"] is True


@pytest.mark.parametrize("environ", [
    {"FLASK_ENV": "production"},
    {"FLASK_ENV": "production", "SECRET_KEY": ""},
])
def test_production_requires_secret_key(environ):
    from app import _security_config

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        _security_config(environ)


def test_local_start_without_secret_key_gets_random_one():
    from app import _security_config

    assert len(_security_config({"SECRET_KEY": ""})["SECRET_KEY"]) == 64


# --- P1.8 -------------------------------------------------------------------

def _try_login(client, forwarded_for):
    return client.post("/admin/login", data={"username": "x", "password": "y"},
                       headers={"X-Forwarded-For": forwarded_for}).status_code


def test_login_page_views_are_not_limited(client, no_login_limit):
    assert {client.get("/admin/login").status_code for _ in range(15)} == {200}


def test_forwarded_header_is_ignored_without_proxy(client, no_login_limit):
    codes = [_try_login(client, f"10.0.0.{i}") for i in range(11)]

    assert codes[-1] == 429


def test_each_client_behind_proxy_has_own_limit(app, client, monkeypatch, no_login_limit):
    from app import _behind_proxy

    monkeypatch.setattr(app, "wsgi_app", _behind_proxy(app.wsgi_app, {"TRUSTED_PROXY_COUNT": "1"}))

    codes = [_try_login(client, "10.0.0.1") for _ in range(11)]

    assert codes[-1] == 429
    assert _try_login(client, "10.0.0.2") == 200


# --- P1.9 -------------------------------------------------------------------

@pytest.mark.parametrize("password", ["krotkie", " " * 10])
def test_weak_password_is_rejected_for_new_user(admin_client, password):
    admin_client.post("/admin/users", data={"username": "nowy", "password": password})

    assert "nowy" not in [u["username"] for u in db.list_users()]
    assert any("co najmniej 8" in m for m in _messages(admin_client))


def test_password_is_stored_exactly_as_typed(admin_client):
    admin_client.post("/admin/users", data={"username": "nowy", "password": " haslo ze spacja "})

    assert db.verify_user("nowy", " haslo ze spacja ") is not None


def test_weak_password_is_rejected_on_change(admin_client):
    admin_client.post("/admin/change-password", data={
        "current_password": "test_password_123",
        "new_password": "abc",
        "confirm_password": "abc",
    })

    assert db.verify_user("test_admin", "test_password_123") is not None


# --- P1.10 ------------------------------------------------------------------

def test_exception_text_is_not_shown(admin_client, monkeypatch):
    import io
    from routes import admin as admin_routes

    def boom(path):
        raise ValueError("/tajna/sciezka&success=ok")

    monkeypatch.setattr(admin_routes, "prepare_match", boom)
    r = admin_client.post("/admin/upload", data={
        "ranking_id": "1", "file": (io.BytesIO(b"x"), "a.cab"),
    })

    assert "tajna" not in r.headers["Location"]
    page = admin_client.get(r.headers["Location"]).get_data(as_text=True)
    assert "Nie udało się zaimportować pliku" in page
    assert "tajna" not in page


def test_message_cannot_be_injected_through_url(admin_client):
    page = admin_client.get("/admin?error=PODRZUCONY&success=PODRZUCONY").get_data(as_text=True)

    assert "PODRZUCONY" not in page


def test_message_is_shown_once_and_tab_is_kept(admin_client):
    r = admin_client.post("/admin/rankings", data={"name": "Liga"})

    assert r.headers["Location"].endswith("/admin?tab=rankings")
    assert "Ranking dodany" in admin_client.get(r.headers["Location"]).get_data(as_text=True)
    assert "Ranking dodany" not in admin_client.get("/admin").get_data(as_text=True)


# --- P1.6 -------------------------------------------------------------------

def test_names_are_not_placed_inside_scripts(admin_client):
    payload = "x');alert(1);//"
    db.add_ranking(payload, [])
    db.add_user(payload, "haslo-testowe")

    page = admin_client.get("/admin").get_data(as_text=True)

    questions = re.findall(r'data-confirm="([^"]*)"', page)
    assert any("alert(1)" in question for question in questions)
    assert not re.search(r"\son[a-z]+\s*=", page)


@pytest.mark.parametrize("template", ["wyniki.html", "index.html", "admin.html", "admin_login.html"])
def test_templates_have_no_inline_scripts(template):
    """CSP bez 'unsafe-inline' zablokowałaby je w przeglądarce (PLAN.md P3.6)."""
    html = (TEMPLATES / template).read_text(encoding="utf-8")

    assert not re.search(r"<script(?![^>]*\ssrc=)", html)
    assert not re.search(r"""\son[a-z]+\s*=\s*["']""", html)


def test_scripts_do_not_generate_inline_handlers():
    for script in (TEMPLATES.parent / "static" / "js").glob("*.js"):
        source = script.read_text(encoding="utf-8")
        assert not re.search(r"""<[^>]*\son[a-z]+\s*=""", source), script.name


def test_csp_blocks_inline_scripts(client):
    policy = client.get("/").headers["Content-Security-Policy"]
    script_src = next(p for p in policy.split("; ") if p.startswith("script-src"))

    assert "'unsafe-inline'" not in script_src and "'unsafe-eval'" not in script_src


# --- P1.12 ------------------------------------------------------------------

@pytest.mark.parametrize("template", ["wyniki.html", "index.html", "admin.html", "admin_login.html"])
def test_every_external_resource_has_integrity(template):
    html = (TEMPLATES / template).read_text(encoding="utf-8")
    tags = re.findall(r'<(?:script\s[^>]*src|link\s[^>]*href)="https?://[^>]*>', html)

    assert tags
    for tag in tags:
        assert re.search(r'integrity="sha(256|384|512)-[A-Za-z0-9+/=]+"', tag), tag
        assert 'crossorigin="anonymous"' in tag, tag


@pytest.mark.parametrize("path", ["/", "/klasyczny", "/admin/login", "/api/matches"])
def test_security_headers(client, path):
    headers = client.get(path).headers

    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"]
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["X-Content-Type-Options"] == "nosniff"


# --- P3.7 -------------------------------------------------------------------

def _set_legacy_hash(user_id, password):
    conn = db.get_db()
    conn.execute("UPDATE users SET password_hash = ? WHERE id = ?",
                 (hashlib.sha256(password.encode()).hexdigest(), user_id))
    conn.commit()
    conn.close()


def test_admin_sees_accounts_with_legacy_hash_until_they_log_in(admin_client, app, no_login_limit, caplog):
    old = db.add_user("stare_konto", "haslo-testowe")
    _set_legacy_hash(old, "haslo-testowe")
    assert db.list_legacy_hash_users() == ["stare_konto"]
    assert 'id="legacyHashWarning"' in admin_client.get("/admin").get_data(as_text=True)

    with caplog.at_level("INFO", logger="database"):
        assert _is_logged_in(_login(app, "stare_konto", "haslo-testowe"))

    assert f"id={old} przeniesione" in caplog.text
    assert "haslo-testowe" not in caplog.text
    assert db.list_legacy_hash_users() == []
    assert 'id="legacyHashWarning"' not in admin_client.get("/admin").get_data(as_text=True)
