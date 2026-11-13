"""Replay a compiled workflow with zero LLM calls (spec 5.7).

    run(workflow, params):
      schema_hash changed -> 409 SCHEMA_DRIFT (needs re-approval)
      template outside its envelope -> 409 ENVELOPE_EXCEEDED (before any DB work)
      validate params; t0 = now
      ProposedAction(origin=workflow, tainted=false) -> review -> rows
      dry run exceeds the envelope -> 409 ENVELOPE_EXCEEDED, nothing executed
      record workflow_run(llm_calls=0, cost_inr=0, duration_ms)

Nothing here can reach a model: there is no provider import in this package.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from ulid import ULID

from app.chariot.compile import SchemaColumnsFn, month_bounds, schema_hash
from app.chariot.envelope import EnvelopeExceeded, check_impact, check_static
from app.config import REPO_ROOT
from app.schemas import WorkflowDefinition, WorkflowFirstRun, WorkflowMetrics

log = logging.getLogger(__name__)

# intent_key -> the first-run metrics recorded from a real LIVE run (seed/record_live.py)
RECORDED_FIRST_RUNS: dict[str, Path] = {
    "monthly_invoice_report": REPO_ROOT / "fixtures" / "replays" / "monthly_report_first_run.json",
}

# action (ProposedAction fields + "params") -> {"decision", "columns", "rows"}
ReviewFn = Callable[[dict[str, Any]], dict[str, Any]]


class SchemaDrift(RuntimeError):
    pass


class BadParams(ValueError):
    pass


class NotAutoApproved(RuntimeError):
    """The interceptor did not auto-approve the replay (a read-only report always should)."""


def load(conn: sqlite3.Connection, workflow_id: str) -> WorkflowDefinition | None:
    r = conn.execute("SELECT * FROM workflows WHERE id = ? AND enabled = 1", (workflow_id,)).fetchone()
    if r is None:
        return None
    return WorkflowDefinition(id=r["id"], name=r["name"], intent_key=r["intent_key"], version=r["version"],
                              template_sql=r["template_sql"], param_schema=json.loads(r["param_schema"]),
                              envelope=json.loads(r["envelope"]), schema_hash=r["schema_hash"],
                              first_run=json.loads(r["first_run"]))


def list_all(conn: sqlite3.Connection) -> list[WorkflowDefinition]:
    ids = [r[0] for r in conn.execute("SELECT id FROM workflows WHERE enabled = 1 ORDER BY name")]
    return [wf for wf in (load(conn, i) for i in ids) if wf is not None]


def recorded_first_run(path: Path, intent_key: str) -> WorkflowFirstRun | None:
    """The LIVE recording at `path` if it is a valid one for `intent_key`, else None.

    Not valid: missing or unreadable file, not a WorkflowFirstRun, zero LLM calls or the
    seed placeholder model (not a LIVE run), or an `intent_key` field naming another workflow."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        first = WorkflowFirstRun.model_validate(raw)
    except FileNotFoundError:
        return None
    except (OSError, ValueError, ValidationError) as e:
        log.warning("ignoring recorded first run %s: %s", path, e)
        return None
    if not isinstance(raw, dict) or raw.get("intent_key", intent_key) != intent_key:
        return None
    if first.llm_calls <= 0 or first.model == "unrecorded":
        return None
    return first


def with_recorded_first_run(wf: WorkflowDefinition,
                            recorded: Mapping[str, Path] | None = None) -> WorkflowDefinition:
    """`wf` with its first_run taken from the LIVE recording when one is valid, so the
    metrics are right without re-seeding the app DB. Falls back to the stored first_run."""
    path = (RECORDED_FIRST_RUNS if recorded is None else recorded).get(wf.intent_key)
    first = recorded_first_run(path, wf.intent_key) if path is not None else None
    return wf if first is None else wf.model_copy(update={"first_run": first})


def bind_params(wf: WorkflowDefinition, params: dict[str, Any]) -> dict[str, Any]:
    bound: dict[str, Any] = {}
    for name, spec in wf.param_schema.items():
        if name not in params:
            if spec.required:
                raise BadParams(f"missing parameter {name!r}")
            continue
        value = params[name]
        if spec.type == "month":
            try:
                bound[f"{name}_start"], bound[f"{name}_end"] = month_bounds(str(value))
            except ValueError as e:
                raise BadParams(str(e)) from None
        elif spec.type == "int":
            if not isinstance(value, int) or isinstance(value, bool):
                raise BadParams(f"{name!r} must be an integer")
            bound[name] = value
        else:
            bound[name] = str(value)
    unknown = set(params) - set(wf.param_schema)
    if unknown:
        raise BadParams(f"unknown parameters {sorted(unknown)}")
    return bound


def run(conn: sqlite3.Connection, wf: WorkflowDefinition, params: dict[str, Any], *,
        review: ReviewFn, schema_columns: SchemaColumnsFn,
        clock: Callable[[], float] = time.perf_counter) -> dict[str, Any]:
    if violations := check_static(wf):  # before any database work
        raise EnvelopeExceeded(violations)
    touched = sorted({*wf.envelope.tables_read, *wf.envelope.tables_written})
    current = schema_hash(schema_columns(touched))
    if current != wf.schema_hash:
        raise SchemaDrift(f"the schema of {wf.envelope.tables_read} changed since '{wf.name}' "
                          "was approved; it needs re-approval")
    bound = bind_params(wf, params)

    t0 = clock()
    kind = "sql" if wf.envelope.tables_written else "report"
    result = review({"session_id": None, "parent_id": None, "origin": "workflow", "tainted": False,
                     "kind": kind, "sql": wf.template_sql, "params": bound,
                     "rationale": f"Sun Chariot replay of '{wf.name}' v{wf.version}"})
    if violations := check_impact(wf, result.get("report")):  # the Eye's dry run vs the envelope
        raise EnvelopeExceeded(violations)
    if result.get("decision") != "auto":
        raise NotAutoApproved(f"interceptor decision {result.get('decision')!r}")
    duration_ms = max(1, round((clock() - t0) * 1000))

    metrics = WorkflowMetrics(llm_calls=0, cost_inr=0.0, duration_ms=duration_ms)
    conn.execute(
        "INSERT INTO workflow_runs (id, workflow_id, params, llm_calls, cost_inr, duration_ms, row_count,"
        " created_at) VALUES (?, ?, ?, 0, 0, ?, ?, ?)",
        (f"run_{ULID()}", wf.id, json.dumps(params), duration_ms, len(result.get("rows", [])),
         datetime.now(UTC).isoformat().replace("+00:00", "Z")))
    conn.commit()
    return {"columns": result.get("columns", []), "rows": result.get("rows", []), "metrics": metrics,
            "first_run": WorkflowFirstRun.model_validate(wf.first_run.model_dump())}
