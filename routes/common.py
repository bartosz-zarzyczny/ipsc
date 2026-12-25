"""
Wspólne elementy tras: CSRF i limit żądań, sesja administratora, walidacja i błędy.
"""

from __future__ import annotations

import secrets
from functools import wraps

from flask import request, jsonify, session, redirect, url_for, flash
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_wtf.csrf import CSRFProtect

from database import get_match_with_multiplier, apply_division_mappings, get_session_token

csrf = CSRFProtect()
limiter = Limiter(get_remote_address, default_limits=[], storage_uri="memory://")

MIN_PASSWORD_LENGTH = 8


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
