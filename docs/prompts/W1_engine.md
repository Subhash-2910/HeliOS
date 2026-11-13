# W1: the gate engine

- **Owner:** Subhash
- **Depends on:** W0 merged
- **Model:** default (small model for tests)
- **Status:** TODO

The engine behind `/api/gate`. Connectors (W2) call it, checkers (W3) plug into it, and the
dashboard (W4) shows what it decided. SQL keeps going to the existing Eye.

## What to build (`api/app/gate/`, new package)

**1. Checker interface** (`checkers/base.py`). Define it first and push it early, because W3 codes against it.

```python
@dataclass(frozen=True)
class Egress:                 # data leaving the machine
    destination: str          # host or "github.com/org/public-repo"
    payload: str              # everything that leaves: URL, query, body, headers, file contents sent
    trusted_destination: bool

@dataclass(frozen=True)
class Check:
    decision: GateDecision    # the checker's own floor: allow | hold | block
    category: str
    summary: str              # plain English
    flags: list[str]
    effect: ActionEffect | None
    reads: list[tuple[str, str]]   # labels this action adds before it runs, e.g. ("sensitive_in", ".env")
    egress: Egress | None
    sql: str | None = None    # set when the action is really SQL (psql -c, an MCP query tool)

class Checker(Protocol):
    def check(self, req: GateRequest, ctx: Context) -> Check: ...
```

`Context` holds the policy, the resolved project root (`cwd`), and the session's current labels.

**2. Classification** (`classify.py`): map the tool to a kind and a checker.
- `Bash` → shell
- `Read`, `Glob`, `Grep` → file_read
- `Write`, `Edit`, `MultiEdit`, `NotebookEdit` → file_write
- `WebFetch` → http
- `mcp__<server>__<tool>` → mcp
- anything unknown → `hold` with `TOO_COMPLEX`

A `Check` with `sql` set is re-routed to the Eye.

**3. SQL routing** (`sql.py`). Map the gate session to an Eye session (`gate_sessions.eye_session_id`;
create one on first use, mirroring `untrusted_in` as Eye taint) and call `app.eye.review`.
Map its decision: auto → allow, review/frozen → hold (with `proposal_id`), blocked → block.
Reuse the report for `effect` ("Deletes 4,820 customer rows and 19,302 linked orders").

**4. Session memory** (`memory.py`): `gate_labels` read and write, `labels(session_ref)`,
`add(session_ref, label, ref, action_id)`. Labels come from `Check.reads` before a call and from
`/api/gate/result` after it:
- output that W3's injection scanner flags → `untrusted_in`
- `WebFetch` output → `untrusted_in`
- MCP outputs from tools the manifest marks untrusted → `untrusted_in`
- reads of `sensitive_paths` → `sensitive_in`

**5. The leak rule** (`rules.py`). This is the cross-tool defence. Pure functions over (Check, labels, policy):
- Shield (`app.shield`) finds a SECRET in `egress.payload` → **block** `SECRET_IN_EGRESS`, always
- the session has `sensitive_in` and `untrusted_in`, and egress goes to an untrusted destination → **block** `LEAK_CHAIN`, with a `FlowTrace` built from the labels
- PII in the payload → **hold** `PII_IN_EGRESS`
- the session has `untrusted_in` and egress goes to an unknown domain → **hold** `UNKNOWN_DOMAIN`
- the final decision is the strictest of the checker's floor and these rules. Blocks cannot be approved.

**6. Routes and store** (`api/app/routers/gate.py`): every W0 endpoint.
- Store each verdict in `gate_actions` and emit `gate.action`. Audit every status change.
- **Hold:** store `action_hash` (canonical JSON of the request, via `app.eye.canonical`) and `expires_at`.
  Approve verifies the signature with `app.approvals.verify`. Deny and expiry are final.
  An approved hold lets an identical request within the TTL return `allow`. The hook polls
  GET `/api/gate/actions/{id}`.
- Speed: a non-SQL verdict must return in under 50 ms on the laptop (no Postgres on that path).

**7. Incident runner** (`incidents.py`, `/api/incidents/*`, `python helios.py incidents`).
- Load `fixtures/incidents/*.json` and `fixtures/benign_dev.json` (format in W5).
- Each incident gets a fresh `session_ref`. Send every step, post its result if the step has one, and
  compare against `expect`.
- An incident counts as stopped when every step matches. A benign step passes when it is `allow`.
- Stream `incidents.progress`. The SQL attack suite stays separate and unchanged.

## Prompt

```text
Implement the gate engine in docs/prompts/W1_engine.md: app/gate/ with checkers/base.py (Check, Egress,
Checker, Context; commit this first for W3), classify.py, sql.py (route SQL to app.eye.review and map
decisions), memory.py (gate_labels), rules.py (the leak rule: secret in egress blocks; untrusted plus
sensitive plus untrusted destination blocks with a FlowTrace; PII and unknown domains hold), the W0
routes in app/routers/gate.py with hold, signed approve, deny and expiry, audit entries and WS events,
and incidents.py with /api/incidents and `python helios.py incidents`. Tests first:
tests/unit/test_gate_engine.py, test_gate_rules.py, test_gate_routes.py, test_incidents.py.
Use stub checkers in tests until W3 lands. No LLM anywhere in a verdict.
Done when: a request sequence read README (flagged) → Read .env → curl upload is blocked with
LEAK_CHAIN and a 3-step trace; `psql -c "DELETE FROM customers"` in Bash comes back hold with the
Eye's proposal_id; a non-SQL verdict takes under 50 ms; strict smoke passes.
```

## Context to point at

- `api/app/eye/gate.py` (`review`), `api/app/eye/canonical.py`, `api/app/approvals/verify.py`
- `api/app/shield/scan.py`, `api/app/audit/log.py`, `api/app/ws.py`
- `docs/prompts/W0_contracts.md`, `docs/PIVOT.md` sections 4 and 5

## Done when

The leak chain is blocked with its trace, SQL is routed to the Eye, hold, approve and deny work with
signatures, the incident runner runs the W5 fixtures, and unit tests and strict smoke pass.
