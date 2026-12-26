"""
Panel administracyjny: logowanie i formularze (/admin...).
"""

from __future__ import annotations

import math
import os
import sqlite3
import tempfile

from flask import (
    Blueprint,
    current_app,
    render_template,
    request,
    jsonify,
    session,
    redirect,
    url_for,
)

from database import (
    save_match,
    update_match,
    MatchNotFoundError,
    RankingNotFoundError,
    list_matches,
    delete_match,
    add_user,
    verify_user,
    list_users,
    list_legacy_hash_users,
    delete_user,
    change_password,
    list_rankings,
    get_ranking,
    add_ranking,
    update_ranking,
    delete_ranking,
    get_session_token,
    list_import_templates,
)
import region_list
from division_import import apply_assignment
from match_import import prepare_match
from winmss_results import CabError

from routes.common import (
    InputError,
    _admin_redirect,
    _import_plan,
    _password_error,
    _remember_choices,
    _template_name_field,
    admin_required,
    limiter,
)

bp = Blueprint("admin", __name__)


# ---------------------------------------------------------------------------
# Admin panel
# ---------------------------------------------------------------------------

@bp.route("/admin/login", methods=["GET", "POST"])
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
            return redirect(url_for("admin.admin_panel"))
        return render_template("admin_login.html", error="Nieprawidłowy login lub hasło")
    return render_template("admin_login.html", error=None)


@bp.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("admin.admin_login"))


@bp.route("/admin")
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
        legacy_hash_users=list_legacy_hash_users(),
        rankings=rankings,
        editing_ranking=editing_ranking,
        import_templates=list_import_templates(),
        region_list=region_list.load_config(),
    )


@bp.route("/admin/config/region-list", methods=["POST"])
@admin_required
def admin_region_list():
    """Adres listy zawodników regionu i włącznik sprawdzania."""
    url = request.form.get("region_list_url", "").strip()
    if not region_list.is_valid_url(url):
        return _admin_redirect("Adres listy musi zaczynać się od http:// lub https://", tab="competitors")
    try:
        region_list.save_config(url, bool(request.form.get("region_list_enabled")))
    except OSError:
        current_app.logger.exception("Błąd zapisu ustawień listy regionu")
        return _admin_redirect("Nie udało się zapisać ustawień", tab="competitors")
    return _admin_redirect("Zapisano ustawienia listy regionu", "success", tab="competitors")


@bp.route("/admin/upload", methods=["POST"])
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
        result = prepare_match(tmp.name)
        template_name = _template_name_field(request.form)
        plan = _import_plan(result, request.form)
        apply_assignment(result, plan["assignment"])
        # Zapis zawodów i przypisanie do rankingu to jedna transakcja
        save_match(result, ranking_id=ranking_id)
        _remember_choices(plan, template_name)
    except InputError as exc:
        return _admin_redirect(f"Nie zaimportowano pliku: {exc}")
    except RankingNotFoundError:
        return _admin_redirect("Wybrany ranking nie istnieje. Zawody nie zostały zaimportowane.")
    except CabError as exc:
        current_app.logger.warning("Odrzucony plik .cab: %s", exc)
        return _admin_redirect(f"Nie zaimportowano pliku: {exc}")
    except Exception:
        current_app.logger.exception("Błąd importu zawodów")
        return _admin_redirect("Nie udało się zaimportować pliku. Szczegóły w logu serwera.")
    finally:
        os.unlink(tmp.name)
    message = "Zawody zaimportowane i przypisane do rankingu"
    if plan["warnings"]:
        return _admin_redirect(f"{message}. Uwaga: {' '.join(plan['warnings'])}", "warning")
    return _admin_redirect(message, "success")


def _save_match_form(with_level: bool):
    """Wspólna obsługa formularzy edycji zawodów: wszystko albo nic."""
    match_id = request.form.get("match_id", type=int)
    if not match_id:
        return _admin_redirect("Brak ID zawodów")

    try:
        ranking_ids = [int(value) for value in request.form.getlist("ranking_ids")]
        multiplier = float(request.form.get("multiplier", "").strip() or 1.0)
        level = int(request.form.get("level", "").strip() or 1) if with_level else None
        if level is not None and not 1 <= level <= 5:
            raise ValueError("poziom spoza zakresu 1-5")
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
        current_app.logger.exception("Błąd aktualizacji zawodów")
        return _admin_redirect("Nie udało się zaktualizować zawodów. Szczegóły w logu serwera.")

    return _admin_redirect("Zawody zaktualizowane", "success")


@bp.route("/admin/matches/update", methods=["POST"])
@admin_required
def admin_update_match():
    """Update match level, ranking assignments and multiplier."""
    return _save_match_form(with_level=True)


# Zachowaj stary endpoint dla kompatybilności
@bp.route("/admin/matches/assign-rankings", methods=["POST"])
@admin_required
def admin_assign_rankings():
    """Update ranking assignments and multiplier for a match."""
    return _save_match_form(with_level=False)


@bp.route("/admin/delete/<int:match_id>", methods=["POST"])
@admin_required
def admin_delete(match_id):
    if not delete_match(match_id):
        return _admin_redirect("Nie znaleziono zawodów")
    return _admin_redirect("Zawody usunięte", "success")


@bp.route("/admin/rankings", methods=["POST"])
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
        current_app.logger.exception("Błąd dodawania rankingu")
        return _admin_redirect("Nie udało się dodać rankingu", tab="rankings")

    return _admin_redirect("Ranking dodany", "success", tab="rankings")


@bp.route("/admin/rankings/<int:ranking_id>", methods=["POST"])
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
        current_app.logger.exception("Błąd zapisu rankingu")
        return _admin_redirect("Nie udało się zapisać rankingu", tab="rankings")

    if not updated:
        return _admin_redirect("Nie znaleziono rankingu", tab="rankings")

    return _admin_redirect("Ranking zapisany", "success", tab="rankings")


@bp.route("/admin/rankings/<int:ranking_id>/delete", methods=["POST"])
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


@bp.route("/admin/users", methods=["GET"])
@admin_required
def admin_users_list():
    """List all users (API)."""
    return jsonify(list_users())


@bp.route("/admin/users", methods=["POST"])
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
        current_app.logger.exception("Błąd tworzenia użytkownika")
        return _admin_redirect("Nie udało się dodać użytkownika. Szczegóły w logu serwera.", tab="users")

    return _admin_redirect("Użytkownik dodany", "success", tab="users")


@bp.route("/admin/users/<int:user_id>", methods=["POST"])
@admin_required
def admin_delete_user(user_id):
    """Delete a user."""
    if not delete_user(user_id):
        return _admin_redirect("Nie usunięto: konto nie istnieje albo jest ostatnie", tab="users")
    return _admin_redirect("Użytkownik usunięty", "success", tab="users")


@bp.route("/admin/change-password", methods=["POST"])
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
        current_app.logger.error("Zmiana hasła: brak username w sesji. user_id=%s", raw_user_id)
        return _admin_redirect("Błąd sesji", tab="users")

    if not isinstance(raw_user_id, (int, str)):
        current_app.logger.error("Zmiana hasła: brak user_id w sesji. username=%s", username)
        return _admin_redirect("Błąd sesji", tab="users")

    try:
        user_id = int(raw_user_id)
    except (TypeError, ValueError):
        current_app.logger.error("Zmiana hasła: nieprawidłowy user_id w sesji. username=%s", username)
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
        current_app.logger.error("Zmiana hasła nie powiodła się. user_id=%s", user_id)
        return _admin_redirect("Nie udało się zmienić hasła", tab="users")
