#!/usr/bin/env python3
"""
WinMSS Web UI – przeglądarkowy interfejs do wyników zawodów strzeleckich.

Uruchom:  python3 app.py
Otwórz:   http://localhost:5000
"""

from __future__ import annotations
import json
import logging
import math
import os
import secrets
import sqlite3
import tempfile
import threading
import webbrowser
from datetime import timedelta
from functools import wraps
from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.middleware.proxy_fix import ProxyFix

from winmss_results import (
    load_data, build_results, rank_competitors, add_percent_of_best, CabError
)
from ranking import build_standings, group_persons, max_hf_by_division, plan_identity
from database import (
    init_db,
    save_match,
    update_match,
    MatchNotFoundError,
    RankingNotFoundError,
    list_matches,
    get_match,
    get_match_with_multiplier,
    delete_match,
    add_user,
    verify_user,
    list_users,
    delete_user,
    change_password,
    list_rankings,
    get_ranking,
    add_ranking,
    update_ranking,
    delete_ranking,
    update_competitor_name,
    delete_competitor_from_match,
    get_division_mapping,
    set_division_mapping,
    get_all_division_mappings,
    copy_division_mappings,
    get_imported_divisions,
    get_standard_divisions,
    get_standard_division,
    add_standard_division,
    update_standard_division,
    delete_standard_division,
    init_standard_divisions_from_json,
    apply_division_mappings,
    is_valid_color,
    get_session_token,
    get_ranking_identities,
    save_ranking_identity,
    delete_ranking_identity,
)

# Komunikaty startowe (w tym hasło pierwszego użytkownika) idą przez logging na stderr
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def _security_config(environ) -> dict:
    """Ustawienia klucza i ciasteczka sesji ze zmiennych środowiskowych."""
    secret_key = environ.get("SECRET_KEY")
    if not secret_key:
        if environ.get("FLASK_ENV") == "production":
            raise RuntimeError("Ustaw zmienną SECRET_KEY (wymagana przy FLASK_ENV=production)")
        # Lokalnie: losowy klucz, sesje wygasają po restarcie
        secret_key = secrets.token_hex(32)
    return {
        "SECRET_KEY": secret_key,
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        # Włączać tylko za HTTPS — po zwykłym HTTP przeglądarka nie odeśle ciasteczka
        "SESSION_COOKIE_SECURE": environ.get("SESSION_COOKIE_SECURE", "").lower() in ("1", "true", "yes"),
        "PERMANENT_SESSION_LIFETIME": timedelta(hours=int(environ.get("SESSION_LIFETIME_HOURS") or 12)),
    }


def _behind_proxy(wsgi_app, environ):
    """
    Za reverse proxy (TRUSTED_PROXY_COUNT > 0) adres klienta i protokół pochodzą
    z nagłówków X-Forwarded-*. Bez proxy nagłówki są ignorowane, bo klient może
    je dowolnie podrobić.
    """
    count = int(environ.get("TRUSTED_PROXY_COUNT") or 0)
    if count <= 0:
        return wsgi_app
    return ProxyFix(wsgi_app, x_for=count, x_proto=count)


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100 MB
app.config.update(_security_config(os.environ))
app.wsgi_app = _behind_proxy(app.wsgi_app, os.environ)

csrf = CSRFProtect(app)
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)

SUPPORTED_LANGUAGES = ("pl", "en", "de", "fr", "cz")
MIN_PASSWORD_LENGTH = 8

init_db()

# Skrypty i style w szablonach są wbudowane w HTML, stąd 'unsafe-inline'. CSP
# ogranicza mimo to źródła zewnętrzne, wysyłkę formularzy i osadzanie w ramkach.
SECURITY_HEADERS = {
    "Content-Security-Policy": "; ".join((
        "default-src 'self'",
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net https://cdnjs.cloudflare.com",
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net",
        "font-src 'self' data: https://cdn.jsdelivr.net",
        "img-src 'self' data: blob:",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    )),
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}


@app.after_request
def _add_security_headers(response):
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response

# Dane dywizji są teraz w bazie danych (tabela standard_divisions)
# Zdedykowana funkcja do zapewnienia że są zawsze dostępne
def _ensure_standard_divisions_exist():
    """Ensure standard divisions exist in database. If not, create defaults."""
    existing = get_standard_divisions()
    if len(existing) > 0:
        logger.info("Dywizje już istniejące: %d pozycji", len(existing))
        return existing
    
    # Domyślne dywizje
    default_divisions = [
        {"id": 1, "name": "Modified"},
        {"id": 2, "name": "Open"},
        {"id": 3, "name": "Standard"},
        {"id": 4, "name": "Standard Manual"},
        {"id": 5, "name": "Classic"},
        {"id": 6, "name": "Rewolwer"},
        {"id": 7, "name": "Mini Rifle"},
        {"id": 8, "name": "Optics"},
        {"id": 9, "name": "PC Optic"},
        {"id": 10, "name": "Production"},
        {"id": 11, "name": "Production Optics"},
        {"id": 12, "name": "Mini Rifle Open"},
        {"id": 13, "name": "Mini Rifle Standard"},
        {"id": 14, "name": "PCC Optics"},
        {"id": 15, "name": "PCC Standard"},
        {"id": 16, "name": "Karabin Open"},
        {"id": 17, "name": "Karabin Standard"},
    ]
    
    logger.info("Baza nowa - wpisuję %d domyślnych dywizji", len(default_divisions))
    init_standard_divisions_from_json(default_divisions)
    return default_divisions

_ensure_standard_divisions_exist()


def _session_is_valid() -> bool:
    """Sesja jest ważna, dopóki użytkownik istnieje i nie zmienił hasła."""
    user_id = session.get("user_id")
    token = session.get("token")
    if not session.get("admin") or not isinstance(user_id, int) or not isinstance(token, str):
        return False
    current = get_session_token(user_id)
    return current is not None and secrets.compare_digest(current, token)


def admin_required(f):
    """Decorator: wymaga zalogowania do panelu admina."""
    @wraps(f)
    def decorated(*args, **kwargs):
        if not _session_is_valid():
            session.clear()
            if request.is_json or request.headers.get("X-Requested-With") == "XMLHttpRequest":
                return jsonify({"error": "Wymagane zalogowanie"}), 401
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return decorated


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _error_response(message: str, code: str | None = None, http_status: int = 400):
    """Return a JSON error response conforming to spec/schemas/error.json."""
    body: dict = {"error": message}
    if code is not None:
        body["code"] = code
    return jsonify(body), http_status


class InputError(ValueError):
    """Niepoprawne dane w żądaniu JSON — zwracane klientowi jako 400."""


_MAX_ID = 2**31 - 1


@app.errorhandler(InputError)
def _invalid_input(error):
    return _error_response(str(error), "invalid_input", 400)


@app.errorhandler(OverflowError)
def _number_out_of_range(error):
    """Id z adresu lub formularza większe niż 64 bity, których SQLite nie przyjmie."""
    return _error_response("Liczba poza zakresem", "invalid_input", 400)


def _json_object() -> dict:
    """Treść żądania, która musi być obiektem JSON."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise InputError("Oczekiwano obiektu JSON")
    return data


def _text_field(data: dict, key: str, required: bool = False) -> str:
    """Pole tekstowe bez skrajnych spacji; brak i null oznaczają pusty tekst."""
    value = data.get(key)
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise InputError(f"Pole {key} musi być tekstem")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise InputError(f"Pole {key} zawiera niepoprawne znaki") from None
    value = value.strip()
    if required and not value:
        raise InputError(f"Pole {key} jest wymagane")
    return value


def _id_field(data: dict, key: str) -> int:
    """Dodatnia liczba całkowita (także zapisana jako tekst)."""
    value = data.get(key)
    if isinstance(value, str) and value.strip().isascii() and value.strip().isdigit():
        value = int(value.strip()[:20])
    # bool jest w Pythonie podtypem int
    if not isinstance(value, int) or isinstance(value, bool) or not 0 < value <= _MAX_ID:
        raise InputError(f"Pole {key} jest wymagane i musi być dodatnią liczbą całkowitą")
    return value


def _admin_redirect(message: str, category: str = "error", tab: str | None = None):
    """Wraca do panelu z komunikatem. Treść idzie przez sesję, nie przez adres URL."""
    flash(message, category)
    return redirect(url_for("admin_panel", tab=tab))


def _password_error(password: str) -> str | None:
    """Zwraca powód odrzucenia nowego hasła albo None."""
    if len(password) < MIN_PASSWORD_LENGTH or not password.strip():
        return f"Hasło musi mieć co najmniej {MIN_PASSWORD_LENGTH} znaków"
    return None


def _prepare(cab_path: str) -> dict:
    """Przetwarza plik .cab i zwraca słownik gotowy do serializacji JSON."""
    data = load_data(cab_path)
    match_info, stages, competitors = build_results(data)
    ranked = rank_competitors(competitors)
    ranked = add_percent_of_best(ranked)

    # Max HF per stage per division (potrzebne do % w torze w ramach dywizji)
    stage_div_max_hf = [max_hf_by_division(ranked, i) for i in range(len(stages))]

    # Wyodrębnij level z nazwy (szukaj różnych formatów)
    match_name = match_info.get("MatchName", "")
    import re
    
    def roman_to_int(roman):
        """Konwertuj cyfry rzymskie na arabskie"""
        roman_vals = {'I': 1, 'V': 5, 'X': 10, 'L': 50, 'C': 100, 'D': 500, 'M': 1000}
        total = 0
        prev_val = 0
        for char in reversed(roman.upper()):
            val = roman_vals.get(char, 0)
            if val < prev_val:
                total -= val
            else:
                total += val
            prev_val = val
        return total if total > 0 else None
    
    level = None
    
    # Spróbuj znaleźć wzory w tej kolejności (od Most specific do least specific):
    
    # 1. LEVEL 1, LEVEL 2, itd. (słowo + cyfra arabska)
    m = re.search(r'\bLEVEL\s+(\d+)\b', match_name, re.IGNORECASE)
    if m:
        level = int(m.group(1))
    
    # 2. LEVEL I, LEVEL II, itd. (słowo + cyfra rzymska)
    if not level:
        m = re.search(r'\bLEVEL\s+([IVX]+)\b', match_name, re.IGNORECASE)
        if m:
            roman_level = roman_to_int(m.group(1))
            if roman_level:
                level = roman_level
    
    # 3. L1, L2, L3, itd. (litera L + cyfra, unikając LEVEL)
    if not level:
        m = re.search(r'\bL\s*(\d+)(?!\w)', match_name, re.IGNORECASE)
        if m and not match_name[m.start():m.start()+5].upper().startswith('LEVEL'):
            level = int(m.group(1))
    
    # 4. L I, L II, L III, itd. (litera + cyfra rzymska)
    if not level:
        m = re.search(r'\bL\s+([IVX]+)\b', match_name, re.IGNORECASE)
        if m and not match_name[m.start():m.start()+5].upper().startswith('LEVEL'):
            roman_level = roman_to_int(m.group(1))
            if roman_level:
                level = roman_level
    
    # 5. Jeśli nie znalazł w nazwie, użyj wartości z danych
    if not level:
        # MatchLevel w WinMSS liczony jest od zera (0 = L1)
        level = int(match_info.get("MatchLevel", 0)) + 1
    
    match_meta = {
        "name":  match_name if match_name else "(brak nazwy)",
        "date":  match_info.get("MatchDt", "")[:10],
        "level": level,
    }
    # Rodzaj broni rozróżnia w rankingu dywizje o tej samej nazwie (ranking.py)
    firearm_id = str(match_info.get("FirearmId", "")).strip()
    if firearm_id.isascii() and firearm_id.isdigit():
        match_meta["firearm_id"] = int(firearm_id[:9])

    return {
        "match": match_meta,
        "stages": [
            {
                "id":         s.get("StageId"),
                "name":       s.get("StageName", f"Stage {s.get('StageId')}"),
                "max_points": int(s.get("MaxPoints", 0)),
                "max_hf_by_div": stage_div_max_hf[i],
            }
            for i, s in enumerate(stages)
        ],
        "competitors": [
            {
                "rank":         c["rank"],
                "comp_id":      c["comp_id"],
                "firstname":    c["firstname"],
                "lastname":     c["lastname"],
                "name":         f"{c['lastname']} {c['firstname']}",
                "division":     c["division"],
                "div_id":       c["div_id"],
                "category":     c["category"],
                "female":       c["female"],
                "squad":        c["squad"],
                "is_disq":      c["is_disq"],
                "total_points": c["total_points"],
                "total_points_overall": c.get("total_points_overall", c["total_points"]),
                "total_points_in_division": c.get("total_points_in_division", c["total_points"]),
                "total_time":   round(c["total_time"], 2),
                "overall_hf":   round(c["overall_hf"], 4),
                "pct":          round(c.get("pct", 0.0), 2),
                "stage_scores": [
                    {
                        "pts":  sc["pts"],
                        "time": round(sc["time"], 2),
                        "hf":   round(sc["hf"], 4),
                        "A": sc["A"], "B": sc["B"],
                        "C": sc["C"], "D": sc["D"],
                        "M": sc["M"], "PE": sc["PE"],
                        "NS": sc.get("NS", 0),
                        "disq": sc["disq"],
                    } if sc else None
                    for sc in c["stage_scores"]
                ],
            }
            for c in ranked
        ],
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/api/set-language", methods=["POST"])
def set_language():
    """Ustaw język aplikacji i zapisz w ciastku"""
    data = _json_object()
    lang = data.get('language', 'pl')
    
    if lang not in SUPPORTED_LANGUAGES:
        return _error_response("Nieznany język", "invalid_input", 400)
    
    response = jsonify({"status": "ok", "language": lang})
    response.set_cookie('language', lang, max_age=31536000)  # 1 rok
    return response

@app.route("/api/translations", methods=["GET"])
def get_translations():
    """Pobierz tłumaczenia dla wybranego języka"""
    import json
    lang = request.args.get('lang', 'pl')
    
    if lang not in SUPPORTED_LANGUAGES:
        lang = 'pl'
    
    translation_file = os.path.join(os.path.dirname(__file__), f'static/i18n/{lang}.json')
    
    try:
        with open(translation_file, 'r', encoding='utf-8') as f:
            translations = json.load(f)
        return jsonify(translations)
    except FileNotFoundError:
        return jsonify({"error": "Tłumaczenia nie znalezione"}), 404

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/analyze", methods=["POST"])
@admin_required
def analyze():
    if "file" not in request.files:
        return jsonify({"error": "Brak pliku w żądaniu"}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "Nie wybrano pliku"}), 400
    if not f.filename.lower().endswith(".cab"):
        return jsonify({"error": "Plik musi mieć rozszerzenie .cab"}), 400

    tmp = tempfile.NamedTemporaryFile(suffix=".cab", delete=False)
    try:
        f.save(tmp.name)
        tmp.close()
        result = _prepare(tmp.name)
        match_id = save_match(result)
        result["match"]["id"] = match_id
        return jsonify(result)
    except CabError as exc:
        app.logger.warning("Odrzucony plik .cab: %s", exc)
        return _error_response(str(exc), "invalid_cab", 400)
    except Exception as exc:
        app.logger.error("analyze error: %s", exc)
        return jsonify({"error": "Błąd przetwarzania pliku"}), 500
    finally:
        os.unlink(tmp.name)


@app.route("/api/analyze-local")
@admin_required
def analyze_local():
    """Analizuje WinMSS.cab z katalogu roboczego."""
    path = os.path.join(os.getcwd(), "WinMSS.cab")
    if not os.path.exists(path):
        return jsonify({"error": "Plik WinMSS.cab nie znaleziony w bieżącym katalogu"}), 404
    try:
        result = _prepare(path)
        match_id = save_match(result)
        result["match"]["id"] = match_id
        return jsonify(result)
    except CabError as exc:
        app.logger.warning("Odrzucony plik .cab: %s", exc)
        return _error_response(str(exc), "invalid_cab", 400)
    except Exception as exc:
        app.logger.error("analyze-local error: %s", exc)
        return jsonify({"error": "Błąd przetwarzania pliku"}), 500


@app.route("/api/check-local")
def check_local():
    exists = os.path.exists(os.path.join(os.getcwd(), "WinMSS.cab"))
    return jsonify({"exists": exists})


@app.route("/api/matches")
def api_list_matches():
    """Zwraca listę zapisanych zawodów."""
    return jsonify(list_matches())


@app.route("/api/matches/<int:match_id>")
def api_get_match(match_id):
    """Zwraca dane zapisanych zawodów (z aplikowanymi mapowaniami dywizji)."""
    result = get_match(match_id)
    if result is None:
        return jsonify({"error": "Nie znaleziono zawodów"}), 404
    result["match"]["id"] = match_id
    
    # Aplikuj mapowania dywizji
    result = apply_division_mappings(result, match_id)
    
    return jsonify(result)


@app.route("/api/matches/<int:match_id>", methods=["DELETE"])
@admin_required
def api_delete_match(match_id):
    """Usuwa zapisane zawody."""
    if delete_match(match_id):
        return jsonify({"ok": True})
    return jsonify({"error": "Nie znaleziono zawodów"}), 404


@app.route("/api/rankings")
def api_list_rankings():
    """Zwraca listę zapisanych rankingów."""
    return jsonify(list_rankings())


def _load_ranking_matches(ranking: dict) -> list[dict]:
    """Zawody rankingu z mnożnikami i zaaplikowanymi mapowaniami dywizji."""
    matches_data = []
    for match_id in ranking.get("match_ids", []):
        match_result = get_match_with_multiplier(match_id)
        if match_result:
            match_result["match"]["id"] = match_id
            matches_data.append(apply_division_mappings(match_result, match_id))
    return matches_data


@app.route("/api/rankings/<int:ranking_id>/standings")
def api_get_ranking_standings(ranking_id):
    """Klasyfikacja rankingu, opcjonalnie dla dywizji (?div=) i kategorii (?category=)."""
    ranking = get_ranking(ranking_id)
    if ranking is None:
        return _error_response("Nie znaleziono rankingu", "not_found", 404)
    standings = build_standings(
        _load_ranking_matches(ranking),
        top_matches_count=ranking.get("top_matches_count") or 0,
        divisions=request.args.getlist("div"),
        category=request.args.get("category", ""),
        overrides=get_ranking_identities(ranking_id),
    )
    return jsonify({"standings": standings})


@app.route("/api/rankings/<int:ranking_id>")
def api_get_ranking(ranking_id):
    """Zwraca dane zapisanego rankingu wraz z zawodami (z mnożnikami)."""
    result = get_ranking(ranking_id)
    if result is None:
        return jsonify({"error": "Nie znaleziono rankingu"}), 404
    
    result["matches"] = _load_ranking_matches(result)
    return jsonify(result)


# ---------------------------------------------------------------------------
# Admin panel
# ---------------------------------------------------------------------------

@app.route("/admin/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])
def admin_login():
    if request.method == "POST":
        user = request.form.get("username", "")
        pwd  = request.form.get("password", "")
        user_id = verify_user(user, pwd)
        if user_id is not None:
            session.clear()
            session.permanent = True  # wygasa po PERMANENT_SESSION_LIFETIME bezczynności
            session["admin"] = True
            session["username"] = user
            session["user_id"] = user_id
            session["token"] = get_session_token(user_id)
            return redirect(url_for("admin_panel"))
        return render_template("admin_login.html", error="Nieprawidłowy login lub hasło")
    return render_template("admin_login.html", error=None)


@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin")
@admin_required
def admin_panel():
    matches = list_matches()
    users = list_users()
    rankings = list_rankings()
    editing_ranking_id = request.args.get("edit_ranking_id", type=int)
    editing_ranking = get_ranking(editing_ranking_id) if editing_ranking_id else None
    return render_template(
        "admin.html",
        matches=matches,
        users=users,
        rankings=rankings,
        editing_ranking=editing_ranking,
    )


@app.route("/admin/upload", methods=["POST"])
@admin_required
def admin_upload():
    """Upload .cab z panelu admina oraz przypisanie do rankingu."""
    f = request.files.get("file")
    ranking_id = request.form.get("ranking_id", type=int)
    
    if not f or not f.filename:
        return _admin_redirect("Nie wybrano pliku")
    if not f.filename.lower().endswith(".cab"):
        return _admin_redirect("Plik musi mieć rozszerzenie .cab")
    if not ranking_id:
        return _admin_redirect("Musisz wybrać ranking")

    tmp = tempfile.NamedTemporaryFile(suffix=".cab", delete=False)
    try:
        f.save(tmp.name)
        tmp.close()
        result = _prepare(tmp.name)
        # Zapis zawodów i przypisanie do rankingu to jedna transakcja
        save_match(result, ranking_id=ranking_id)
    except RankingNotFoundError:
        return _admin_redirect("Wybrany ranking nie istnieje. Zawody nie zostały zaimportowane.")
    except CabError as exc:
        app.logger.warning("Odrzucony plik .cab: %s", exc)
        return _admin_redirect(f"Nie zaimportowano pliku: {exc}")
    except Exception:
        app.logger.exception("Błąd importu zawodów")
        return _admin_redirect("Nie udało się zaimportować pliku. Szczegóły w logu serwera.")
    finally:
        os.unlink(tmp.name)
    return _admin_redirect("Zawody zaimportowane i przypisane do rankingu", "success")


def _save_match_form(with_level: bool):
    """Wspólna obsługa formularzy edycji zawodów: wszystko albo nic."""
    match_id = request.form.get("match_id", type=int)
    if not match_id:
        return _admin_redirect("Brak ID zawodów")

    try:
        ranking_ids = [int(value) for value in request.form.getlist("ranking_ids")]
        multiplier = float(request.form.get("multiplier", "").strip() or 1.0)
        level = int(request.form.get("level", "").strip() or 1) or 1 if with_level else None
        if not math.isfinite(multiplier):
            raise ValueError("mnożnik spoza zakresu")
    except ValueError:
        return _admin_redirect("Nieprawidłowe dane formularza. Niczego nie zmieniono.")

    try:
        update_match(match_id, ranking_ids, multiplier, level)
    except MatchNotFoundError:
        return _admin_redirect("Nie znaleziono zawodów")
    except RankingNotFoundError:
        return _admin_redirect("Wybrany ranking nie istnieje. Niczego nie zmieniono.")
    except Exception:
        app.logger.exception("Błąd aktualizacji zawodów")
        return _admin_redirect("Nie udało się zaktualizować zawodów. Szczegóły w logu serwera.")

    return _admin_redirect("Zawody zaktualizowane", "success")


@app.route("/admin/matches/update", methods=["POST"])
@admin_required
def admin_update_match():
    """Update match level, ranking assignments and multiplier."""
    return _save_match_form(with_level=True)


# Zachowaj stary endpoint dla kompatybilności
@app.route("/admin/matches/assign-rankings", methods=["POST"])
@admin_required
def admin_assign_rankings():
    """Update ranking assignments and multiplier for a match."""
    return _save_match_form(with_level=False)


@app.route("/admin/delete/<int:match_id>", methods=["POST"])
@admin_required
def admin_delete(match_id):
    if not delete_match(match_id):
        return _admin_redirect("Nie znaleziono zawodów")
    return _admin_redirect("Zawody usunięte", "success")


@app.route("/admin/rankings", methods=["POST"])
@admin_required
def admin_create_ranking():
    name = request.form.get("name", "").strip()
    match_ids = request.form.getlist("match_ids")
    top_matches_count = request.form.get("top_matches_count", type=int) or 0

    if not name:
        return _admin_redirect("Nazwa rankingu jest wymagana", tab="rankings")

    try:
        add_ranking(name, match_ids, top_matches_count)
    except Exception:
        app.logger.exception("Błąd dodawania rankingu")
        return _admin_redirect("Nie udało się dodać rankingu", tab="rankings")

    return _admin_redirect("Ranking dodany", "success", tab="rankings")


@app.route("/admin/rankings/<int:ranking_id>", methods=["POST"])
@admin_required
def admin_update_ranking_route(ranking_id):
    name = request.form.get("name", "").strip()
    match_ids = request.form.getlist("match_ids")
    top_matches_count = request.form.get("top_matches_count", type=int) or 0

    if not name:
        return _admin_redirect("Nazwa rankingu jest wymagana", tab="rankings")

    try:
        updated = update_ranking(ranking_id, name, match_ids, top_matches_count)
    except Exception:
        app.logger.exception("Błąd zapisu rankingu")
        return _admin_redirect("Nie udało się zapisać rankingu", tab="rankings")

    if not updated:
        return _admin_redirect("Nie znaleziono rankingu", tab="rankings")

    return _admin_redirect("Ranking zapisany", "success", tab="rankings")


@app.route("/admin/rankings/<int:ranking_id>/delete", methods=["POST"])
@admin_required
def admin_delete_ranking_route(ranking_id):
    ranking = get_ranking(ranking_id)
    if ranking is None:
        return _admin_redirect("Nie znaleziono rankingu", tab="rankings")
    if ranking["match_count"] > 0:
        return _admin_redirect("Nie można usunąć rankingu z przypisanymi zawodami", tab="rankings")
    if not delete_ranking(ranking_id):
        return _admin_redirect("Nie udało się usunąć rankingu", tab="rankings")
    return _admin_redirect("Ranking usunięty", "success", tab="rankings")


@app.route("/admin/users", methods=["GET"])
@admin_required
def admin_users_list():
    """List all users (API)."""
    return jsonify(list_users())


@app.route("/admin/users", methods=["POST"])
@admin_required
def admin_create_user():
    """Create a new user."""
    username = request.form.get("username", "").strip()
    # Bez strip(): logowanie porównuje hasło dokładnie tak, jak je wpisano
    password = request.form.get("password", "")
    
    if not username or not password:
        return _admin_redirect("Podaj login i hasło", tab="users")

    error = _password_error(password)
    if error:
        return _admin_redirect(error, tab="users")

    try:
        add_user(username, password)
    except sqlite3.IntegrityError:
        return _admin_redirect("Użytkownik o takim loginie już istnieje", tab="users")
    except Exception:
        app.logger.exception("Błąd tworzenia użytkownika")
        return _admin_redirect("Nie udało się dodać użytkownika. Szczegóły w logu serwera.", tab="users")

    return _admin_redirect("Użytkownik dodany", "success", tab="users")


@app.route("/admin/users/<int:user_id>", methods=["POST"])
@admin_required
def admin_delete_user(user_id):
    """Delete a user."""
    if not delete_user(user_id):
        return _admin_redirect("Nie usunięto: konto nie istnieje albo jest ostatnie", tab="users")
    return _admin_redirect("Użytkownik usunięty", "success", tab="users")


@app.route("/admin/change-password", methods=["POST"])
@admin_required
def admin_change_password():
    """Change password for logged-in user."""
    username = session.get("username")
    raw_user_id = session.get("user_id")
    current_pwd = request.form.get("current_password", "")
    new_pwd = request.form.get("new_password", "")
    confirm_pwd = request.form.get("confirm_password", "")
    
    # Validate inputs
    if not current_pwd or not new_pwd or not confirm_pwd:
        return _admin_redirect("Puste pola", tab="users")
    
    if new_pwd != confirm_pwd:
        return _admin_redirect("Hasła nie zgadzają się", tab="users")
    
    error = _password_error(new_pwd)
    if error:
        return _admin_redirect(error, tab="users")
    
    # Check session
    if not isinstance(username, str) or not username:
        app.logger.error("Zmiana hasła: brak username w sesji. user_id=%s", raw_user_id)
        return _admin_redirect("Błąd sesji", tab="users")

    if not isinstance(raw_user_id, (int, str)):
        app.logger.error("Zmiana hasła: brak user_id w sesji. username=%s", username)
        return _admin_redirect("Błąd sesji", tab="users")

    try:
        user_id = int(raw_user_id)
    except (TypeError, ValueError):
        app.logger.error("Zmiana hasła: nieprawidłowy user_id w sesji. username=%s", username)
        return _admin_redirect("Błąd sesji", tab="users")
    
    # Verify current password
    verify_result = verify_user(username, current_pwd)
    if verify_result is None:
        return _admin_redirect("Nieprawidłowe hasło", tab="users")
    
    # Update password
    if change_password(user_id, new_pwd):
        # Bieżąca sesja zostaje, pozostałe tracą ważność
        session["token"] = get_session_token(user_id)
        return _admin_redirect("Hasło zmienione", "success", tab="users")
    else:
        app.logger.error("Zmiana hasła nie powiodła się. user_id=%s", user_id)
        return _admin_redirect("Nie udało się zmienić hasła", tab="users")


# ---------------------------------------------------------------------------
# Competitors (Admin API)
# ---------------------------------------------------------------------------

@app.route("/admin/api/competitors/<int:match_id>", methods=["GET"])
@admin_required
def admin_get_competitors(match_id):
    """Get all competitors for a match."""
    match_data = get_match(match_id)
    if match_data is None:
        return jsonify({"error": "Nie znaleziono zawodów"}), 404
    
    competitors = match_data.get("competitors", [])
    # Zwróć tylko potrzebne pola
    result = []
    for c in competitors:
        # Jeśli firstname/lastname są puste, rozbij name
        firstname = c.get("firstname", "").strip()
        lastname = c.get("lastname", "").strip()
        
        if not firstname or not lastname:
            # Rozbij name "Lastname Firstname" na części
            name = c.get("name", "").strip()
            if name and not firstname and not lastname:
                parts = name.rsplit(" ", 1)  # Rozbij na ostatnią spację
                if len(parts) == 2:
                    lastname, firstname = parts
                else:
                    lastname = parts[0]
        
        result.append({
            "comp_id": c.get("comp_id"),
            "firstname": firstname,
            "lastname": lastname,
            "name": c.get("name", ""),
            "division": c.get("division", ""),
            "category": c.get("category", ""),
        })
    return jsonify({"competitors": result})


@app.route("/admin/api/competitors/<int:match_id>", methods=["POST"])
@admin_required
def admin_update_competitor(match_id):
    """Update competitor's first name, last name, and optionally category."""
    data = _json_object()

    comp_id = data.get("comp_id")
    if not isinstance(comp_id, (int, str)) or isinstance(comp_id, bool) or comp_id == "":
        raise InputError("Pole comp_id jest wymagane i musi być liczbą lub tekstem")
    firstname = _text_field(data, "firstname", required=True)
    lastname = _text_field(data, "lastname", required=True)
    # Brak pola (lub null) — bez zmian; pusty tekst usuwa kategorię
    category = _text_field(data, "category") if data.get("category") is not None else None

    if update_competitor_name(match_id, comp_id, firstname, lastname, category):
        return jsonify({"ok": True, "message": "Zawodnik zaktualizowany"})
    return _error_response("Nie znaleziono zawodnika", "not_found", 404)


@app.route("/admin/api/competitors/<int:match_id>/<comp_id>", methods=["DELETE"])
@admin_required
def admin_delete_competitor(match_id, comp_id):
    """Delete a competitor from a match."""
    if delete_competitor_from_match(match_id, comp_id):
        return jsonify({"ok": True, "message": "Zawodnik usunięty"})
    else:
        return jsonify({"error": "Nie znaleziono zawodnika"}), 404


# ---------------------------------------------------------------------------
# Łączenie zawodników w rankingu
# ---------------------------------------------------------------------------

def _ranking_persons(ranking: dict) -> list[dict]:
    return group_persons(_load_ranking_matches(ranking), get_ranking_identities(ranking["id"]))


@app.route("/admin/api/rankings/<int:ranking_id>/identities", methods=["GET"])
@admin_required
def admin_api_get_identities(ranking_id):
    """Osoby w rankingu wraz ze startami, z których się składają."""
    ranking = get_ranking(ranking_id)
    if ranking is None:
        return _error_response("Nie znaleziono rankingu", "not_found", 404)
    persons = [
        {
            "name": person["name"],
            "division": person["division"],
            "group_id": person["group_id"],
            "needs_review": person["needs_review"],
            "entries": [
                {
                    "match_id": entry["id"][0],
                    "comp_id": entry["id"][1],
                    "match_name": entry["match"].get("name", ""),
                    "name": entry["comp"]["name"],
                    "division": entry["division"],
                    "category": entry["comp"].get("category", ""),
                }
                for entry in person["entries"]
            ],
        }
        for person in _ranking_persons(ranking)
    ]
    persons.sort(key=lambda p: (p["name"].casefold(), p["division"]))
    return jsonify({"persons": persons})


@app.route("/admin/api/rankings/<int:ranking_id>/identities", methods=["POST"])
@admin_required
def admin_api_set_identity(ranking_id):
    """Zaznaczone starty to jedna osoba — i nikt poza nimi."""
    data = _json_object()
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        raise InputError("Pole entries musi być niepustą listą")
    selected = []
    for item in entries:
        if not isinstance(item, dict):
            raise InputError("Każdy element entries musi być obiektem")
        comp_id = item.get("comp_id")
        if not isinstance(comp_id, (int, str)) or isinstance(comp_id, bool):
            raise InputError("Pole comp_id musi być liczbą lub tekstem")
        selected.append((_id_field(item, "match_id"), str(comp_id)))
    selected = list(dict.fromkeys(selected))
    if len({match_id for match_id, _ in selected}) != len(selected):
        raise InputError("Jedna osoba może mieć w rankingu tylko jeden start z danych zawodów")

    ranking = get_ranking(ranking_id)
    if ranking is None:
        return _error_response("Nie znaleziono rankingu", "not_found", 404)
    persons = _ranking_persons(ranking)
    known = {entry["id"] for person in persons for entry in person["entries"]}
    if not known.issuperset(selected):
        raise InputError("Wskazany start nie należy do tego rankingu")

    absorbed, remainders = plan_identity(persons, set(selected))
    try:
        group_id = save_ranking_identity(ranking_id, selected, absorbed, remainders)
    except (RankingNotFoundError, sqlite3.IntegrityError):
        # Ranking albo zawody usunięte w międzyczasie
        return _error_response("Ranking lub zawody już nie istnieją", "not_found", 404)
    return jsonify({"ok": True, "group_id": group_id})


@app.route("/admin/api/rankings/<int:ranking_id>/identities/<int:group_id>", methods=["DELETE"])
@admin_required
def admin_api_delete_identity(ranking_id, group_id):
    """Cofa ręczne ustawienie dla grupy."""
    if delete_ranking_identity(ranking_id, group_id):
        return jsonify({"ok": True})
    return _error_response("Nie ma takiego ustawienia", "not_found", 404)


# ---------------------------------------------------------------------------
# Division Mappings API
# ---------------------------------------------------------------------------

@app.route("/admin/api/divisions-mapping", methods=["GET"])
@admin_required
def admin_api_get_divisions_mapping():
    """Get all division mappings and available standard divisions."""
    match_id = request.args.get("match_id", type=int)

    # Pobierz dywizje z bazy
    standard_divs = get_standard_divisions()
    
    mappings = get_all_division_mappings(match_id) if match_id is not None else {}
    imported_divisions = get_imported_divisions(match_id)
    
    result = {
        "standard_divisions": standard_divs,
        "mappings": mappings,
        "imported_divisions": imported_divisions,
    }
    return jsonify(result)


@app.route("/admin/api/divisions-mapping", methods=["POST"])
@admin_required
def admin_api_set_divisions_mapping():
    """Set or update a division mapping."""
    data = _json_object()
    match_id = _id_field(data, "match_id")
    source_division = _text_field(data, "source_division", required=True)
    color = _text_field(data, "mapped_division_color") or None
    if color is not None and not is_valid_color(color):
        return _error_response("Kolor musi mieć format #RRGGBB", "invalid_color", 400)

    # null lub 0: usuń mapowanie / zachowaj tylko kolor
    mapped_division_id = data.get("mapped_division_id")
    if mapped_division_id in (None, 0, "0"):
        mapped_division_id = None
    else:
        mapped_division_id = _id_field(data, "mapped_division_id")
        if get_standard_division(mapped_division_id) is None:
            return _error_response("Nie ma takiej dywizji standardowej", "invalid_input", 400)

    if get_match(match_id) is None:
        return _error_response("Nie znaleziono zawodów", "not_found", 404)

    if set_division_mapping(match_id, source_division, mapped_division_id, color):
        return jsonify({
            "ok": True,
            "message": f"Mapowanie dla '{source_division}' w zawodach {match_id} zaktualizowane"
        })
    return _error_response("Nie udało się zapisać mapowania", "server_error", 500)


@app.route("/admin/api/divisions-mapping/copy", methods=["POST"])
@admin_required
def admin_api_copy_divisions_mapping():
    """Copy all division mapping from source_match_id to target_match_id."""
    data = _json_object()
    source_match_id = _id_field(data, "source_match_id")
    target_match_id = _id_field(data, "target_match_id")

    if source_match_id == target_match_id:
        return _error_response("source_match_id i target_match_id nie mogą być takie same", "invalid_input", 400)
    if get_match(source_match_id) is None or get_match(target_match_id) is None:
        return _error_response("Nie znaleziono zawodów", "not_found", 404)

    if copy_division_mappings(source_match_id, target_match_id):
        return jsonify({"ok": True, "message": f"Mapowania skopiowane z {source_match_id} do {target_match_id}"})
    return _error_response("Nie udało się skopiować mapowania", "server_error", 500)


@app.route("/admin/api/standard-divisions", methods=["GET"])
@admin_required
def admin_api_get_standard_divisions():
    """Get all standard divisions."""
    divisions = get_standard_divisions()
    return jsonify({"standard_divisions": divisions})


@app.route("/admin/api/standard-divisions", methods=["POST"])
@admin_required
def admin_api_add_standard_division():
    """Add a new standard division."""
    data = _json_object()
    division_id = _id_field(data, "id")
    name = _text_field(data, "name", required=True)
    description = _text_field(data, "description")

    if add_standard_division(division_id, name, description):
        return jsonify({
            "ok": True,
            "message": f"Dywizja '{name}' dodana",
            "division": {"id": division_id, "name": name, "description": description}
        })
    return _error_response("Nie udało się dodać dywizji (ID może już istnieć lub nazwa zajęta)",
                           "constraint_violation", 400)


@app.route("/admin/api/standard-divisions/<int:division_id>", methods=["PUT"])
@admin_required
def admin_api_update_standard_division(division_id):
    """Update an existing standard division."""
    data = _json_object()
    name = _text_field(data, "name", required=True)
    description = _text_field(data, "description")

    if get_standard_division(division_id) is None:
        return _error_response("Nie ma takiej dywizji", "not_found", 404)
    if update_standard_division(division_id, name, description):
        return jsonify({"ok": True, "message": f"Dywizja #{division_id} zaktualizowana"})
    return _error_response("Nie udało się zaktualizować dywizji (nazwa może być zajęta)",
                           "constraint_violation", 400)


@app.route("/admin/api/standard-divisions/<int:division_id>", methods=["DELETE"])
@admin_required
def admin_api_delete_standard_division(division_id):
    """Delete a standard division."""
    if get_standard_division(division_id) is None:
        return _error_response("Nie ma takiej dywizji", "not_found", 404)
    if delete_standard_division(division_id):
        return jsonify({"ok": True, "message": f"Dywizja #{division_id} usunięta"})
    return _error_response("Nie udało się usunąć dywizji (być może jest używana w mapowaniach)",
                           "constraint_violation", 400)


# ---------------------------------------------------------------------------
# Start
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import os
    
    # Konfiguracja dla lokalnego uruchamiania vs Docker
    is_docker = os.path.exists('/.dockerenv')
    
    if not is_docker:
        # Lokalnie - otwórz przeglądarkę
        def _open():
            webbrowser.open("http://localhost:5000")
        threading.Timer(1.2, _open).start()
        logger.info("WinMSS Web UI: http://localhost:5000  (Ctrl+C aby zatrzymać)")
    else:
        # Docker - słuchaj na 0.0.0.0
        logger.info("WinMSS Web UI running in Docker on 0.0.0.0:5000")
    
    app.run(host='0.0.0.0', port=5000, debug=False)
