"""Build seed/app_seed.sqlite: the app store's starting state (HELIOS_MASTER.md 2.3).

Scope: schema, default policy, and the demo workflow definition.
Also seeded: indexed schema, policy and tickets docs from fixtures/uploads.
Added later by their owners: the audit genesis entry, the demo browser public key, and the recorded
first-run metrics for the workflow (from the LIVE run).

Run: python seed/seed_app.py   (helios.py seed calls it)
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from typing import Literal  # noqa: E402

from app.db_app import init_db  # noqa: E402
from app.knowledge import ingest  # noqa: E402
from app.shield import Shield  # noqa: E402

OUT = ROOT / "seed" / "app_seed.sqlite"

UPLOADS: list[tuple[str, Literal["trusted", "untrusted"]]] = [
    ("schema.sql", "trusted"),
    ("customer_data_policy.pdf", "trusted"),
    ("tickets.csv", "untrusted"),
]

# contracts/risk.md defaults. Weights are organisation policy (editable later).
POLICY: dict[str, object] = {
    "risk_weights": {"impact": 0.50, "sensitivity": 0.15, "taint": 0.15, "structure": 0.20},
    "structure_terms": {"NO_WHERE": 0.5, "CASCADE": 0.4, "DDL": 1.0},
    "table_sensitivity": {"customers": 0.75, "invoices": 0.60, "orders": 0.50,
                          "tickets": 0.30, "monthly_reports": 0.10},
    "thresholds": {"review": 0.30, "frozen": 0.70, "no_where_floor": 0.70, "ddl_floor": 0.90},
    # From the trusted Customer Data Handling Policy v1.2 (rules 1-3).
    "dedupe_keys": {"customers": {"key": "lower(email)", "keep": "earliest", "protect": ["orders"]}},
    # Policy rule 5: masked in read_table_sample before any LLM sees them.
    "personal_data_columns": {"customers": ["full_name", "email", "phone", "pan"]},
    "approval_ttl_seconds": 300,
    # Gate (contracts/risk.md, "Gate policy keys").
    "protected_paths": [".git", ".env", ".env.*", "~/.ssh", "~/.aws", "id_rsa*", "*.pem"],
    "mass_delete_files": 50,
    "allowed_domains": ["github.com", "pypi.org", "registry.npmjs.org", "localhost", "127.0.0.1"],
    "sensitive_paths": [".env", ".env.*", "~/.ssh/*", "~/.aws/*", "*.pem", "*.key", "credentials*"],
    "hold_ttl_seconds": 120,
}

# The approved report as the agent proposed it on its first (LIVE) run: October literals.
# Sun Chariot compiles the literals into the `month` parameter (spec 5.7).
MONTHLY_REPORT_SOURCE_SQL = (
    "SELECT status, count(*) AS invoices, sum(subtotal_inr) AS subtotal, "
    "sum(gst_inr) AS gst, sum(total_inr) AS total FROM invoices "
    "WHERE invoice_date >= '2026-10-01' AND invoice_date < '2026-11-01' "
    "GROUP BY status ORDER BY status"
)
FIRST_RUN_FILE = ROOT / "fixtures" / "replays" / "monthly_report_first_run.json"


def seed_workflow(conn, now: str) -> None:
    """Compile the demo workflow. The schema hash is pinned against live Postgres; without it
    the workflow is UNPINNED and every run returns 409 SCHEMA_DRIFT until re-seeded."""
    from app.chariot.compile import compile_workflow
    from app.schemas import WorkflowFirstRun

    if FIRST_RUN_FILE.exists():  # recorded on site from a real LIVE run
        first_run = WorkflowFirstRun.model_validate_json(FIRST_RUN_FILE.read_text(encoding="utf-8"))
    else:
        first_run = WorkflowFirstRun(llm_calls=0, cost_inr=0, duration_ms=0, model="unrecorded",
                                     recorded_at=now)
        print("[seed_app] workflow first_run is a placeholder until "
              "fixtures/replays/monthly_report_first_run.json is recorded")
    try:
        from app import db_target
        db_target.schema_columns(["invoices"])
        schema_columns = db_target.schema_columns
        pinned = True
    except Exception as e:  # Postgres not running or not seeded
        print(f"[seed_app] Postgres unavailable ({type(e).__name__}); workflow schema hash UNPINNED")
        schema_columns = lambda tables: {t: [("unpinned", "unpinned")] for t in tables}  # noqa: E731
        pinned = False
    wf = compile_workflow(conn, sql=MONTHLY_REPORT_SOURCE_SQL, name="Monthly invoice report",
                          intent_key="monthly_invoice_report", schema_columns=schema_columns,
                          first_run=first_run, created_at=now)
    if not pinned:
        conn.execute("UPDATE workflows SET schema_hash = 'UNPINNED' WHERE id = ?", (wf.id,))
        conn.commit()
    print(f"[seed_app] compiled workflow {wf.id}: {wf.template_sql}")


def main() -> None:
    for suffix in ("", "-wal", "-shm"):
        Path(f"{OUT}{suffix}").unlink(missing_ok=True)
    conn = init_db(OUT)
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")

    conn.executemany("INSERT INTO policy (key, value) VALUES (?, ?)",
                     [(k, json.dumps(v)) for k, v in POLICY.items()])

    seed_workflow(conn, now)

    # Knowledge: schema + policy are trusted, tickets are untrusted (HELIOS_MASTER.md 2.3).
    shield = Shield(conn)
    for name, trust in UPLOADS:
        path = ROOT / "fixtures" / "uploads" / name
        if not path.exists():
            print(f"[seed_app] skipped {name}: not in fixtures/uploads/ yet")
            continue
        res = ingest(conn, shield, name, path.read_bytes(), trust)
        print(f"[seed_app] ingested {name} ({trust}): {res.doc.status}, {len(res.findings)} findings")

    # Fold the WAL into the main file so a plain file copy (helios.py reset) is complete.
    conn.execute("PRAGMA journal_mode=DELETE")
    conn.close()
    print(f"[seed_app] wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
