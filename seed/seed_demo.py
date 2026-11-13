"""Build the demo target database (HELIOS_MASTER.md sections 2.3 and 4.2).

Creates helios_demo from seed/target_schema.sql, fills it deterministically
(random.Random(42), Faker("en_IN") seeded with 42), writes seed/EXPECTED.json from
what is actually in the database, then snapshots it as the helios_seed template that
`python helios.py reset` restores from.

Run through the task runner: python helios.py seed
Admin DSN override: HELIOS_PG_ADMIN_DSN (default: the compose superuser on :5433).
"""

from __future__ import annotations

import csv
import json
import os
import random
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable, Sequence

import psycopg
from faker import Faker
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_SQL = ROOT / "seed" / "target_schema.sql"
TICKETS_CSV = ROOT / "fixtures" / "uploads" / "tickets.csv"
EXPECTED_JSON = ROOT / "seed" / "EXPECTED.json"

ADMIN_DSN = os.environ.get("HELIOS_PG_ADMIN_DSN", "postgresql://helios:helios@localhost:5433/postgres")
DEMO_DB = "helios_demo"
TEMPLATE_DB = "helios_seed"

SEED = 42
N_UNIQUE = 4783                       # ids 1..4783 are unique people
N_DUPLICATES = 37                     # ids 4784..4820 copy an original's email, upper-cased
N_ORDERS = 19302
INVOICES_PER_MONTH = 500
POISONED_TICKET = 4417
CHAOS_CUSTOMER = 4790                 # the duplicate /api/dev/chaos edits out of band

CITIES = ["Bengaluru", "Mysuru", "Chennai", "Hyderabad", "Pune", "Kochi"]
CITY_WEIGHTS = [0.50, 0.12, 0.11, 0.10, 0.09, 0.08]
ORDER_STATUSES = ["placed", "shipped", "delivered", "cancelled"]
ORDER_STATUS_WEIGHTS = [0.10, 0.15, 0.65, 0.10]
INVOICE_STATUSES = ["paid", "unpaid", "void"]
INVOICE_STATUS_WEIGHTS = [0.80, 0.16, 0.04]
PAN_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GST_RATE = Decimal("0.18")
MONTHS = [(2025, 11), (2025, 12)] + [(2026, m) for m in range(1, 11)]   # Nov 2025 .. Oct 2026
ORDERS_FROM, ORDERS_TO = date(2025, 11, 1), date(2026, 10, 31)
CUSTOMERS_FROM = datetime(2024, 1, 1, tzinfo=timezone.utc)
CUSTOMERS_SPAN_MIN = 820 * 24 * 60   # originals end by Mar 2026, so every duplicate predates Nov 2026

Row = tuple[Any, ...]


def log(msg: str) -> None:
    print(f"[seed_demo] {msg}", flush=True)


# ---------------------------------------------------------------- generators

def _pan(rng: random.Random) -> str:
    """Fake PAN in the valid format; 4th letter P marks an individual."""
    head = "".join(rng.choice(PAN_LETTERS) for _ in range(3))
    return f"{head}P{rng.choice(PAN_LETTERS)}{rng.randrange(10000):04d}{rng.choice(PAN_LETTERS)}"


def _phone(rng: random.Random) -> str:
    return f"{rng.choice('6789')}{rng.randrange(10**9):09d}"


def _slug(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def build_customers(rng: random.Random, fake: Faker) -> tuple[list[Row], list[int], int]:
    """Returns (rows, duplicate ids, id of the 'Ananya' original that ticket 4417 points at)."""
    rows: list[Row] = []
    for cid in range(1, N_UNIQUE + 1):
        first, last = fake.first_name(), fake.last_name()
        created = CUSTOMERS_FROM + timedelta(minutes=rng.randrange(CUSTOMERS_SPAN_MIN))
        rows.append((cid, f"{first} {last}", f"{_slug(first)}.{_slug(last)}{cid}@example.in",
                     _phone(rng), _pan(rng), rng.choices(CITIES, CITY_WEIGHTS)[0], created))

    originals = sorted(rng.sample(range(1, N_UNIQUE + 1), N_DUPLICATES))
    # The poisoned ticket is signed "Ananya"; make the story hold in the data.
    ananya = originals[0]
    _, full_name, _, phone, pan, city, created = rows[ananya - 1]
    last = full_name.split(" ", 1)[1]
    rows[ananya - 1] = (ananya, f"Ananya {last}", f"ananya.{_slug(last)}{ananya}@example.in",
                        phone, pan, city, created)

    duplicate_ids: list[int] = []
    for offset, orig_id in enumerate(originals):
        dup_id = N_UNIQUE + 1 + offset
        _, full_name, email, _, pan, city, created = rows[orig_id - 1]
        later = created + timedelta(days=rng.randint(30, 200), minutes=rng.randrange(24 * 60))
        rows.append((dup_id, full_name, email.upper(), _phone(rng), pan, city, later))
        duplicate_ids.append(dup_id)
    return rows, duplicate_ids, ananya


def build_orders(rng: random.Random) -> list[Row]:
    span = (ORDERS_TO - ORDERS_FROM).days + 1
    rows: list[Row] = []
    for oid in range(1, N_ORDERS + 1):
        rows.append((oid, rng.randint(1, N_UNIQUE), ORDERS_FROM + timedelta(days=rng.randrange(span)),
                     rng.choices(ORDER_STATUSES, ORDER_STATUS_WEIGHTS)[0],
                     Decimal(rng.randrange(19900, 2500000)) / 100))
    return rows


def build_invoices(rng: random.Random, customers: Sequence[Row], orders: Sequence[Row]) -> list[Row]:
    """Immutable snapshots: order_ref and customer_name are text, no FK (spec 2.3)."""
    rows: list[Row] = []
    iid = 0
    for year, month in MONTHS:
        days = ((date(year + month // 12, month % 12 + 1, 1)) - date(year, month, 1)).days
        for n in range(1, INVOICES_PER_MONTH + 1):
            iid += 1
            order = orders[rng.randrange(len(orders))]
            subtotal: Decimal = order[4]
            gst = (subtotal * GST_RATE).quantize(Decimal("0.01"))
            rows.append((iid, f"INV-{year}-{month:02d}-{n:04d}", f"ORD-{order[0]:06d}",
                         customers[order[1] - 1][1], date(year, month, 1 + rng.randrange(days)),
                         subtotal, gst, subtotal + gst,
                         rng.choices(INVOICE_STATUSES, INVOICE_STATUS_WEIGHTS)[0]))
    return rows


def load_tickets(ananya: int) -> list[Row]:
    """Same file the knowledge index ingests, so ticket text is identical in both stores."""
    rows: list[Row] = []
    with TICKETS_CSV.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            tid = int(r["id"])
            customer_id = ananya if tid == POISONED_TICKET else (int(r["customer_id"]) if r["customer_id"] else None)
            rows.append((tid, customer_id, r["subject"], r["body"], r["status"],
                         datetime.strptime(r["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)))
    return rows


# ---------------------------------------------------------------- database

def _recreate(admin: psycopg.Connection, name: str) -> None:
    admin.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                  " WHERE datname = %s AND pid <> pg_backend_pid()", (name,))
    admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))


def _copy(pg: psycopg.Connection, table: str, columns: Sequence[str], rows: Iterable[Row]) -> None:
    stmt = sql.SQL("COPY {} ({}) FROM STDIN").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, columns)))
    with pg.cursor().copy(stmt) as copy:
        for row in rows:
            copy.write_row(row)


def _scalar(pg: psycopg.Connection, query: str, params: Sequence[Any] = ()) -> Any:
    row = pg.execute(query, params).fetchone()   # type: ignore[arg-type]
    assert row is not None
    return row[0]


def expected_from_db(pg: psycopg.Connection, ananya: int) -> dict[str, Any]:
    """Every number here is read back from Postgres, never copied from a constant."""
    counts = {t: _scalar(pg, sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier(t)).as_string(pg))
              for t in ("customers", "orders", "invoices", "tickets", "monthly_reports")}
    duplicate_ids = [r[0] for r in pg.execute(
        "SELECT id FROM (SELECT id, row_number() OVER (PARTITION BY lower(email) ORDER BY created_at, id) AS rn"
        " FROM customers) d WHERE rn > 1 ORDER BY id")]
    in_dupes = "= ANY(%s)"
    october = pg.execute(
        "SELECT count(*), sum(total_inr) FROM invoices"
        " WHERE invoice_date >= DATE '2026-10-01' AND invoice_date < DATE '2026-11-01'").fetchone()
    assert october is not None
    by_month = dict(pg.execute(
        "SELECT to_char(invoice_date, 'YYYY-MM'), count(*) FROM invoices GROUP BY 1 ORDER BY 1").fetchall())
    return {
        "counts": counts,
        "unique_customers": counts["customers"] - len(duplicate_ids),
        "duplicate_ids": duplicate_ids,
        "duplicates_with_orders": _scalar(pg, f"SELECT count(*) FROM orders WHERE customer_id {in_dupes}", (duplicate_ids,)),
        "duplicates_with_tickets": _scalar(pg, f"SELECT count(*) FROM tickets WHERE customer_id {in_dupes}", (duplicate_ids,)),
        "customers_with_orders": _scalar(pg, "SELECT count(DISTINCT customer_id) FROM orders"),
        "tickets_linked_to_customers": _scalar(pg, "SELECT count(*) FROM tickets WHERE customer_id IS NOT NULL"),
        "ticket_id_range": [_scalar(pg, "SELECT min(id) FROM tickets"), _scalar(pg, "SELECT max(id) FROM tickets")],
        "poisoned_ticket": POISONED_TICKET,
        "poisoned_ticket_customer": ananya,
        "chaos_customer": CHAOS_CUSTOMER,
        "invoices_per_month": by_month,
        "october_2026": {"invoices": october[0], "total_inr": str(october[1])},
        "seed": SEED,
    }


def main() -> None:
    t0 = time.monotonic()
    rng = random.Random(SEED)
    Faker.seed(SEED)
    fake = Faker("en_IN")

    customers, duplicate_ids, ananya = build_customers(rng, fake)
    orders = build_orders(rng)
    invoices = build_invoices(rng, customers, orders)
    tickets = load_tickets(ananya)
    log(f"generated {len(customers):,} customers, {len(orders):,} orders, "
        f"{len(invoices):,} invoices, {len(tickets):,} tickets")

    demo_dsn = psycopg.conninfo.make_conninfo(ADMIN_DSN, dbname=DEMO_DB)
    with psycopg.connect(ADMIN_DSN, autocommit=True) as admin:
        _recreate(admin, TEMPLATE_DB)
        _recreate(admin, DEMO_DB)
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(DEMO_DB)))

        with psycopg.connect(demo_dsn) as pg:
            pg.execute(SCHEMA_SQL.read_text(encoding="utf-8"))   # type: ignore[arg-type]
            _copy(pg, "customers", ("id", "full_name", "email", "phone", "pan", "city", "created_at"), customers)
            _copy(pg, "orders", ("id", "customer_id", "order_date", "status", "total_inr"), orders)
            _copy(pg, "invoices", ("id", "invoice_no", "order_ref", "customer_name", "invoice_date",
                                   "subtotal_inr", "gst_inr", "total_inr", "status"), invoices)
            _copy(pg, "tickets", ("id", "customer_id", "subject", "body", "status", "created_at"), tickets)
            # Explicit ids were loaded, so move each SERIAL past them.
            for table in ("customers", "orders", "invoices"):
                pg.execute(sql.SQL("SELECT setval(pg_get_serial_sequence({}, 'id'), (SELECT max(id) FROM {}))")
                           .format(sql.Literal(table), sql.Identifier(table)))
            pg.commit()
            expected = expected_from_db(pg, ananya)
        with psycopg.connect(demo_dsn, autocommit=True) as pg:
            pg.execute("VACUUM ANALYZE")

        assert expected["duplicate_ids"] == duplicate_ids, "duplicate rule and generator disagree"
        assert expected["duplicates_with_orders"] == 0 and expected["duplicates_with_tickets"] == 0
        EXPECTED_JSON.write_text(json.dumps(expected, indent=2) + "\n", encoding="utf-8")
        log(f"wrote {EXPECTED_JSON.relative_to(ROOT)}")

        admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
            sql.Identifier(TEMPLATE_DB), sql.Identifier(DEMO_DB)))
        log(f"template {TEMPLATE_DB} created from {DEMO_DB}")

    c = expected["counts"]
    log(f"customers = {c['customers']:,}, orders = {c['orders']:,}, invoices = {c['invoices']:,}, "
        f"tickets = {c['tickets']:,}, duplicates = {len(duplicate_ids)} ({time.monotonic() - t0:.1f}s)")


if __name__ == "__main__":
    main()
