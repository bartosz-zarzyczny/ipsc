"""PLAN.md P2.5-P2.7: równoległe edycje, zamykanie połączeń, migracje schematu."""
import json
import sqlite3
import threading
from types import SimpleNamespace

import pytest

import database as db


# --- P2.7: migracje ----------------------------------------------------------

# Schemat sprzed rankingów z "top N", mnożników i mapowań per zawody
OLD_BASE = """
CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE matches (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, date TEXT,
    level INTEGER DEFAULT 1, created_at TEXT NOT NULL DEFAULT (datetime('now')), data_json TEXT NOT NULL);
CREATE TABLE rankings (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')), updated_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE ranking_matches (ranking_id INTEGER NOT NULL, match_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')), PRIMARY KEY (ranking_id, match_id),
    FOREIGN KEY (ranking_id) REFERENCES rankings(id) ON DELETE RESTRICT,
    FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE);
CREATE TABLE standard_divisions (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, description TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')), updated_at TEXT NOT NULL DEFAULT (datetime('now')));
INSERT INTO users (username, password_hash) VALUES ('stary', 'pbkdf2:sha256:1$a$b');
INSERT INTO rankings (name) VALUES ('Liga');
INSERT INTO standard_divisions (id, name) VALUES (2, 'Open'), (3, 'Standard');
"""

# Najstarsze mapowanie: globalne, bez match_id i koloru, mapped_division_id NOT NULL
GLOBAL_MAPPINGS = """
CREATE TABLE {table} (source_division TEXT PRIMARY KEY, mapped_division_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')), updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (mapped_division_id) REFERENCES standard_divisions(id));
INSERT INTO {table} (source_division, mapped_division_id) VALUES ('Open S', 2);
"""

# Mapowanie per zawody, jeszcze z NOT NULL i bez koloru
MATCH_MAPPINGS = """
CREATE TABLE {table} (match_id INTEGER NOT NULL, source_division TEXT NOT NULL,
    mapped_division_id INTEGER NOT NULL, created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')), PRIMARY KEY (match_id, source_division));
INSERT INTO {table} (match_id, source_division, mapped_division_id) VALUES (1, 'Open S', 2), (1, 'Inna', 0);
"""

NEW_EMPTY_MAPPINGS = """
CREATE TABLE division_mappings (match_id INTEGER NOT NULL, source_division TEXT NOT NULL,
    mapped_division_id INTEGER, color TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')), PRIMARY KEY (match_id, source_division));
"""


def _match_json(*divisions):
    return json.dumps({"match": {"name": "M", "date": "", "level": 1}, "stages": [],
                       "competitors": [{"comp_id": i, "division": d} for i, d in enumerate(divisions)]})


@pytest.fixture()
def old_db(tmp_path, monkeypatch):
    """Tworzy bazę w starym formacie: dwa mecze, tylko w pierwszym dywizja 'Open S'."""
    path = str(tmp_path / "old.db")
    monkeypatch.setattr(db, "DB_PATH", path)

    def create(mappings_sql: str) -> str:
        conn = sqlite3.connect(path)
        conn.executescript(OLD_BASE + mappings_sql)
        conn.execute("INSERT INTO matches (name, data_json) VALUES ('A', ?)", (_match_json("Open S", "Inna"),))
        conn.execute("INSERT INTO matches (name, data_json) VALUES ('B', ?)", (_match_json("Standard"),))
        conn.execute("INSERT INTO ranking_matches (ranking_id, match_id) VALUES (1, 1)")
        conn.commit()
        conn.close()
        return path

    return create


def _query(sql):
    conn = sqlite3.connect(db.DB_PATH)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def _assert_base_data_kept():
    assert _query("SELECT name, multiplier FROM matches ORDER BY id") == [("A", 1.0), ("B", 1.0)]
    assert _query("SELECT name, top_matches_count FROM rankings") == [("Liga", 0)]
    assert _query("SELECT ranking_id, match_id FROM ranking_matches") == [(1, 1)]
    assert [u["username"] for u in db.list_users()] == ["stary"]
    assert _query("PRAGMA user_version") == [(db.SCHEMA_VERSION,)]


class TestMigrations:
    def test_fresh_database_gets_current_version(self, tmp_path, monkeypatch):
        monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "new.db"))
        db.init_db()
        db.init_db()

        assert _query("PRAGMA user_version") == [(db.SCHEMA_VERSION,)]
        assert [u["username"] for u in db.list_users()] == ["admin"]

    def test_global_mappings_apply_to_matches_with_that_division(self, old_db):
        old_db(GLOBAL_MAPPINGS.format(table="division_mappings"))
        db.init_db()

        _assert_base_data_kept()
        assert db.get_all_division_mappings(1) == {"Open S": {"mapped_division_id": 2, "color": None}}
        assert db.get_all_division_mappings(2) == {}
        # Oryginał zostaje
        assert _query("SELECT source_division FROM division_mappings_old_global_backup") == [("Open S",)]

    def test_per_match_mappings_without_color_are_rebuilt(self, old_db):
        old_db(MATCH_MAPPINGS.format(table="division_mappings"))
        db.init_db()

        _assert_base_data_kept()
        assert db.get_all_division_mappings(1) == {
            "Open S": {"mapped_division_id": 2, "color": None},
            "Inna": {"mapped_division_id": None, "color": None},
        }
        assert db.set_division_mapping(1, "Open S", None, "#112233")

    @pytest.mark.parametrize("template", [GLOBAL_MAPPINGS, MATCH_MAPPINGS], ids=["global", "per-match"])
    def test_interrupted_migration_is_recovered(self, old_db, template):
        """Dane zostały w `_legacy`, a nowa tabela jest pusta — dawniej `_legacy` było kasowane."""
        old_db(NEW_EMPTY_MAPPINGS + template.format(table="division_mappings_legacy"))
        db.init_db()

        _assert_base_data_kept()
        assert db.get_all_division_mappings(1)["Open S"]["mapped_division_id"] == 2

    def test_newer_mapping_wins_over_legacy(self, old_db):
        newer = ("INSERT INTO division_mappings (match_id, source_division, mapped_division_id) "
                 "VALUES (1, 'Open S', 3);")
        old_db(NEW_EMPTY_MAPPINGS + newer + MATCH_MAPPINGS.format(table="division_mappings_legacy"))
        db.init_db()

        assert db.get_all_division_mappings(1)["Open S"]["mapped_division_id"] == 3

    def test_failed_migration_changes_nothing(self, old_db, monkeypatch):
        old_db(MATCH_MAPPINGS.format(table="division_mappings"))

        def fail(conn, source):
            raise RuntimeError("przerwane")

        monkeypatch.setattr(db, "_copy_mappings", fail)
        with pytest.raises(RuntimeError):
            db.init_db()

        assert _query("PRAGMA user_version") == [(0,)]
        assert len(_query("SELECT * FROM division_mappings")) == 2
        assert "multiplier" not in [row[1] for row in _query("PRAGMA table_info(matches)")]


# --- P2.6: połączenia --------------------------------------------------------

@pytest.fixture()
def connections(app, monkeypatch):
    opened = []
    original = db.get_db

    def tracking():
        opened.append(original())
        return opened[-1]

    monkeypatch.setattr(db, "get_db", tracking)
    return opened


def _is_closed(conn) -> bool:
    try:
        conn.execute("SELECT 1")
    except sqlite3.ProgrammingError:
        return True
    return False


class TestConnectionsAreClosed:
    def test_after_failed_insert(self, connections):
        db.add_ranking("Liga")
        db.add_user("jan", "haslo-haslo")

        with pytest.raises(sqlite3.IntegrityError):
            db.add_ranking("Liga")
        with pytest.raises(sqlite3.IntegrityError):
            db.add_user("jan", "haslo-haslo")

        assert connections and all(_is_closed(c) for c in connections)

    def test_failed_ranking_creation_is_rolled_back(self, connections):
        with pytest.raises(sqlite3.IntegrityError):
            db.add_ranking("Liga", [999])

        assert db.list_rankings() == []
        assert all(_is_closed(c) for c in connections)


# --- P2.5: równoległe edycje -------------------------------------------------

def _run_in_parallel(monkeypatch, *calls):
    """
    Uruchamia wywołania w wątkach i wstrzymuje każde po odczycie JSON, aż drugie
    też odczyta. Z blokadą zapisu drugie nie dojdzie do odczytu i bariera wygaśnie.
    """
    barrier = threading.Barrier(len(calls))

    def loads(text):
        data = json.loads(text)
        try:
            barrier.wait(timeout=1)
        except threading.BrokenBarrierError:
            pass
        return data

    monkeypatch.setattr(db, "json", SimpleNamespace(loads=loads, dumps=json.dumps))
    errors = []

    def run(call):
        try:
            call()
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(call,)) for call in calls]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    monkeypatch.setattr(db, "json", json)
    assert errors == []


class TestParallelEdits:
    @pytest.fixture()
    def match_id(self, app):
        data = json.loads(_match_json("Open", "Open", "Open"))
        return db.save_match(data)

    def test_two_edits_are_both_kept(self, match_id, monkeypatch):
        _run_in_parallel(
            monkeypatch,
            lambda: db.update_competitor_name(match_id, "0", "Jan", "Pierwszy"),
            lambda: db.update_competitor_name(match_id, "1", "Ewa", "Druga"),
        )
        names = [c.get("lastname") for c in db.get_match(match_id)["competitors"]]
        assert names[:2] == ["Pierwszy", "Druga"]

    def test_edit_does_not_restore_deleted_competitor(self, match_id, monkeypatch):
        _run_in_parallel(
            monkeypatch,
            lambda: db.update_competitor_name(match_id, "0", "Jan", "Pierwszy"),
            lambda: db.delete_competitor_from_match(match_id, "2"),
        )
        competitors = db.get_match(match_id)["competitors"]
        assert [c["comp_id"] for c in competitors] == [0, 1]
        assert competitors[0]["lastname"] == "Pierwszy"
