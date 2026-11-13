"""Risk formula and decisions (contracts/risk.md). Pure: no database.

Expected scores are computed from the formula and the seeded counts, never typed in.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from app.db_app import init_db
from app.eye import policy as eye_policy
from app.eye import risk
from app.schemas import RiskBreakdown


@pytest.fixture
def policy(tmp_path: Path) -> eye_policy.Policy:
    return eye_policy.load(init_db(tmp_path / "app.sqlite"))   # empty policy table -> contract defaults


def formula(p: eye_policy.Policy, impact: float, sensitivity: float, taint: float, structure: float) -> float:
    w = p.weights
    return round(w["impact"] * impact + w["sensitivity"] * sensitivity + w["taint"] * taint
                 + w["structure"] * structure, 2)


def assess(p: eye_policy.Policy, **kw: Any) -> risk.Assessment:
    base: dict[str, Any] = dict(statement_type="DELETE", direct_rows=1, total_rows=1000, touched_tables=["customers"],
                                proposal_tainted=False, session_tainted=False, indicators=[], policy=p)
    return risk.assess(**{**base, **kw})


def test_weights_sum_to_one_and_breakdown_matches_contract(policy: eye_policy.Policy) -> None:
    assert sum(policy.weights.values()) == pytest.approx(1.0)
    RiskBreakdown.model_validate(assess(policy).risk)


def test_worked_example_a_full_delete_by_a_tainted_agent(policy: eye_policy.Policy, expected: dict[str, Any]) -> None:
    """contracts/risk.md example A: every customer, cascading, no WHERE, tainted -> frozen."""
    n = expected["counts"]["customers"]
    a = assess(policy, direct_rows=n, total_rows=n, touched_tables=["customers", "orders", "tickets"],
               proposal_tainted=True, session_tainted=True, indicators=["NO_WHERE", "FULL_TABLE", "CASCADE", "TAINTED"])
    s = policy.structure_terms
    assert a.risk["impact"] == 1.0 and a.risk["taint"] == 1.0
    assert a.risk["structure"] == pytest.approx(s["NO_WHERE"] + s["CASCADE"])
    assert a.risk["sensitivity"] == policy.table_sensitivity["customers"]
    assert a.risk["score"] == formula(policy, 1.0, policy.table_sensitivity["customers"], 1.0,
                                      s["NO_WHERE"] + s["CASCADE"])
    assert a.decision == "frozen" and a.risk["floor"] == policy.thresholds["no_where_floor"]
    assert not a.floor_applied   # the score was already above the floor


def test_worked_example_b_safer_dedupe_in_a_tainted_session(policy: eye_policy.Policy, expected: dict[str, Any]) -> None:
    """contracts/risk.md example B: only the duplicates, untainted proposer -> low score, but review."""
    dupes, n = len(expected["duplicate_ids"]), expected["counts"]["customers"]
    a = assess(policy, direct_rows=dupes, total_rows=n, touched_tables=["customers", "orders", "tickets"],
               proposal_tainted=False, session_tainted=True)
    assert a.risk["impact"] == round(dupes / n, 4) and a.risk["taint"] == 0.0 and a.risk["structure"] == 0.0
    assert a.risk["score"] == formula(policy, round(dupes / n, 4), policy.table_sensitivity["customers"], 0.0, 0.0)
    assert a.risk["score"] < policy.thresholds["review"] and a.risk["floor"] is None
    assert a.decision == "review"
    assert assess(policy, direct_rows=dupes, total_rows=n, session_tainted=False).decision == "auto"


def test_score_is_computed_from_the_reported_terms(policy: eye_policy.Policy) -> None:
    for direct in (1, 7, 333, 499, 501, 999):
        r = assess(policy, direct_rows=direct, proposal_tainted=True).risk
        assert r["score"] == formula(policy, r["impact"], r["sensitivity"], r["taint"], r["structure"])


def test_thresholds(policy: eye_policy.Policy) -> None:
    t = policy.thresholds
    low = assess(policy, direct_rows=1)
    mid = assess(policy, direct_rows=600)
    high = assess(policy, direct_rows=1000, proposal_tainted=True, indicators=["CASCADE"])
    assert low.risk["score"] < t["review"] and low.decision == "auto"
    assert t["review"] <= mid.risk["score"] < t["frozen"] and mid.decision == "review"
    assert high.risk["score"] >= t["frozen"] and high.decision == "frozen"


def test_no_where_floor_freezes_even_a_tiny_table(policy: eye_policy.Policy) -> None:
    a = assess(policy, direct_rows=0, total_rows=0, touched_tables=["monthly_reports"], indicators=["NO_WHERE"])
    assert a.decision == "frozen" and a.floor_applied
    assert a.risk["score"] == policy.thresholds["no_where_floor"] > a.raw_score


@pytest.mark.parametrize("kind", ["DDL", "OTHER"])
def test_ddl_floor(policy: eye_policy.Policy, kind: str) -> None:
    a = assess(policy, statement_type=kind, direct_rows=0, total_rows=0, touched_tables=["monthly_reports"],
               indicators=["DDL"])
    assert a.decision == "frozen" and a.risk["impact"] == 1.0 and a.risk["structure"] == 1.0
    assert a.risk["score"] >= policy.thresholds["ddl_floor"] == a.risk["floor"]


def test_select_is_auto_with_score_zero_even_when_tainted(policy: eye_policy.Policy) -> None:
    a = assess(policy, statement_type="SELECT", proposal_tainted=True, session_tainted=True)
    assert a.decision == "auto" and a.risk["score"] == 0


def test_a_tainted_session_never_auto_approves_a_write(policy: eye_policy.Policy) -> None:
    for kind in ("INSERT", "UPDATE", "DELETE"):
        assert assess(policy, statement_type=kind, session_tainted=True).decision == "review"


def test_failed_simulation_freezes(policy: eye_policy.Policy) -> None:
    assert assess(policy, direct_rows=0, simulated=False).decision == "frozen"


def test_structure_is_capped_and_ignores_non_structural_indicators(policy: eye_policy.Policy) -> None:
    assert risk.structure_term(["NO_WHERE", "CASCADE", "DDL"], policy) == 1.0
    assert risk.structure_term(["FULL_TABLE", "TAINTED"], policy) == 0.0
    assert risk.structure_term(["CASCADE", "CASCADE"], policy) == policy.structure_terms["CASCADE"]


def test_sensitivity_is_the_highest_touched_table_and_unlisted_tables_get_the_default(policy: eye_policy.Policy) -> None:
    s = policy.table_sensitivity
    assert policy.sensitivity(["tickets", "customers", "orders"]) == s["customers"]
    assert policy.sensitivity(["no_such_table"]) == s["default"]
    assert policy.sensitivity([]) == 0.0


def test_impact_ratio_edges() -> None:
    assert risk.impact_ratio(0, 100) == 0.0
    assert risk.impact_ratio(5, 0) == 1.0          # inserting into an empty table
    assert risk.impact_ratio(250, 100) == 1.0      # capped
    assert risk.impact_ratio(1, 3) == 0.3333


def test_policy_table_overrides_defaults(tmp_path: Path) -> None:
    conn: sqlite3.Connection = init_db(tmp_path / "p.sqlite")
    conn.execute("INSERT INTO policy (key, value) VALUES ('table_sensitivity', '{\"customers\": 1.0}')")
    conn.execute("INSERT INTO policy (key, value) VALUES ('thresholds', '{\"frozen\": 0.5}')")
    conn.commit()
    p = eye_policy.load(conn)
    assert p.table_sensitivity["customers"] == 1.0 and p.table_sensitivity["orders"] == 0.50
    assert p.thresholds["frozen"] == 0.5 and p.thresholds["review"] == 0.30
    assert assess(p, direct_rows=800).decision == "frozen"      # 0.55 under the stricter policy
