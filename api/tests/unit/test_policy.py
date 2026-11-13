"""Risk weights and table sensitivity are editable (eye/policy.update), validated, and
the Eye scores with the new values on the next review without a restart.

Expected values come from the seeded policy and the formula, never typed in.
"""

from __future__ import annotations

import json
import math
import sqlite3
from typing import Any

import pytest

from app.errors import ApiError
from app.eye import gate
from app.eye import policy as eye_policy
from app.schemas import UpdatePolicyRequest
from tests.conftest import make_action

NEW_WEIGHTS = {"impact": 0.40, "sensitivity": 0.30, "taint": 0.10, "structure": 0.20}


def update(conn: sqlite3.Connection, body: dict[str, Any]) -> tuple[eye_policy.Policy, dict[str, Any]]:
    return eye_policy.update(conn, UpdatePolicyRequest.model_validate(body))


def rejected(conn: sqlite3.Connection, body: dict[str, Any]) -> ApiError:
    before = eye_policy.load(conn).as_dict()
    with pytest.raises(ApiError) as exc:
        update(conn, body)
    assert exc.value.status == 422 and exc.value.code == "VALIDATION"
    assert eye_policy.load(conn).as_dict() == before, "a rejected update changes nothing"
    return exc.value


def stored(conn: sqlite3.Connection, key: str) -> Any:
    row = conn.execute("SELECT value FROM policy WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value"]) if row else None


def test_update_weights_replaces_all_four(seeded_app):
    before = eye_policy.load(seeded_app)
    policy, changed = update(seeded_app, {"risk_weights": NEW_WEIGHTS})
    assert policy.weights == NEW_WEIGHTS
    assert eye_policy.load(seeded_app).weights == NEW_WEIGHTS
    assert stored(seeded_app, "risk_weights") == NEW_WEIGHTS
    assert changed == {"risk_weights": {"before": before.weights, "after": NEW_WEIGHTS}}
    assert policy.table_sensitivity == before.table_sensitivity, "untouched fields stay"


@pytest.mark.parametrize("weights", [
    {"impact": 0.50, "sensitivity": 0.15, "taint": 0.15, "structure": 0.25},   # sums to 1.05
    {"impact": 0.0, "sensitivity": 0.0, "taint": 0.0, "structure": 0.0},       # sums to 0
])
def test_weights_must_sum_to_one(seeded_app, weights):
    err = rejected(seeded_app, {"risk_weights": weights})
    assert err.details["field"] == "risk_weights" and err.details["reason"] == "sum"
    assert err.details["sum"] == pytest.approx(sum(weights.values()))


def test_weights_summing_to_one_within_float_noise_are_accepted(seeded_app):
    w = {"impact": 0.1, "sensitivity": 0.2, "taint": 0.3, "structure": 0.4}   # 0.1+0.2+... != 1.0 exactly
    assert update(seeded_app, {"risk_weights": w})[0].weights == w


@pytest.mark.parametrize("value", [-0.1, 1.2, math.nan, math.inf])
def test_weight_out_of_range_or_nan_rejected(seeded_app, value):
    err = rejected(seeded_app, {"risk_weights": {**NEW_WEIGHTS, "impact": value}})
    assert err.details["field"] == "risk_weights.impact" and err.details["reason"] == "range"


def test_sensitivity_merges_and_null_removes_override(seeded_app):
    before = eye_policy.load(seeded_app).table_sensitivity
    assert "tickets" in before and before["tickets"] != before["default"]
    policy, changed = update(seeded_app, {"table_sensitivity": {"customers": 0.6, "tickets": None}})
    assert policy.table_sensitivity["customers"] == 0.6
    assert stored(seeded_app, "table_sensitivity").get("tickets") is None
    assert "tickets" not in eye_policy.load(seeded_app).table_sensitivity, "removed, not re-filled"
    assert policy.sensitivity(["tickets"]) == policy.table_sensitivity["default"], "falls back to default"
    for table in set(before) - {"customers", "tickets"}:
        assert policy.table_sensitivity[table] == before[table], f"{table} must be kept"
    assert changed == {"table_sensitivity": {
        "customers": {"before": before["customers"], "after": 0.6},
        "tickets": {"before": before["tickets"], "after": None}}}


def test_default_sensitivity_can_be_set(seeded_app):
    policy, _ = update(seeded_app, {"table_sensitivity": {"default": 0.2}})
    assert policy.sensitivity(["some_new_table"]) == 0.2


def test_default_sensitivity_cannot_be_removed(seeded_app):
    err = rejected(seeded_app, {"table_sensitivity": {"default": None}})
    assert err.details["field"] == "table_sensitivity.default"


@pytest.mark.parametrize("key", ["Customers", "1abc", "drop table;", "", "a" * 64, "public.customers"])
def test_bad_table_key_rejected(seeded_app, key):
    err = rejected(seeded_app, {"table_sensitivity": {key: 0.5}})
    assert err.details["reason"] == "name"


@pytest.mark.parametrize("value", [-0.01, 1.01, math.nan])
def test_sensitivity_out_of_range_rejected(seeded_app, value):
    err = rejected(seeded_app, {"table_sensitivity": {"customers": value}})
    assert err.details == {"field": "table_sensitivity.customers", "reason": "range", "value": value} \
        or math.isnan(value)


def test_too_many_tables_rejected(seeded_app):
    err = rejected(seeded_app, {"table_sensitivity": {f"t{i}": 0.5 for i in range(eye_policy.MAX_SENSITIVITY_TABLES)}})
    assert err.details["reason"] == "too_many"


def test_unknown_table_allowed(seeded_app):
    policy, _ = update(seeded_app, {"table_sensitivity": {"not_created_yet": 0.9}})
    assert policy.sensitivity(["not_created_yet"]) == 0.9


def test_empty_update_rejected(seeded_app):
    err = rejected(seeded_app, {})
    assert err.details["reason"] == "empty"


def test_noop_update_changes_nothing(seeded_app):
    current = eye_policy.load(seeded_app)
    _, changed = update(seeded_app, {"risk_weights": current.weights,
                                     "table_sensitivity": {"customers": current.table_sensitivity["customers"]}})
    assert changed == {}


def test_request_forbids_other_policy_fields():
    with pytest.raises(ValueError):
        UpdatePolicyRequest.model_validate({"thresholds": {"frozen": 0.99}})


def test_next_review_uses_new_weights_without_reload(seeded_app):
    """A hard-blocked review needs no database and echoes the weights it scored with."""
    blocked = make_action("SELECT 1; SELECT 2;")
    first = gate.review(seeded_app, blocked, notify=False)
    assert first["report"]["risk"]["weights"] == eye_policy.load(seeded_app).weights
    update(seeded_app, {"risk_weights": NEW_WEIGHTS})
    second = gate.review(seeded_app, blocked, notify=False)
    assert second["report"]["risk"]["weights"] == NEW_WEIGHTS


def test_next_dry_run_review_rescored_with_new_policy(seeded_app, pg_target):
    """A scoped UPDATE is dry-run (rolled back) on the target; the next review uses the new
    weights and sensitivity in the score."""
    sql = "UPDATE customers SET email = email WHERE id = (SELECT min(id) FROM customers)"
    before = gate.review(seeded_app, make_action(sql), notify=False)["report"]["risk"]
    update(seeded_app, {"risk_weights": NEW_WEIGHTS, "table_sensitivity": {"customers": 1.0}})
    after = gate.review(seeded_app, make_action(sql), notify=False)["report"]["risk"]
    assert after["weights"] == NEW_WEIGHTS and after["sensitivity"] == 1.0
    expected = round(sum(NEW_WEIGHTS[k] * after[k] for k in NEW_WEIGHTS), 2)
    assert after["score"] == expected != before["score"]


def test_update_does_not_touch_the_audit_log_itself(seeded_app):
    """The router appends `policy.updated`; eye.policy.update only writes the policy table."""
    n = seeded_app.execute("SELECT count(*) FROM audit_log").fetchone()[0]
    update(seeded_app, {"risk_weights": NEW_WEIGHTS})
    assert seeded_app.execute("SELECT count(*) FROM audit_log").fetchone()[0] == n
