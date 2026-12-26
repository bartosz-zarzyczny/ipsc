"""Trasy aplikacji podzielone na blueprinty."""

from routes import admin, admin_api, public

BLUEPRINTS = (public.bp, admin.bp, admin_api.bp)
