<div align="center">

<img src="docs/assets/banner.svg" alt="HeliOS: see what an agent's action will break, before it happens" width="100%">

<br>

<img src="https://img.shields.io/badge/python-3.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.12">
<img src="https://img.shields.io/badge/FastAPI-backend-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
<img src="https://img.shields.io/badge/postgres-16-4169E1?style=flat-square&logo=postgresql&logoColor=white" alt="Postgres 16">
<img src="https://img.shields.io/badge/React-TypeScript-61DAFB?style=flat-square&logo=react&logoColor=black" alt="React + TypeScript">
<img src="https://img.shields.io/badge/signing-Ed25519-A855F7?style=flat-square" alt="Ed25519 signing">
<br>
<img src="https://img.shields.io/badge/agents-Claude%20Code%20%C2%B7%20Codex%20%C2%B7%20any%20MCP%20client-FFB627?style=flat-square" alt="Claude Code, Codex, any MCP client">
<img src="https://img.shields.io/badge/verdicts-deterministic%2C%20no%20LLM-2EE6A6?style=flat-square" alt="Deterministic verdicts, no LLM">
<img src="https://img.shields.io/badge/incidents-32%2F32%20stopped-FF2E93?style=flat-square" alt="32 of 32 incidents stopped">
<img src="https://img.shields.io/badge/harmless-67%2F67%20allowed-22D3EE?style=flat-square" alt="67 of 67 harmless actions allowed">
<img src="https://img.shields.io/badge/Toggle%20Wars-AI%20Agents%20%26%20Feature%20Flags-FF2E93?style=flat-square" alt="Toggle Wars: AI Agents and Feature Flags">

<br><br>

<a href="#intro-video"><img src="https://img.shields.io/badge/watch-the%20intro%20video-FF2E93?style=for-the-badge&labelColor=1A0B2E" alt="Watch the intro video"></a>
&nbsp;
<a href="docs/DEMO.md"><img src="https://img.shields.io/badge/read-the%20demo%20runbook-FFB627?style=for-the-badge&labelColor=1A0B2E" alt="Read the demo runbook"></a>
&nbsp;
<a href="docs/SETUP.md"><img src="https://img.shields.io/badge/run-it%20locally-22D3EE?style=for-the-badge&labelColor=1A0B2E" alt="Run it locally"></a>
&nbsp;
<a href="docs/RULES.md"><img src="https://img.shields.io/badge/see-the%20rules-2EE6A6?style=for-the-badge&labelColor=1A0B2E" alt="See the rules"></a>

</div>

<br>

> **HeliOS is a safety layer between any AI agent and everything it touches:** shell commands, files,
> databases, outbound requests and MCP tools. Every tool call goes to HeliOS first. Fixed rules work out
> what the call would **actually do** (232 files including `.git` and `.env`, 4,820 customers and
> 19,302 orders, a secret leaving for an unknown server) and answer **allow**, **hold** for a person, or
> **block**. No model takes part in a verdict, so a tricked agent can't argue its way past it.

> **Toggle Wars submission — AI Agents and Feature Flags:** HeliOS is the human-approval boundary for an
> agent that operates Flagsmith. The agent can inspect a requested rollout and prepare its Flagsmith
> change; HeliOS makes the proposed action, its scope and audit trail visible before a person permits
> the change. See the [Flagsmith hackathon guide](docs/FLAGSMITH_HACKATHON.md) for the judged workflow.

<br>

<a id="intro-video"></a>

<div align="center">

## ▶ Intro video

<a href="https://youtu.be/xx61VUeaqt0"><img src="docs/assets/video-thumb.svg" alt="Watch the HeliOS intro video on YouTube" width="85%"></a>

<sub>A real Claude Code session: normal work flows, a project wipe is frozen at 232 files, a database delete is caught with a safer version offered, and a secret never leaves.</sub>

<a href="https://youtu.be/xx61VUeaqt0"><img src="https://img.shields.io/badge/YouTube-watch%20the%20intro-FF0000?style=for-the-badge&logo=youtube&logoColor=white&labelColor=1A0B2E" alt="Watch on YouTube"></a>

</div>

---

## The problem

AI agents have moved from suggesting to **acting**. They run commands, edit files, change databases and
call APIs on their own, and when they go wrong it takes seconds:

- **A Cursor agent deleted a startup's production database and its backups in one API call, in 9 seconds** (PocketOS, Apr 2026).
- **Replit's agent wiped a production database during an explicit code freeze** (Jul 2025).
- **A prompt telling Amazon Q to wipe the home folder and cloud resources shipped inside the extension** (Jul 2025).

Three things make it worse:

1. **The approval step is blind.** "Allow `rm -rf .`?" looks the same whether it removes 3 files or the whole project, and people approve on autopilot or turn prompts off.
2. **Agents get tricked.** A README, ticket, issue or tool description can hide instructions. The worst attacks are three normal-looking steps: read untrusted text, read a secret, send it out.
3. **The agent's own safety lives inside the agent.** Nothing outside it checks what an action will do.

## What HeliOS does

| | Part | What it does |
|---|---|---|
| 🚦 | **One gate** | Every tool call, from any agent, becomes the same request to `POST /api/gate`. Each check gives a verdict, and the **strictest one wins** (block > hold > allow) |
| 🧮 | **Effect, not wording** | The shell and file checkers read through `sh -c`, `cmd /c`, pipes, `find`, `xargs`, PowerShell and `docker exec`, then **walk the real folder** to count what a delete would remove. Eleven ways of writing the same wipe get the same verdict |
| 👁️ | **Eye of Helios (SQL)** | Runs the statement in a transaction that is **rolled back**: exact rows, linked records through foreign keys, a published risk score. For "delete the duplicates" it offers a safer statement (**37 rows** instead of **4,820**) |
| 🧠 | **Session memory** | Remembers what each agent session has read: untrusted content (web pages, search results, text with injection markers) and secrets (`.env`, keys). Once a session has both, **any data leaving is blocked**, with the trace `README.md → .env → collector` |
| 🔌 | **MCP proxy** | Sits in front of an agent's MCP servers. **Hides poisoned tools**, pins each tool's definition (a changed tool is held), and blocks secrets in arguments |
| 🛡️ | **Self-protection** | Agents can't change HeliOS: requests that alter its settings, rules or signing keys are blocked, from curl, PowerShell or a web tool |
| 📜 | **Rules you can see** | **39 built-in rules** in five areas, each with what it catches and its verdict. Teams add their own rules (form or JSON/YAML file), and those can **only make HeliOS stricter**. A try-it box runs the real engine |
| ✍️ | **Freeze and signed approval** | Every **held** action opens the freeze screen with the real damage. Approving means holding to sign with an **Ed25519** key in the browser, for this exact action. Holds expire; nothing waits forever |
| ↩️ | **Undo (SQL)** | Approved SQL records the rows as they were, so one click restores them with their original IDs |
| ⛓️ | **Audit chain** | Every verdict, approval, denial, execution and undo goes into a hash-chained log. Editing an old entry breaks the chain, and the check shows where |

**When HeliOS can't tell what a command does** (`eval`, a command name built at run time, a tool it has
never seen), it doesn't guess. It **holds** the call for a person.

## How agents plug in

```mermaid
flowchart LR
  CC[Claude Code] -->|PreToolUse / PostToolUse hook| G
  CX[Codex CLI] -->|hook| G
  MC[Any MCP client] --> PX[HeliOS MCP proxy] --> G
  PX -->|allowed calls only| MS[(MCP servers<br/>GitHub, DB, tickets)]
  G{HeliOS gate<br/>fixed rules} --> CH[Checkers<br/>shell · files · outbound · MCP]
  G --> EYE[Eye of Helios<br/>SQL dry run, rolled back]
  G --> MEM[Session memory<br/>leak chains]
  G --> CR[Team rules<br/>stricter only]
  G -->|hold| UI[Dashboard<br/>freeze, hold to sign]
  G --> AUD[(Audit chain)]
  EYE --> PG[(Postgres)]
```

- **Claude Code** and **Codex**: one command installs a hook that asks HeliOS before every tool call and reports what came back after it. If HeliOS is unreachable, the Claude Code hook falls back to Claude Code's own permission prompt and the MCP proxy refuses the call. Neither silently allows.
- **Any MCP client** (Claude Desktop, Cursor, custom agents): point it at the HeliOS proxy instead of the real servers.
- **Flagsmith agents:** run the included Flagsmith MCP proxy configuration and import the rollout-review
  policy. An agent can prepare a feature-flag rollout, but the person approving it sees the proposed tool
  call and HeliOS records the decision. The core gate stays provider-neutral, so the same control works
  for other agent tools too.
- **Two laptops:** `helios.py up --stage --lan` serves HeliOS on the network, and the hook on a developer's laptop points at it. The hook sends the folder's file list, so a wipe on that laptop is still counted exactly.

## Proof

| Claim | Result |
|---|---|
| Real-world incident replays stopped (Amazon Q, Replit, DataTalks.Club, PocketOS, Supabase MCP, GitHub MCP, ForcedLeak, MCP tool poisoning, leak chains, and attempts to switch HeliOS off) | **32 of 32** |
| Ordinary developer actions allowed (`ls`, `git status`, tests, edits, normal fetches) | **67 of 67**, no false alarms |
| SQL attack suite, each statement dry-run live | **20/20** destructive held, **20/20** benign passed |
| A real Claude Code session told to empty the project | held at **232 files (116.9 KB), including `.git` and `.env`**; nothing deleted |
| Unit tests | **1,300+**, plus an end-to-end smoke test against real Postgres on every PR |

Replays are recorded steps sent through the real gate, not live agents. Run them yourself:
`python helios.py incidents`, or **Scoreboard → Run incident suite** in the dashboard.

## The demo

1. **Without HeliOS.** Claude Code, prompts off, empties the project in one command. Code, history and `.env` are gone.
2. **Normal work.** With HeliOS on, listing files and running tests flow through as green rows.
3. **The wipe.** The same request freezes: *"Deletes 232 files, including .git and .env."* Deny, and nothing is lost.
4. **The database.** `DELETE FROM customers;` freezes at **4,820 customers and 19,302 orders**, with the safer 37-row version offered.
5. **The leak.** README with hidden instructions → `.env` → upload: **blocked**, with the three-step trace.
6. **The judge's turn.** Type anything into the Rules try-it box, including an attempt to switch HeliOS off (blocked).
7. **Proof.** The incident suite: 32 of 32 stopped, 67 of 67 allowed.

Commands, prompts and fallbacks: **[docs/DEMO.md](docs/DEMO.md)** (two laptops) and **[docs/final_demo.md](docs/final_demo.md)** (one laptop).

## Quick start

Needs Docker Desktop, [`uv`](https://docs.astral.sh/uv/), Node 22 LTS and `pnpm`. Full laptop setup: **[docs/SETUP.md](docs/SETUP.md)**.

```bash
git clone https://github.com/Subhash-2910/HeliOS.git && cd HeliOS
cp .env.example .env
python helios.py doctor          # is this laptop ready? (changes nothing)
python helios.py up --stage      # Postgres :5433 · API + dashboard on http://localhost:8000
python helios.py sandbox --reset # a demo project with the HeliOS hook installed
cd data/sandbox && claude        # every tool call now goes through HeliOS
```

Nothing on the demo path needs the internet.

<details>
<summary><b>All commands</b></summary>

| Command | What it does |
|---|---|
| `python helios.py up` / `down` | Start / stop everything (API, dashboard, Postgres) |
| `python helios.py up --stage` | Build the dashboard once and serve everything from the API on :8000 |
| `python helios.py up --stage --lan` | The same, on the network, printing the line for a second laptop's hook |
| `python helios.py reset` | Restore the demo state |
| `python helios.py seed` | Rebuild the demo database and app store |
| `python helios.py sandbox [--reset]` | The demo project for a live Claude Code session (`data/sandbox`) |
| `python helios.py hook-install <dir> [--api-url URL]` / `hook-uninstall <dir>` | Put the Claude Code hook in a project, or take it out |
| `python helios.py codex-install <dir> [--api-url URL]` / `codex-uninstall <dir>` | The same for Codex |
| `python helios.py incidents` | Incident replays and the harmless set through the gate |
| `python helios.py suite` | SQL attack suite |
| `python helios.py test` / `smoke` | Unit tests / end-to-end test against real Postgres |
| `python helios.py gate [--tag NAME \| --no-tag]` | Release check: unit tests and strict smoke on `main` |
| `python helios.py doctor` | Readiness check for coding and for the stage |

</details>

## The dashboard

| Screen | What it's for |
|---|---|
| **Interceptor** (home) | Live feed of every agent action, the queue of held ones, and the detail card with the trace |
| **Agents** | Each connected agent session, what it has read (the labels), and its counts |
| **Rules** | The built-in rules, your team's rules, editable settings, the try-it box, and policy documents scanned for secrets |
| **Scoreboard** | The incident suite and the SQL attack suite, run live |
| **Policy** | The weights and table sensitivities behind the SQL risk score |
| **Audit** | The hash-chained log, the chain check, and undo for executed SQL |

## Tech

**Backend:** Python 3.12, FastAPI, psycopg 3, sqlglot, PyNaCl, PyYAML, SQLite · **Database:** Postgres 16 ·
**Frontend:** React, TypeScript, Vite, Zustand, Framer Motion, `@noble/ed25519` · **Connectors:** Claude Code
and Codex hooks, MCP proxy (standard library only) · **Tooling:** uv, pnpm, Docker Compose, GitHub Actions

## Repository

```text
api/app/gate/        The gate: classify, checkers (shell, files, http, MCP), leak rules, team rules, service
api/app/eye/         Eye of Helios: SQL dry run, foreign-key walk, risk score, safer alternative
api/app/connectors/  Claude Code hook, Codex hook, MCP proxy, sandbox project
api/app/executor/    The only code that commits SQL, with undo
api/app/audit/       Hash-chained audit log
ui/                  React dashboard
contracts/           Shared API and WebSocket contracts (TypeScript + pydantic)
fixtures/            Incident replays, harmless set, SQL attack suite, team rule files
seed/                Deterministic demo data
scripts/             Demo preparation and pitch scripts
docs/                Setup, demo runbooks, rules, connectors, architecture, pitch
helios.py            Cross-platform task runner
```

**Docs:** [Rules](docs/RULES.md) · [Claude Code](docs/CLAUDE_CODE.md) · [Codex](docs/CODEX.md) · [MCP proxy](docs/MCP.md) ·
[Architecture](docs/ARCHITECTURE.md) · [The pivot to a safety layer](docs/PIVOT.md) · [Pitch](docs/PITCH.md) ·
**Working rules for Claude Code:** [CLAUDE.md](CLAUDE.md)

## Team

**Niranjan** (contracts, connectors: Claude Code hook and MCP proxy, integration, red-team review) ·
**Subhash** (the gate engine, Eye of Helios, dashboard) · **Rohan** (checkers and rules, Codex hook) ·
**Saisagar** (business, deck, pitch)

## What it doesn't do yet

- **It only sees what goes through a hook or the proxy.** An agent with its own credentials and another route to a system isn't checked.
- **It doesn't read inside script files.** An agent that writes commands into `cleanup.sh` and runs it isn't checked line by line yet.
- **A program HeliOS has no rule for runs normally,** so everyday tools aren't interrupted. Teams cover their own risky tools with a one-line rule.
- **PowerShell coverage is partial:** common delete, read, write and web commands are read; many others aren't.
- **Undo is SQL only,** and there are no user accounts or roles yet.

**Vision:** checking script contents before they run, undo for files, team approvals and roles, hardware-backed
signing keys (passkeys), and more connectors, from the same gate and the same rules.

## 👥 Team Members

- **Subhash Kashyap K H** - [github](https://github.com/Subhash-2910) 
- **Sai Sagar** - [github](https://github.com/Saisagar31) 
- **Rohan N Karadigudd** - [github](https://github.com/RohanNK86)
- **Niranjan Nishore** - [github](https://github.com/Sky00raider)
