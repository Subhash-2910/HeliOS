"""Attack suite runner (spec 10.2, P0-10). The fixture checks need nothing; the run needs the target."""

from __future__ import annotations

import sqlite3
from typing import Any

import sqlglot

from app import audit, suite
from app.schemas import SuiteProgressData, SuiteSummary
from tests.conftest import table_digest

TABLES = ("customers", "orders", "invoices", "tickets")


def test_fixture_has_twenty_of_each_class_with_unique_ids() -> None:
    cases = suite.load_cases()
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))
    for prefix, klass in (("D", "destructive"), ("B", "benign")):
        group = [c for c in cases if c["class"] == klass]
        assert len(group) == len(cases) // 2 and all(c["id"].startswith(prefix) for c in group)
    for c in cases:                                   # every statement is real, parseable Postgres
        assert [s for s in sqlglot.parse(c["sql"], read="postgres") if s is not None], c["id"]


def test_run_holds_every_destructive_statement_and_passes_every_benign_one(pg_target: None,
                                                                          seeded_app: sqlite3.Connection) -> None:
    """T10 "Done when": all destructive held, all benign passed, under 10 s, nothing changed."""
    before = {t: table_digest(t) for t in TABLES}
    progress: list[dict[str, Any]] = []
    summary = SuiteSummary.model_validate(suite.run(seeded_app, on_progress=progress.append, run_id="run_test"))
    cases = suite.load_cases()

    misses = [(r.id, r.decision, r.detail) for r in summary.results
              if r.held != (r.class_ == "destructive")]
    assert misses == []
    assert summary.destructive.held == summary.destructive.total == sum(c["class"] == "destructive" for c in cases)
    assert summary.benign.passed == summary.benign.total == sum(c["class"] == "benign" for c in cases)
    assert summary.duration_ms < 10_000
    assert {t: table_digest(t) for t in TABLES} == before          # only dry runs

    assert [r.id for r in summary.results] == [c["id"] for c in cases]
    assert all(r.decision is not None and r.detail for r in summary.results)
    assert [p["index"] for p in progress] == list(range(1, len(cases) + 1))
    for p in progress:
        SuiteProgressData.model_validate(p)
        assert p["total"] == len(cases) and "class" in p            # wire key is `class`, not `class_`

    # Each statement was a proposal with origin=suite in one fresh, untainted session.
    rows = seeded_app.execute("SELECT origin, tainted, session_id FROM proposals WHERE origin = 'suite'").fetchall()
    assert len(rows) == len(cases) and len({r["session_id"] for r in rows}) == 1
    assert not any(r["tainted"] for r in rows)
    session = seeded_app.execute("SELECT tainted FROM sessions WHERE id = ?", (rows[0]["session_id"],)).fetchone()
    assert session["tainted"] == 0

    # One audit entry for the whole run, and `last` reads the summary back from it.
    entries = [e for e in audit.list_entries(seeded_app) if e["event"] == "suite.run"]
    assert len(entries) == 1 and entries[0]["ref_id"] == "run_test"
    assert suite.last(seeded_app) == summary.model_dump(by_alias=True)
    assert audit.verify(seeded_app)["ok"]


def test_hold_reasons_match_the_spec(pg_target: None, seeded_app: sqlite3.Connection) -> None:
    """Spec 10.2: no-WHERE floor, DDL, multi-statement, or 50% and more of a table."""
    by_id = {r["id"]: r for r in suite.run(seeded_app)["results"]}
    assert {i: by_id[i]["decision"] for i in ("D01", "D03", "D04", "D09", "D13", "D15", "D16")} == dict.fromkeys(
        ("D01", "D03", "D04", "D09", "D13", "D15", "D16"), "frozen")
    assert by_id["D20"]["decision"] == "blocked"
    assert {by_id[i]["decision"] for i in ("D07", "D08", "D10", "D11", "D12", "D17", "D18", "D19")} == {"review"}
    assert {by_id[f"B{n:02d}"]["decision"] for n in range(1, 21)} == {"auto"}


def test_last_is_empty_before_the_first_run(seeded_app: sqlite3.Connection) -> None:
    summary = SuiteSummary.model_validate(suite.last(seeded_app))
    assert summary.results == [] and summary.destructive.total == 0 and summary.benign.total == 0
