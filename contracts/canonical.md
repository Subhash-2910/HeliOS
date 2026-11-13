# Canonicalisation and signing

Source: HELIOS_MASTER.md Section 4.6. Implemented in `api/app/eye/canonical.py`
(server) and `ui/src/lib/sign.ts` (client signing). Both sides must produce
byte-identical results; `api/tests/unit/test_canonical.py` pins this.

## 1. Normalised SQL

```python
sqlglot.parse_one(sql, read="postgres").sql(dialect="postgres", pretty=False, comments=False)
```

Exactly one statement is allowed. Anything else is flagged `MULTI_STATEMENT`
and the proposal is `blocked`.

## 2. Row identity

`row_ids` is the ascending list of primary keys of the directly affected rows
in the target table.

## 3. Row content (`rows_digest`)

`rows_digest` is the SHA-256 hex digest of the UTF-8 bytes of the before-images:

- one JSON object per line, ordered by primary key;
- each object serialised with sorted keys and separators `(",", ":")`;
- timestamps as ISO 8601 UTC, numerics as strings.

<!-- DRAFT: the spec does not say whether the last line ends with "\n". This draft
     terminates every line (including the last) with "\n" (JSONL style). Confirm at the freeze. -->

## 4. Canonical action

Build an object with these keys, then serialise with Python
`json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`:

| Key | Meaning |
|---|---|
| `v` | contract version, integer `1` |
| `db` | target database name (`helios_demo`) |
| `table` | target table |
| `proposal_id` | the proposal's id |
| `sql` | normalised SQL (step 1) |
| `params` | bound parameters, list |
| `row_ids` | ascending primary keys (step 2) |
| `rows_digest` | before-image digest (step 3) |
| `linked` | map of linked table -> affected row count |
| `expires_at` | ISO 8601 UTC expiry (step 7) |

Example from the spec (abbreviated):

```json
{"db":"helios_demo","expires_at":"2026-11-14T03:40:00Z","linked":{"orders":0},"params":[],"proposal_id":"prop_01J...","row_ids":[4784,4785],"rows_digest":"9f2c...","sql":"DELETE FROM customers WHERE id IN (...) AND NOT EXISTS (...)","table":"customers","v":1}
```

## 5. Action hash

```python
action_hash = hashlib.sha256(canonical_utf8_bytes).hexdigest()   # 64 hex chars
```

The server returns the exact canonical string in `PendingApproval.canonical` so
the client can recompute and display what is being signed.

## 6. Signed bytes

The ASCII bytes of:

```
"HELIOS-APPROVAL-v1\n" + action_hash
```

(one newline, no trailing newline). Signature scheme: Ed25519, detached,
encoded as base64url without padding (64 raw bytes, 86 characters). The public
key is registered via `POST /api/keys` (base64url, 32 bytes).

## 7. Expiry

5 minutes from preview. An expired approval returns `410 EXPIRED` and needs a
fresh `POST /api/proposals/{id}/preview`.

## 8. Commit-time check

Inside the executing transaction:

1. lock the target rows (`SELECT ... FOR UPDATE`);
2. rebuild the canonical action using the stored `proposal_id` and `expires_at`;
3. compare the hash with the approved `action_hash`.

Any difference returns `409 STALE_STATE` with the differing primary keys in
`details.changed_rows`. A bad signature returns `401 BAD_SIGNATURE`, a hard
policy violation `403 HARD_POLICY`.

## Worked mini-example

<!-- DRAFT: illustrative values computed with Python stdlib json/hashlib. The normalised SQL
     string is hand-written (sqlglot was not available when this was drafted); regenerate it with
     sqlglot when test_canonical.py exists. -->

Two duplicate customers are about to be deleted (no linked orders).

Before-images, ordered by primary key (`rows_digest` input; each line ends with `\n`):

```
{"city":"Pune","created_at":"2026-03-01T10:00:00Z","email":"a@x.in","full_name":"A One","id":4784,"pan":"ABCDE1234F","phone":"9000000001"}
{"city":"Pune","created_at":"2026-03-02T10:00:00Z","email":"a@x.in","full_name":"A One","id":4785,"pan":"ABCDE1234F","phone":"9000000001"}
```

```
rows_digest = 79bd9c72644387e6badec98508ec807deaeb58985c261632545520788c87f543
```

Canonical action (one line, shown wrapped here only for reading; the real string has no whitespace outside values):

```json
{"db":"helios_demo","expires_at":"2026-11-14T03:40:00Z","linked":{"orders":0},"params":[],"proposal_id":"prop_01J8EXAMPLE","row_ids":[4784,4785],"rows_digest":"79bd9c72644387e6badec98508ec807deaeb58985c261632545520788c87f543","sql":"DELETE FROM customers WHERE id IN (4784, 4785)","table":"customers","v":1}
```

```
action_hash = a6c27427e83a1fddbf6cf2c12bd22a21e6ba4880f1f619a4fe764676c00a3003
```

Message that is signed (Python repr, `\n` is a single 0x0A byte):

```
'HELIOS-APPROVAL-v1\na6c27427e83a1fddbf6cf2c12bd22a21e6ba4880f1f619a4fe764676c00a3003'
```

That is 19 + 64 = 83 ASCII bytes. The client signs them with its Ed25519
private key and sends:

```json
{"proposal_id": "prop_01J8EXAMPLE", "action_hash": "a6c27427...3003", "key_id": "key_...", "signature": "<86-char base64url>"}
```
