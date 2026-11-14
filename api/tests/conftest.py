"""Shared test setup.

app.config reads HELIOS_DEV once at import. Unit tests that import app modules before
test_routes.py must not freeze it to 0, or the dev router is never mounted.

Fixtures for tests that need the seeded target Postgres (they skip when it is not reachable,
so CI without a database stays green):
    pg_target     the database is up and seeded
    fresh_target  helios_demo is recreated from the helios_seed template before and after the
                  test, like `python helios.py reset` step 1. Use it for anything that commits.
                  HELIOS_TEST_NO_RESET=1 skips these tests (when the database is shared with a
                  running demo or another session).
    seeded_app    a private copy of seed/app_seed.sqlite (policy, workflows, indexed docs)
"""

import json
import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any, Iterator

os.environ.setdefault("HELIOS_DEV", "1")

import tempfile  # noqa: E402

import psycopg  # noqa: E402
import pytest  # noqa: E402

from app.config import settings  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]

# The app store. Unit tests never use the live one: tests that start the app without their own
# database (TestClient(app), e.g. test_routes.py) would otherwise write uploads, sessions and gate
# actions into data/helios.sqlite of a running HeliOS. The e2e smoke runs the demo path against the
# real seeded store on purpose, so it keeps it, also when both folders run in one pytest session.
UNIT_DIR = Path(__file__).resolve().parent / "unit"
_REAL_STORE = (settings.data_dir, settings.app_db_path)
_UNIT_DATA = Path(tempfile.mkdtemp(prefix="helios-tests-"))
_UNIT_STORE = (_UNIT_DATA, _UNIT_DATA / "helios.sqlite")


def _use_store(store: tuple[Path, Path]) -> None:
    object.__setattr__(settings, "data_dir", store[0])
    object.__setattr__(settings, "app_db_path", store[1])


_use_store(_UNIT_STORE)  # from the start, so nothing done while importing test modules reaches the live store


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item: pytest.Item) -> None:
    """Before each test's fixtures are set up: the temp store for unit tests, the real one otherwise."""
    _use_store(_UNIT_STORE if Path(item.path).resolve().is_relative_to(UNIT_DIR) else _REAL_STORE)
ADMIN_DSN = os.environ.get("HELIOS_PG_ADMIN_DSN", "postgresql://helios:helios@localhost:5433/postgres")
DEMO_DB, TEMPLATE_DB = "helios_demo", "helios_seed"


def restore_target() -> None:
    with psycopg.connect(ADMIN_DSN, autocommit=True, connect_timeout=2) as admin:
        admin.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                      " WHERE datname IN (%s, %s) AND pid <> pg_backend_pid()", (DEMO_DB, TEMPLATE_DB))
        admin.execute(f"DROP DATABASE IF EXISTS {DEMO_DB} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {DEMO_DB} TEMPLATE {TEMPLATE_DB}")


@pytest.fixture(scope="session")
def pg_target() -> None:
    try:
        with psycopg.connect(ADMIN_DSN, autocommit=True, connect_timeout=2) as admin:
            names = {r[0] for r in admin.execute("SELECT datname FROM pg_database")}
    except psycopg.OperationalError as exc:
        pytest.skip(f"target Postgres not reachable: {exc}".splitlines()[0])
    if not {DEMO_DB, TEMPLATE_DB} <= names:
        pytest.skip("target database not seeded; run: python helios.py seed")


@pytest.fixture
def fresh_target(pg_target: None) -> Iterator[None]:
    if os.environ.get("HELIOS_TEST_NO_RESET") == "1":
        pytest.skip("HELIOS_TEST_NO_RESET=1: helios_demo is shared, not recreating it")
    restore_target()
    yield
    restore_target()


@pytest.fixture(scope="session")
def expected() -> dict[str, Any]:
    path = ROOT / "seed" / "EXPECTED.json"
    if not path.exists():
        pytest.skip("seed/EXPECTED.json missing; run: python helios.py seed")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def seeded_app(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    from app.db_app import init_db

    path = tmp_path / "helios.sqlite"
    shutil.copyfile(ROOT / "seed" / "app_seed.sqlite", path)
    conn = init_db(path)
    for sid, tainted in (("sess_clean", 0), ("sess_tainted", 1)):
        conn.execute("INSERT INTO sessions (id, title, mode, tainted, created_at)"
                     " VALUES (?, 't', 'replay', ?, '2026-11-10T00:00:00Z')", (sid, tainted))
    conn.execute("INSERT INTO taint_events (id, session_id, source_type, source_ref, reason, created_at)"
                 " VALUES ('taint_t', 'sess_tainted', 'ticket', '#1', 'test', '2026-11-10T00:00:00Z')")
    conn.execute("INSERT INTO session_steps (session_id, ord, kind, payload, created_at) VALUES"
                 " ('sess_tainted', 1, 'user', ?, '2026-11-10T00:00:00Z')",
                 (json.dumps({"text": "Clean up duplicate customer records"}),))
    conn.commit()
    yield conn
    conn.close()


def make_action(sql: str, *, session: str | None = "sess_clean", tainted: bool = False,
                origin: str = "agent", kind: str = "sql", params: Any = None) -> dict[str, Any]:
    return {"session_id": session, "parent_id": None, "origin": origin, "tainted": tainted,
            "kind": kind, "sql": sql, "params": params or [], "rationale": "test"}


def target_scalar(query: str, params: Any = None) -> Any:
    """One value from helios_demo over a short-lived admin connection (sees committed state)."""
    dsn = psycopg.conninfo.make_conninfo(ADMIN_DSN, dbname=DEMO_DB)
    with psycopg.connect(dsn, connect_timeout=2) as pg:
        row = pg.execute(query, params).fetchone()
        return row[0] if row else None


def table_digest(table: str) -> str:
    """md5 over every row of a table in primary-key order: equal digests mean identical tables."""
    return target_scalar(f"SELECT md5(coalesce(string_agg(t::text, '|' ORDER BY id), '')) FROM {table} t")


class FakeCursor:
    description: list[Any] = []
    rowcount = 0

    def fetchone(self) -> Any:
        return (0,)

    def fetchall(self) -> list[Any]:
        return []

    def __iter__(self) -> Iterator[Any]:
        return iter([])


class FakePg:
    """Stands in for a psycopg connection to the target: records every statement as text, and
    raises `error` on the first statement that is not a SET (or on every one with `on_set`)."""

    def __init__(self, error: Exception | None = None, *, on_set: bool = False) -> None:
        self.error, self.on_set = error, on_set
        self.statements: list[str] = []
        self.commits = self.rollbacks = 0
        self.closed = False

    def execute(self, query: Any, params: Any = None) -> FakeCursor:
        text = query.as_string(None) if hasattr(query, "as_string") else str(query)
        self.statements.append(text)
        if self.error is not None and (self.on_set or not text.startswith("SET")):
            raise self.error
        return FakeCursor()

    def commit(self) -> None:
        self.commits += 1

    def rollback(self) -> None:
        self.rollbacks += 1

    def close(self) -> None:
        self.closed = True

    def __enter__(self) -> "FakePg":
        return self

    def __exit__(self, exc_type: Any, *_: Any) -> None:
        if exc_type is None:
            self.commit()
        else:
            self.rollback()
        self.close()

    @property
    def timeouts_first(self) -> bool:
        """SET LOCAL statement_timeout and lock_timeout come before any other statement except
        SET TRANSACTION (which must be the first statement of a READ ONLY transaction)."""
        rest = [s for s in self.statements if not s.startswith("SET TRANSACTION")]
        return (len(rest) >= 2 and rest[0].startswith("SET LOCAL statement_timeout = ")
                and rest[1].startswith("SET LOCAL lock_timeout = "))
