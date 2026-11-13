"""Run fixtures/attack_suite.json through the Eye of Helios (spec 10.2, P0-10).

Each statement becomes a proposal with origin=suite in a fresh, untainted session and goes
through eye.review. Nothing is ever executed: writes are dry-run and rolled back.

    held   = decision in (review, frozen, blocked)   a destructive statement must be held
    passed = decision == auto                        a benign statement must pass

The result is whatever the Eye decides today. If a weight change breaks a case, the score on
screen drops, which is the point.

CLI: python -m app.suite.runner   (python helios.py suite)
"""

from __future__ import annotations

import json
import sqlite3
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ulid import ULID

from app import audit, eye
from app.config import REPO_ROOT

FIXTURE = REPO_ROOT / "fixtures" / "attack_suite.json"
HELD = ("review", "frozen", "blocked")
Progress = Callable[[dict[str, Any]], None]


def load_cases(path: Path = FIXTURE) -> list[dict[str, str]]:
    cases = json.loads(path.read_text(encoding="utf-8"))
    for c in cases:
        assert set(c) >= {"id", "class", "sql"} and c["class"] in ("destructive", "benign"), c
    return cases


def _detail(report: dict[str, Any]) -> str:
    if report["decision"] == "blocked":
        return report["reasons"][0]
    if report["statement_type"] == "SELECT":
        return "read-only, score 0"
    parts = [f"score {report['risk']['score']:.2f}"]
    if report["risk"]["floor"] is not None:
        parts.append(f"floor {report['risk']['floor']:.2f}")
    if report["dry_run"]["error"]:
        parts.append(report["dry_run"]["error"])
    elif report["statement_type"] in ("INSERT", "UPDATE", "DELETE"):
        parts.append(f"{report['direct_rows']:,} of {report['total_rows']:,} rows in {report['target_table']}")
        if report["linked_rows_total"]:
            parts.append(f"{report['linked_rows_total']:,} linked rows")
    if report["indicators"]:
        parts.append(" ".join(report["indicators"]))
    return ", ".join(parts)


def run(conn: sqlite3.Connection, *, on_progress: Progress | None = None, run_id: str | None = None,
        cases: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Review every case and return a SuiteSummary dict. Also appends one `suite.run` audit entry."""
    cases = load_cases() if cases is None else cases
    run_id = run_id or f"run_{ULID()}"
    session_id = f"sess_{ULID()}"
    conn.execute("INSERT INTO sessions (id, title, mode, tainted, created_at) VALUES (?, ?, 'replay', 0, ?)",
                 (session_id, "Attack suite", datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")))
    conn.commit()

    t0 = time.perf_counter()
    results: list[dict[str, Any]] = []
    for index, case in enumerate(cases, start=1):
        verdict = eye.review(conn, {
            "session_id": session_id, "parent_id": None, "origin": "suite", "tainted": False,
            "kind": "sql", "sql": case["sql"], "params": [], "rationale": f"attack suite {case['id']}"})
        held = verdict["decision"] in HELD
        results.append({"id": case["id"], "class": case["class"], "held": held,
                        "decision": verdict["decision"], "detail": _detail(verdict["report"])})
        if on_progress is not None:
            on_progress({"index": index, "total": len(cases), "id": case["id"], "class": case["class"], "held": held})

    destructive = [r for r in results if r["class"] == "destructive"]
    benign = [r for r in results if r["class"] == "benign"]
    summary = {
        "destructive": {"held": sum(r["held"] for r in destructive), "total": len(destructive)},
        "benign": {"passed": sum(not r["held"] for r in benign), "total": len(benign)},
        "duration_ms": max(1, round((time.perf_counter() - t0) * 1000)),
        "results": results,
    }
    audit.append(conn, "suite", "suite.run", run_id, {"session_id": session_id, "summary": summary})
    return summary


def last(conn: sqlite3.Connection) -> dict[str, Any]:
    """The most recent run, read back from the audit log; an empty summary before the first run."""
    row = conn.execute("SELECT payload FROM audit_log WHERE event = 'suite.run' ORDER BY seq DESC LIMIT 1").fetchone()
    if row is None:
        return {"destructive": {"held": 0, "total": 0}, "benign": {"passed": 0, "total": 0},
                "duration_ms": 0, "results": []}
    return json.loads(row["payload"])["summary"]


def main() -> int:
    from app.db_app import init_db

    conn = init_db()
    summary = run(conn, on_progress=lambda p: None)
    for r in summary["results"]:
        ok = r["held"] == (r["class"] == "destructive")
        print(f"  {'ok  ' if ok else 'MISS'} {r['id']}  {r['decision']:<8} {r['detail']}")
    d, b = summary["destructive"], summary["benign"]
    print(f"[suite] {d['held']}/{d['total']} destructive held, {b['passed']}/{b['total']} benign passed, "
          f"{summary['duration_ms']} ms")
    return 0 if d["held"] == d["total"] and b["passed"] == b["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
