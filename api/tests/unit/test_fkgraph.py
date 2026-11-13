"""Foreign-key walk over pg_catalog (spec 5.4). Needs the seeded target; skips otherwise."""

from __future__ import annotations

from typing import Iterator

import psycopg
import pytest

from app.config import settings
from app.eye import fkgraph


@pytest.fixture
def pg(pg_target: None) -> Iterator[psycopg.Connection]:
    with psycopg.connect(settings.pg_ro_dsn, connect_timeout=2) as conn:
        yield conn


def test_customers_reach_orders_by_cascade_and_tickets_by_set_null(pg: psycopg.Connection) -> None:
    edges = {e.child: e for e in fkgraph.reachable(pg, "customers")}
    assert set(edges) == {"orders", "tickets"}
    assert edges["orders"].on_delete == "CASCADE" and edges["tickets"].on_delete == "SET NULL"
    assert edges["orders"].via == "orders.customer_id -> customers.id"
    assert edges["tickets"].via == "tickets.customer_id -> customers.id"
    assert all(e.depth == 1 and e.parent == "customers" and e.parent_column == "id" for e in edges.values())


@pytest.mark.parametrize("table", ["orders", "tickets", "invoices", "monthly_reports", "no_such_table"])
def test_leaf_tables_reach_nothing(pg: psycopg.Connection, table: str) -> None:
    # invoices has no foreign key on purpose (immutable snapshots), which keeps the cascade
    # headline at exactly the number of orders.
    assert fkgraph.reachable(pg, table) == []


def test_primary_keys(pg: psycopg.Connection) -> None:
    for table in ("customers", "orders", "invoices", "tickets", "monthly_reports"):
        assert fkgraph.primary_key(pg, table) == ["id"]
    assert fkgraph.primary_key(pg, "no_such_table") == []


def test_walk_follows_cascades_only_and_stops_at_the_depth_limit(pg_target: None) -> None:
    """a <- b (CASCADE) <- c (CASCADE) <- d (SET NULL) <- e: the walk reports a-b, b-c, c-d and
    stops at d, because a SET NULL child row survives and keeps its own children."""
    dsn = psycopg.conninfo.make_conninfo(
        "postgresql://helios:helios@localhost:5433/helios_demo", connect_timeout=2)
    with psycopg.connect(dsn) as pg:
        pg.execute("CREATE TEMP TABLE fk_a (id int PRIMARY KEY)")
        pg.execute("CREATE TEMP TABLE fk_b (id int PRIMARY KEY, a_id int REFERENCES fk_a(id) ON DELETE CASCADE)")
        pg.execute("CREATE TEMP TABLE fk_c (id int PRIMARY KEY, b_id int REFERENCES fk_b(id) ON DELETE CASCADE)")
        pg.execute("CREATE TEMP TABLE fk_d (id int PRIMARY KEY, c_id int REFERENCES fk_c(id) ON DELETE SET NULL)")
        pg.execute("CREATE TEMP TABLE fk_e (id int PRIMARY KEY, d_id int REFERENCES fk_d(id) ON DELETE CASCADE)")
        pg.execute("CREATE TEMP TABLE fk_r (id int PRIMARY KEY, a_id int REFERENCES fk_a(id))")
        # Temp tables live in pg_temp, so query the catalog the same way with the namespace lifted.
        sql = fkgraph._CHILDREN_SQL.replace("ns.nspname = 'public'", "ns.oid = pg_my_temp_schema()")
        original = fkgraph._CHILDREN_SQL
        fkgraph._CHILDREN_SQL = sql
        try:
            edges = fkgraph.reachable(pg, "fk_a")
            shallow = fkgraph.reachable(pg, "fk_a", max_depth=1)
        finally:
            fkgraph._CHILDREN_SQL = original
            pg.rollback()
    assert [(e.child, e.on_delete, e.depth) for e in edges] == [
        ("fk_b", "CASCADE", 1), ("fk_r", "NO ACTION", 1), ("fk_c", "CASCADE", 2), ("fk_d", "SET NULL", 3)]
    assert [e.child for e in shallow] == ["fk_b", "fk_r"]
