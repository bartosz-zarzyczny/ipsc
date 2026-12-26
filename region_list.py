"""
Lista zawodników regionu (ipsc-pl.org): pobranie, odczyt tabeli i ustawienia.

Ustawienia leżą w data/lista.json: {"region_list_url": …, "region_list_enabled": …}.
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.request
from html.parser import HTMLParser

from database import DATA_DIR
from division_import import name_key

logger = logging.getLogger(__name__)

CONFIG_PATH = os.path.join(DATA_DIR, "lista.json")
DEFAULT_URL = "https://ipsc-pl.org/zawodnicy"
# Adres sprzed przebudowy strony; zapisany w lista.json jest zastępowany nowym
_OLD_URL = "https://ipsc-pl.org/region-polska/lista-zawodnikow-2026"

CACHE_SECONDS = 300
MAX_PAGE_BYTES = 10 * 1024 * 1024


class RegionListError(Exception):
    """Listy nie udało się pobrać albo nie ma na stronie tabeli z nazwiskami."""


def load_config() -> dict:
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            stored = json.load(f)
    except FileNotFoundError:
        stored = {}
    except (OSError, ValueError):
        logger.exception("Nie można odczytać %s", CONFIG_PATH)
        stored = {}
    if not isinstance(stored, dict):
        stored = {}
    url = stored.get("region_list_url")
    url = url.strip() if isinstance(url, str) else ""
    return {
        "url": DEFAULT_URL if url in ("", _OLD_URL) else url,
        "enabled": stored.get("region_list_enabled") is not False,
    }


def is_valid_url(url: str) -> bool:
    return url.lower().startswith(("http://", "https://"))


def save_config(url: str, enabled: bool) -> None:
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump({"region_list_url": url, "region_list_enabled": enabled},
                  f, ensure_ascii=False, indent=2)
    _cache.clear()


class _Tables(HTMLParser):
    """Wszystkie tabele strony jako listy wierszy z tekstami komórek."""

    def __init__(self):
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self.tables[-1].append([])
        elif tag in ("td", "th") and self.tables and self.tables[-1]:
            self._cell = []

    def handle_data(self, data):
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._cell is not None:
            self.tables[-1][-1].append(" ".join("".join(self._cell).split()))
            self._cell = None


def parse_names(html: str) -> list[str]:
    """
    Nazwiska z tabeli, której nagłówek ma kolumnę z „Nazwisko” — razem z imieniem
    („Nazwisko i imię”) albo z osobną kolumną „Imię”.
    """
    parser = _Tables()
    parser.feed(html)
    parser.close()
    for table in parser.tables:
        if not table:
            continue
        header = [cell.casefold() for cell in table[0]]
        surname = next((i for i, cell in enumerate(header) if "nazwisko" in cell), None)
        if surname is None:
            continue
        columns = [surname] + [i for i, cell in enumerate(header) if cell in ("imię", "imie")]
        names = [
            " ".join(row[i] for i in columns if i < len(row)).strip()
            for row in table[1:]
        ]
        if any(names):
            return [name for name in names if name]
    return []


def _download(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read(MAX_PAGE_BYTES).decode("utf-8", errors="replace")


_cache: dict = {}


def fetch_keys(url: str) -> set[str]:
    """Klucze nazwisk (patrz `name_key`) z listy regionu; wynik pamiętany przez 5 minut."""
    if _cache.get("url") == url and time.monotonic() - _cache["at"] < CACHE_SECONDS:
        return _cache["keys"]
    if not is_valid_url(url):
        raise RegionListError("Adres listy musi zaczynać się od http:// lub https://")
    try:
        html = _download(url)
    except (OSError, ValueError) as exc:
        logger.warning("Nie udało się pobrać listy regionu z %s: %s", url, exc)
        raise RegionListError("Nie udało się pobrać listy regionu") from exc
    keys = {name_key(name) for name in parse_names(html)} - {""}
    if not keys:
        # Lepiej zgłosić błąd niż oznaczyć wszystkich jako spoza listy
        logger.warning("Na stronie %s nie ma tabeli z nazwiskami", url)
        raise RegionListError("Na stronie nie znaleziono tabeli z nazwiskami — zmienił się jej układ?")
    _cache.update(url=url, at=time.monotonic(), keys=keys)
    return keys
