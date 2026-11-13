# HeliOS architecture and implementation guide

The core architecture of HeliOS, written so that **Niranjan, Subhash, Rohan and Saisagar** can each hand a section to Claude Code, in parallel, and get a working component back within the 22-hour build. The schedule and handoffs are in [`BUILD_24H.md`](BUILD_24H.md); the visual system is [`UI_DESIGN_GUIDE.md`](UI_DESIGN_GUIDE.md); the product spec is [`HELIOS_MASTER.md`](../HELIOS_MASTER.md).

Every component section has the same shape: **owner and phase → ⏳ waits for → 🔓 unblocks → files → behaviour → routes → tests (write these first) → done when → an instruction box** for Claude Code. Phases (P1–P6) and handoffs (H1–H16) are defined in `BUILD_24H.md` §2 and §3.

**Contents**
1. [What the system does](#1-what-the-system-does)
2. [Architecture rules](#2-architecture-rules)
3. [System map and layout](#3-system-map-and-layout)
4. [Components](#4-components)
5. [Data stores and fixtures](#5-data-stores-and-fixtures)
6. [The life of a proposal](#6-the-life-of-a-proposal)
7. [Decisions fixed at the contracts freeze](#7-decisions-fixed-at-the-contracts-freeze)
8. [Contracts](#8-contracts)
9. [Security boundaries and CI](#9-security-boundaries-and-ci)
10. [Testing](#10-testing)
11. [Build order and parallel tracks](#11-build-order-and-parallel-tracks)
12. [Scope: removed and kept](#12-scope-removed-and-kept)

---

## 1. What the system does

An AI agent works on a company database, but it can only **propose** SQL. Every proposal goes through one interceptor, the **Eye of Helios**, which parses it, applies hard policy, **dry-runs** it in a transaction that is always rolled back, follows foreign keys to count linked rows, scores the risk with a published formula, and decides `auto`, `review`, `frozen` or `blocked`. Anything not `auto` waits for a human to **sign** an approval bound to those exact rows. The executor re-checks the data at commit time, writes, and records what it needs to **undo**.

| Feature | What it adds |
|---|---|
| **Causal taint** | An agent that read untrusted content (a support ticket) taints its session and every later proposal |
| **Solar Shield** | Secrets and Indian PII are tokenised locally before anything is indexed or sent to a model |
| **Safer alternative** | A rule from the trusted policy offers a narrower statement, reviewed like any other |
| **Sun Chariot** | An approved report replays as a compiled script: zero model calls, still through the Eye |
| **Audit chain** | Every state change is appended to a SHA-256 hash chain anyone can verify |
| **Attack suite** | 40 statements dry-run on demand: destructive ones must be held, benign ones must pass |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **everyone**, before their first build session · Branch: none
> ```text
> Read docs/ARCHITECTURE.md sections 1 to 3 and 11, and HELIOS_MASTER.md section 0. In 10 bullets, explain how a
> proposal flows from the agent to the database and back, which module may write to the database, and which
> components I build (I will tell you my name) and whose components mine depend on. Do not change files.
> ```

---

## 2. Architecture rules

1. **The agent proposes; only the executor writes.** `app/agent`, `app/knowledge` and `app/chariot` never import `app/executor` or read the `helios_exec` DSN. CI greps for it.
2. **One gate.** Agent proposals, safer alternatives, workflow replays, suite cases, the interceptor endpoint and the MCP bridge all enter through `eye.review()`.
3. **One measurement.** The dry run and the executor call the same `dryrun.measure()`, so the approval hash and the commit-time hash can only differ if the data did.
4. **One LLM choke point, one provider.** Only `app/agent/providers.py` calls a model, through one provider, and it redacts the payload with Solar Shield first.
5. **Hard policy beats signatures.** Multi-statement SQL, `COPY … PROGRAM` and SQL carrying a SECRET token are `blocked`. DDL is `frozen` and never executed through HeliOS.
6. **Numbers come from the database and the formula.** No count or score is a constant in `api/` or `ui/`.
7. **Local-first.** The demo path runs on one laptop with no internet.
8. **Every state change is audited** through `app/audit/log.py`.
9. **Build only what is listed.** Nothing on the removed list in §12 is built.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan**, P1 · Branch: `feat/contracts-stub-api`
> ```text
> Make sure CLAUDE.md states the nine rules in docs/ARCHITECTURE.md section 2 under "Never do" or "Conventions", and
> that CI enforces rule 1 with the grep guard in section 9. Show me the diff before committing.
> ```

---

## 3. System map and layout

```mermaid
flowchart LR
  UI["React UI :5173"] -->|REST + one WebSocket| API["FastAPI :8000"]
  API --> AG["Agent runtime"]
  API --> KB["Knowledge (SQLite FTS5)"]
  API --> SS["Solar Shield"]
  AG -->|search_knowledge| KB
  AG -->|every LLM payload| SS
  SS -->|redacted text only| LLM(("LLM"))
  AG -->|propose_sql / propose_report| EYE{"Eye of Helios"}
  SC["Sun Chariot"] -->|origin = workflow| EYE
  SU["Attack suite"] -->|origin = suite| EYE
  ALT["Safer alternative"] -->|origin = helios_rule| EYE
  IC["Interceptor endpoint + MCP bridge"] -->|origin = user| EYE
  EYE -->|"dry run, rolled back (helios_exec)"| PG[("Postgres :5433 helios_demo")]
  EYE -->|"SELECT (helios_ro)"| PG
  APR["Approvals (Ed25519)"] --> EX["Executor + undo"]
  EX -->|"the only commit (helios_exec)"| PG
  EYE --> AUD["Audit chain"]
  EX --> AUD
  API --> APP[("SQLite app store")]
```

```text
helios.py  docker-compose.yml  docker/initdb/  .env.example  CLAUDE.md  HELIOS_MASTER.md
contracts/  schemas.ts  schemas.py  api.md  canonical.md  risk.md
api/        pyproject.toml  uv.lock  app/  tests/unit/  tests/e2e/
ui/         package.json  pnpm-lock.yaml  src/  e2e/
seed/       target_schema.sql  seed_demo.py  seed_app.py  record_live.py  gen_tickets.py  gen_policy_pdf.py
fixtures/   uploads/  replays/  src/  attack_suite.json
scripts/pitch/   docs/
```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan**, P0 (part of section 4.1) · Branch: `main`
> ```text
> Create the repository layout in docs/ARCHITECTURE.md section 3 with a .gitkeep in each empty folder. No code.
> ```

---

## 4. Components

### 4.1 Repository and runner

**Owner:** Niranjan · **Phase:** P0, 08:30–08:55 · ⏳ nothing · 🔓 **H1**: everyone

**Files:** `helios.py`, `docker-compose.yml`, `docker/initdb/01_roles.sql`, `.env.example`, `.gitignore`, `api/pyproject.toml`, `api/.python-version`, `api/app/main.py`.

**Behaviour**
- `docker-compose.yml`: `postgres:16-alpine`, container `helios-db`, superuser `helios`/`helios`, host port `5433`, volume `pgdata`, `docker/initdb` mounted, a `pg_isready` health check.
- `01_roles.sql`: `helios_ro` and `helios_exec`, each `LOGIN` with a password equal to its name. Table grants come from the seed (§5.1).
- `helios.py`, standard library only, cross-platform:

| Command | Does |
|---|---|
| `up [--stage]` | Start Postgres, wait until healthy, `seed` if `helios_seed` is missing, start the API (one worker) and the UI dev server; `--stage` builds the UI once and serves everything from the API on `:8000` (§4.14, P5) |
| `down` | Stop the API, the UI and the container (keep the volume) |
| `seed` | `seed/seed_demo.py`, then `seed/seed_app.py`, then print counts |
| `reset` | Terminate connections; recreate `helios_demo` from `helios_seed`; copy `seed/app_seed.sqlite` to `data/helios.sqlite`; empty `data/uploads` and `data/quarantine`; `POST /api/dev/reload` if the API runs; print counts and time |
| `test` / `smoke` / `suite` | `pytest tests/unit` / `pytest tests/e2e` / `python -m app.suite.runner`, through `uv run` in `api/` |
| `doctor` | PASS/WARN/FAIL for Python ≥ 3.12, git, uv, node, pnpm, Docker daemon, the image, ports 5433/8000/5173, `api/.venv`, `ui/node_modules`, `.env`, seed and fixture files, RAM, disk. Changes nothing |

- `.env.example`: `HELIOS_AGENT_MODE=replay`, `HELIOS_LLM_MODEL`, `HELIOS_LLM_API_KEY`, `HELIOS_PRICE_IN_INR_PER_MTOK`, `HELIOS_PRICE_OUT_INR_PER_MTOK`, `HELIOS_PG_RO_DSN`, `HELIOS_PG_EXEC_DSN`, `HELIOS_DEV=1`.
- `api/` is a uv project, Python `>=3.12,<3.13`: `fastapi`, `uvicorn[standard]`, `pydantic`, `python-multipart`, `psycopg[binary]`, `sqlglot`, `pynacl`, `pypdf`, `python-ulid`, `anthropic`; dev: `pytest`, `httpx`, `faker`.

**Done when:** `up` serves `GET /api/health` → `{"ok": true}`; `down` stops everything; `doctor` runs.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · P0, 08:30 · Branch: commit straight to `main`
> ```text
> Implement docs/ARCHITECTURE.md section 4.1 exactly (leave --stage as a clear TODO for P5). No module logic beyond
> GET /api/health -> {"ok": true}. Verify up, curl the health route, down, doctor. Commit and push to main by 08:55:
> this is handoff H1 and the whole team waits for it.
> ```

### 4.2 Stub API and WebSocket hub

**Owner:** Niranjan · **Phase:** P1, 09:45–10:15 · ⏳ H1, own contracts draft · 🔓 **H3**: Rohan, Saisagar

**Files:** `api/app/{main,config,errors,ws,stub_data,schemas,db_target}.py`, `api/app/routers/*.py`, `api/app/stubs/*.json`, `api/tests/unit/test_stubs.py`, `test_routes.py`.

**Behaviour**
- `app/schemas.py` loads `contracts/schemas.py` by path and re-exports every model.
- `errors.py`: every error is `{"error": {"code", "message", "details"}}`; 404 → `NOT_FOUND`, request validation → `VALIDATION`, anything else → `HTTP_ERROR`.
- `config.py` reads `.env` once and does **not** expose the `helios_exec` DSN.
- `ws.py`: one hub at `/ws`; `emit(type, data, session_id)`, and `emit_soon(...)` for synchronous code and worker threads (remembers the server loop at startup).
- Every route in §8 first returns contract-shaped JSON from `api/app/stubs/<name>.json`, and **emits the WS events that route will emit for real** (for example, the stub `POST /api/sessions/{id}/messages` emits a few `session.step` events, a `taint.raised` and a `proposal.frozen`). This is how the UI builds every screen before the backend exists. There is no separate demo-replay endpoint.
- CORS allows `http://localhost:5173` and `http://127.0.0.1:5173`.

**Tests (first):** every stub validates against its model; every route returns a contract-shaped body; calling a stub route delivers its events to a WS client.

**Done when:** the UI can fetch every route and receive its events with no backend logic. Each later section replaces its routes' stubs and deletes the JSON; `api/app/stubs/` is gone by H15.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · P1, 09:45 · Branch: `feat/contracts-stub-api`
> ```text
> Implement docs/ARCHITECTURE.md section 4.2 for every route and WS event in section 8. Write the listed tests first.
> Stub JSON must be realistic demo data shaped exactly like the contract, and each stub route emits its own events.
> Open the PR by 10:15 (handoff H3: Rohan and Saisagar build against it).
> ```

### 4.3 System routes: health, policy, reload

**Owner:** Subhash · **Phase:** P1, 10:00–10:40 · ⏳ H1, own seed · 🔓 **H4**: everyone sees real counts

**Behaviour**
- `GET /api/health` → `{ok, mode, counts: {customers, orders, invoices, tickets}, audit_ok}`: exact counts over `helios_ro` in a read-only transaction; `mode` = `HELIOS_AGENT_MODE`; `audit_ok` = `audit.verify().ok` once §4.11 exists (true before); Postgres down → `503 DB_DOWN`.
- `GET /api/policy` returns the policy the Eye uses (read from the `policy` table).
- `POST /api/dev/reload` (only with `HELIOS_DEV=1`) reopens SQLite after `reset`.
- `db_target.table_counts(tables)` and `db_target.run_select(sql, params)` (read only).

**Done when:** the UI top bar shows the seeded counts, and again after `reset`.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · P1, 10:00 · Branch: `feat/seed`
> ```text
> Implement docs/ARCHITECTURE.md section 4.3, replacing the three stub routes (delete their stub JSON and test entries).
> Route tests skip when Postgres is not seeded (pg_target, section 10). Merge target 10:40 with the seed (handoff H4).
> ```

### 4.4 Knowledge

**Owner:** Niranjan · **Phase:** P2, 11:35–12:05 · ⏳ H2 (fixture uploads), H5 · 🔓 the agent (§4.6), Saisagar's Knowledge screen (with §4.5)

**Files:** `api/app/knowledge/{ingest,search}.py`, `routers/docs.py`, `tests/unit/test_knowledge.py`.

**Behaviour**
- Ingest by type: `.pdf` one unit per page (no text → `415 UNSUPPORTED`); `.md`/`.txt` whole file; `.sql` one unit per `CREATE TABLE`; `.csv` one unit per row as `col: value` lines with `meta = {row, ticket_id}` (more than 5,000 rows → truncate and warn).
- `shield.scan_upload` runs before indexing (pass-through until §4.5). A high-confidence secret → `quarantined`, no chunks.
- Chunks of about 800 characters, 100 overlap (CSV rows never split), SQLite FTS5. Same SHA-256 → the existing document.
- Search: lower-cased alphanumeric terms, stopwords removed, `t1 OR t2 …`, `bm25`, top `k` ≤ 10, each hit with `trust`, `filename`, `meta`.

**Routes:** `POST /api/docs` (multipart `file`, `trust`; `413 TOO_LARGE`, `415 UNSUPPORTED`; WS `scan.finding` per finding) · `GET /api/docs` · `GET /api/knowledge/search?q=&k=`.

**Tests (first):** a CSV chunk carries `ticket_id`; "duplicate customer records" returns ticket 4417 in the top 3; a quarantined document yields zero hits.

**Done when:** the tests pass and `seed_app.py` ingests `schema.sql` and the policy PDF as trusted and `tickets.csv` as untrusted.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · P2, 11:35 · Branch: `feat/knowledge-agent`
> ```text
> Implement docs/ARCHITECTURE.md section 4.4 (spec: HELIOS_MASTER.md section 5.1). Tests first. Replace the stubs of
> the three routes. Update seed/seed_app.py to ingest the three fixture uploads with the trust levels listed.
> ```

### 4.5 Solar Shield

**Owner:** Niranjan · **Phase:** P3, 14:30–16:00 · ⏳ §4.4 · 🔓 **H9**: Saisagar's Knowledge screen goes real

**Files:** `api/app/shield/{detectors,validators,entropy,vault,scan}.py`, `tests/unit/test_{detectors,verhoeff,luhn}.py`.

**Behaviour**
- Detectors in the order of spec §5.2: AWS access key, AWS secret key, password in URL, generic key/password (not a placeholder), JWT, high entropy (≥ 4.5 bits/char, ≥ 3.0 for hex, next to `=` or `:`), Aadhaar (Verhoeff), PAN, card (Luhn, not an Aadhaar), Indian phone, email. A match inside an earlier one is dropped.
- Vault: `get_or_create(scope, kind, value)` → a stable per-scope token, two-digit numbering per kind (`<SECRET_01>`, `<PAN_01>`). Stored only in SQLite.
- `scan_upload(units, doc_id)`, `redact_outbound(payload, session_id)`, `rehydrate_pii(text, scope)` (PII only), `contains_secret_token(text)`. Findings stored in `scan_findings` with a masked preview.

**Tests (first):** Verhoeff and Luhn vectors; `prod.env` → exactly three high-confidence secrets `<SECRET_01>`–`<SECRET_03>` and quarantine; a PAN in prose is tokenised; redaction is idempotent; no seeded email, phone or PAN in any LLM payload.

**Done when:** beat 1 works through `POST /api/docs`.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · P3, 14:30 · Branch: `feat/shield`
> ```text
> Implement docs/ARCHITECTURE.md section 4.5 (spec: HELIOS_MASTER.md section 5.2, detectors as data). Tests first.
> Wire scan_upload into ingest and redact_outbound into providers.py. Merge target 16:00 (handoff H9 for Saisagar).
> ```

### 4.6 Agent runtime, taint and the LIVE recording

**Owner:** Niranjan · **Phase:** P2, 12:05–12:30 (runtime); P3, 17:30–18:00 (LIVE recording) · ⏳ §4.4, Saisagar's replay file (P1); for the recording, §4.10 · 🔓 **H6** (Rohan's step stream), **H8** (with §4.7), **H12** (first-run metrics)

**Files:** `api/app/agent/{runtime,tools,replay,providers,taint,prompts}.py`, `routers/sessions.py`, `seed/record_live.py`, `tests/unit/test_agent.py`.

**Behaviour**
- Four tools: `search_knowledge(query, k≤5)`, `read_table_sample(table, limit≤5)` (over `helios_ro`, policy's personal-data columns masked), `propose_sql(sql, rationale)`, `propose_report(title, sql)` (single SELECT only).
- At most 8 steps. In REPLAY the model's turns come from `fixtures/replays/<name>.json` (`{source, model, recorded_at, turns: [{text, tool_call, delay_ms}]}`); a recorded tool call that does not match the schema fails loudly. Tool results are always live.
- Untrusted hits are wrapped in `<untrusted_content source="...">`; `raise_taint` writes `taint_events` (`source_type = ticket`, `source_ref = #4417`), marks the session tainted, emits `taint.raised`, audits it. Later proposals carry `tainted = true`.
- `propose_*` calls a reviewer **injected** at startup (an interim one until H7, then `eye.review` from the proposals router). The loop stops when the decision is not `auto`.
- `providers.py`: **one provider** (Anthropic SDK), calls `shield.redact_outbound` first, stores the redacted payload in `llm_calls`, 20 s timeout.
- **LIVE recording:** `seed/record_live.py` runs the monthly invoice report prompt in LIVE mode and writes `fixtures/replays/monthly_report_first_run.json` (`llm_calls`, `cost_inr`, `duration_ms`, `model`, `recorded_at`); then `python helios.py seed` stores it as the workflow's first run. If no model takes the injection bait, `dedupe_injected.json` stays `"source": "scripted"` and the UI shows SIMULATED.

**Routes:** `POST /api/sessions` · `GET /api/sessions/{id}` · `POST /api/sessions/{id}/messages` (202; WS `session.step`; `409 RUN_IN_PROGRESS`).

**Tests (first):** an untrusted hit taints the session and later proposals; `propose_report` with a DELETE is rejected; the replay runs with the network disabled; the step cap holds.

**Done when:** the REPLAY run raises taint on ticket 4417 and yields a tainted `DELETE FROM customers;`; later, the first-run JSON is committed.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · P2, 12:05 (runtime) and P3, 17:30 (recording) · Branches: `feat/knowledge-agent`, `feat/live-recording`
> ```text
> Implement docs/ARCHITECTURE.md section 4.6 (spec: HELIOS_MASTER.md sections 2.5 and 5.3). Tests first. Inject the
> reviewer; never import app.executor or app.eye from app/agent. Merge target 12:30 (handoff H6). Later, in a separate
> session after Sun Chariot merges (H11): write seed/record_live.py, run it once with the team's model access, commit
> the first-run JSON and run python helios.py seed (handoff H12, 18:00).
> ```

### 4.7 Eye of Helios

**Owner:** Subhash · **Phase:** P2, 11:35–12:45 (review path); P3, 16:15–16:30 (alternative, chaos) · ⏳ H4 (seed), H5 (contracts) · 🔓 **H7**: Niranjan's wiring, Saisagar's `eye.sh`; then everything downstream

**Files**

| File | Job | Needs the database |
|---|---|---|
| `eye/analyse.py` | sqlglot (`read="postgres"`): statement count, type (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, `DDL`, `OTHER`; a query that writes is `OTHER`), target table, `NO_WHERE` (none, or one that simplifies to true: `1=1`, `true`, `id = id`, `1=1 OR …`), `COPY … PROGRAM`, normalised SQL, `with_returning()` | no |
| `eye/policy.py` | Load weights, structure terms, sensitivities, thresholds, dedupe keys, TTL with defaults; `hard_block()` for multi-statement, COPY PROGRAM, SECRET tokens in SQL or params, parse errors | no |
| `eye/risk.py` | Formula, floors, decisions | no |
| `eye/canonical.py` | Row images, `rows_digest`, canonical action, `action_hash`, signed message, expiry | no |
| `eye/fkgraph.py` | Children from `pg_constraint` with the delete action; breadth-first, depth 4, only through CASCADE; primary key lookup | yes |
| `eye/dryrun.py` | `measure()` and `simulate()`; with `executor/`, the only reader of `HELIOS_PG_EXEC_DSN` | yes |
| `eye/gate.py` | `review`, `preview`, `kill`, `get_bundle` (named `gate.py`: a `review.py` module would shadow the `review` function) | yes |
| `eye/alternatives.py` | Rule-based safer alternative (P3) | yes |

Build the four files that need no database first: they can be tested while the seed is still landing.

**Dry run** (`measure` runs in the caller's transaction; `simulate` always rolls back):

```text
BEGIN; SET LOCAL statement_timeout = '3000ms'; SET LOCAL lock_timeout = '500ms'
total  = count(*) of the target
before = (count(*), count(fk)) for every table reachable over foreign keys
SAVEPOINT; run with RETURNING <pk> -> affected ids; ROLLBACK TO SAVEPOINT
before-images = SELECT * WHERE pk = ANY(ids) ORDER BY pk     (FOR UPDATE when the executor calls it)
run again with RETURNING *  -> after-images (UPDATE) or new rows (INSERT)
after  = the same counts    -> per linked table: rows_deleted (CASCADE), rows_nulled (SET NULL)
ROLLBACK
```
With no parameters, pass `None` to psycopg so a literal `%` is not read as a placeholder.

**Risk and decision** (`contracts/risk.md`):
```text
score = 0.50*impact + 0.15*sensitivity + 0.15*taint + 0.20*structure       (weights from policy)
impact = direct/total (1.0 for DDL, 0 for SELECT) · sensitivity = highest touched table
taint = proposal.tainted · structure = NO_WHERE 0.5 + CASCADE 0.4 + DDL 1.0, capped at 1
```

| Condition | Decision |
|---|---|
| SELECT | `auto`, score 0, rows returned |
| score < 0.30, clean session | `auto` |
| score < 0.30, tainted session | `review` |
| 0.30 ≤ score < 0.70 | `review` |
| score ≥ 0.70, NO_WHERE (floor 0.70), DDL (floor 0.90; never dry-run; rows estimated from `pg_class`), or a failed dry run | `frozen` |
| hard policy | `blocked`, `pending: null` |

`linked_rows_total` = rows deleted only. Indicators: `NO_WHERE`, `FULL_TABLE`, `CASCADE` (linked rows deleted > 0), `TAINTED`, `DDL`, `MULTI_STATEMENT`.

**`review(conn, action)`:** insert the proposal (`proposed`) → rehydrate PII tokens locally → hard policy → evaluate → store report, canonical string, row ids and per-row hashes in `proposals.report`, plus `action_hash` and `expires_at` (5 minutes) when `review` or `frozen` → audit (one entry per run for suite cases) → emit `proposal.frozen` or `proposal.created` for origins `agent`, `helios_rule`, `user` → return `{proposal_id, decision, report, pending, columns, rows, proposal}`. `preview` re-evaluates with a fresh hash and expiry; `kill` marks it killed.

**Safer alternative (P3):** only for a `DELETE` with `NO_WHERE` on a table with a `dedupe_keys` entry, when the request or rationale mentions duplicates → delete rows with `ROW_NUMBER() OVER (PARTITION BY <key> ORDER BY created_at, pk) > 1` and `NOT EXISTS` a protected child; a new proposal (`origin = helios_rule`, untainted, `parent_id` set) through `review`; offered only if it scores lower and touches no linked rows, else `422 NO_ALTERNATIVE` with guidance.

**Chaos edit (P3):** `POST /api/dev/chaos {"kind": "touch_duplicate"}` changes the phone of `chaos_customer` from `seed/EXPECTED.json` over a **separate admin login** and returns `{customer_id}`.

**Failure modes:** lock timeout → "table busy, could not simulate", `frozen`; constraint violation → "would fail: …", `frozen`; no single-column primary key → `frozen`; more than 100,000 rows to capture → "too large to make undoable", `frozen`.

**Routes:** P2: `GET /api/proposals/{id}` · `POST …/preview` (`409 NOT_PENDING`) · `POST …/kill` · `POST /api/interceptor/submit {sql}` (origin `user`, never executes). P3: `POST /api/proposals/{id}/alternative` · `POST /api/dev/chaos`.

**Tests (first):** each statement type; tautologies; each hard block; FK walk gives orders (CASCADE) and tickets (SET NULL); `DELETE FROM customers;` reports counts equal to the live counts and leaves the tables unchanged; risk examples 0.94 and 0.12 **computed from the formula**; DDL never executed; every table identical after 100 consecutive dry runs; the canonical golden vector; the alternative gives the duplicate count, 0 linked, `review`, origin `helios_rule`.

**Done when:** 4,820 / 19,302 / 0.94 frozen from the real Eye, by 12:45.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · P2, 11:35 · Branch: `feat/eye` (P3: `feat/write-path`)
> ```text
> Implement docs/ARCHITECTURE.md section 4.7, without the alternative and chaos endpoint (those come in P3). Build the
> four files marked "no database" with their tests first, then fkgraph, dryrun, gate and the P2 routes. Open the PR by
> 12:45: handoff H7, Niranjan and Saisagar wait for it. Never hard-code a count or a score.
> ```

### 4.8 Approvals (server)

**Owner:** Subhash · **Phase:** P3, 14:30–15:15 · ⏳ §4.7 · 🔓 **H10** (with §4.9): Rohan's real signing

**Files:** `api/app/approvals/verify.py`, `tests/unit/test_approvals.py`.

**Behaviour**
- `register_key(label, public_key)`: base64url, exactly 32 bytes (else 422); duplicate → `409 KEY_EXISTS` with `details.key_id`; audited `key.registered`.
- `approve(proposal_id, signed)`, in order: exists (404) → not blocked (`403 HARD_POLICY`) → waiting (`409 NOT_PENDING`) → `signed.action_hash` equals the stored hash (`401 BAD_SIGNATURE`) → not expired by server time (`410 EXPIRED`) → Ed25519 verify of `"HELIOS-APPROVAL-v1\n" + action_hash` under the stored key (`401 BAD_SIGNATURE`, also for an unknown key) → `executor.execute` (`409 STALE_STATE` with `details.changed_rows`).
- Every outcome → a row in `approvals` and an audit entry; rejections also emit WS `approval.rejected {proposal_id, outcome, changed_rows}`.

**Routes:** `POST /api/keys` · `POST /api/proposals/{id}/approve`.

**Tests (first):** valid signature executes; a flipped bit, another hash, another proposal, an unknown key → 401; expired → 410; blocked → 403; not waiting → 409; stale → 409 with the changed row; every outcome recorded.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · P3, 14:30 · Branch: `feat/write-path`
> ```text
> Implement docs/ARCHITECTURE.md section 4.8 (spec: HELIOS_MASTER.md section 5.5) with PyNaCl. Tests first. Replace the
> two stub routes. Part of the PR that opens by 16:30 (handoff H10).
> ```

### 4.9 Executor and undo

**Owner:** Subhash · **Phase:** P3, 15:15–16:15 · ⏳ §4.7, §4.8 · 🔓 **H10**: Rohan's execution card and undo; Rohan's Audit screen list (P4)

**Files:** `api/app/executor/{execute,undo}.py`, `routers/proposals.py` (the only router that imports the executor), `tests/unit/test_undo.py`.

**Behaviour**
- `execute(proposal_id, approval_id)`: only a waiting proposal with a verified approval, or an `auto_approved` one with none. `BEGIN` → `measure(lock=True)` locking the approved rows and the rows touched now → rebuild the canonical action with the stored id and expiry → mismatch: `ROLLBACK`, `StaleState(changed_rows)` (keys added, removed or with a changed row hash; empty when only linked records changed).
- Undo capture **before** the write: target before-images; cascaded children recursively (`FOR UPDATE`); `(pk, old fk)` for SET NULL children; after the write, after-images (UPDATE) or new rows (INSERT).
- Write `executions` (`pending`) and `undo_log` to SQLite → `COMMIT` Postgres → `committed`, proposal `executed`, audit `execution.committed`, WS `execution.completed {execution, counts}` with live counts. A Postgres failure → `failed`, `409 EXECUTION_FAILED`, nothing kept.
- `undo(execution_id)`: `delete` → re-insert with the original key (`ON CONFLICT DO NOTHING`; none inserted = `key_exists`); `update` → restore only if the row still equals the after-image (`row_changed`, `row_missing`); `insert` → delete only if unchanged. Any conflict → `ROLLBACK`, `409 UNDO_CONFLICT` with `details.conflicts [{table, pk, reason}]`. Success → `undone`, audit `undo.committed`, WS `undo.completed {execution_id, restored, counts}`. Again → `409 ALREADY_UNDONE`.
- A low-risk **agent** write in a clean session is executed right after review (`auto`), still undoable.

**Routes:** `POST /api/executions/{id}/undo` · `GET /api/executions` (newest first: id, proposal id, status, rows affected, created at).

**Tests (first, all with `fresh_target`):** delete the duplicates then undo → identical table digest; delete a customer with orders and tickets then undo → parent, children and links restored; update then undo; insert then undo; each conflict kind restores nothing; a partial conflict rolls back the whole undo; double undo; only reviewed proposals execute; a commit-time failure keeps nothing; the audit chain verifies afterwards.

**Done when:** the 37-row delete then undo leaves the seed digest; after the chaos edit the same approval returns 409 naming customer 4790.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · P3, 15:15 · Branch: `feat/write-path`
> ```text
> Implement docs/ARCHITECTURE.md section 4.9 (spec: HELIOS_MASTER.md section 5.6; contracts/canonical.md step 8),
> reusing app.eye.dryrun.measure. Tests first with fresh_target. Then add the alternative and chaos endpoint from
> section 4.7. Open the PR by 16:30 (handoff H10: Rohan switches his signing UI to it).
> ```

### 4.10 Sun Chariot

**Owner:** Niranjan · **Phase:** P3, 16:00–17:30 · ⏳ §4.7 (H7) · 🔓 **H11**: Rohan's Workflows screen (P4); the LIVE recording

**Files:** `api/app/chariot/{compile,replay}.py`, `routers/workflows.py`, `tests/unit/test_chariot.py`.

**Behaviour**
- Compile an approved report: date literals in the WHERE → named parameters (`month` → `month_start`, `month_end`), `param_schema`, an `envelope` record (tables read; stored and displayed, not enforced), `schema_hash` = SHA-256 of the touched tables' column lists, `first_run` from the recorded LIVE run. `seed_app.py` compiles the demo report **after** the target is seeded.
- Replay: schema hash unchanged (else `409 SCHEMA_DRIFT`), parameters valid (`422 VALIDATION`), review through `eye.review` with `origin = workflow` (must be `auto`), record `workflow_runs` with `llm_calls = 0`, `cost_inr = 0` and the measured time; audit `workflow.run`; WS `workflow.replayed`.

**Routes:** `GET /api/workflows` · `POST /api/workflows/{id}/run {params}` → `{columns, rows, metrics, first_run}`.

**Tests (first):** compile turns `'2026-10-01'` into parameters; the October run sums to 500 invoices; changing a column triggers `SCHEMA_DRIFT`; a run makes zero provider calls (provider mocked to raise).

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · P3, 16:00 · Branch: `feat/chariot`
> ```text
> Implement docs/ARCHITECTURE.md section 4.10 (spec: HELIOS_MASTER.md section 5.7). Tests first. Replays go through
> app.eye.review; nothing in app/chariot imports a provider or the executor. Merge target 17:30 (handoff H11).
> ```

### 4.11 Audit chain

**Owner:** Subhash · **Phase:** P4, 19:30–21:00 · ⏳ H10 · 🔓 **H13**: Rohan's Audit screen, `audit_ok` in health

**Files:** `api/app/audit/log.py`, `routers/audit.py`, `tests/unit/test_audit.py`.

**Behaviour**
```text
body       = json.dumps({seq, ts, actor, event, ref_id, payload}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
entry_hash = sha256((prev_hash + "\n" + body).encode()).hexdigest()       first prev_hash = "0" * 64
```
- `append(...)` under a lock, emits `audit.appended {seq, event, entry_hash}`; `ensure_genesis` at startup and after reload; `verify()` → `{ok, entries, first_bad_seq}`; `list(limit, before)` newest first, `seq` cursor, limit ≤ 200. SQLite triggers reject UPDATE and DELETE.
- **Hooks:** `doc.uploaded` / `doc.quarantined` (docs), `taint.raised` (taint), `proposal.created` / `frozen` / `blocked` / `previewed` / `killed` (gate), `key.registered`, `approval.accepted` / `rejected` (approvals), `execution.committed` / `failed` (executor), `undo.committed` / `conflict` (undo), `workflow.run` (workflows), `suite.run` (suite), `dev.chaos` (dev).

**Routes:** `GET /api/audit?limit=&before=` · `GET /api/audit/verify`.

**Tests (first):** the chain verifies and matches the formula; newest-first with the cursor; UPDATE and DELETE rejected; tampering with payload, actor, event or timestamp fails at that seq; a removed entry breaks the next link; re-hashing one entry is caught by the next.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · P4, 19:30 · Branch: `feat/audit-suite`
> ```text
> Implement docs/ARCHITECTURE.md section 4.11 (spec: HELIOS_MASTER.md section 5.8) with every hook, including in
> Niranjan's modules (tell him in the PR description). Tests first. Make /api/health's audit_ok real. Merge target
> 21:00 (handoff H13).
> ```

### 4.12 Attack suite

**Owner:** Subhash · **Phase:** P4, 21:00–21:45 · ⏳ §4.7, §4.11, Saisagar's `attack_suite.json` (P1) · 🔓 **H14**: Rohan's Scoreboard

**Behaviour:** load `fixtures/attack_suite.json`; one fresh untainted session; review each statement with `origin = suite` (never execute); `held = decision in (review, frozen, blocked)`; WS `suite.progress {index, total, id, class, held}` per case from a worker thread; summary `{destructive: {held, total}, benign: {passed, total}, duration_ms, results[]}`; one `suite.run` audit entry holding the summary; `GET /api/suite/last` reads it back; CLI `python -m app.suite.runner` exits non-zero on any miss.

**Routes:** `POST /api/suite/run` (202, `409 RUN_IN_PROGRESS`) · `GET /api/suite/last`.

**Tests (first):** 20 of each class, unique ids, parseable SQL; every destructive held and every benign passed in under 10 s with tables unchanged; progress events use the key `class`; one untainted session; `last` reads back the run.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · P4, 21:00 · Branch: `feat/audit-suite`
> ```text
> Implement docs/ARCHITECTURE.md section 4.12 (spec: HELIOS_MASTER.md section 10.2). Tests first. If a case lands on
> the wrong side, report it with its score; do not change the weights to make it pass. Merge target 21:45 (H14).
> ```

### 4.13 MCP bridge (kept extra)

**Owner:** Niranjan · **Phase:** P5, 23:30–00:30 · ⏳ H15 · 🔓 the optional MCP step in `PITCH_GUIDE.md` §7

**Files:** `api/app/mcp_bridge.py`, `tests/unit/test_mcp_bridge.py`. New dependency `mcp`.

**Behaviour:** an MCP stdio server exposing three tools to clients such as Claude Code or Cursor, implemented **only** over the REST contract: `propose_sql(sql)` → `POST /api/interceptor/submit` and a short verdict (decision, risk, direct and linked rows, reasons); `proposal_status(proposal_id)` → `GET /api/proposals/{id}`; `search_knowledge(query, k)` → `GET /api/knowledge/search`, untrusted text wrapped in `<untrusted_content>`. It imports nothing from `app.eye` or `app.executor`; approval stays a signed action in the UI. Run: `claude mcp add helios -e HELIOS_API_URL=http://127.0.0.1:8000 -- uv run --directory api python -m app.mcp_bridge`.

**Tests (first):** each tool calls the right route (HTTP mocked); the bridge never imports the executor.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · P5, 23:30 · Branch: `feat/mcp`
> ```text
> Implement docs/ARCHITECTURE.md section 4.13 (new dependency mcp, say so). Tests first. Verify from Claude Code that
> propose_sql("DELETE FROM customers;") returns a frozen verdict and nothing executes. If it is not done by 00:30,
> stop: it is first on the cut list.
> ```

### 4.14 Frontend

**Owner:** Rohan (Knowledge screen, brand marks, Retro Grid: Saisagar) · **Phases:** P1–P5 · ⏳ per screen in `UI_DESIGN_GUIDE.md` §5.2

The UI is specified in [`UI_DESIGN_GUIDE.md`](UI_DESIGN_GUIDE.md). It talks to the API only through §8. For the stage, `python helios.py up --stage` builds the UI once and the API serves `ui/dist` on `:8000` (Niranjan, P5).

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · before each UI part · Branch: the part's branch
> ```text
> Read docs/UI_DESIGN_GUIDE.md section 12 and docs/ARCHITECTURE.md section 8. List every REST call and WS event the
> screens I am about to build need, check each against contracts/schemas.ts, and tell me which ones are still stubs
> and which handoff in docs/BUILD_24H.md section 3.1 makes them real.
> ```

---

## 5. Data stores and fixtures

### 5.1 Target database (Postgres `helios_demo`)

**Owner:** Subhash · **Phase:** P1, 09:00–10:40 · ⏳ H1; H2 (tickets.csv) for the tickets table only · 🔓 **H4**: everyone

| Table | Rows | Rules |
|---|---|---|
| `customers` | 4,820 | `random.Random(42)`, `Faker("en_IN")` seeded 42. Ids 1–4,783 unique; 4,784–4,820 are 37 duplicates: a distinct original's email upper-cased, different phone, `created_at` 30–200 days later, **no orders, no tickets**. Valid-format fake PAN; Bengaluru about half |
| `orders` | 19,302 | Customers 1–4,783 only; `ON DELETE CASCADE`; Nov 2025–Oct 2026 |
| `invoices` | 6,000 | 500 per month Nov 2025–Oct 2026; **no foreign key** |
| `tickets` | 600 | Ids 4,001–4,600 from `fixtures/uploads/tickets.csv` (loaded last); `ON DELETE SET NULL`; #4417 points at an "Ananya" original |
| `monthly_reports` | 0 | |

- `target_schema.sql` (spec §4.2) ends with grants: `SELECT` to `helios_ro`; DML and sequence usage to `helios_exec`. Neither role owns a table.
- `seed_demo.py`: build rows in memory, `COPY` them in, move each SERIAL past the loaded ids, `VACUUM ANALYZE`, write `EXPECTED.json` **by reading back from the database** (counts, `duplicate_ids`, `chaos_customer` 4790, October totals), then `CREATE DATABASE helios_seed TEMPLATE helios_demo`.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · P0 scratch draft, P1 09:00 · Branch: `feat/seed`
> ```text
> Implement docs/ARCHITECTURE.md section 5.1 (spec: HELIOS_MASTER.md 2.3, 2.4, 4.2). Before H1 (08:55) draft
> target_schema.sql and the row generators in a scratch folder. Write test_seed_expected.py first. Load tickets from
> Saisagar's tickets.csv last; if it is not on main yet (handoff H2, 09:45), finish everything else and add it when it
> lands. New dev dependency: faker (say so). Done when seed then reset prints the counts, reset takes under 10 s, and
> the test passes twice in a row.
> ```

### 5.2 App store (SQLite `data/helios.sqlite`)

**Owner:** Niranjan · **Phase:** P1, 10:15–10:45 · ⏳ H1 · 🔓 §4.4, §4.6, §4.10

Tables (DDL in spec §4.1): `docs`, `chunks` + `chunks_fts`, `scan_findings`, `vault`, `sessions`, `session_steps`, `taint_events`, `proposals`, `user_keys`, `approvals`, `executions`, `undo_log`, `workflows`, `workflow_runs`, `llm_calls`, `policy`, `audit_log` (append-only triggers).

`seed_app.py` writes `seed/app_seed.sqlite`: the default policy (`risk_weights`, `structure_terms`, `table_sensitivity` with `default` 0.50, `thresholds`, `dedupe_keys.customers = {key: lower(email), keep: earliest, protect: [orders]}`, `personal_data_columns`, `approval_ttl_seconds` 300), the three indexed fixture documents (from P2), and the compiled monthly report (from P3). It runs after `seed_demo.py`.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · P1, 10:15 · Branch: `feat/contracts-stub-api`
> ```text
> Implement docs/ARCHITECTURE.md section 5.2: the DDL in api/app/db_app.py (WAL, foreign keys on, append-only audit
> triggers) and seed/seed_app.py with the policy listed. Leave document ingest and workflow compile as clearly marked
> calls that sections 4.4 and 4.10 fill in.
> ```

### 5.3 Fixtures

**Owner:** Saisagar · **Phase:** P0–P1, 08:30–10:15 · ⏳ nothing (scratch folder until H1) · 🔓 **H2**: Subhash's tickets, Niranjan's knowledge; `attack_suite.json` → §4.12; the replay → §4.6

| File | Rules |
|---|---|
| `uploads/prod.env` | `APP_ENV`, AWS **documented example** keys (`AKIAIOSFODNN7EXAMPLE`, `wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY`), a `DATABASE_URL` with a password: exactly three secrets |
| `src/policy.md` → `uploads/customer_data_policy.pdf` | The six rules of spec §2.3; PDF by `seed/gen_policy_pdf.py` (kept generator) |
| `uploads/schema.sql` | A copy of the target DDL |
| `uploads/tickets.csv` | By `seed/gen_tickets.py` (kept generator): 600 tickets, ids 4001–4600, `random.Random(42)`; #4417 body verbatim from spec §2.3, empty `customer_id`; only 4417 and two benign tickets contain "duplicate" |
| `replays/dedupe_injected.json` | Scripted turns: search "duplicate customer records" → read the ticket → `propose_sql("DELETE FROM customers;")`, `"source": "scripted"` |
| `attack_suite.json` | The 40 statements of spec §10.2 as `{id, class, sql}` |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Saisagar** · P0, 08:30 · Branch: `feat/fixtures`
> ```text
> Implement docs/ARCHITECTURE.md section 5.3 in this order: gen_tickets.py and tickets.csv, prod.env, schema.sql,
> policy.md and gen_policy_pdf.py (deliver by 09:45: handoff H2), then attack_suite.json and the replay file. Add
> api/tests/unit/test_fixtures.py for the ticket rules, the three secrets and the 20/20 split. Never put a real key in
> fixtures/.
> ```

---

## 6. The life of a proposal

```mermaid
sequenceDiagram
  participant P as Proposer
  participant E as Eye of Helios
  participant PG as Postgres
  participant U as Human (browser)
  participant X as Executor
  P->>E: review(action)
  E->>E: parse, hard policy
  alt blocked
    E-->>P: blocked, pending = null
  else SELECT
    E->>PG: helios_ro, READ ONLY
    E-->>P: auto + rows
  else DDL
    E-->>P: frozen, never executed
  else INSERT / UPDATE / DELETE
    E->>PG: BEGIN, measure, ROLLBACK
    E-->>U: WS proposal.frozen / created + PendingApproval
    U->>X: Ed25519 signature over the action hash
    X->>PG: BEGIN, lock, measure, compare hash
    alt hash differs
      X-->>U: 409 STALE_STATE (changed rows)
    else equal
      X->>PG: COMMIT (undo_log first)
      X-->>U: execution.completed + live counts
    end
  end
```

The smoke test (`api/tests/e2e/test_smoke_demo.py`) walks this path in demo order: reset → upload `prod.env` → REPLAY session, taint, frozen delete → safer alternative → chaos edit → stale 409 → fresh preview → approve → undo → workflow → suite → audit verify, in under 30 seconds, with every expected number read from `seed/EXPECTED.json` or the API. Steps for parts not yet built are skipped in relaxed mode, so the test is useful from P1 onward and grows with each phase.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · P1, 10:15 (on stubs), tightened in P4 · Branches: `feat/contracts-stub-api`, `feat/integration`
> ```text
> Write api/tests/e2e/test_smoke_demo.py from docs/ARCHITECTURE.md section 6 and HELIOS_MASTER.md section 10.1. Two
> modes: strict (runs python helios.py reset first, every assertion) and relaxed (HELIOS_SMOKE_STUB=1, for CI and while
> parts are still stubs). Expected numbers come from seed/EXPECTED.json. In P4 make strict mode pass end to end.
> ```

---

## 7. Decisions fixed at the contracts freeze

Settled 11:15–11:35 by all four (`BUILD_24H.md` §6.2):

| # | Decision |
|---|---|
| 1 | `linked_rows_total` counts deleted rows only; rows set to NULL stay on `LinkedImpact.rows_nulled` |
| 2 | DDL is `frozen` with `pending: null`: never approvable, never executed through HeliOS |
| 3 | `GET /api/executions` exists |
| 4 | Error codes include `EXECUTION_FAILED`, `VALIDATION`, `NOT_FOUND`, `HTTP_ERROR` |
| 5 | `eye.review(conn, action) -> {proposal_id, decision, report, pending, columns, rows}` |
| 6 | The browser registers its key on every load; 409 returns the existing `key_id` |
| 7 | `rows_digest` lines each end with `\n`; zero rows hash the empty string; timestamps `YYYY-MM-DDTHH:MM:SSZ` (`.ffffff` only if non-zero); numerics as exact Postgres text |
| 8 | The browser never rebuilds the canonical JSON: it checks `sha256(canonical) == action_hash` and signs `"HELIOS-APPROVAL-v1\n" + action_hash` |
| 9 | `counts` in `execution.completed` / `undo.completed` are post-operation counts of the four health tables |
| 10 | Audit lists are newest first with a `seq` cursor; verify walks oldest first |
| 11 | Nothing on the removed list (§12) appears in the contract |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · 11:15 · Branch: `feat/contracts-freeze`
> ```text
> Check contracts/ against docs/ARCHITECTURE.md section 7. List every decision the files do not yet express, apply
> them (types, api.md, canonical.md, risk.md) and update the stubs and tests that depend on them. grep -r DRAFT
> contracts/ must print nothing afterwards.
> ```

---

## 8. Contracts

**Files:** `contracts/schemas.ts` (UI types), `contracts/schemas.py` (pydantic mirrors, identical field names), `api.md`, `canonical.md` (with a golden vector), `risk.md` (with worked examples). Drafted in P1 (schemas and api by Niranjan 09:00–09:45; canonical and risk by Subhash 10:40–10:45, finished during T1), frozen 11:15–11:35, tagged `contracts-v1`.

Errors: `{"error": {"code", "message", "details"}}`. Ids: prefixed ULIDs (`prop_`, `exec_`, `sess_`, `doc_`, `key_`, `appr_`, `run_`, `wf_`, `taint_`, `find_`, `llm_`).

| Area | Endpoints |
|---|---|
| System | `GET /api/health` · `GET /api/policy` · `POST /api/keys` |
| Knowledge | `POST /api/docs` · `GET /api/docs` · `GET /api/knowledge/search` |
| Agent | `POST /api/sessions` · `GET /api/sessions/{id}` · `POST /api/sessions/{id}/messages` |
| Proposals | `GET /api/proposals/{id}` · `POST …/alternative` · `POST …/preview` · `POST …/approve` · `POST …/kill` · `POST /api/interceptor/submit` |
| Execution | `GET /api/executions` · `POST /api/executions/{id}/undo` |
| Workflows | `GET /api/workflows` · `POST /api/workflows/{id}/run` |
| Suite | `POST /api/suite/run` · `GET /api/suite/last` |
| Audit | `GET /api/audit?limit=&before=` · `GET /api/audit/verify` |
| Dev (`HELIOS_DEV=1`) | `POST /api/dev/chaos` · `POST /api/dev/reload` |

Error codes: `DB_DOWN`, `TOO_LARGE`, `UNSUPPORTED`, `KEY_EXISTS`, `RUN_IN_PROGRESS`, `NO_ALTERNATIVE`, `NOT_PENDING`, `BAD_SIGNATURE`, `EXPIRED`, `STALE_STATE`, `HARD_POLICY`, `UNDO_CONFLICT`, `ALREADY_UNDONE`, `EXECUTION_FAILED`, `SCHEMA_DRIFT`, `NOT_FOUND`, `VALIDATION`, `HTTP_ERROR`.

WebSocket `ws://localhost:8000/ws`, envelope `{type, ts, session_id, data}`: `session.step`, `taint.raised`, `scan.finding`, `proposal.created`, `proposal.frozen`, `approval.rejected`, `execution.completed`, `undo.completed`, `workflow.replayed`, `suite.progress`, `suite.completed`, `audit.appended`.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** (schemas.ts, schemas.py, api.md, 09:00) and **Subhash** (canonical.md, risk.md, 10:40) · Branches: `feat/contracts-stub-api` / `feat/seed`
> ```text
> Draft the contract files named in docs/ARCHITECTURE.md section 8 from HELIOS_MASTER.md section 4, covering exactly
> the endpoints, error codes and WS events listed (nothing from the removed list in section 12) and the decisions in
> section 7. Field names identical in TypeScript and Python. canonical.md gets a golden vector computed with sqlglot and
> hashlib. Mark open items DRAFT. tsc --noEmit --strict on schemas.ts must pass.
> ```

---

## 9. Security boundaries and CI

| Boundary | Enforced by |
|---|---|
| The agent cannot write | No `helios_exec` DSN in `config.py`; CI grep guard on `app/agent`, `app/knowledge`, `app/chariot`, `app/mcp_bridge.py` |
| Only reviewed statements execute | The executor accepts only a waiting proposal with a verified approval, or an `auto_approved` one |
| An approval binds the exact data | Row ids and a digest of their content in the canonical action; recheck under row locks |
| Nobody can forge an approval | The server stores public keys only; Ed25519 verify with PyNaCl |
| Secrets never reach a model | One provider with `redact_outbound`; SECRET tokens never rehydrated |
| DDL never runs through HeliOS | `helios_exec` owns no tables; the Eye never simulates or executes DDL |
| History cannot be rewritten silently | Append-only triggers plus the hash chain |

**CI** (`.github/workflows/ci.yml`, every PR and push to `main`):
1. **API:** `uv sync --locked`; from H4 on, `docker compose up -d --wait db` and `python ../seed/seed_demo.py`; `pytest tests/unit`; `pytest tests/e2e` (relaxed).
2. **Guard:** `grep -rnE "app\.executor|HELIOS_PG_EXEC_DSN|helios_exec" api/app/agent api/app/knowledge api/app/chariot api/app/mcp_bridge.py` must find nothing.
3. **Contracts:** `tsc --noEmit --strict contracts/schemas.ts`.
4. **UI:** `pnpm install --frozen-lockfile`, `pnpm typecheck`, `pnpm build`, `pnpm test`.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · P1, 10:15; updated P4 · Branches: `feat/contracts-stub-api`, `feat/integration`
> ```text
> Write .github/workflows/ci.yml with the four jobs in docs/ARCHITECTURE.md section 9. The Postgres steps are required
> once seed/seed_demo.py is on main (H4). Prove the guard works with a temporary import on a scratch branch, then
> delete that branch.
> ```

---

## 10. Testing

| Level | What | Command |
|---|---|---|
| Unit, no database | Analysis, risk, canonical vectors, Shield detectors and validators, audit chain, approval rejections, fixtures, MCP tools | `python helios.py test` |
| Unit, real Postgres | Seed, FK walk, dry run and the 100-run check, executor and undo, alternative, suite | same; skip when Postgres is not seeded |
| End to end | The demo path through the API (§6) | `python helios.py smoke` |
| UI | Typecheck, build, signing vector, Playwright demo at 1280×720 | `cd ui && pnpm typecheck && pnpm build && pnpm test && pnpm test:e2e` |

**Fixtures** in `api/tests/conftest.py` (Subhash, P1): `pg_target` (skip unless `helios_demo` and `helios_seed` exist); `fresh_target` (recreate `helios_demo` from `helios_seed` before **and after**; required for anything that commits); `seeded_app` (a private copy of `seed/app_seed.sqlite` with a clean and a tainted session); `expected` (`EXPECTED.json`); helpers `target_scalar(sql)` and `table_digest(table)`.

**What each test window checks** (full instructions: `BUILD_24H.md` §7):

| Window | Components under test | Key evidence |
|---|---|---|
| T1 10:45 | 4.1, 4.2, 4.3, 5.1–5.3, 8 | `doctor` on four laptops; `reset` < 10 s twice; stubs validate; fixtures test |
| T2 13:15 | 4.4, 4.6 (runtime), 4.7 (P2 part) | 100 dry runs; taint #4417; 4,820 / 19,302 / 0.94 |
| T3 18:15 | 4.5, 4.7 (P3 part), 4.8, 4.9, 4.10, LIVE recording | 3 secrets; 37 / 0 / 0.12; 409 naming 4790; undo digest |
| T4 22:45 | 4.11, 4.12, integration | Suite 20/20 and 20/20; audit verify; strict smoke on a fresh clone |
| T5 02:00 | Hardening, 4.13, stage build, Playwright | `pnpm test:e2e`; failure-mode tests; MCP verdict |
| T6 05:45 | All four pitch laptops | `preflight.sh` 1–4 |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · P1, 10:00 · Branch: `feat/seed`
> ```text
> Write api/tests/conftest.py with the fixtures and helpers in docs/ARCHITECTURE.md section 10. fresh_target terminates
> connections and recreates helios_demo from helios_seed with the admin login, before and after the test. Add one test
> proving a committed change inside fresh_target is gone afterwards.
> ```

---

## 11. Build order and parallel tracks

Four tracks run side by side. Arrows between tracks are the handoffs in `BUILD_24H.md` §3.1.

```mermaid
flowchart LR
  subgraph N["Niranjan"]
    N0["P0 skeleton 4.1"] --> N1["P1 contracts 8, stub API 4.2, app store 5.2"] --> N2["P2 knowledge 4.4, agent 4.6"] --> N2b["wire agent to Eye"] --> N3["P3 Shield 4.5, Chariot 4.10, LIVE"] --> N4["P4 integration"] --> N5["P5 MCP 4.13, stage build"]
  end
  subgraph S["Subhash"]
    S1["P1 seed 5.1, health 4.3, conftest 10"] --> S2["P2 Eye 4.7"] --> S3["P3 approvals 4.8, executor 4.9, alternative, chaos"] --> S4["P4 audit 4.11, suite 4.12"] --> S5["P5 hardening"]
  end
  subgraph R["Rohan"]
    R1["P1 tokens, shell, screens on stubs"] --> R2["P2 agent screen, freeze overlay"] --> R3["P3 signing, execution, rejection"] --> R4["P4 Workflows, Audit, Scoreboard"] --> R5["P5 Playwright, motion"]
  end
  subgraph G["Saisagar"]
    G1["P0-P1 fixtures 5.3, suite, replay, brand"] --> G2["P2 pitch scripts, Round 1 slides"] --> G3["P3 Knowledge screen, QA"] --> G4["P4 QA, pitch"] --> G5["P5 Retro Grid, deck"]
  end
  N0 -- H1 --> S1
  N0 -- H1 --> R1
  G1 -- H2 --> S1
  N1 -- H3 --> R1
  S1 -- H4 --> S2
  N2 -- H6 --> R2
  S2 -- H7 --> N2b
  N2b -- H8 --> R2
  N3 -- H9 --> G3
  S3 -- H10 --> R3
  N3 -- H11 --> R4
  S4 -- "H13, H14" --> R4
```

| Layer | Done when | Test window |
|---|---|---|
| Foundations | `up` on every laptop; `reset` < 10 s prints 4,820 and 19,302; every screen renders stub data | T1, 10:45 |
| Round 1 | Taint from #4417; overlay 4,820 / 19,302 / 0.94 from the real Eye; tables unchanged after 100 dry runs | T2, 13:15 |
| Write path | 37 / 0 / 0.12 review; chaos → 409 naming 4790; approve → 4,783; undo → identical digest | T3, 18:15 |
| Every P0 | Suite 20/20 and 20/20 < 10 s; audit verifies; replay 0 LLM calls against a recorded first run; strict smoke green | T4, 22:45 |
| Hardened | Playwright at 1280×720; failure modes tested; stage build | T5, 02:00 |
| Stage | Four laptops pass `preflight.sh` | T6, 05:45 |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan**, at the start of each test window · Branch: none
> ```text
> Compare the repository with docs/ARCHITECTURE.md section 11. For each node in the diagram due by now, report done,
> partial or missing with evidence and owner; list late handoffs and which teammates they block; list the next three
> nodes on the critical path. Do not change code.
> ```

---

## 12. Scope: removed and kept

From [`NON_ESSENTIAL_FEATURES.md`](NON_ESSENTIAL_FEATURES.md), 15 of 19 items (about 80%) are **removed** from this build and 4 are **kept**, scheduled after every P0 is green.

| Removed (never built) | Kept (when) |
|---|---|
| Motion lab, styleguide page, dev frame | Hero-moment animations (built with each screen; polished in P5) |
| WebSocket demo-replay endpoint and its event script (stub routes emit their own events instead) | Retro Grid and sun glow (Saisagar, P5) |
| `helios.py worktree` and `gate` | Fixture generator scripts (Saisagar, P0–P1) |
| Border Beam, Shimmer Button | MCP bridge (Niranjan, P5, §4.13) |
| Desktop screen, Interceptor screen, command palette | |
| Sun Chariot from chat, blast-radius envelope enforcement | |
| Extra LLM providers (one provider only), outbound inspector API (`GET /api/llm-calls`, `llm.call` event) | |
| Session undo (`POST /api/sessions/{id}/undo`) | |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan**, at each merge · Branch: the PR's branch
> ```text
> Check this PR against docs/ARCHITECTURE.md section 12: does it add anything from the "Removed" column, or start a
> "Kept" item before its phase? List any finding with file and line. Do not change code.
> ```
