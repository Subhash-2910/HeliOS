"""Organisation policy for the Eye: the risk weights and thresholds (stored in the app store's
`policy` table, seeded by seed/seed_app.py) and the hard rules no approval can override."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from app.eye.analyse import Analysis
from app.shield import Shield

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
            return {**default, **stored.get(key, {})}
        return stored.get(key, default)

    return Policy(weights=merged("risk_weights"), structure_terms=merged("structure_terms"),
                  table_sensitivity=merged("table_sensitivity"), thresholds=merged("thresholds"),
                  dedupe_keys=merged("dedupe_keys"), personal_data_columns=merged("personal_data_columns"),
                  approval_ttl_seconds=int(merged("approval_ttl_seconds")),
                  max_undo_rows=int(merged("max_undo_rows")))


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
