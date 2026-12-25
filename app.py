#!/usr/bin/env python3
"""
WinMSS Web UI – przeglądarkowy interfejs do wyników zawodów strzeleckich.

Uruchom:  python3 app.py
Otwórz:   http://localhost:5000
"""

from __future__ import annotations

import logging
import os
import secrets
import threading
import webbrowser
from datetime import timedelta

from flask import Flask
from werkzeug.middleware.proxy_fix import ProxyFix

from database import (
    init_db,
    get_standard_divisions,
    init_standard_divisions_from_json,
    DEFAULT_DIVISIONS,
)
from routes import BLUEPRINTS
from routes.common import InputError, _error_response, csrf, limiter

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

csrf.init_app(app)
limiter.init_app(app)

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
    
    logger.info("Baza nowa - wpisuję %d domyślnych dywizji", len(DEFAULT_DIVISIONS))
    init_standard_divisions_from_json(DEFAULT_DIVISIONS)
    return DEFAULT_DIVISIONS

_ensure_standard_divisions_exist()


for blueprint in BLUEPRINTS:
    app.register_blueprint(blueprint)


@app.errorhandler(InputError)
def _invalid_input(error):
    return _error_response(str(error), "invalid_input", 400)


@app.errorhandler(OverflowError)
def _number_out_of_range(error):
    """Id z adresu lub formularza większe niż 64 bity, których SQLite nie przyjmie."""
    return _error_response("Liczba poza zakresem", "invalid_input", 400)


# ---------------------------------------------------------------------------
# Start
# ---------------------------------------------------------------------------

if __name__ == "__main__":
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
