# HeliOS

A safety layer between AI agents and everything they touch (SQL, files, shell, outbound requests,
MCP tools). Agents plug in through a Claude Code hook or an MCP proxy; fixed rules decide allow, hold
or block; people use the web dashboard.
Current plan: docs/PIVOT.md (wins over the spec). Task briefs: docs/prompts/W0 to W5.
Full spec of what is built: HELIOS_MASTER.md. Contracts: contracts/ (frozen; W0 is the one pivot change).

## Architecture in five lines
- ui/ (React + Vite + TS) talks to api/ (FastAPI) over REST and one WebSocket.
- api/app/agent proposes actions. It never executes anything.
- api/app/eye reviews every proposal: parse, policy, dry run in a rolled-back
  transaction, FK walk, risk score, decision.
- api/app/executor is the only code that commits writes to Postgres. It records undo data.
- App state is SQLite (data/helios.sqlite). The demo target is Postgres on port 5433.

## Commands
- python helios.py up | down | reset | seed
- python helios.py up --stage   # build the UI once, serve everything from the API on :8000
- python helios.py test        # unit tests (pytest)
- python helios.py smoke       # e2e demo path, must stay green (real Postgres)
- cd api && HELIOS_SMOKE_STUB=1 uv run pytest tests/e2e   # relaxed smoke (CI runs this): no reset, no recorded first run needed
- python helios.py suite       # attack suite from fixtures/attack_suite.json
- python helios.py doctor      # laptop readiness check, changes nothing
- cd ui && pnpm dev | pnpm build | pnpm test:e2e
- cd api && uv run pytest tests/unit -q            # same as helios.py test
- cd api && uv run uvicorn app.main:app --reload    # API with auto-reload while coding
- Python deps: uv only (api/pyproject.toml + uv.lock). Add with `uv add`, never pip.
- Tests that need the seeded Postgres use the pg_target / fresh_target fixtures
  (api/tests/conftest.py) and skip when it is not running.

## Conventions
- Python 3.12, type hints everywhere, pydantic models from contracts/schemas.py.
- TypeScript strict; types from contracts/schemas.ts. No `any`.
- All API errors use {"error": {"code", "message", "details"}}.
- SQL against the target uses psycopg 3 with parameters. Never string-format values.
- Parse SQL with sqlglot (read="postgres"). Never use regex to understand SQL.
- Every state change appends to the audit log via app/audit/log.py.
- Times are ISO 8601 UTC. IDs are prefixed ULIDs (prop_, exec_, doc_, sess_).
- Tests live next to the module's name in api/tests/unit. Write the test first.

## Never do
- Never import app.executor or the helios_exec DSN from app.agent, app.knowledge,
  app.chariot or any router except proposals/workflows going through app.eye.
- Never call an LLM except through app/agent/providers.py (it redacts first).
- Never execute DDL in a dry run. Never auto-approve in a tainted session.
- Never put an LLM in a gate verdict. Checks are deterministic.
- Never let the hook silently allow when HeliOS is unreachable (answer "ask").
- Never let a secret leave in an egress payload (hard block, no signature overrides it).
- Never change ticket #4417, fixtures/attack_suite.json or the counts below; pivot data is additive.
- Never hard-code demo numbers (4820, 19302, 37, 0.94, 0.12) in api/ or ui/.
  They must come from the database and the formula.
- Never change files in contracts/ without being told to.
- Never add a dependency without saying so in the summary.
- Never load fonts, scripts or images from the network in ui/.
- Never commit real secrets. fixtures/ uses documented example keys only.

## Demo numbers the smoke test asserts
customers 4820, orders 19302, duplicates 37, risk 0.94 and 0.12, suite 20/20 and 20/20.
