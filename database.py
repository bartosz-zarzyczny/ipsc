#!/usr/bin/env python3
"""
SQLite database for persisting match results.
"""

from __future__ import annotations
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

from ranking import recompute_division_points

logger = logging.getLogger(__name__)

_COLOR_RE = re.compile(r"#[0-9a-fA-F]{6}")


def is_valid_color(color) -> bool:
    """Kolor etykiety dywizji: wyłącznie #RRGGBB (trafia do atrybutu style)."""
    return isinstance(color, str) and _COLOR_RE.fullmatch(color) is not None


DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
os.makedirs(DATA_DIR, exist_ok=True)
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")


def _load_or_create_config() -> dict:
    """
    Wczytaj config lub utwórz nowy z unikalnym ID instancji.

    Kilka procesów może startować jednocześnie (np. workery gunicorn), a ID
    wyznacza nazwę bazy, więc wszystkie muszą dostać to samo. Plik powstaje
    pod nazwą tymczasową i jest podpinany pod docelową tylko, gdy jej nie ma.
    """
    if not os.path.exists(CONFIG_PATH):
        # Generuj nową konfigurację z unikalnym ID
        instance_id = str(uuid.uuid4())[:8]  # Pierwsze 8 znaków UUID
        config = {"instance_id": instance_id, "created_at": datetime.now().isoformat()}
        tmp_path = f"{CONFIG_PATH}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
        with open(tmp_path, "w") as f:
            json.dump(config, f, indent=2)
        try:
            os.link(tmp_path, CONFIG_PATH)
        except FileExistsError:
            pass  # inny proces był pierwszy
        except OSError:
            # System plików bez twardych dowiązań
            os.replace(tmp_path, CONFIG_PATH)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    with open(CONFIG_PATH, "r") as f:
        return json.load(f)


# Wczytaj konfigurację przy imporcie
CONFIG = _load_or_create_config()
INSTANCE_ID = CONFIG["instance_id"]
DB_PATH = os.path.join(DATA_DIR, f"{INSTANCE_ID}.db")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
    except Exception:
        conn.close()
        raise
    return conn


@contextmanager
def _db(write: bool = False):
    """
    Połączenie zamykane zawsze: commit po udanym bloku, rollback po wyjątku.

    `write=True` rozpoczyna transakcję od `BEGIN IMMEDIATE`, więc odczyt i
    następujący po nim zapis nie przeplatają się z innym zapisującym.
    """
    conn = get_db()
    try:
        if write:
            conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Schemat i migracje
# ---------------------------------------------------------------------------

# Wersja zapisywana w `PRAGMA user_version`. Bazy sprzed wersjonowania mają 0.
# Nowa zmiana schematu: podnieść numer i dopisać krok w `init_db()`.
SCHEMA_VERSION = 3

_TABLES = (
    """
    CREATE TABLE IF NOT EXISTS users (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        username    TEXT    UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS matches (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT    NOT NULL,
        date        TEXT,
        level       INTEGER DEFAULT 1,
        multiplier  REAL    DEFAULT 1.0,
        created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
        data_json   TEXT    NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS rankings (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT    UNIQUE NOT NULL,
        top_matches_count INTEGER DEFAULT 0,
        created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
        updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
    )
    """,
    # Powiązanie rankingów z zawodami (grupy rankingowe)
    """
    CREATE TABLE IF NOT EXISTS ranking_matches (
        ranking_id  INTEGER NOT NULL,
        match_id    INTEGER NOT NULL,
        created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
        PRIMARY KEY (ranking_id, match_id),
        FOREIGN KEY (ranking_id) REFERENCES rankings(id) ON DELETE RESTRICT,
        FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS standard_divisions (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL UNIQUE,
        description TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        updated_at TEXT NOT NULL DEFAULT (datetime('now'))
    )
    """,
)

# Mapowanie dywizji per zawody
_DIVISION_MAPPINGS_TABLE = """
    CREATE TABLE IF NOT EXISTS division_mappings (
        match_id INTEGER NOT NULL,
        source_division TEXT NOT NULL,
        mapped_division_id INTEGER,
        color TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        updated_at TEXT NOT NULL DEFAULT (datetime('now')),
        PRIMARY KEY (match_id, source_division),
        FOREIGN KEY (mapped_division_id) REFERENCES standard_divisions(id),
        FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
    )
"""


def _columns(conn: sqlite3.Connection, table: str) -> dict:
    """Kolumny tabeli; pusty słownik, gdy tabela nie istnieje."""
    return {row["name"]: row for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _copy_mappings(conn: sqlite3.Connection, source: str) -> None:
    """
    Przenosi wiersze ze starej tabeli mapowań. Istniejące już mapowania (nowsze)
    mają pierwszeństwo.
    """
    columns = _columns(conn, source)
    color = "old.color" if "color" in columns else "NULL"
    values = f"NULLIF(old.mapped_division_id, 0), {color}, old.created_at, old.updated_at"
    target = ("INSERT OR IGNORE INTO division_mappings "
              "(match_id, source_division, mapped_division_id, color, created_at, updated_at)")

    if "match_id" in columns:
        conn.execute(f"{target} SELECT old.match_id, old.source_division, {values} FROM {source} AS old")
        conn.execute(f"DROP TABLE {source}")
        return

    # Najstarszy schemat: mapowanie globalne — obowiązuje we wszystkich zawodach,
    # w których występuje dana dywizja. Oryginał zostaje jako kopia zapasowa.
    conn.execute(f"""
        {target}
        SELECT DISTINCT m.id, old.source_division, {values}
        FROM {source} AS old, matches AS m, json_each(m.data_json, '$.competitors') AS c
        WHERE json_extract(c.value, '$.division') = old.source_division
    """)
    conn.execute(f"ALTER TABLE {source} RENAME TO {source}_global_backup")


def _migrate_to_v1(conn: sqlite3.Connection) -> None:
    """Tworzy brakujące tabele i doprowadza do porządku bazy sprzed wersjonowania."""
    for statement in _TABLES:
        conn.execute(statement)

    if "top_matches_count" not in _columns(conn, "rankings"):
        conn.execute("ALTER TABLE rankings ADD COLUMN top_matches_count INTEGER DEFAULT 0")
    if "multiplier" not in _columns(conn, "matches"):
        conn.execute("ALTER TABLE matches ADD COLUMN multiplier REAL DEFAULT 1.0")

    current = _columns(conn, "division_mappings")
    if current:
        if "match_id" not in current or current["mapped_division_id"]["notnull"]:
            conn.execute("ALTER TABLE division_mappings RENAME TO division_mappings_old")
        elif "color" not in current:
            conn.execute("ALTER TABLE division_mappings ADD COLUMN color TEXT")
    conn.execute(_DIVISION_MAPPINGS_TABLE)

    # `_legacy` istnieje tylko po przerwanej wcześniejszej migracji — zawiera
    # dane, których nie ma w nowej tabeli, więc nie wolno jej po prostu usunąć.
    for source in ("division_mappings_old", "division_mappings_legacy"):
        if _columns(conn, source):
            _copy_mappings(conn, source)


def _migrate_to_v2(conn: sqlite3.Connection) -> None:
    """Ręczne łączenie i rozdzielanie zawodników w rankingu."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS ranking_identities (
            ranking_id INTEGER NOT NULL,
            match_id   INTEGER NOT NULL,
            comp_id    TEXT    NOT NULL,
            group_id   INTEGER NOT NULL,
            PRIMARY KEY (ranking_id, match_id, comp_id),
            FOREIGN KEY (ranking_id) REFERENCES rankings(id) ON DELETE CASCADE,
            FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
        )
    """)


# Szablony tworzone przy migracji: (nazwa, FirearmId, {DivId: (dywizja, niejednoznaczny)})
_SEED_TEMPLATES = (
    ("Strzelba", 3, {
        "10": ("Open", False), "11": ("Standard", False),
        "12": ("Standard Manual", False), "13": ("Modified", False),
    }),
    ("Pistolet / PCC / Mini Rifle", 1, {
        # DivId 1 to w zależności od zawodów Open albo Mini Rifle
        "1": ("Open", True), "2": ("Standard", False), "4": ("Production", False),
        "18": ("Classic", False), "24": ("Production Optics", False),
        "29": ("PCC Optics", False), "31": ("PC Iron", False), "50": ("Optics", False),
    }),
)


def _migrate_to_v3(conn: sqlite3.Connection) -> None:
    """Szablony importu i zapamiętane nazwy dywizji."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS import_templates (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT    UNIQUE NOT NULL,
            firearm_id INTEGER
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS template_divisions (
            template_id INTEGER NOT NULL,
            div_id      TEXT    NOT NULL,
            division    TEXT    NOT NULL,
            ambiguous   INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (template_id, div_id),
            FOREIGN KEY (template_id) REFERENCES import_templates(id) ON DELETE CASCADE
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS division_aliases (
            source   TEXT PRIMARY KEY,
            division TEXT NOT NULL
        )
    """)
    # Organizatorzy zapisują tę dywizję na dwa sposoby
    conn.execute("INSERT OR IGNORE INTO division_aliases VALUES ('pc optic', 'PCC Optics')")

    for name, firearm_id, divisions in _SEED_TEMPLATES:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO import_templates (name, firearm_id) VALUES (?, ?)",
            (name, firearm_id),
        )
        if not cursor.rowcount:
            continue
        conn.executemany(
            "INSERT INTO template_divisions VALUES (?, ?, ?, ?)",
            [(cursor.lastrowid, div_id, division, ambiguous)
             for div_id, (division, ambiguous) in divisions.items()],
        )

    # Pustą tabelę wypełni w całości DEFAULT_DIVISIONS (patrz app.py)
    conn.execute("""
        INSERT INTO standard_divisions (id, name)
        SELECT MAX(id) + 1, 'PC Iron' FROM standard_divisions
        HAVING COUNT(*) > 0
           AND NOT EXISTS (SELECT 1 FROM standard_divisions WHERE name = 'PC Iron')
    """)


def init_db() -> None:
    """Create tables if they don't exist and migrate older schemas."""
    try:
        conn = get_db()
        try:
            # Przy przebudowie tabel klucze obce muszą być wyłączone (i nie da
            # się ich przełączyć wewnątrz transakcji).
            conn.execute("PRAGMA foreign_keys=OFF")
            conn.execute("BEGIN IMMEDIATE")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            if version < 1:
                _migrate_to_v1(conn)
            if version < 2:
                _migrate_to_v2(conn)
            if version < 3:
                _migrate_to_v3(conn)
            if version < SCHEMA_VERSION:
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

        logger.info("Baza danych zainicjalizowana: %s", DB_PATH)

        # Dodaj domyślnego użytkownika jeśli baza jest nowa. Sprawdzenie i zapis
        # w jednej transakcji, bo kilka procesów może startować jednocześnie.
        random_password = secrets.token_urlsafe(16)
        pwd_hash = generate_password_hash(random_password, method="pbkdf2:sha256")
        with _db(write=True) as conn:
            created = conn.execute(
                "INSERT INTO users (username, password_hash) "
                "SELECT 'admin', ? WHERE NOT EXISTS (SELECT 1 FROM users)",
                (pwd_hash,),
            ).rowcount > 0
        if created:
            # WARNING, żeby hasło było widoczne także bez konfiguracji logowania
            logger.warning(
                "Utworzono użytkownika 'admin'. Hasło startowe: %s (zmień po pierwszym logowaniu)",
                random_password,
            )

    except Exception as e:
        logger.error("Błąd inicjalizacji bazy: %s", e)
        raise


class MatchNotFoundError(LookupError):
    """Nie ma zawodów o podanym id."""


class RankingNotFoundError(LookupError):
    """Nie ma rankingu o podanym id."""


def _require_match(conn: sqlite3.Connection, match_id: int) -> None:
    if conn.execute("SELECT 1 FROM matches WHERE id = ?", (match_id,)).fetchone() is None:
        raise MatchNotFoundError(match_id)


def _require_rankings(conn: sqlite3.Connection, ranking_ids: list[int]) -> None:
    for ranking_id in ranking_ids:
        if conn.execute("SELECT 1 FROM rankings WHERE id = ?", (ranking_id,)).fetchone() is None:
            raise RankingNotFoundError(ranking_id)


def _assign(conn: sqlite3.Connection, ranking_id: int, match_id: int) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO ranking_matches (ranking_id, match_id) VALUES (?, ?)",
        (ranking_id, match_id),
    )
    conn.execute("UPDATE rankings SET updated_at = datetime('now') WHERE id = ?", (ranking_id,))


def save_match(result: dict, ranking_id: int | None = None) -> int:
    """
    Save processed match result to DB. Returns match id.

    Z `ranking_id` zapis i przypisanie do rankingu są jedną transakcją;
    nieistniejący ranking → RankingNotFoundError i nic nie zostaje zapisane.
    """
    with _db(write=True) as conn:
        if ranking_id is not None:
            _require_rankings(conn, [ranking_id])
        match_id = conn.execute(
            "INSERT INTO matches (name, date, level, data_json) VALUES (?, ?, ?, ?)",
            (
                result["match"]["name"],
                result["match"]["date"],
                result["match"]["level"],
                json.dumps(result, ensure_ascii=False),
            ),
        ).lastrowid
        if ranking_id is not None:
            _assign(conn, ranking_id, match_id)
    return match_id


def list_matches() -> list[dict]:
    """Return all saved matches (without full data)."""
    with _db() as conn:
        # Pobierz metadane zawodów z rankingami
        rows = conn.execute(
            """
            SELECT
                m.id,
                m.name,
                m.date,
                m.level,
                m.multiplier,
                m.created_at,
                COALESCE(GROUP_CONCAT(r.name, ' || '), '') AS ranking_names,
                COALESCE(GROUP_CONCAT(rm.ranking_id, ','), '') AS ranking_ids_str
            FROM matches m
            LEFT JOIN ranking_matches rm ON rm.match_id = m.id
            LEFT JOIN rankings r ON r.id = rm.ranking_id
            GROUP BY m.id
            ORDER BY m.created_at DESC
            """
        ).fetchall()

    result = []
    for r in rows:
        d = dict(r)
        # Konwertuj ranking_ids_str na listę liczb
        d["ranking_ids"] = [int(x) for x in d["ranking_ids_str"].split(",") if x.strip()]
        del d["ranking_ids_str"]
        result.append(d)
    return result


def get_match(match_id: int) -> dict | None:
    """Load a saved match by id."""
    with _db() as conn:
        row = conn.execute(
            "SELECT data_json, level FROM matches WHERE id = ?", (match_id,)
        ).fetchone()
    if row is None:
        return None
    data = json.loads(row["data_json"])
    _apply_level(data, row["level"])
    _add_division_points(data)
    return data


def _apply_level(data: dict, level: int | None) -> None:
    """Kolumna `level` (edytowana w panelu) ma pierwszeństwo przed data_json."""
    if level is not None and "match" in data:
        data["match"]["level"] = level


def _add_division_points(data: dict) -> None:
    """
    Zawody zaimportowane przed wprowadzeniem punktacji w dywizjach nie mają
    total_points_in_division — liczymy je przy odczycie z HF na torach.
    Bez wyników na torach zostaje suma ogólna.
    """
    old = [c for c in data.get("competitors", []) if "total_points_in_division" not in c]
    recompute_division_points(data, {c["division"] for c in old if c.get("stage_scores")})
    for comp in old:
        comp.setdefault("total_points_in_division", comp.get("total_points", 0.0))


def get_match_with_multiplier(match_id: int) -> dict | None:
    """Load a saved match by id with multiplier metadata."""
    with _db() as conn:
        row = conn.execute(
            "SELECT data_json, multiplier, level FROM matches WHERE id = ?", (match_id,)
        ).fetchone()
    if row is None:
        return None
    data = json.loads(row["data_json"])
    _apply_level(data, row["level"])
    _add_division_points(data)
    data["match"]["multiplier"] = 1.0 if row["multiplier"] is None else row["multiplier"]
    return data


def delete_match(match_id: int) -> bool:
    """Delete a match by id. Returns True if deleted."""
    with _db(write=True) as conn:
        return conn.execute("DELETE FROM matches WHERE id = ?", (match_id,)).rowcount > 0


# ---------------------------------------------------------------------------
# Rankings
# ---------------------------------------------------------------------------

def _normalize_match_ids(match_ids: list[str] | list[int] | None) -> list[int]:
    values: list[int] = []
    if not match_ids:
        return values
    for value in match_ids:
        try:
            values.append(int(value))
        except (TypeError, ValueError):
            continue
    return list(dict.fromkeys(values))


def list_rankings() -> list[dict]:
    """Return all rankings with attached match counts and names."""
    with _db() as conn:
        rows = conn.execute(
            """
            SELECT
                r.id,
                r.name,
                r.top_matches_count,
                r.created_at,
                r.updated_at,
                COUNT(rm.match_id) AS match_count,
                COALESCE(GROUP_CONCAT(m.name, ' || '), '') AS match_names
            FROM rankings r
            LEFT JOIN ranking_matches rm ON rm.ranking_id = r.id
            LEFT JOIN matches m ON m.id = rm.match_id
            GROUP BY r.id
            ORDER BY r.created_at DESC, r.name COLLATE NOCASE
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_ranking(ranking_id: int) -> dict | None:
    """Load a ranking together with assigned match ids."""
    with _db() as conn:
        ranking_row = conn.execute(
            "SELECT id, name, top_matches_count, created_at, updated_at FROM rankings WHERE id = ?",
            (ranking_id,),
        ).fetchone()
        if ranking_row is None:
            return None
        match_rows = conn.execute(
            "SELECT match_id FROM ranking_matches WHERE ranking_id = ? ORDER BY created_at, match_id",
            (ranking_id,),
        ).fetchall()

    result = dict(ranking_row)
    result["match_ids"] = [row["match_id"] for row in match_rows]
    result["match_count"] = len(result["match_ids"])
    return result


def add_ranking(name: str, match_ids: list[str] | list[int] | None = None, top_matches_count: int = 0) -> int:
    """Create a ranking and attach selected matches."""
    normalized_match_ids = _normalize_match_ids(match_ids)
    with _db(write=True) as conn:
        ranking_id = conn.execute(
            "INSERT INTO rankings (name, top_matches_count) VALUES (?, ?)", (name, top_matches_count)
        ).lastrowid
        conn.executemany(
            "INSERT OR IGNORE INTO ranking_matches (ranking_id, match_id) VALUES (?, ?)",
            [(ranking_id, match_id) for match_id in normalized_match_ids],
        )
    return ranking_id


def update_ranking(ranking_id: int, name: str, match_ids: list[str] | list[int] | None = None, top_matches_count: int = 0) -> bool:
    """Update ranking details and replace match assignments."""
    normalized_match_ids = _normalize_match_ids(match_ids)
    with _db(write=True) as conn:
        cur = conn.execute(
            "UPDATE rankings SET name = ?, top_matches_count = ?, updated_at = datetime('now') WHERE id = ?",
            (name, top_matches_count, ranking_id),
        )
        if cur.rowcount == 0:
            return False

        conn.execute("DELETE FROM ranking_matches WHERE ranking_id = ?", (ranking_id,))
        conn.executemany(
            "INSERT OR IGNORE INTO ranking_matches (ranking_id, match_id) VALUES (?, ?)",
            [(ranking_id, match_id) for match_id in normalized_match_ids],
        )
    return True


def _ranking_match_count(conn: sqlite3.Connection, ranking_id: int) -> int:
    return conn.execute(
        "SELECT COUNT(*) AS c FROM ranking_matches WHERE ranking_id = ?",
        (ranking_id,),
    ).fetchone()["c"]


def ranking_match_count(ranking_id: int) -> int:
    """Return number of matches assigned to a ranking."""
    with _db() as conn:
        return _ranking_match_count(conn, ranking_id)


def delete_ranking(ranking_id: int) -> bool:
    """Delete a ranking only when it has no assigned matches."""
    with _db(write=True) as conn:
        if _ranking_match_count(conn, ranking_id) > 0:
            return False
        return conn.execute("DELETE FROM rankings WHERE id = ?", (ranking_id,)).rowcount > 0


def add_match_to_ranking(ranking_id: int, match_id: int) -> bool:
    """Add a match to a ranking. Returns True if added (or if already assigned)."""
    try:
        with _db(write=True) as conn:
            _require_match(conn, match_id)
            _require_rankings(conn, [ranking_id])
            _assign(conn, ranking_id, match_id)
        return True
    except (LookupError, sqlite3.Error):
        logger.exception("Błąd przypisania zawodów do rankingu")
        return False


def _replace_rankings(conn: sqlite3.Connection, match_id: int, ranking_ids: list[int]) -> None:
    _require_match(conn, match_id)
    _require_rankings(conn, ranking_ids)
    conn.execute("DELETE FROM ranking_matches WHERE match_id = ?", (match_id,))
    for ranking_id in ranking_ids:
        _assign(conn, ranking_id, match_id)


def update_match(match_id: int, ranking_ids: list[str] | list[int] | None = None,
                 multiplier: float = 1.0, level: int | None = None) -> None:
    """
    Zapisuje przypisania, mnożnik i (opcjonalnie) poziom w jednej transakcji.
    MatchNotFoundError / RankingNotFoundError → nic nie jest zmieniane.
    """
    with _db(write=True) as conn:
        _replace_rankings(conn, match_id, _normalize_match_ids(ranking_ids))
        conn.execute("UPDATE matches SET multiplier = ? WHERE id = ?", (max(0.0, multiplier), match_id))
        if level is not None:
            conn.execute("UPDATE matches SET level = ? WHERE id = ?", (max(0, level), match_id))


def update_match_rankings(match_id: int, ranking_ids: list[str] | list[int] | None = None) -> bool:
    """Replace all ranking assignments for a match with new ones."""
    try:
        with _db(write=True) as conn:
            _replace_rankings(conn, match_id, _normalize_match_ids(ranking_ids))
        return True
    except (LookupError, sqlite3.Error):
        logger.exception("Błąd zapisu przypisań do rankingów")
        return False


def _update_match_column(match_id: int, column: str, value) -> bool:
    """`column` pochodzi wyłącznie z kodu poniżej, nigdy od użytkownika."""
    try:
        with _db(write=True) as conn:
            return conn.execute(
                f"UPDATE matches SET {column} = ? WHERE id = ?", (value, match_id)
            ).rowcount > 0
    except sqlite3.Error:
        logger.exception("Błąd aktualizacji zawodów")
        return False


def update_match_multiplier(match_id: int, multiplier: float = 1.0) -> bool:
    """Update multiplier for a match (used only in rankings)."""
    return _update_match_column(match_id, "multiplier", max(0.0, multiplier))


def update_match_level(match_id: int, level: int = 1) -> bool:
    """Update level for a match."""
    return _update_match_column(match_id, "level", max(0, level))


# ---------------------------------------------------------------------------
# Ręczne łączenie zawodników w rankingu
# ---------------------------------------------------------------------------

def get_ranking_identities(ranking_id: int) -> dict[tuple[int, str], int]:
    """(match_id, comp_id) → numer grupy ustawionej przez administratora."""
    with _db() as conn:
        rows = conn.execute(
            "SELECT match_id, comp_id, group_id FROM ranking_identities WHERE ranking_id = ?",
            (ranking_id,),
        ).fetchall()
    return {(row["match_id"], row["comp_id"]): row["group_id"] for row in rows}


def save_ranking_identity(ranking_id: int, selected: list[tuple[int, str]],
                          absorbed: set[int], remainders: list) -> int:
    """
    Zapisuje plan z ranking.plan_identity() w jednej transakcji i zwraca numer
    grupy zaznaczonych startów.
    """
    with _db(write=True) as conn:
        _require_rankings(conn, [ranking_id])
        next_id = conn.execute(
            "SELECT COALESCE(MAX(group_id), 0) + 1 FROM ranking_identities WHERE ranking_id = ?",
            (ranking_id,),
        ).fetchone()[0]
        group_id = next_id

        def put(target: int, entries) -> None:
            conn.executemany(
                "INSERT OR REPLACE INTO ranking_identities "
                "(ranking_id, match_id, comp_id, group_id) VALUES (?, ?, ?, ?)",
                [(ranking_id, match_id, comp_id, target) for match_id, comp_id in entries],
            )

        # Także starty z zawodów chwilowo wyjętych z rankingu idą z grupą
        conn.executemany(
            "UPDATE ranking_identities SET group_id = ? WHERE ranking_id = ? AND group_id = ?",
            [(group_id, ranking_id, old) for old in absorbed],
        )
        put(group_id, selected)
        for old, entries in remainders:
            if old is None:
                next_id += 1
                old = next_id
            put(old, entries)
    return group_id


def delete_ranking_identity(ranking_id: int, group_id: int) -> bool:
    """Cofa ręczne ustawienie — starty z grupy wracają do łączenia automatycznego."""
    with _db(write=True) as conn:
        return conn.execute(
            "DELETE FROM ranking_identities WHERE ranking_id = ? AND group_id = ?",
            (ranking_id, group_id),
        ).rowcount > 0


# ---------------------------------------------------------------------------
# User management
# ---------------------------------------------------------------------------

def add_user(username: str, raw_password: str) -> int:
    """Add a new user. Hashes the password with PBKDF2. Returns user id."""
    pwd_hash = generate_password_hash(raw_password, method="pbkdf2:sha256")
    with _db(write=True) as conn:
        return conn.execute(
            "INSERT INTO users (username, password_hash) VALUES (?, ?)",
            (username, pwd_hash),
        ).lastrowid


def verify_user(username: str, raw_password: str) -> int | None:
    """Verify username/password. Supports werkzeug hashes and legacy SHA-256.
    Auto-upgrades legacy hashes to werkzeug PBKDF2 on successful login."""
    with _db() as conn:
        row = conn.execute(
            "SELECT id, password_hash FROM users WHERE username = ?", (username,)
        ).fetchone()
    if row is None:
        return None
    stored_hash = row["password_hash"]
    user_id = row["id"]

    # Modern werkzeug hash (starts with 'pbkdf2:', 'scrypt:', etc.)
    if ":" in stored_hash:
        if check_password_hash(stored_hash, raw_password):
            return user_id
        return None

    # Legacy: 64-char hex SHA-256 — verify and auto-upgrade
    sha_hash = hashlib.sha256(raw_password.encode()).hexdigest()
    if hmac.compare_digest(sha_hash, stored_hash):
        new_hash = generate_password_hash(raw_password, method="pbkdf2:sha256")
        with _db(write=True) as conn:
            # Tylko jeśli hasło nie zostało w międzyczasie zmienione
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ? AND password_hash = ?",
                (new_hash, user_id, stored_hash),
            )
        logger.info("Hasło użytkownika id=%s przeniesione ze starego SHA-256 na PBKDF2", user_id)
        return user_id
    return None


def get_session_token(user_id: int) -> str | None:
    """
    Znacznik zapisywany w sesji. Zmienia się razem z hasłem, a po usunięciu
    użytkownika znika — dzięki temu stare sesje przestają działać.
    """
    with _db() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        return None
    return hashlib.sha256(row["password_hash"].encode()).hexdigest()


def list_users() -> list[dict]:
    """Return all users (without password hashes)."""
    with _db() as conn:
        rows = conn.execute(
            "SELECT id, username, created_at FROM users ORDER BY username"
        ).fetchall()
    return [dict(r) for r in rows]


def list_legacy_hash_users() -> list[str]:
    """
    Loginy kont, których hasło ma jeszcze stary skrót SHA-256 (bez „:”). Taki skrót
    zamienia się na PBKDF2 przy logowaniu; gdy lista jest pusta na wszystkich
    instancjach, obsługę starego formatu można usunąć (ADR 003).
    """
    with _db() as conn:
        rows = conn.execute(
            "SELECT username FROM users WHERE instr(password_hash, ':') = 0 ORDER BY username"
        ).fetchall()
    return [r["username"] for r in rows]


def delete_user(user_id: int) -> bool:
    """Delete a user by id. Returns True if deleted. Refuses if only 1 user."""
    with _db(write=True) as conn:
        if conn.execute("SELECT COUNT(*) as c FROM users").fetchone()["c"] <= 1:
            return False  # Prevent deleting last user
        return conn.execute("DELETE FROM users WHERE id = ?", (user_id,)).rowcount > 0


def change_password(user_id: int, raw_password: str) -> bool:
    """Change user's password. Hashes with PBKDF2. Returns True if successful."""
    pwd_hash = generate_password_hash(raw_password, method="pbkdf2:sha256")
    with _db(write=True) as conn:
        cur = conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (pwd_hash, user_id))
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Competitor management
# ---------------------------------------------------------------------------

def _load_match_data(conn: sqlite3.Connection, match_id: int) -> dict | None:
    row = conn.execute("SELECT data_json FROM matches WHERE id = ?", (match_id,)).fetchone()
    return None if row is None else json.loads(row["data_json"])


def _store_match_data(conn: sqlite3.Connection, match_id: int, data: dict) -> None:
    conn.execute(
        "UPDATE matches SET data_json = ? WHERE id = ?",
        (json.dumps(data, ensure_ascii=False), match_id),
    )


def update_competitor_name(match_id: int, comp_id: str, firstname: str, lastname: str, category: str | None = None) -> bool:
    """Update competitor's first name, last name, and optionally category in a match. Returns True if successful."""
    with _db(write=True) as conn:
        data = _load_match_data(conn, match_id)
        if data is None:
            return False

        for competitor in data.get("competitors", []):
            if str(competitor.get("comp_id")) == str(comp_id):
                competitor["firstname"] = firstname.strip()
                competitor["lastname"] = lastname.strip()
                # Zaktualizuj połączone imię i nazwisko
                competitor["name"] = f"{competitor['lastname']} {competitor['firstname']}"
                # Zaktualizuj kategorię jeśli podana
                if category is not None:
                    competitor["category"] = category.strip()
                _store_match_data(conn, match_id, data)
                return True
    return False


def delete_competitor_from_match(match_id: int, comp_id: str) -> bool:
    """Delete a competitor from a match. Returns True if successful."""
    with _db(write=True) as conn:
        data = _load_match_data(conn, match_id)
        if data is None:
            return False

        competitors = data.get("competitors", [])
        remaining = [c for c in competitors if str(c.get("comp_id")) != str(comp_id)]
        if len(remaining) == len(competitors):
            return False  # Zawodnik nie znaleziony

        data["competitors"] = remaining
        _store_match_data(conn, match_id, data)
    return True


# ---------------------------------------------------------------------------
# Division Mappings
# ---------------------------------------------------------------------------

def get_division_mapping(match_id: int, source_division: str) -> dict | None:
    """Get the mapped info for a source division in a specific match. Returns dict with mapped_division_id and color."""
    with _db() as conn:
        row = conn.execute(
            """
            SELECT mapped_division_id, color
            FROM division_mappings
            WHERE match_id = ? AND source_division = ?
            """,
            (match_id, source_division)
        ).fetchone()
    if not row:
        return None
    mapped_id = int(row["mapped_division_id"]) if row["mapped_division_id"] is not None else None
    return {
        "mapped_division_id": mapped_id if mapped_id and mapped_id > 0 else None,
        "color": row["color"] if is_valid_color(row["color"]) else None,
    }


def set_division_mapping(match_id: int, source_division: str, mapped_division_id: int | None, color: str | None = None) -> bool:
    """Set or update a division mapping for a specific match."""
    if isinstance(color, str):
        color = color.strip() or None
    if color is not None and not is_valid_color(color):
        return False
    try:
        with _db(write=True) as conn:
            # Usuń mapowanie, jeśli nie ma nic do zapisania
            if mapped_division_id is None and color is None:
                conn.execute(
                    "DELETE FROM division_mappings WHERE match_id = ? AND source_division = ?",
                    (match_id, source_division)
                )
            else:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO division_mappings (
                        match_id, source_division, mapped_division_id, color, updated_at
                    )
                    VALUES (?, ?, ?, ?, datetime('now'))
                    """,
                    (match_id, source_division, mapped_division_id, color)
                )
        return True
    except sqlite3.Error:
        logger.exception("Błąd mapowania dywizji")
        return False


def _read_division_mappings(conn: sqlite3.Connection, match_id: int) -> dict[str, dict]:
    rows = conn.execute(
        """
        SELECT source_division, mapped_division_id, color
        FROM division_mappings
        WHERE match_id = ?
        """,
        (match_id,)
    ).fetchall()
    return {
        row["source_division"]: {
            "mapped_division_id": (int(row["mapped_division_id"]) if row["mapped_division_id"] is not None and int(row["mapped_division_id"]) > 0 else None),
            # Starsze wpisy mogły zawierać dowolny tekst
            "color": row["color"] if is_valid_color(row["color"]) else None,
        }
        for row in rows
    }


def get_all_division_mappings(match_id: int) -> dict[str, dict]:
    """Get all division mappings for a specific match."""
    with _db() as conn:
        return _read_division_mappings(conn, match_id)


def copy_division_mappings(source_match_id: int, target_match_id: int) -> bool:
    """Copy division mappings from one match to another."""
    try:
        with _db(write=True) as conn:
            for src_div, mapping in _read_division_mappings(conn, source_match_id).items():
                # Dywizja docelowa mogła zostać usunięta — wtedy kopiujemy sam kolor
                conn.execute(
                    """
                    INSERT OR REPLACE INTO division_mappings
                        (match_id, source_division, mapped_division_id, color, updated_at)
                    VALUES (?, ?, (SELECT id FROM standard_divisions WHERE id = ?), ?, datetime('now'))
                    """,
                    (target_match_id, src_div, mapping["mapped_division_id"], mapping["color"])
                )
        return True
    except sqlite3.Error:
        logger.exception("Błąd kopiowania mapowania dywizji")
        return False


def get_imported_divisions(match_id: int | None = None) -> list[str]:
    """Get source divisions imported from matches, optionally scoped to one match."""
    query = """
        SELECT DISTINCT json_extract(value, '$.division') as division
        FROM matches, json_each(matches.data_json, '$.competitors')
        WHERE json_extract(value, '$.division') IS NOT NULL
    """
    params: tuple = ()
    if match_id is not None:
        query += " AND matches.id = ?"
        params = (match_id,)
    try:
        with _db() as conn:
            rows = conn.execute(query, params).fetchall()
        return sorted({row["division"] for row in rows if row["division"]})
    except sqlite3.Error:
        logger.exception("Błąd pobierania dywizji")
        return []


# ---------------------------------------------------------------------------
# Szablony importu i nazwy dywizji
# ---------------------------------------------------------------------------

class TemplateNameError(ValueError):
    """Nazwa szablonu jest już zajęta."""


class TemplateNotFoundError(LookupError):
    """Nie ma szablonu o podanym id."""


def list_import_templates() -> list[dict]:
    """Szablony importu w kolejności dodania (pierwszy jest domyślny)."""
    with _db() as conn:
        templates = [
            {**dict(row), "divisions": []}
            for row in conn.execute("SELECT id, name, firearm_id FROM import_templates ORDER BY id")
        ]
        by_id = {t["id"]: t for t in templates}
        rows = conn.execute(
            "SELECT template_id, div_id, division, ambiguous FROM template_divisions "
            "ORDER BY CAST(div_id AS INTEGER)"
        )
        for row in rows:
            by_id[row["template_id"]]["divisions"].append({
                "div_id": row["div_id"],
                "division": row["division"],
                "ambiguous": bool(row["ambiguous"]),
            })
    return templates


def get_import_template(template_id: int) -> dict | None:
    return next((t for t in list_import_templates() if t["id"] == template_id), None)


def _write_entries(conn: sqlite3.Connection, template_id: int, entries: list[dict]) -> None:
    conn.executemany(
        "INSERT OR REPLACE INTO template_divisions VALUES (?, ?, ?, ?)",
        [(template_id, e["div_id"], e["division"], bool(e.get("ambiguous"))) for e in entries],
    )


def save_import_template(name: str, firearm_id: int | None, entries: list[dict],
                         template_id: int | None = None) -> int:
    """Tworzy szablon albo (z `template_id`) zastępuje jego nazwę i wszystkie wpisy."""
    try:
        with _db(write=True) as conn:
            if template_id is None:
                template_id = conn.execute(
                    "INSERT INTO import_templates (name, firearm_id) VALUES (?, ?)",
                    (name, firearm_id),
                ).lastrowid
            else:
                updated = conn.execute(
                    "UPDATE import_templates SET name = ?, firearm_id = ? WHERE id = ?",
                    (name, firearm_id, template_id),
                ).rowcount
                if not updated:
                    raise TemplateNotFoundError(template_id)
                conn.execute("DELETE FROM template_divisions WHERE template_id = ?", (template_id,))
            _write_entries(conn, template_id, entries)
    except sqlite3.IntegrityError as exc:
        raise TemplateNameError(name) from exc
    return template_id


def extend_import_template(name: str, firearm_id: int | None, entries: list[dict]) -> None:
    """
    „Zapisz jako szablon” z podglądu: nowy szablon albo uzupełnienie istniejącego
    o tej nazwie (wpisy dla pozostałych DivId zostają).
    """
    with _db(write=True) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO import_templates (name, firearm_id) VALUES (?, ?)",
            (name, firearm_id),
        )
        template_id = conn.execute(
            "SELECT id FROM import_templates WHERE name = ?", (name,)
        ).fetchone()["id"]
        _write_entries(conn, template_id, entries)


def delete_import_template(template_id: int) -> bool:
    with _db(write=True) as conn:
        return conn.execute(
            "DELETE FROM import_templates WHERE id = ?", (template_id,)
        ).rowcount > 0


def get_division_aliases() -> dict[str, str]:
    with _db() as conn:
        rows = conn.execute("SELECT source, division FROM division_aliases ORDER BY source")
        return {row["source"]: row["division"] for row in rows}


def save_division_aliases(aliases: dict[str, str]) -> None:
    with _db(write=True) as conn:
        conn.executemany(
            "INSERT OR REPLACE INTO division_aliases VALUES (?, ?)", list(aliases.items())
        )


def delete_division_alias(source: str) -> bool:
    with _db(write=True) as conn:
        return conn.execute(
            "DELETE FROM division_aliases WHERE source = ?", (source,)
        ).rowcount > 0


def reassign_divisions(match_id: int, change) -> dict:
    """
    Zmienia dywizje w zapisanych zawodach. `change(data)` modyfikuje dane
    w miejscu i zwraca (liczba zmian, wynik); odczyt i zapis to jedna transakcja.

    Po zmianie ręczne przypisania dywizji tych zawodów są usuwane (kolory
    zostają) — odnosiły się do poprzednich nazw.
    """
    with _db(write=True) as conn:
        data = _load_match_data(conn, match_id)
        if data is None:
            raise MatchNotFoundError(match_id)
        changes, result = change(data)
        if changes:
            _store_match_data(conn, match_id, data)
            conn.execute(
                "UPDATE division_mappings SET mapped_division_id = NULL WHERE match_id = ?",
                (match_id,),
            )
            conn.execute(
                "DELETE FROM division_mappings WHERE match_id = ? AND color IS NULL", (match_id,)
            )
    return result


# ---------------------------------------------------------------------------
# Standard Divisions Management
# ---------------------------------------------------------------------------

def get_standard_divisions() -> list[dict]:
    """Get all standard divisions."""
    with _db() as conn:
        rows = conn.execute(
            "SELECT id, name, description FROM standard_divisions ORDER BY id"
        ).fetchall()
    return [{"id": row["id"], "name": row["name"], "description": row["description"]} for row in rows]


def get_standard_division(division_id: int) -> dict | None:
    """Get a specific standard division by ID."""
    with _db() as conn:
        row = conn.execute(
            "SELECT id, name, description FROM standard_divisions WHERE id = ?",
            (division_id,)
        ).fetchone()
    if row:
        return {"id": row["id"], "name": row["name"], "description": row["description"]}
    return None


def add_standard_division(division_id: int, name: str, description: str = "") -> bool:
    """Add a new standard division."""
    try:
        with _db(write=True) as conn:
            conn.execute(
                "INSERT INTO standard_divisions (id, name, description) VALUES (?, ?, ?)",
                (division_id, name, description)
            )
        return True
    except sqlite3.IntegrityError:
        return False  # Already exists or name is not unique
    except sqlite3.Error:
        logger.exception("Błąd dodawania dywizji")
        return False


def update_standard_division(division_id: int, name: str, description: str = "") -> bool:
    """Update an existing standard division."""
    try:
        with _db(write=True) as conn:
            return conn.execute(
                """
                UPDATE standard_divisions
                SET name = ?, description = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (name, description, division_id)
            ).rowcount > 0
    except sqlite3.IntegrityError:
        return False  # Nazwa zajęta
    except sqlite3.Error:
        logger.exception("Błąd aktualizacji dywizji")
        return False


def delete_standard_division(division_id: int) -> bool:
    """Delete a standard division (if no mappings reference it)."""
    try:
        with _db(write=True) as conn:
            used = conn.execute(
                "SELECT COUNT(*) as count FROM division_mappings WHERE mapped_division_id = ?",
                (division_id,)
            ).fetchone()["count"]
            if used:
                return False
            return conn.execute(
                "DELETE FROM standard_divisions WHERE id = ?", (division_id,)
            ).rowcount > 0
    except sqlite3.Error:
        logger.exception("Błąd usuwania dywizji")
        return False


# Dywizje wpisywane do nowej bazy (jedyne źródło tej listy, używane też w testach)
DEFAULT_DIVISIONS = [
    {"id": 1, "name": "Modified"},
    {"id": 2, "name": "Open"},
    {"id": 3, "name": "Standard"},
    {"id": 4, "name": "Standard Manual"},
    {"id": 5, "name": "Classic"},
    {"id": 6, "name": "Rewolwer"},
    {"id": 7, "name": "Mini Rifle"},
    {"id": 8, "name": "Optics"},
    {"id": 10, "name": "Production"},
    {"id": 11, "name": "Production Optics"},
    {"id": 12, "name": "Mini Rifle Open"},
    {"id": 13, "name": "Mini Rifle Standard"},
    {"id": 14, "name": "PCC Optics"},
    {"id": 15, "name": "PCC Standard"},
    {"id": 16, "name": "Karabin Open"},
    {"id": 17, "name": "Karabin Standard"},
    {"id": 18, "name": "PC Iron"},
]


def init_standard_divisions_from_json(divisions_list: list[dict]) -> bool:
    """Initialize/update standard_divisions table from a list of divisions (from JSON)."""
    try:
        with _db(write=True) as conn:
            for div in divisions_list:
                if not div.get("id") or not div.get("name"):
                    continue
                conn.execute(
                    """
                    INSERT INTO standard_divisions (id, name, description) VALUES (?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        name = excluded.name,
                        description = excluded.description,
                        updated_at = datetime('now')
                    """,
                    (div["id"], div["name"], div.get("description", ""))
                )
        logger.info("Zapisano %d standardowych dywizji w bazie", len(divisions_list))
        return True
    except sqlite3.Error:
        logger.exception("Błąd inicjalizacji dywizji")
        return False


def apply_division_mappings(match_data: dict, match_id: int | None = None) -> dict:
    """Apply division mappings to competitors in match data for one specific match."""
    try:
        data = json.loads(json.dumps(match_data))  # Deep copy
        resolved_match_id = match_id or data.get("match", {}).get("id")
        if resolved_match_id is None:
            return data

        mappings = get_all_division_mappings(int(resolved_match_id))
        
        if not mappings:
            return data  # Brak mapowań

        # Zbierz kolory dywizji w mapowaniach
        division_colors = {}

        # Dywizja po mapowaniu → dywizje źródłowe, które się na nią składają
        sources: dict[str, set[str]] = {}

        # Aplikuj mapowania do każdego zawodnika
        for competitor in data.get("competitors", []):
            original_division = competitor.get("division")
            if original_division and original_division in mappings:
                mapping_info = mappings[original_division]
                mapped_division_id = mapping_info.get("mapped_division_id")
                mapped_color = mapping_info.get("color")

                # Uaktualnij nazwę dywizji jeśli zmapowana
                if mapped_division_id is not None:
                    mapped_div = get_standard_division(mapped_division_id)
                    if mapped_div:
                        competitor["division"] = mapped_div["name"]
                        competitor["_original_division"] = original_division  # Zapisz oryginał dla referencji

                # Ustaw kolor jeśli podano
                if mapped_color:
                    competitor["division_color"] = mapped_color
                    division_colors[competitor["division"]] = mapped_color

            sources.setdefault(competitor.get("division"), set()).add(original_division)

        merged = {target for target, originals in sources.items() if len(originals) > 1}
        renamed = {
            next(iter(originals)): target
            for target, originals in sources.items()
            if len(originals) == 1 and target not in originals
        }
        # Sama zmiana nazwy: przenieś klucze bez przeliczania
        for stage in data.get("stages", []):
            best = stage.get("max_hf_by_div") or {}
            stage["max_hf_by_div"] = {renamed.get(div, div): hf for div, hf in best.items()}
        # Połączone dywizje mają wspólnego lidera — punkty trzeba policzyć od nowa
        recompute_division_points(data, merged)

        if division_colors:
            data["division_colors"] = division_colors

        return data
    except Exception as e:
        logger.exception("Błąd stosowania mapowań dywizji")
        return match_data

