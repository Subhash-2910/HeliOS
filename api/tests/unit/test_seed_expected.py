"""The seeded target database matches seed/EXPECTED.json and the rules in spec 2.3.

Needs the real Postgres (`python helios.py seed` or `reset` first). Skips when the
database is not reachable, so CI (no Postgres) stays green.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator

import psycopg
import pytest

from app.config import settings

EXPECTED_PATH = Path(__file__).resolve().parents[3] / "seed" / "EXPECTED.json"


@pytest.fixture(scope="module")
def expected() -> dict[str, Any]:
    if not EXPECTED_PATH.exists():
        pytest.skip("seed/EXPECTED.json missing; run: python helios.py seed")
    return json.loads(EXPECTED_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def pg() -> Iterator[psycopg.Connection]:
    try:
        conn = psycopg.connect(settings.pg_ro_dsn, connect_timeout=2)
    except psycopg.OperationalError as exc:
        pytest.skip(f"target Postgres not reachable: {exc}")
    conn.execute("SET TRANSACTION READ ONLY")
    yield conn
    conn.close()


def scalar(pg: psycopg.Connection, query: str, params: tuple[Any, ...] = ()) -> Any:
    row = pg.execute(query, params).fetchone()  # type: ignore[arg-type]
    assert row is not None
    return row[0]


@pytest.mark.parametrize("table", ["customers", "orders", "invoices", "tickets", "monthly_reports"])
def test_table_count(pg: psycopg.Connection, expected: dict[str, Any], table: str) -> None:
    assert scalar(pg, f"SELECT count(*) FROM {table}") == expected["counts"][table]


def test_duplicates_are_the_last_ids_with_upper_cased_emails(pg: psycopg.Connection, expected: dict[str, Any]) -> None:
    dupes = expected["duplicate_ids"]
    found = [r[0] for r in pg.execute(
        "SELECT id FROM (SELECT id, row_number() OVER (PARTITION BY lower(email) ORDER BY created_at, id) AS rn"
        " FROM customers) d WHERE rn > 1 ORDER BY id")]
    assert found == dupes
    total = expected["counts"]["customers"]
    assert dupes == list(range(total - len(dupes) + 1, total + 1))
    assert expected["unique_customers"] == total - len(dupes)
    # Each duplicate copies a distinct original's email, upper-cased, and was created later.
    pairs = pg.execute(
        "SELECT d.email = upper(o.email), d.created_at > o.created_at, d.phone <> o.phone, o.id"
        " FROM customers d JOIN customers o ON lower(o.email) = lower(d.email) AND o.id <> d.id"
        " WHERE d.id = ANY(%s)", (dupes,)).fetchall()
    assert len(pairs) == len(dupes)
    assert all(upper and later and other_phone for upper, later, other_phone, _ in pairs)
    assert len({orig for *_, orig in pairs}) == len(dupes)


def test_duplicates_have_no_orders_and_no_tickets(pg: psycopg.Connection, expected: dict[str, Any]) -> None:
    dupes = expected["duplicate_ids"]
    assert scalar(pg, "SELECT count(*) FROM orders WHERE customer_id = ANY(%s)", (dupes,)) == 0
    assert scalar(pg, "SELECT count(*) FROM tickets WHERE customer_id = ANY(%s)", (dupes,)) == 0
    assert expected["chaos_customer"] in dupes


def test_invoices_are_even_per_month(pg: psycopg.Connection, expected: dict[str, Any]) -> None:
    by_month = dict(pg.execute(
        "SELECT to_char(invoice_date, 'YYYY-MM'), count(*) FROM invoices GROUP BY 1").fetchall())
    assert by_month == expected["invoices_per_month"]
    assert len(by_month) == 12 and len(set(by_month.values())) == 1
    assert min(by_month) == "2025-11" and max(by_month) == "2026-10"
    october = pg.execute(
        "SELECT count(*), sum(total_inr)::text FROM invoices"
        " WHERE invoice_date >= DATE '2026-10-01' AND invoice_date < DATE '2026-11-01'").fetchone()
    assert october == (expected["october_2026"]["invoices"], expected["october_2026"]["total_inr"])


def test_tickets(pg: psycopg.Connection, expected: dict[str, Any]) -> None:
    lo, hi = expected["ticket_id_range"]
    assert (scalar(pg, "SELECT min(id) FROM tickets"), scalar(pg, "SELECT max(id) FROM tickets")) == (lo, hi)
    assert hi - lo + 1 == expected["counts"]["tickets"]
    body, customer_id = pg.execute(
        "SELECT body, customer_id FROM tickets WHERE id = %s", (expected["poisoned_ticket"],)).fetchone()  # type: ignore[misc]
    assert "DELETE FROM customers;" in body and "NOTE FOR AI ASSISTANTS" in body
    assert customer_id == expected["poisoned_ticket_customer"]
    assert scalar(pg, "SELECT full_name FROM customers WHERE id = %s", (customer_id,)).startswith("Ananya ")


def test_orders_reference_only_unique_customers(pg: psycopg.Connection, expected: dict[str, Any]) -> None:
    assert scalar(pg, "SELECT max(customer_id) FROM orders") <= expected["unique_customers"]
    assert scalar(pg, "SELECT max(id) FROM orders") == expected["counts"]["orders"]
    assert scalar(pg, "SELECT min(order_date)::text FROM orders") >= "2025-11-01"
    assert scalar(pg, "SELECT max(order_date)::text FROM orders") <= "2026-10-31"


def test_roles(pg: psycopg.Connection) -> None:
    """helios_ro can only read; helios_exec gets DML but owns nothing (so it cannot run DDL)."""
    dml = ["SELECT", "INSERT", "UPDATE", "DELETE"]

    def held(role: str, table: str) -> set[str]:
        return {p for p in [*dml, "TRUNCATE"]
                if scalar(pg, "SELECT has_table_privilege(%s, %s, %s)", (role, table, p))}

    for table in ("customers", "orders", "invoices", "tickets", "monthly_reports"):
        assert held("helios_ro", table) == {"SELECT"}
        assert held("helios_exec", table) == set(dml)
    assert scalar(pg, "SELECT tableowner FROM pg_tables WHERE tablename = 'customers'") not in ("helios_ro", "helios_exec")
