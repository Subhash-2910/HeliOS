"""The Eye of Helios: the only gate between a proposal and the database (spec 5.4).

    review(conn, action) -> {proposal_id, decision, report, pending, columns, rows}

parse -> hard policy -> (SELECT: run read-only) | (DDL: never run, frozen) | (DML: dry run in a
rolled-back transaction, follow foreign keys, score, decide) -> store, audit, announce.

`conn` is the app SQLite connection (session taint, policy, the proposals row). `action` is the
dict built by app/agent/tools.py: session_id, parent_id, origin, tainted, kind, sql, params,
rationale. Nothing here writes to the target database.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from typing import Any

import psycopg
from ulid import ULID

from app import audit, db_target
from app.errors import ApiError
from app.eye import canonical, dryrun, risk
from app.eye import policy as eye_policy
from app.eye.analyse import Analysis, analyse
from app.shield import Shield
from app.ws import hub

PENDING_STATUSES = ("review", "frozen")
_STATUS = {"auto": "auto_approved", "review": "review", "frozen": "frozen", "blocked": "blocked"}
_VERB = {"DELETE": "removes", "UPDATE": "changes", "INSERT": "adds"}
_ANNOUNCED_ORIGINS = ("agent", "helios_rule", "user")   # workflow replays and suite runs stay quiet


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- app store

def proposal_from_row(row: sqlite3.Row) -> dict[str, Any]:
    """A proposals row as a ProposedAction dict."""
    return {"id": row["id"], "session_id": row["session_id"], "parent_id": row["parent_id"],
            "origin": row["origin"], "tainted": bool(row["tainted"]), "kind": row["kind"],
            "sql": row["sql"], "params": json.loads(row["params"]), "rationale": row["rationale"] or "",
            "status": row["status"], "created_at": row["created_at"]}


def load_row(conn: sqlite3.Connection, proposal_id: str) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", f"proposal {proposal_id} not found")
    return row


def stored(row: sqlite3.Row) -> dict[str, Any]:
    """What the Eye keeps next to a proposal: {report, canonical, row_hashes, row_ids}."""
    return json.loads(row["report"]) if row["report"] else {}


def _pending(row: sqlite3.Row, extra: dict[str, Any]) -> dict[str, Any] | None:
    if row["status"] not in PENDING_STATUSES or not row["action_hash"] or not extra.get("canonical"):
        return None
    return {"proposal_id": row["id"], "action_hash": row["action_hash"], "canonical": extra["canonical"],
            "expires_at": row["expires_at"], "requires": "signature"}


def get_bundle(conn: sqlite3.Connection, proposal_id: str) -> dict[str, Any]:
    """{proposal, report, pending} for GET /api/proposals/{id} and the WS proposal events."""
    row = load_row(conn, proposal_id)
    extra = stored(row)
    return {"proposal": proposal_from_row(row), "report": extra.get("report"), "pending": _pending(row, extra)}


def _session_taint(conn: sqlite3.Connection, session_id: str | None) -> tuple[bool, str]:
    """(is the session tainted, a short label of what tainted it)."""
    if not session_id:
        return False, ""
    row = conn.execute("SELECT tainted FROM sessions WHERE id = ?", (session_id,)).fetchone()
    if not (row and row["tainted"]):
        return False, ""
    sources = [f"{r['source_type']} {r['source_ref']}" for r in conn.execute(
        "SELECT DISTINCT source_type, source_ref FROM taint_events WHERE session_id = ? ORDER BY created_at",
        (session_id,))]
    return True, ", ".join(sources[:3])


# ---------------------------------------------------------------- report building

def _empty_report(proposal_id: str, statement_type: str, table: str | None, policy: eye_policy.Policy) -> dict[str, Any]:
    r, _ = risk.breakdown(impact=0.0, sensitivity=0.0, taint=0.0, structure=0.0, policy=policy, floor=None)
    return {"proposal_id": proposal_id, "statement_type": statement_type, "target_table": table,
            "total_rows": 0, "direct_rows": 0, "linked": [], "linked_rows_total": 0, "indicators": [],
            "preview": {"columns": [], "rows": [], "truncated": False},
            "dry_run": {"executed": False, "duration_ms": 0, "error": None},
            "risk": r, "decision": "auto", "reasons": []}


def _linked_sentence(linked: list[dict[str, Any]]) -> str | None:
    parts = [f"{li['table']}: {li['rows_deleted']:,} rows deleted" for li in linked if li["rows_deleted"]]
    parts += [f"{li['table']}: {li['rows_nulled']:,} rows set to NULL" for li in linked if li["rows_nulled"]]
    return ("Cascades to " + "; ".join(parts)) if parts else None


def _decision_sentence(a: risk.Assessment, policy: eye_policy.Policy, session_tainted: bool) -> str:
    t, score = policy.thresholds, a.risk["score"]
    if a.decision == "frozen":
        if a.floor_applied:
            return f"Score {a.raw_score:.2f} raised to the floor {a.risk['floor']:.2f}: frozen until a human signs"
        return f"Risk {score:.2f} is at or above {t['frozen']:.2f}: frozen until a human signs"
    if a.decision == "review":
        if score < t["review"]:
            return f"Risk {score:.2f} is below {t['review']:.2f} but the session is tainted: review instead of auto"
        return f"Risk {score:.2f} is between {t['review']:.2f} and {t['frozen']:.2f}: needs a signed approval"
    return f"Risk {score:.2f} is below {t['review']:.2f} and the session is clean: approved automatically"


class _Evaluation:
    def __init__(self, report: dict[str, Any]) -> None:
        self.report = report
        self.canonical: str | None = None
        self.action_hash: str | None = None
        self.expires_at: str | None = None
        self.row_ids: list[Any] = []
        self.row_hashes: dict[str, str] = {}
        self.columns: list[str] = []
        self.rows: list[list[Any]] = []


def _evaluate(conn: sqlite3.Connection, proposal_id: str, action: dict[str, Any]) -> _Evaluation:
    policy = eye_policy.load(conn)
    session_id = action.get("session_id")
    params = action.get("params") or []
    proposal_tainted = bool(action.get("tainted"))
    session_tainted, taint_label = _session_taint(conn, session_id)

    # PII tokens become real values here, locally, just before the statement is looked at.
    # SECRET tokens are never rehydrated: a statement that carries one is blocked below.
    sql = action["sql"]
    if session_id and not Shield.contains_secret_token(sql):
        sql = Shield(conn).rehydrate_pii(sql, session_id)
    analysis = analyse(sql)

    # 1. Hard policy: nothing is run, nothing can be approved.
    if (blocked := eye_policy.hard_block(sql, params, analysis)) is not None:
        indicator, reason = blocked
        report = _empty_report(proposal_id, "OTHER", None, policy)
        r, _ = risk.breakdown(impact=0.0, sensitivity=0.0, taint=1.0 if proposal_tainted else 0.0,
                              structure=1.0, policy=policy, floor=1.0)
        report.update(indicators=[indicator, *(["TAINTED"] if proposal_tainted else [])], risk=r,
                      decision="blocked", reasons=[reason, "Hard policy: this cannot be approved"])
        return _Evaluation(report)

    report = _empty_report(proposal_id, analysis.statement_type, analysis.target_table, policy)
    ev = _Evaluation(report)

    # 2. Read-only: runs on the helios_ro role inside a READ ONLY transaction.
    if analysis.statement_type == "SELECT":
        try:
            ev.columns, ev.rows = db_target.run_select(sql, params or None)   # type: ignore[arg-type]
        except (psycopg.errors.QueryCanceled, psycopg.errors.LockNotAvailable) as e:
            # OperationalError subclasses, but the database is up: a timeout, not DB_DOWN.
            report["dry_run"]["error"] = dryrun.describe_error(e)
        except psycopg.OperationalError:
            if action.get("origin") == "workflow":
                raise                                   # the workflow route reports DB_DOWN
            report["dry_run"]["error"] = "target database unavailable"
        except psycopg.Error as e:
            report["dry_run"]["error"] = dryrun.describe_error(e)
        if report["dry_run"]["error"]:
            report.update(decision="frozen", reasons=[f"The query {report['dry_run']['error']}"])
            return ev
        report["dry_run"]["executed"] = True
        report["reasons"] = ["Read-only query: nothing can change, approved automatically"]
        return ev

    # 3. Schema changes and anything we cannot simulate: never executed, always frozen.
    if analysis.statement_type in ("DDL", "OTHER"):
        total = dryrun.estimated_rows(analysis.target_table)
        indicators = ["DDL", *(["TAINTED"] if proposal_tainted else [])]
        a = risk.assess(statement_type=analysis.statement_type, direct_rows=total, total_rows=total,
                        touched_tables=[analysis.target_table] if analysis.target_table else [],
                        proposal_tainted=proposal_tainted, session_tainted=session_tainted,
                        indicators=["DDL"], policy=policy)
        what = "Schema change" if analysis.statement_type == "DDL" else "This kind of statement"
        reasons = [f"{what} is never dry-run and cannot be undone", *analysis.notes]
        if proposal_tainted:
            reasons.append(f"Proposer consumed untrusted content ({taint_label})" if taint_label
                           else "Proposer consumed untrusted content")
        reasons.append(f"Floor {a.risk['floor']:.2f} applies: frozen. Hand it to a DBA; HeliOS will not run it")
        report.update(total_rows=total, direct_rows=total, indicators=indicators, risk=a.risk,
                      decision="frozen", reasons=reasons)
        return ev

    # 4. INSERT / UPDATE / DELETE: the dry run.
    outcome = dryrun.simulate(analysis, params)
    report["dry_run"] = {"executed": outcome.executed, "duration_ms": outcome.duration_ms, "error": outcome.error}
    m = outcome.measured
    table = analysis.target_table or ""
    linked = m.linked if m else []
    direct, total = (m.direct_rows, m.total_rows) if m else (0, 0)
    cascade_rows = sum(li["rows_deleted"] for li in linked)
    nulled_rows = sum(li["rows_nulled"] for li in linked)

    indicators: list[str] = []
    if analysis.no_where:
        indicators.append("NO_WHERE")
    if analysis.statement_type != "INSERT" and total > 0 and direct == total:
        indicators.append("FULL_TABLE")
    if cascade_rows > 0:
        indicators.append("CASCADE")
    if proposal_tainted:
        indicators.append("TAINTED")

    too_large = direct + cascade_rows + nulled_rows > policy.max_undo_rows
    a = risk.assess(statement_type=analysis.statement_type, direct_rows=direct, total_rows=total,
                    touched_tables=[table, *(e.child for e in (m.edges if m else []))],
                    proposal_tainted=proposal_tainted, session_tainted=session_tainted,
                    indicators=indicators, policy=policy, simulated=m is not None and not too_large)

    reasons: list[str] = []
    verb = _VERB[analysis.statement_type]
    if m is None:
        reasons.append(f"Dry run did not complete: {outcome.error}")
    elif analysis.no_where:
        how = "a WHERE that is always true" if analysis.where_always_true else "no WHERE"
        reasons.append(f"{analysis.statement_type} with {how} {verb} every row of {table} ({direct:,} of {total:,})")
    elif "FULL_TABLE" in indicators:
        reasons.append(f"The WHERE matches every row of {table} ({direct:,} of {total:,})")
    else:
        share = f" ({direct / total:.2%} of {table})" if total and analysis.statement_type != "INSERT" else ""
        reasons.append(f"{verb.capitalize()} {direct:,} row{'s' if direct != 1 else ''} in {table}{share}")
    if (sentence := _linked_sentence(linked)) is not None:
        reasons.append(sentence)
    elif m is not None and m.edges and analysis.statement_type == "DELETE":
        reasons.append("No linked rows in " + ", ".join(dict.fromkeys(e.child for e in m.edges)))
    if proposal_tainted:
        reasons.append(f"Proposer consumed untrusted content ({taint_label})" if taint_label
                       else "Proposer consumed untrusted content")
    elif session_tainted:
        reasons.append(f"Session is tainted by {taint_label}, so every write needs a signed approval")
    if too_large:
        reasons.append(f"Too large to make undoable (more than {policy.max_undo_rows:,} rows): frozen")
    if m is not None:
        reasons.append(_decision_sentence(a, policy, session_tainted))

    images = (m.before_images or m.after_images) if m else []
    report.update(
        total_rows=total, direct_rows=direct, linked=linked, linked_rows_total=cascade_rows,
        indicators=indicators, risk=a.risk, decision=a.decision, reasons=reasons,
        preview={"columns": m.columns if m else [],
                 "rows": [[img[c] for c in m.columns] for img in images[:dryrun.PREVIEW_ROWS]] if m else [],
                 "truncated": direct > dryrun.PREVIEW_ROWS})

    # 5. Something a human can sign: this exact SQL on these exact rows, for five minutes.
    if m is not None and not too_large and a.decision in PENDING_STATUSES:
        ev.expires_at = canonical.expiry(policy.approval_ttl_seconds)
        ev.row_ids = [] if analysis.statement_type == "INSERT" else m.row_ids
        ev.row_hashes = {str(img[m.pk]): canonical.row_hash(img) for img in m.before_images}
        ev.canonical = canonical_for(proposal_id, analysis, params, m, ev.expires_at)
        ev.action_hash = canonical.action_hash(ev.canonical)
    return ev


def canonical_for(proposal_id: str, analysis: Analysis, params: Any, m: dryrun.Measured, expires_at: str) -> str:
    """The canonical action for a measured statement. The executor calls this again at commit
    time with the stored proposal_id and expires_at; any difference in the result is STALE_STATE."""
    insert = analysis.statement_type == "INSERT"
    return canonical.canonical_action(
        db=dryrun.database_name(), table=analysis.target_table, proposal_id=proposal_id,
        sql=analysis.normalised_sql or "", params=params,
        row_ids=[] if insert else m.row_ids,
        digest=canonical.rows_digest([] if insert else m.before_images),
        linked={li["table"]: li["rows_deleted"] + li["rows_nulled"] for li in m.linked},
        expires_at=expires_at)


def executable_sql(conn: sqlite3.Connection, row: sqlite3.Row) -> str:
    """The proposal's SQL as it is analysed and run: PII vault tokens swapped back locally."""
    sql = row["sql"]
    if row["session_id"] and not Shield.contains_secret_token(sql):
        sql = Shield(conn).rehydrate_pii(sql, row["session_id"])
    return sql


# ---------------------------------------------------------------- public API

def _store(conn: sqlite3.Connection, proposal_id: str, ev: _Evaluation) -> None:
    extra = {"report": ev.report, "canonical": ev.canonical, "row_ids": ev.row_ids, "row_hashes": ev.row_hashes}
    conn.execute(
        "UPDATE proposals SET status = ?, report = ?, risk = ?, action_hash = ?, expires_at = ? WHERE id = ?",
        (_STATUS[ev.report["decision"]], json.dumps(extra), json.dumps(ev.report["risk"]),
         ev.action_hash, ev.expires_at, proposal_id))
    conn.commit()


def _result(conn: sqlite3.Connection, proposal_id: str, ev: _Evaluation) -> dict[str, Any]:
    bundle = get_bundle(conn, proposal_id)
    return {"proposal_id": proposal_id, "decision": ev.report["decision"], "report": ev.report,
            "pending": bundle["pending"], "columns": ev.columns, "rows": ev.rows, "proposal": bundle["proposal"]}


def announce(result: dict[str, Any]) -> None:
    """Tell the UI about a reviewed proposal (`proposal.frozen` or `proposal.created`)."""
    bundle = {k: result[k] for k in ("proposal", "report", "pending")}
    hub.emit_soon("proposal.frozen" if result["report"]["decision"] == "frozen" else "proposal.created",
                  bundle, result["proposal"]["session_id"])


def review(conn: sqlite3.Connection, action: dict[str, Any], *, notify: bool = True) -> dict[str, Any]:
    """Record the proposal, evaluate it, and return the verdict. Never executes a write.
    `notify=False` leaves the WebSocket announcement to the caller (see `announce`)."""
    proposal_id = f"prop_{ULID()}"
    origin = action.get("origin", "agent")
    conn.execute(
        "INSERT INTO proposals (id, session_id, parent_id, origin, tainted, kind, sql, params, rationale,"
        " status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'proposed', ?)",
        (proposal_id, action.get("session_id"), action.get("parent_id"), origin, int(bool(action.get("tainted"))),
         action.get("kind", "sql"), action["sql"], json.dumps(canonical.jsonable(action.get("params") or [])),
         action.get("rationale", ""), _now()))
    conn.commit()

    ev = _evaluate(conn, proposal_id, action)
    _store(conn, proposal_id, ev)
    result = _result(conn, proposal_id, ev)

    report, decision = ev.report, ev.report["decision"]
    if origin != "suite":   # the suite writes one audit entry for the whole run
        event = {"frozen": "proposal.frozen", "blocked": "proposal.blocked"}.get(decision, "proposal.created")
        audit.append(conn, origin, event, proposal_id, {
            "session_id": action.get("session_id"), "sql": action["sql"], "decision": decision,
            "statement_type": report["statement_type"], "target_table": report["target_table"],
            "direct_rows": report["direct_rows"], "linked_rows_total": report["linked_rows_total"],
            "risk": report["risk"]["score"], "indicators": report["indicators"],
            "tainted": bool(action.get("tainted")), "action_hash": ev.action_hash})
    if notify and origin in _ANNOUNCED_ORIGINS:
        announce(result)
    return result


def _action_of(row: sqlite3.Row) -> dict[str, Any]:
    return {"session_id": row["session_id"], "parent_id": row["parent_id"], "origin": row["origin"],
            "tainted": bool(row["tainted"]), "kind": row["kind"], "sql": row["sql"],
            "params": json.loads(row["params"]), "rationale": row["rationale"] or ""}


def preview(conn: sqlite3.Connection, proposal_id: str) -> dict[str, Any]:
    """Re-run the dry run for a proposal that is waiting for approval: fresh numbers, a fresh
    action_hash and a fresh five-minute expiry."""
    row = load_row(conn, proposal_id)
    if row["status"] not in PENDING_STATUSES:
        raise ApiError(409, "NOT_PENDING", f"proposal is {row['status']}, not waiting for approval",
                       {"status": row["status"]})
    ev = _evaluate(conn, proposal_id, _action_of(row))
    _store(conn, proposal_id, ev)
    bundle = get_bundle(conn, proposal_id)
    audit.append(conn, "user", "proposal.previewed", proposal_id, {
        "decision": ev.report["decision"], "direct_rows": ev.report["direct_rows"],
        "risk": ev.report["risk"]["score"], "action_hash": ev.action_hash})
    hub.emit_soon("proposal.frozen" if ev.report["decision"] == "frozen" else "proposal.created",
                  bundle, row["session_id"])
    return bundle


def kill(conn: sqlite3.Connection, proposal_id: str) -> dict[str, str]:
    row = load_row(conn, proposal_id)
    if row["status"] not in ("proposed", *PENDING_STATUSES):
        raise ApiError(409, "NOT_PENDING", f"proposal is {row['status']} and can no longer be killed",
                       {"status": row["status"]})
    conn.execute("UPDATE proposals SET status = 'killed' WHERE id = ?", (proposal_id,))
    conn.commit()
    audit.append(conn, "user", "proposal.killed", proposal_id, {"was": row["status"]})
    return {"status": "killed"}
