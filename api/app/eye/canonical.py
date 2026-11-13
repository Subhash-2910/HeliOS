"""Canonical action, hashing and the signed message (contracts/canonical.md, spec 4.6).

One encoding for everything that is hashed or stored as a row image:
    json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
Timestamps are ISO 8601 UTC ending in Z (microseconds only when non-zero), numerics are the
exact Postgres text (str(Decimal)), SQL NULL is JSON null.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Sequence
from uuid import UUID

from sqlglot import exp

VERSION = 1
SIGN_PREFIX = "HELIOS-APPROVAL-v1\n"
RowImage = dict[str, Any]


def jsonable(value: Any) -> Any:
    """A Postgres value as it appears in row images, previews and undo records."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        utc = value.astimezone(UTC) if value.tzinfo else value.replace(tzinfo=UTC)
        fmt = "%Y-%m-%dT%H:%M:%S.%fZ" if utc.microsecond else "%Y-%m-%dT%H:%M:%SZ"
        return utc.strftime(fmt)
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, float):
        return value
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value).hex()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return str(value)


def dumps(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def row_image(columns: Sequence[str], row: Sequence[Any]) -> RowImage:
    return {c: jsonable(v) for c, v in zip(columns, row)}


def row_hash(image: RowImage) -> str:
    """Digest of one row image; lets a stale approval name exactly which rows changed."""
    return hashlib.sha256(dumps(image).encode()).hexdigest()


def rows_digest(images: Sequence[RowImage]) -> str:
    """SHA-256 over the before-images as JSON lines, in primary-key order, each line ending
    with a newline. No rows hashes the empty byte string."""
    h = hashlib.sha256()
    for image in images:
        h.update(dumps(image).encode())
        h.update(b"\n")
    return h.hexdigest()


def normalise_sql(ast: exp.Expression) -> str:
    return ast.sql(dialect="postgres", pretty=False, comments=False)


def expiry(ttl_seconds: int, now: datetime | None = None) -> str:
    """Whole seconds, UTC, Z suffix."""
    at = (now or datetime.now(UTC)) + timedelta(seconds=ttl_seconds)
    return at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_expired(expires_at: str, now: datetime | None = None) -> bool:
    at = datetime.strptime(expires_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    return (now or datetime.now(UTC)) >= at


def canonical_action(*, db: str, table: str | None, proposal_id: str, sql: str, params: Any,
                     row_ids: Sequence[Any], digest: str, linked: dict[str, int], expires_at: str) -> str:
    """The exact string that is hashed, shown to the approver and bound by the signature."""
    return dumps({
        "v": VERSION, "db": db, "table": table, "proposal_id": proposal_id, "sql": sql,
        "params": jsonable(params), "row_ids": list(row_ids), "rows_digest": digest,
        "linked": linked, "expires_at": expires_at,
    })


def action_hash(canonical: str) -> str:
    return hashlib.sha256(canonical.encode()).hexdigest()


def signed_message(action_hash_hex: str) -> bytes:
    """The bytes an approver signs: 19 + 64 = 83 ASCII bytes, no trailing newline."""
    return (SIGN_PREFIX + action_hash_hex).encode("ascii")
