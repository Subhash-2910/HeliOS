"""Canonicalisation, hashing and the signed bytes (contracts/canonical.md). No database."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

from nacl.signing import SigningKey

from app.eye import canonical
from app.eye.analyse import analyse

# The worked mini-example in contracts/canonical.md.
BEFORE_IMAGES = [
    {"city": "Pune", "created_at": "2026-03-01T10:00:00Z", "email": "a@x.in", "full_name": "A One",
     "id": 4784, "pan": "ABCDE1234F", "phone": "9000000001"},
    {"city": "Pune", "created_at": "2026-03-02T10:00:00Z", "email": "a@x.in", "full_name": "A One",
     "id": 4785, "pan": "ABCDE1234F", "phone": "9000000001"},
]
DOC_ROWS_DIGEST = "79bd9c72644387e6badec98508ec807deaeb58985c261632545520788c87f543"
DOC_ACTION_HASH = "a6c27427e83a1fddbf6cf2c12bd22a21e6ba4880f1f619a4fe764676c00a3003"
DOC_SQL = "DELETE FROM customers WHERE id IN (4784, 4785)"


def doc_canonical(**overrides: object) -> str:
    args: dict = dict(db="helios_demo", table="customers", proposal_id="prop_01J8EXAMPLE", sql=DOC_SQL,
                      params=[], row_ids=[4784, 4785], digest=DOC_ROWS_DIGEST, linked={"orders": 0},
                      expires_at="2026-11-14T03:40:00Z")
    return canonical.canonical_action(**{**args, **overrides})


def test_contract_vector_rows_digest() -> None:
    assert canonical.rows_digest(BEFORE_IMAGES) == DOC_ROWS_DIGEST


def test_contract_vector_action_hash_and_signed_bytes() -> None:
    text = doc_canonical()
    assert text.startswith('{"db":"helios_demo","expires_at":"2026-11-14T03:40:00Z","linked":{"orders":0},"params":[]')
    assert " " not in text.replace(DOC_SQL, "")           # no whitespace outside values
    assert canonical.action_hash(text) == DOC_ACTION_HASH
    message = canonical.signed_message(DOC_ACTION_HASH)
    assert message == b"HELIOS-APPROVAL-v1\n" + DOC_ACTION_HASH.encode() and len(message) == 83


def test_sqlglot_normalisation_reproduces_the_contract_sql() -> None:
    assert analyse("delete from customers where id in (4784,4785);").normalised_sql == DOC_SQL


def test_rows_digest_is_jsonl_with_a_trailing_newline_and_empty_is_the_empty_hash() -> None:
    lines = "".join(json.dumps(r, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
                    for r in BEFORE_IMAGES)
    assert canonical.rows_digest(BEFORE_IMAGES) == hashlib.sha256(lines.encode()).hexdigest()
    assert canonical.rows_digest([]) == hashlib.sha256(b"").hexdigest()


def test_any_change_to_the_action_changes_the_hash() -> None:
    base = canonical.action_hash(doc_canonical())
    changed_row = [dict(BEFORE_IMAGES[0], phone="9000000002"), BEFORE_IMAGES[1]]
    variants = [
        doc_canonical(digest=canonical.rows_digest(changed_row)),       # a row's content changed
        doc_canonical(row_ids=[4784]),                                   # the row set changed
        doc_canonical(linked={"orders": 1}),                             # a linked record appeared
        doc_canonical(sql=DOC_SQL + " AND 1 = 1"),
        doc_canonical(params=[1]),
        doc_canonical(expires_at="2026-11-14T03:45:00Z"),
        doc_canonical(proposal_id="prop_OTHER"),
        doc_canonical(db="helios_prod"),
    ]
    hashes = {canonical.action_hash(v) for v in variants}
    assert base not in hashes and len(hashes) == len(variants)


def test_value_encoding() -> None:
    ist = timezone(timedelta(hours=5, minutes=30))
    assert canonical.jsonable(datetime(2026, 3, 1, 15, 30, tzinfo=ist)) == "2026-03-01T10:00:00Z"
    assert canonical.jsonable(datetime(2026, 3, 1, 10, 0, 0, 250000, tzinfo=UTC)) == "2026-03-01T10:00:00.250000Z"
    assert canonical.jsonable(date(2026, 10, 31)) == "2026-10-31"
    assert canonical.jsonable(Decimal("1234.50")) == "1234.50"       # exact Postgres text, not 1234.5
    assert canonical.jsonable(None) is None and canonical.jsonable(True) is True
    assert canonical.jsonable(4784) == 4784
    assert canonical.jsonable({"a": [Decimal("1.0"), None]}) == {"a": ["1.0", None]}


def test_non_ascii_names_are_not_escaped() -> None:
    image = {"full_name": "Añjali ಕನ್ನಡ", "id": 1}
    assert canonical.dumps(image) == '{"full_name":"Añjali ಕನ್ನಡ","id":1}'
    assert canonical.rows_digest([image]) == hashlib.sha256((canonical.dumps(image) + "\n").encode()).hexdigest()


def test_row_image_and_row_hash_follow_content() -> None:
    a = canonical.row_image(["id", "total_inr"], [7, Decimal("10.00")])
    assert a == {"id": 7, "total_inr": "10.00"}
    assert canonical.row_hash(a) == canonical.row_hash({"total_inr": "10.00", "id": 7})   # key order is irrelevant
    assert canonical.row_hash(a) != canonical.row_hash({"id": 7, "total_inr": "10.01"})


def test_expiry_is_whole_seconds_utc_and_judged_by_the_given_clock() -> None:
    now = datetime(2026, 11, 14, 3, 35, 0, 987654, tzinfo=UTC)
    expires = canonical.expiry(300, now)
    assert expires == "2026-11-14T03:40:00Z"
    assert not canonical.is_expired(expires, now)
    assert not canonical.is_expired(expires, datetime(2026, 11, 14, 3, 39, 59, tzinfo=UTC))
    assert canonical.is_expired(expires, datetime(2026, 11, 14, 3, 40, 0, tzinfo=UTC))


def test_signature_round_trip_over_the_contract_message() -> None:
    key = SigningKey(bytes(range(32)))
    signed = key.sign(canonical.signed_message(DOC_ACTION_HASH))
    assert len(signed.signature) == 64
    key.verify_key.verify(canonical.signed_message(DOC_ACTION_HASH), signed.signature)
