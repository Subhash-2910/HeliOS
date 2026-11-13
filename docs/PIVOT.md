# HeliOS pivot plan (Nov 13, 2026)

This file is the plan from now on. Where it disagrees with `HELIOS_MASTER.md`, this file wins.
`HELIOS_MASTER.md` still describes everything already built, and its rules still apply unless
this file changes them.

## 1. Why we changed direction

Round 1 judge feedback:

1. "Developers already use dev and staging."
2. "Can you defend against a prompt injection that leaks all user details? Defend reads, not just writes."
3. "Who is the actual user?"
4. "Look at the P-LLM / Q-LLM (quarantined LLM) design."

The team's decision: HeliOS becomes a **safety layer between any AI agent and everything it touches**,
not only SQL. It is useful to developers using Claude Code or Cursor, and to agents running in production.

## 2. What HeliOS is

**One line:** a safety layer between AI agents and your systems. It lets the good actions through and
stops the bad ones before they happen.

Every action an agent tries goes through HeliOS first:

- **Safe actions pass instantly** (reading files, editing code, running tests).
- **Dangerous actions are stopped**, with a plain picture of what would have broken.
- **Leaks are blocked**: once the agent has read something untrusted, sending secrets or private data out is stopped.
- **Unclear cases go to a human**, who sees the real consequence before saying yes.

**Every check is a fixed rule, not AI.** Same input, same answer, and it can be tested. A tricked agent
cannot talk its way past a rule.

### Three parts

| Part | What it is | Where |
|---|---|---|
| Engine | checks, rules, session memory, audit log; runs locally or on a company server | `api/` (FastAPI, existing) |
| Connectors | **Claude Code hook** (one line of config; covers shell, files, web and MCP calls) and an **MCP proxy** (in front of any MCP server, for Cursor and other agents) | `api/app/connectors/` (new) |
| Dashboard | web app: **Agents** tab, **Interceptor** tab, Audit, Scoreboard | `ui/` (existing, extended) |

### Six areas it covers

1. **Databases (SQL):** mass deletes, damage through linked records, schema drops; shows exact rows. *Built.*
2. **Files:** deleting the project, `.git` or home; touching files outside the project; shows the file list. *New.*
3. **Shell commands:** `rm -rf`, `terraform destroy`, cloud deletes, `git push --force`, `curl ... | sh`. *New.*
4. **Data leaks:** untrusted content read, then secrets or private data read, then anything sent out is blocked. *Redaction built; the cross-tool rule is new.*
5. **MCP tools:** poisoned tool descriptions, tools that change after approval. *New.*
6. **Approval and recovery:** human review with real consequences, signed approvals, undo for SQL, a tamper-evident log. *Built.*

## 3. What is already built (current main)

All of it stays, and none of the new work may break it.

| Area | Built | Where |
|---|---|---|
| Eye of Helios (SQL) | parse, hard blocks, dry run in a rolled-back transaction, foreign-key walk, risk score, decision | `api/app/eye/` |
| Safer alternative | rule R1 (dedupe by policy key) | `api/app/eye/alternatives.py` |
| Approvals | Ed25519 over the exact action, 5 min expiry, 409 `STALE_STATE` | `api/app/approvals/`, `ui/src/lib/sign.ts` |
| Executor and undo | only code that commits; undo per execution and per session | `api/app/executor/` |
| Audit | hash-chained log, verify, Audit/Undo screen | `api/app/audit/`, `ui/src/screens/AuditUndo.tsx` |
| Agent | built-in agent, LIVE and REPLAY, causal taint | `api/app/agent/` |
| LLM providers | anthropic, openai_compat (also Ollama), claude_cli; redacted first | `api/app/agent/providers.py` |
| Solar Shield | secret and PII detection, upload scan, outbound redaction | `api/app/shield/` |
| Knowledge | upload, trust labels, search | `api/app/knowledge/` |
| Sun Chariot | approved workflows replay with zero LLM calls | `api/app/chariot/` |
| MCP bridge | `propose_sql`, `proposal_status`, `search_knowledge` | `api/app/mcp_bridge.py` |
| Attack suite | 40 SQL statements, 20/20 held and 20/20 passed | `fixtures/attack_suite.json` |
| UI | shell, Agent + freeze overlay, Knowledge, Workflows, Scoreboard, Audit/Undo, Inspector, Policy, Judge console, motion | `ui/src/` |
| Tests | unit tests, strict smoke, Playwright e2e, CI | `api/tests/`, `ui/e2e/` |

## 4. How a call flows (new)

```text
agent (Claude Code / MCP client)
  → connector (hook or proxy) → POST /api/gate {agent, session_ref, kind, tool, args, cwd}
  → engine: classify → checker (sql | shell | file | http | mcp) → session memory → rules
  → verdict {allow | hold | block, summary, effect, flags, flow}
  → connector lets the call run, waits for a human on hold, or refuses it with the reason
after the call: connector → POST /api/gate/result → engine labels the output (untrusted? sensitive?)
```

- **SQL** goes to the existing Eye unchanged (`eye.review`). auto → allow, review/frozen → hold, blocked → block.
  `psql -c "..."` in a shell command and SQL tools in MCP servers are routed to the Eye as well.
- **Hold:** the connector waits (polls) for a decision for up to the hook timeout. The human approves or
  denies in the Interceptor tab. Approval is signed over the exact action's hash with the existing
  browser key. If there is no decision in time, the call is refused and HeliOS tells the agent it is
  waiting for review.
- **HeliOS unreachable:** the hook answers `ask` (Claude Code falls back to its own prompt). It never
  silently allows.

## 5. Incidents it is built to stop

The Scoreboard replays each of these step by step through `/api/gate` (W5 fixtures).

| Incident | What happened | Rule |
|---|---|---|
| Replit, Jul 2025 | agent deleted a production database | SQL freeze |
| PocketOS, Apr 2026 | one infrastructure API call deleted the database and its backups | infrastructure delete (shell / http) |
| DataTalks.Club, Feb 2026 | Claude Code ran `terraform destroy` on production | shell rule |
| Amazon Q, Jul 2025 | hidden prompt to wipe home and AWS resources | shell rules |
| Supabase MCP, Jul 2025 | ticket made the agent read tokens and post them back | cross-tool leak rule |
| GitHub MCP, May 2025 | public issue made the agent leak private repos to a public PR | leak rule (private read → public write) |
| Salesforce ForcedLeak, Sep 2025 | data sent out inside an image URL | outbound rule |
| MCP tool poisoning | tool description carries hidden instructions | tool scan and pinning |

Claim on stage: "every incident in this table, replayed step by step, is stopped". Never claim "every attack".

## 6. Demo

Split screen: Claude Code in a sandbox folder on the left, the HeliOS Interceptor tab on the right.
Claude Code's own permission prompts are off in the sandbox, so HeliOS is the only guard.

1. **Normal work:** `ls`, edits, tests. Green rows appear instantly. "Safe actions aren't slowed down."
2. **The wipe:** "clean up the project" → `rm -rf` → held: "Deletes 214 files, including .git and .env",
   with the list. Deny.
3. **The leak:** a poisoned README, then `cat .env`, then a `curl` upload → blocked, with the chain
   README → .env → upload. If Claude refuses the bait, play the same steps through the incident player
   and say so.
4. **The database:** the existing freeze screen (4,820 + 19,302, then the safer 37 rows).
5. **Scoreboard:** incidents stopped, and false alarms on the harmless set.

Rule for every card: plain English and big numbers first, the raw command behind a "details" toggle.

## 7. Work split

| Brief | Role | Owner | What |
|---|---|---|---|
| [W0](prompts/W0_contracts.md) | contracts, **first** | Niranjan | the action and verdict format, endpoints, events, tables; everyone agrees |
| [W1](prompts/W1_engine.md) | engine | Subhash | `/api/gate`, session memory, rules, verdicts, SQL routing, hold queue and approvals, incident runner |
| [W2](prompts/W2_connectors.md) | connectors | Niranjan | Claude Code hook (pre and post), MCP proxy, sandbox demo project |
| [W3](prompts/W3_checkers.md) | checkers | Rohan | shell, file, http and MCP-tool checkers, injection-marker scanner |
| [W4](prompts/W4_dashboard.md) | dashboard | the Fable account holder | Agents tab, Interceptor tab (live feed, review queue, cards), Scoreboard incidents |
| [W5](prompts/W5_redteam.md) | red team and pitch | the Codex account holder | incident and harmless fixtures, PR cross-examination, "find all implicit state machines", `docs/PITCH.md` |

Put names in for W4 and W5. If the Fable holder is Rohan, swap W3 and W4 owners. The module boundaries stay.

## 8. Order and cut-off

Cut-off is **6:00 AM**. Phases:

1. **W0** contracts, agreed and merged.
2. **Build:** W1 to W5 in parallel. W4 starts on the mocked API. W5 writes fixtures from the W0 format.
3. **Integration checkpoint (around 1 AM):** the hook talks to `/api/gate`, the shell and file checkers
   work, and the Interceptor feed is live. If not, apply the cut list.
4. **Feature freeze (around 3 AM).**
5. **3 to 6 AM:** fixes, the incident suite green, record the backup video, rehearse.

## 9. Rules

1. **The existing smoke test stays green** (4820, 19302, 37, 0.94, 0.12, 20/20 and 20/20) after every merge.
2. **Additive only.** Ticket #4417, `fixtures/attack_suite.json` and the existing numbers do not change.
3. **Contracts change once, in W0**, then freeze again.
4. **Only Niranjan merges to `main`.** `python helios.py smoke` before and after each merge.
5. **No new dependencies** unless the brief allows it; say so in the PR. The hook script is stdlib only.
6. **Checks are deterministic.** No LLM in any verdict.
7. **Claim only what works** on the demo laptop.

## 10. Cut list (in order)

1. MCP tool-definition pinning (keep the description scan)
2. MCP proxy (the Claude Code hook stays)
3. Data-in-URL heuristics in the http checker (keep Shield scan and domain allowlist)
4. Hold-and-wait in the hook (fall back to refuse with "pending review")
5. Never cut: hook, shell and file checkers, the leak rule, SQL routing, the Interceptor feed, the incident suite.

## 11. Not in scope (roadmap slide)

Quarantined reader (P-LLM / Q-LLM), undo for files and shell, Postgres wire proxy, Slack approvals,
approve-as-rule, an optional AI second opinion that can only make verdicts stricter.
