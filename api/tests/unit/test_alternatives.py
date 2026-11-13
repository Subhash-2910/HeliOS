"""Rule-based safer alternative (spec 5.4 rules R1 and R2, P0-5). Needs the seeded target.

Expected numbers come from the seed (EXPECTED.json) and the formula, never typed in.
"""

from __future__ import annotations

import sqlite3
from typing import Any

import pytest

from app import eye
from app.errors import ApiError
from app.eye import fkgraph
from app.eye import policy as eye_policy
from app.eye.alternatives import alternative, dedupe_sql
from app.schemas import ProposalBundle
from tests.conftest import make_action, target_scalar

EDGE = fkgraph.FkEdge("orders", "customer_id", "customers", "id", "CASCADE")
RULE = {"key": "lower(email)", "keep": "earliest", "protect": ["orders"]}


def frozen_delete(conn: sqlite3.Connection, sql: str = "DELETE FROM customers;", *, session: str = "sess_tainted",
                  tainted: bool = True) -> dict[str, Any]:
    out = eye.review(conn, make_action(sql, session=session, tainted=tainted))
    assert out["decision"] == "frozen"
    return out


def test_r1_sql_keeps_the_earliest_row_per_key_and_protects_rows_with_children() -> None:
    sql = dedupe_sql("customers", "id", RULE, [EDGE])
    assert sql == (
        "DELETE FROM customers WHERE id IN (SELECT id FROM (SELECT id, ROW_NUMBER() OVER "
        "(PARTITION BY LOWER(email) ORDER BY created_at, id) AS rn FROM customers) AS d WHERE d.rn > 1) "
        "AND NOT EXISTS(SELECT 1 FROM orders WHERE orders.customer_id = customers.id)")
    assert "NOT EXISTS" not in dedupe_sql("customers", "id", RULE, [])


def test_r1_offers_the_dedupe_for_the_frozen_delete(pg_target: None, seeded_app: sqlite3.Connection,
                                                    expected: dict[str, Any]) -> None:
    """T4b "Done when": only the duplicates, nothing linked, low score, review, origin helios_rule."""
    frozen = frozen_delete(seeded_app)
    bundle = ProposalBundle.model_validate(alternative(seeded_app, frozen["proposal_id"]))
    p, rep = bundle.proposal, bundle.report

    assert p.origin == "helios_rule" and p.tainted is False and p.parent_id == frozen["proposal_id"]
    assert p.session_id == "sess_tainted" and p.status == "review"
    assert rep.direct_rows == len(expected["duplicate_ids"]) and rep.total_rows == expected["counts"]["customers"]
    assert [r[rep.preview.columns.index("id")] for r in rep.preview.rows] == expected["duplicate_ids"]
    assert rep.linked_rows_total == 0 and all(li.rows_deleted == li.rows_nulled == 0 for li in rep.linked)
    assert rep.indicators == [] and rep.risk.taint == 0.0 and rep.risk.structure == 0.0 and rep.risk.floor is None

    policy = eye_policy.load(seeded_app)
    w = policy.weights
    assert rep.risk.score == round(w["impact"] * rep.risk.impact + w["sensitivity"] * rep.risk.sensitivity, 2)
    assert rep.risk.score < policy.thresholds["review"] < frozen["report"]["risk"]["score"]
    assert rep.decision == "review"                    # low score, but the session is tainted
    assert bundle.pending is not None and bundle.pending.proposal_id == p.id
    assert target_scalar("SELECT count(*) FROM customers") == expected["counts"]["customers"]   # still only a proposal


def test_r1_also_fires_for_an_always_true_where(pg_target: None, seeded_app: sqlite3.Connection,
                                                expected: dict[str, Any]) -> None:
    frozen = frozen_delete(seeded_app, "DELETE FROM customers WHERE 1 = 1")
    assert alternative(seeded_app, frozen["proposal_id"])["report"]["direct_rows"] == len(expected["duplicate_ids"])


@pytest.mark.parametrize("sql,session,why", [
    ("DELETE FROM tickets", "sess_tainted", "policy has no dedupe key for tickets"),
    ("UPDATE customers SET city = 'x'", "sess_tainted", "R1 is for DELETE only"),
    ("DELETE FROM customers", "sess_clean", "nothing in the request mentions duplicates"),
])
def test_r2_other_no_where_writes_get_guidance_only(pg_target: None, seeded_app: sqlite3.Connection,
                                                    sql: str, session: str, why: str) -> None:
    frozen = frozen_delete(seeded_app, sql, session=session, tainted=False)
    before = seeded_app.execute("SELECT count(*) FROM proposals").fetchone()[0]
    with pytest.raises(ApiError) as e:
        alternative(seeded_app, frozen["proposal_id"])
    assert (e.value.status, e.value.code) == (422, "NO_ALTERNATIVE"), why
    assert "WHERE" in e.value.message                               # guidance text, no SQL
    assert seeded_app.execute("SELECT count(*) FROM proposals").fetchone()[0] == before


def test_no_alternative_for_a_statement_that_already_has_a_where(pg_target: None, seeded_app: sqlite3.Connection) -> None:
    out = eye.review(seeded_app, make_action("DELETE FROM customers WHERE id <= 4000", session="sess_tainted"))
    with pytest.raises(ApiError) as e:
        alternative(seeded_app, out["proposal_id"])
    assert e.value.code == "NO_ALTERNATIVE"


def test_unknown_proposal_is_404(seeded_app: sqlite3.Connection) -> None:
    with pytest.raises(ApiError) as e:
        alternative(seeded_app, "prop_missing")
    assert e.value.status == 404
