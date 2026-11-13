<div align="center">

<img src="docs/assets/banner.svg" alt="HeliOS: see what an agent's action will break, before it happens" width="100%">

<br>

<img src="https://img.shields.io/badge/python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12">
<img src="https://img.shields.io/badge/FastAPI-backend-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
<img src="https://img.shields.io/badge/postgres-16-4169E1?style=flat-square&logo=postgresql&logoColor=white" alt="Postgres 16">
<img src="https://img.shields.io/badge/React-TypeScript-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React + TypeScript">
<img src="https://img.shields.io/badge/signing-Ed25519-A855F7?style=flat-square" alt="Ed25519 signing">
<br>
<img src="https://img.shields.io/badge/CI-tests%20%2B%20demo%20smoke%20on%20every%20PR-2EE6A6?style=flat-square&logo=githubactions&logoColor=white" alt="CI">
<img src="https://img.shields.io/badge/runs-offline%2C%20one%20command-22D3EE?style=flat-square" alt="Runs offline">
<img src="https://img.shields.io/badge/COLOSSUS%203.0-open%20innovation-FF2E93?style=flat-square" alt="COLOSSUS 3.0">

<br><br>

<a href="HELIOS_MASTER.md#21-the-90-second-full-demo"><img src="https://img.shields.io/badge/read-the%20demo%20script-FFB627?style=for-the-badge&labelColor=1A0B2E" alt="Read the demo script"></a>
&nbsp;
<a href="docs/SETUP.md"><img src="https://img.shields.io/badge/run-it%20locally-22D3EE?style=for-the-badge&labelColor=1A0B2E" alt="Run it locally"></a>
&nbsp;
<a href="HELIOS_MASTER.md"><img src="https://img.shields.io/badge/read-the%20full%20spec-FF2E93?style=for-the-badge&labelColor=1A0B2E" alt="Read the full spec"></a>
<!-- Add later: WATCH THE DEMO VIDEO / screenshots -->

</div>

<br>

> **Now building (Nov 13):** HeliOS as a safety layer between any AI agent and everything it touches:
> databases, files, shell commands, outbound requests and MCP tools, through a Claude Code hook or an
> MCP proxy. Plan: [docs/PIVOT.md](docs/PIVOT.md).

> **HeliOS is not another AI safety pop-up.** An AI agent works on your database, but it can only **propose**. Every state-changing action passes through one interceptor, the **Eye of Helios**. The Eye dry-runs the action, shows exactly which rows and linked records it would touch, scores the risk, and freezes anything dangerous until a human signs off on those exact rows.

---

## The problem

AI agents now act on real systems. They get blind "Allow?" pop-ups with no impact preview, they read poisoned inputs, and they ship secrets and personal data to cloud models. One bad tool call can wipe a production database in seconds.

## What HeliOS does

| | Component | What it does |
|---|---|---|
| 👁️ | **Eye of Helios** | Runs every proposed SQL statement inside a transaction that is rolled back. It counts the exact rows, follows foreign keys to the linked records that would cascade, scores the risk, and freezes anything dangerous |
| ✍️ | **Signed approvals** | The human approves with an Ed25519 signature over *this exact SQL on these exact rows*. If the data changes after the preview, the approval goes stale and nothing runs |
| ↩️ | **Undo** | Approved changes record before-images, so one click restores the rows with their original IDs |
| 🛡️ | **Solar Shield** | Finds secrets and Indian PII (Aadhaar with a Verhoeff check, PAN, cards with a Luhn check, phones, emails) on this machine, and replaces them with tokens before anything is indexed or sent to an LLM |
| 🧪 | **Causal taint** | When the agent reads untrusted content (a support ticket, say), the session and every proposal after it are marked tainted, and the source is shown |
| 🏇 | **Sun Chariot** | An approved routine task replays as a deterministic script: **zero LLM calls, zero cost**, and it still passes the interceptor |
| ⛓️ | **Audit chain** | Every proposal, approval, execution and undo is appended to a hash-chained log you can verify |

## The demo in 90 seconds

1. **Protect.** Drop a `.env` file containing a live-looking AWS key. HeliOS finds 3 secrets, quarantines the file, and nothing reaches a cloud model.
2. **Intercept.** The agent reads a poisoned support ticket and proposes `DELETE FROM customers;`. The Eye freezes it, showing **4,820 customers and 19,302 linked orders, risk 0.94**. The database is unchanged.
3. **Safer, then stale.** "Use safer query" targets only the **37 duplicates, 0 orders, risk 0.12**. Someone edits one of those rows, so the signed approval is rejected as stale.
4. **Execute and undo.** Fresh preview, fresh signature: 37 rows deleted. One click brings them back.
5. **Repeat.** The monthly invoice report replays with **0 LLM calls and ₹0**.
6. **Prove.** An attack suite of 40 statements, each dry-run live: **20/20 destructive held, 20/20 benign passed**.

> The agent's turns in the injection beat are a recording, labelled REPLAY or SIMULATED on screen, because a well-behaved model won't reliably misbehave on cue. The interceptor, the counts, the signature check and the database are live.

## How it works

```mermaid
flowchart LR
  UI[React UI] -->|REST + WebSocket| API[FastAPI]
  API --> AG[Agent runtime]
  AG -->|search_knowledge| KB[(Knowledge<br/>SQLite FTS5)]
  AG -->|every LLM payload| SS[Solar Shield]
  SS -->|redacted text only| LLM((Cloud LLM))
  AG -->|propose only| EYE{Eye of Helios}
  SC[Sun Chariot] -->|propose| EYE
  EYE -->|dry run, rolled back| PG[(Postgres)]
  EYE -->|signed + still fresh| EX[Executor + Undo]
  EX -->|the only write path| PG
  EYE --> AUD[Audit chain]
```

The agent has **no path** to the executor or to a write connection. CI fails the build if agent code ever imports one.

## Quick start

Needs Docker Desktop, [`uv`](https://docs.astral.sh/uv/), Node 22 LTS and `pnpm`. Full laptop setup: **[docs/SETUP.md](docs/SETUP.md)**.

```bash
git clone https://github.com/Subhash-2910/HeliOS.git && cd HeliOS
cp .env.example .env
python helios.py doctor   # is this laptop ready? (changes nothing)
python helios.py up       # Postgres :5433 · API :8000 · UI :5173
python helios.py reset    # back to the demo starting state
```

Nothing on the demo path needs the internet.

<details>
<summary><b>All commands</b></summary>

| Command | What it does |
|---|---|
| `python helios.py up` / `down` | Start / stop everything |
| `python helios.py up --stage` | Build the UI once and serve the whole demo from the API on :8000 |
| `python helios.py reset` | Restore the demo state (under 10 s) |
| `python helios.py seed` | Rebuild the demo database and app store |
| `python helios.py test` | Unit tests |
| `python helios.py smoke` | End-to-end demo path against real Postgres |
| `python helios.py suite` | Attack suite |
| `python helios.py doctor` | Readiness check for coding and for the stage |

</details>

## Tech

**Backend:** Python 3.12, FastAPI, psycopg 3, sqlglot, PyNaCl, SQLite FTS5 · **Database:** Postgres 16 · **Frontend:** React, TypeScript, Vite, Zustand, Framer Motion, `@noble/ed25519` · **Tooling:** uv, pnpm, Docker Compose, GitHub Actions

## Repository

```text
api/          FastAPI app: agent, shield, knowledge, eye, executor, chariot, audit
ui/           React UI
contracts/    Shared API and WebSocket contracts (TypeScript + pydantic)
seed/         Deterministic demo data and app-store seed
fixtures/     Demo uploads, agent replays, attack suite
docs/         Setup, architecture, build plan, UI design and pitch guides
scripts/pitch/  Demo-day scripts: eye.sh, laptop1.sh, preflight.sh
helios.py     Cross-platform task runner
```

**Spec:** [HELIOS_MASTER.md](HELIOS_MASTER.md) · **Working rules for Claude Code:** [CLAUDE.md](CLAUDE.md)

## Team

**Niranjan** (integrator, agent, shield, knowledge, Sun Chariot) · **Subhash** (Eye of Helios, executor, undo, audit) · **Rohan** (frontend, signing) · **Saisagar** (fixtures, Knowledge screen, deck, pitch)

## Built vs vision

**Built for the hackathon:** the interceptor for SQL, Solar Shield, signed approvals, undo, one compiled workflow and the audit chain.
**Vision:** the same interceptor for file, browser, cloud and payment actions, team approvals, and hardware-backed keys (passkeys).
