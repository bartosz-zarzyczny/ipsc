"""
Wspólne elementy tras: CSRF i limit żądań, sesja administratora, walidacja i błędy.
"""

from __future__ import annotations

import secrets
import json
from functools import wraps

from flask import request, jsonify, session, redirect, url_for, flash
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect

from database import (
    get_match_with_multiplier,
    apply_division_mappings,
    get_session_token,
    get_import_template,
    get_division_aliases,
    get_standard_divisions,
    save_division_aliases,
    extend_import_template,
)
from division_import import MAX_DIVISION_LENGTH, build_plan, new_aliases, template_entries

csrf = CSRFProtect()
limiter = Limiter(get_remote_address, default_limits=[], storage_uri="memory://")

MIN_PASSWORD_LENGTH = 8
MAX_TEMPLATE_NAME_LENGTH = 60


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
                return _error_response("Wymagane zalogowanie", "auth_required", 401)
            return redirect(url_for("admin.admin_login"))
        return f(*args, **kwargs)
    return decorated


def _error_response(message: str, code: str | None = None, http_status: int = 400):
    """Return a JSON error response conforming to spec/schemas/error.json."""
    body: dict = {"error": message}
    if code is not None:
        body["code"] = code
    return jsonify(body), http_status


class InputError(ValueError):
    """Niepoprawne dane w żądaniu JSON — zwracane klientowi jako 400."""


_MAX_ID = 2**31 - 1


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


def _choices_field(raw: str) -> dict:
    """Wybory z podglądu importu: {"names": {...}, "div_ids": {...}} jako JSON."""
    try:
        choices = json.loads(raw or "{}")
    except (ValueError, RecursionError):
        raise InputError("Pole choices musi być poprawnym JSON-em") from None
    if not isinstance(choices, dict):
        raise InputError("Pole choices musi być obiektem")
    result = {}
    for key in ("names", "div_ids"):
        values = choices.get(key) or {}
        if not isinstance(values, dict):
            raise InputError(f"Pole choices.{key} musi być obiektem")
        result[key] = {
            source: _text_field(values, source, required=True)[:MAX_DIVISION_LENGTH]
            for source in values
        }
    return result


def _import_plan(data: dict, form) -> dict:
    """Plan przypisania dywizji z pól formularza: template_id, results, choices."""
    template = None
    if form.get("template_id"):
        template = get_import_template(form.get("template_id", type=int))
        if template is None:
            raise InputError("Wybrany szablon nie istnieje")
    return build_plan(
        data,
        template,
        form.get("results", ""),
        _choices_field(form.get("choices", "")),
        get_division_aliases(),
        [d["name"] for d in get_standard_divisions()],
    )


def _template_name_field(form) -> str:
    """Nazwa z pola „Zapisz jako szablon”; pusta = nie zapisuj."""
    name = _text_field(form, "save_template")
    if len(name) > MAX_TEMPLATE_NAME_LENGTH:
        raise InputError(f"Nazwa szablonu może mieć najwyżej {MAX_TEMPLATE_NAME_LENGTH} znaków")
    return name


def _remember_choices(plan: dict, template_name: str) -> None:
    """Po zapisaniu zawodów: zapamiętuje nazwy dywizji i opcjonalnie szablon."""
    save_division_aliases(new_aliases(plan))
    if template_name:
        extend_import_template(template_name, plan["firearm_id"], template_entries(plan))


def _admin_redirect(message: str, category: str = "error", tab: str | None = None):
    """Wraca do panelu z komunikatem. Treść idzie przez sesję, nie przez adres URL."""
    flash(message, category)
    return redirect(url_for("admin.admin_panel", tab=tab))


def _password_error(password: str) -> str | None:
    """Zwraca powód odrzucenia nowego hasła albo None."""
    if len(password) < MIN_PASSWORD_LENGTH or not password.strip():
        return f"Hasło musi mieć co najmniej {MIN_PASSWORD_LENGTH} znaków"
    return None


def _load_ranking_matches(ranking: dict) -> list[dict]:
    """Zawody rankingu z mnożnikami i zaaplikowanymi mapowaniami dywizji."""
    matches_data = []
    for match_id in ranking.get("match_ids", []):
        match_result = get_match_with_multiplier(match_id)
        if match_result:
            match_result["match"]["id"] = match_id
            matches_data.append(apply_division_mappings(match_result, match_id))
    return matches_data
