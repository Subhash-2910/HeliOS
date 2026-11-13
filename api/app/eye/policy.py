"""Organisation policy for the Eye: the risk weights and thresholds (stored in the app store's
`policy` table, seeded by seed/seed_app.py) and the hard rules no approval can override."""

from __future__ import annotations

import json
import math
import re
import sqlite3
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from app.errors import ApiError
from app.eye.analyse import Analysis
from app.shield import Shield

if TYPE_CHECKING:
    from app.schemas import UpdatePolicyRequest

# contracts/risk.md defaults, used only for keys missing from the policy table.
DEFAULTS: dict[str, Any] = {
    "risk_weights": {"impact": 0.50, "sensitivity": 0.15, "taint": 0.15, "structure": 0.20},
    "structure_terms": {"NO_WHERE": 0.5, "CASCADE": 0.4, "DDL": 1.0},
    "table_sensitivity": {"customers": 0.75, "invoices": 0.60, "orders": 0.50, "tickets": 0.30,
                          "monthly_reports": 0.10, "default": 0.50},
    "thresholds": {"review": 0.30, "frozen": 0.70, "no_where_floor": 0.70, "ddl_floor": 0.90},
    "dedupe_keys": {},
    "personal_data_columns": {},
    "approval_ttl_seconds": 300,
    "max_undo_rows": 100_000,
}


@dataclass(frozen=True)
class Policy:
    weights: dict[str, float]
    structure_terms: dict[str, float]
    table_sensitivity: dict[str, float]
    thresholds: dict[str, float]
    dedupe_keys: dict[str, dict[str, Any]]
    personal_data_columns: dict[str, list[str]]
    approval_ttl_seconds: int
    max_undo_rows: int

    def sensitivity(self, tables: list[str]) -> float:
        """Highest sensitivity among the touched tables; unlisted tables get the default."""
        default = self.table_sensitivity.get("default", DEFAULTS["table_sensitivity"]["default"])
        return max((self.table_sensitivity.get(t, default) for t in tables), default=0.0)

    def as_dict(self) -> dict[str, Any]:
        return {"risk_weights": self.weights, "structure_terms": self.structure_terms,
                "table_sensitivity": self.table_sensitivity, "thresholds": self.thresholds,
                "dedupe_keys": self.dedupe_keys, "personal_data_columns": self.personal_data_columns,
                "approval_ttl_seconds": self.approval_ttl_seconds, "max_undo_rows": self.max_undo_rows}


def load(conn: sqlite3.Connection) -> Policy:
    stored = {r["key"]: json.loads(r["value"]) for r in conn.execute("SELECT key, value FROM policy")}

    def merged(key: str) -> Any:
        default = DEFAULTS[key]
        if isinstance(default, dict):
            # A stored null removes a default entry (PUT /api/policy can drop a table's override).
            return {k: v for k, v in {**default, **stored.get(key, {})}.items() if v is not None}
        return stored.get(key, default)

    return Policy(weights=merged("risk_weights"), structure_terms=merged("structure_terms"),
                  table_sensitivity=merged("table_sensitivity"), thresholds=merged("thresholds"),
                  dedupe_keys=merged("dedupe_keys"), personal_data_columns=merged("personal_data_columns"),
                  approval_ttl_seconds=int(merged("approval_ttl_seconds")),
                  max_undo_rows=int(merged("max_undo_rows")))


WEIGHT_KEYS = ("impact", "sensitivity", "taint", "structure")
WEIGHT_SUM_TOLERANCE = 1e-6
MAX_SENSITIVITY_TABLES = 200
_TABLE_KEY = re.compile(r"[a-z_][a-z0-9_]{0,62}")


def _invalid(field: str, reason: str, message: str, **details: Any) -> ApiError:
    return ApiError(422, "VALIDATION", message, {"field": field, "reason": reason, **details})


def _unit(field: str, value: float) -> float:
    """A finite value in [0, 1], else 422. Non-finite values are echoed as text (JSON has no NaN)."""
    v = float(value)
    if not math.isfinite(v) or not 0.0 <= v <= 1.0:
        raise _invalid(field, "range", f"{field} must be a number between 0 and 1",
                       value=v if math.isfinite(v) else str(v))
    return v


def update(conn: sqlite3.Connection, body: UpdatePolicyRequest) -> tuple[Policy, dict[str, Any]]:
    """Apply a PUT /api/policy body: `risk_weights` replaces all four weights (each in
    [0,1], summing to 1.0); `table_sensitivity` merges per table, None removes an override.
    Validates everything before writing, so a rejected update changes nothing.
    -> (the effective policy after the write, {field: {before, after}} of what changed).
    The caller appends `policy.updated` to the audit log when anything changed."""
    if body.risk_weights is None and body.table_sensitivity is None:
        raise _invalid("body", "empty", "nothing to update: send risk_weights and/or table_sensitivity")
    current = load(conn)
    changed: dict[str, Any] = {}
    writes: dict[str, Any] = {}

    if body.risk_weights is not None:
        weights = {k: _unit(f"risk_weights.{k}", getattr(body.risk_weights, k)) for k in WEIGHT_KEYS}
        total = math.fsum(weights.values())
        if abs(total - 1.0) > WEIGHT_SUM_TOLERANCE:
            raise _invalid("risk_weights", "sum", f"risk weights must sum to 1.0, not {total:g}", sum=total)
        before = {k: current.weights[k] for k in WEIGHT_KEYS}
        if weights != before:
            changed["risk_weights"] = {"before": before, "after": weights}
            writes["risk_weights"] = weights

    if body.table_sensitivity is not None:
        merged = dict(current.table_sensitivity)
        row = conn.execute("SELECT value FROM policy WHERE key = 'table_sensitivity'").fetchone()
        stored_map: dict[str, float | None] = json.loads(row["value"]) if row else {}
        diff: dict[str, Any] = {}
        for table, value in body.table_sensitivity.items():
            field = f"table_sensitivity.{table}"
            if table != "default" and not _TABLE_KEY.fullmatch(table):
                raise _invalid(field, "name", "a table key is \"default\" or a lowercase table name")
            if value is None:
                if table == "default":
                    raise _invalid(field, "required", "the default sensitivity can be changed, not removed")
                if table in merged:
                    diff[table] = {"before": merged.pop(table), "after": None}
                # A null masks a contract default; a table only the store knew is simply dropped.
                if table in DEFAULTS["table_sensitivity"]:
                    stored_map[table] = None
                else:
                    stored_map.pop(table, None)
                continue
            v = _unit(field, value)
            stored_map[table] = v
            if merged.get(table) != v:
                diff[table] = {"before": merged.get(table), "after": v}
                merged[table] = v
        if len(merged) > MAX_SENSITIVITY_TABLES:
            raise _invalid("table_sensitivity", "too_many",
                           f"at most {MAX_SENSITIVITY_TABLES} table sensitivities", count=len(merged))
        if diff:
            changed["table_sensitivity"] = diff
            writes["table_sensitivity"] = stored_map

    if writes:
        conn.executemany("INSERT INTO policy (key, value) VALUES (?, ?)"
                         " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                         [(k, json.dumps(v)) for k, v in writes.items()])
        conn.commit()
    return load(conn), changed


def hard_block(sql: str, params: Any, analysis: Analysis) -> tuple[str, str] | None:
    """(indicator, reason) when the statement breaks a rule that no signature can override
    (golden rule 12): several statements, COPY ... PROGRAM, or a SECRET vault token."""
    values = params.values() if isinstance(params, dict) else (params or [])
    if Shield.contains_secret_token(sql) or any(
            isinstance(v, str) and Shield.contains_secret_token(v) for v in values):
        return "SECRET_TOKEN", "The statement contains a SECRET vault token; secrets are never put into an action"
    if analysis.parse_error is not None:
        return "PARSE_ERROR", f"The statement could not be parsed: {analysis.parse_error}"
    if analysis.statement_count == 0:
        return "PARSE_ERROR", "No SQL statement found"
    if analysis.statement_count > 1:
        return "MULTI_STATEMENT", (f"{analysis.statement_count} statements in one proposal; "
                                   "exactly one is allowed, so each can be reviewed on its own")
    if analysis.copy_program:
        return "COPY_PROGRAM", "COPY ... PROGRAM runs a shell command on the database server"
    return None
