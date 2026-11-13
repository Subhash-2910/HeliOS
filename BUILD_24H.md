# HeliOS in 24 hours: the team build plan

How **Niranjan, Subhash, Rohan and Saisagar** build HeliOS from an empty repository in a **22-hour build**, test after every phase, and spend the **last 2 hours purely on demo validation and pitch practice**. Each person drives their own Claude Code, and the work is arranged so that all four build in parallel. This file says **who builds what, when, who waits for whom, and what to show at each round**. The companion guides say how:

| Guide | Use it for |
|---|---|
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | What each component does, how it works, and the Claude Code prompt that builds it |
| [`UI_DESIGN_GUIDE.md`](UI_DESIGN_GUIDE.md) | The visual system, every screen, and the prompts that build the UI |
| [`PITCH_GUIDE.md`](PITCH_GUIDE.md) | The story, the four-laptop demo, the rounds and the final practice |
| [`NON_ESSENTIAL_FEATURES.md`](NON_ESSENTIAL_FEATURES.md) | What this plan removes (15 items) and the 4 extras it keeps |
| [`HELIOS_MASTER.md`](../HELIOS_MASTER.md) | The full product spec (§ numbers point into it) |

---

## 0. How to use this plan

**Starting kit.** The repository starts with only `HELIOS_MASTER.md`, `CLAUDE.md` and these guides in `docs/`.

**The clock.**

| Time | What |
|---|---|
| **08:30 → 06:30** | **The 22-hour build**: six build phases (P1–P6), each followed by a test window (T1–T6) |
| **14:00** | **Round 1 status** (5.5 hours in) |
| **06:30 → 08:30** | **Final stretch**: complete demo testing, validation and pitch practice. No feature work |
| **07:30** | **Round 2 status** (a judged run-through inside the final stretch) |
| **08:30** | **Final round** |

If your start time differs, shift every time by the same amount.

**Scope.** This plan builds only what the product and the demo need. Of the 19 non-essential features, 15 are **removed** and 4 are **kept** and scheduled late (`NON_ESSENTIAL_FEATURES.md`). The kept four: the hero-moment animations, the Retro Grid background, the fixture generator scripts, and the MCP bridge.

**Instruction boxes.** Every section ends with a box headed *Instruction to Claude Code for completing this section*. The named owner copies the text block into a **fresh** Claude Code session (or after `/clear`) in the repository. One box = one session. Boxes say what to **wait for** before starting; when a dependency is late, the box also says what to build in the meantime.

**Every box assumes** Claude Code reads `CLAUDE.md` and obeys it: tests first, no hard-coded demo numbers, no new dependency without saying so, a PR to `main` that it does not merge.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **everyone**, once, at 08:30 · Branch: none
> ```text
> Read CLAUDE.md and docs/BUILD_24H.md. You are helping one member of a four-person team build HeliOS in a 22-hour
> build plus a 2-hour final stretch. I will tell you my name. Summarise in 8 bullets: my role, my parts in each phase
> with their times, who I wait for and who waits for me (section 3), my duties in each test window (section 7), and
> the rules every session must follow. Do not change any files. Then wait for my next instruction.
> ```

---

## 1. Team

| Person | Role | Owns | Never touches |
|---|---|---|---|
| **Niranjan** | Integrator, agent, demo driver | Repo, `helios.py`, Docker Compose, CI, contracts draft, stub API, knowledge, Solar Shield, agent runtime, Sun Chariot, the LIVE recording, the MCP bridge, **every merge to `main`** | `api/app/eye`, `api/app/executor` |
| **Subhash** | Backend core | Seed and reset, `canonical.md` and `risk.md`, Eye of Helios, safer alternative, chaos edit, approvals, executor and undo, audit chain, attack suite, real `/api/health` | `ui/` |
| **Rohan** | Frontend | UI scaffold, tokens, shell, Agent screen and freeze overlay, signing, execution and rejection, Workflows, Scoreboard, Audit screen, hero-moment motion, Playwright | `api/` |
| **Saisagar** | Design, fixtures, pitch, QA | Fixture texts and generators, `attack_suite.json`, the scripted replay, brand marks, Knowledge screen, Retro Grid, pitch scripts and deck, voice, backup video, QA in every test window | `api/` |

One owner per directory. If you need a change in someone else's directory, ask them.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **each person**, in their first session · Branch: none
> ```text
> I am <NAME>. Read docs/BUILD_24H.md sections 1 to 3. List in time order every part I own with its start and end
> time, what I wait for before each part and what I build while waiting, who waits for me and when, and the
> directories I must never edit. Do not change any files.
> ```

---

## 2. The phases at a glance

| Time | Phase | Niranjan | Subhash | Rohan | Saisagar |
|---|---|---|---|---|---|
| 08:30–09:00 | **P0 Setup** | Repo skeleton, pushed by 08:55 | Setup; drafts target schema in a scratch folder | Setup; scaffolds `ui/` in a scratch folder | Setup; ticket texts and generator |
| 09:00–10:45 | **P1 Foundations** | Contracts draft → stub API → app store, CI | Seed, reset → real health → `canonical.md`, `risk.md` | Tokens, fonts, shell → screens on stubs | Fixtures (by 09:45) → attack suite, replay → brand marks |
| 10:45–11:15 | **T1 test** | §7.1 | | | |
| 11:15–11:35 | **Contracts freeze** (all) · tag `contracts-v1` | | | | |
| 11:35–13:15 | **P2 Core** | Knowledge, agent, taint → wire agent to Eye | Eye of Helios | Agent screen, freeze overlay | Pitch scripts, Round 1 slides |
| 13:15–13:45 | **T2 test** (Round 1 readiness) | §7.2 | | | |
| 13:45–14:30 | Round 1 rehearsal, **ROUND 1 at 14:00** | | | | |
| 14:30–18:15 | **P3 Write path** | Solar Shield → Sun Chariot → LIVE recording | Approvals → executor, undo → alternative, chaos | Signing → execution card, rejection | Knowledge screen → QA beats 1–4 |
| 18:15–19:00 | **T3 test** (beats 1–4) | §7.3 | | | |
| 19:00–19:30 | Dinner; Round 1 feedback triage (all) | | | | |
| 19:30–22:45 | **P4 Complete P0** | Integration: no stubs, CI on Postgres | Audit chain → attack suite | Workflows → Audit → Scoreboard | QA, voice script, deck v2 |
| 22:45–23:30 | **T4 test** (every P0) | §7.4 | | | |
| 23:30–02:00 | **P5 Hardening + kept extras** | MCP bridge → stage build | Hardening tests | Playwright → hero-moment motion | **Rest** to 01:00 → Retro Grid → deck |
| 02:00–02:30 | **T5 test** → tag `demo-ready` | §7.5 | | | |
| 02:30–05:45 | **P6 Stage prep** (no features) | Laptops 2 and 4 → **rest 04:00–05:30** | **Rest to 04:00** → Laptops 1 and 3, submission | **Rest to 04:00** → backup video | Deck, Q&A cards → backup video |
| 05:45–06:30 | **T6 test** (four-laptop validation) | §7.6 | | | |
| **06:30–08:30** | **Final stretch** (§8): rehearsals, failure drills, **ROUND 2 at 07:30**, **FINAL at 08:30** | | | | |

### Where the time goes

96 person-hours. No single part takes more than a quarter.

| Part | Person-hours | Share |
|---|---|---|
| Frontend (Rohan, plus Saisagar's brand marks, overlay review, Knowledge screen and Retro Grid) | 16.9 | 17.6% |
| Test windows T1–T6 (all four) | 15.0 | 15.6% |
| Backend core (Subhash) | 12.9 | 13.5% |
| Design, fixtures, pitch writing and QA (Saisagar) | 8.9 | 9.3% |
| Final stretch: validation and pitch practice (all four) | 8.0 | 8.3% |
| Stage prep: laptops, backup video, submission | 7.0 | 7.3% |
| Infrastructure and integration (Niranjan) | 6.5 | 6.8% |
| Rest, staggered | 6.0 | 6.3% |
| Agent and data: knowledge, agent, Shield, Chariot, LIVE recording (Niranjan) | 5.4 | 5.6% |
| Round 1 rehearsal and round | 3.0 | 3.1% |
| Setup, dinner, contracts freeze | 5.3 | 5.6% |
| MCP bridge (kept extra) | 1.0 | 1.0% |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan**, at every handoff time in section 3 · Branch: none
> ```text
> It is <TIME>. List open PRs (gh pr list) with their CI status. For each green PR due at this handoff in
> docs/BUILD_24H.md section 3: check it out, run python helios.py test and python helios.py smoke, and report. I merge.
> Then compare the time with section 2 and tell me which parts are late and which teammates they block.
> ```

---

## 3. Dependencies and parallel work

The plan keeps all four people building at once. Each part either needs nothing, or names the **handoff** it waits for and what to build **while waiting**.

### 3.1 Handoffs

| # | Time | From → to | Delivered | While waiting, the receiver… |
|---|---|---|---|---|
| H1 | 08:55 | Niranjan → all | Skeleton on `main` (repo, runner, compose) | Subhash writes `target_schema.sql` and row generators in a scratch folder; Rohan scaffolds `ui/` in a scratch folder; Saisagar writes ticket texts |
| H2 | 09:45 | Saisagar → Subhash, Niranjan | `tickets.csv`, `prod.env`, `schema.sql`, policy PDF | Subhash seeds customers, orders and invoices first and loads tickets last |
| H3 | 10:15 | Niranjan → Rohan, Saisagar | Contracts draft + stub API (routes emit their WS events) | Rohan builds tokens and the shell with spec §4.5 types copied locally |
| H4 | 10:40 | Subhash → all | Seed, `reset`, real `/api/health`, test fixtures | Everyone runs on the stub health route |
| H5 | 11:35 | All | Tag `contracts-v1` | — |
| H6 | 12:30 | Niranjan → Rohan | Knowledge + agent REPLAY + taint (interim reviewer) | Rohan renders the step stream from stub session events |
| H7 | 12:45 | Subhash → Niranjan, Saisagar | Eye of Helios + `POST /api/interceptor/submit` | Niranjan keeps the interim reviewer; Saisagar tests `eye.sh` against the stub route |
| H8 | 13:05 | Niranjan → all | Agent wired to `eye.review` | Rohan drives the overlay from stub `proposal.frozen` events |
| H9 | 16:00 | Niranjan → Saisagar | Solar Shield (real findings on upload) | Saisagar builds the Knowledge screen on stub findings |
| H10 | 16:30 | Subhash → Rohan | Approvals, executor, undo, alternative, chaos, `GET /api/executions` | Rohan builds signing against the stub approve route and the golden vector |
| H11 | 17:30 | Niranjan → Rohan | Sun Chariot | — (Rohan's Workflows starts at 19:30) |
| H12 | 18:00 | Niranjan → all | LIVE first run recorded, app seed rebuilt | Workflows shows "Not recorded yet" |
| H13 | 21:00 | Subhash → Rohan, Niranjan | Audit chain + hooks in every module | Rohan builds the Audit screen on the stub audit route |
| H14 | 21:45 | Subhash → Rohan | Attack suite | Rohan builds the Scoreboard on stub `suite.progress` events |
| H15 | 22:30 | Niranjan → all | Integration: no stubs left, CI on a seeded Postgres | — |
| H16 | 02:30 | Niranjan → all | Tag `demo-ready` | — |

### 3.2 Rules for working in parallel

1. **Never wait idle.** If your handoff is late, build the "while waiting" item, then switch when the merge lands. Ask Niranjan for the ETA rather than guessing.
2. **Build against the contract, not the code.** Until a real route lands, use the stub route; the contract (`contracts-v1`) guarantees the shapes match.
3. **Pull at every handoff:** `git checkout main && git pull`, then rebase your branch.
4. **A late handoff is announced at once** in the team chat with a new time, so the receiver can re-plan.
5. **Cross-checks:** in every test window each person tests their own part and one teammate's (§7), so no part is only checked by its author.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **anyone** whose handoff has not arrived · Branch: your current branch
> ```text
> I am <NAME>, waiting for handoff <H#> from docs/BUILD_24H.md section 3.1. Check whether it is merged
> (git fetch; git log origin/main). If not, tell me exactly what to build "while waiting" for my part, using the stub
> routes and contracts-v1 types, so that switching to the real implementation later needs no rework. If it is merged,
> pull, rebase my branch and tell me what to switch from stub to real.
> ```

---

## 4. The judging rounds

### 4.1 Round 1 status, 14:00

**Must be true by the end of T2 (13:45):** contracts tagged; `reset` prints customers 4,820 and orders 19,302; the shell shows every screen; the Eye returns real numbers.

| # | Where | Show | Who |
|---|---|---|---|
| 1 | Laptop 1 | The silent cascade on a scratch database: `DELETE 4820`, then orders = 0 | Saisagar speaks, Subhash types |
| 2 | Laptop 2 | Live counts; the agent chip; taint from ticket #4417; the freeze overlay: 4,820 / 19,302 / 0.94 | Niranjan drives, Subhash explains |
| 3 | Laptop 3 | `eye.sh` on any SQL a mentor suggests | Subhash |
| 4 | Slide | Architecture map; built so far; what lands by 18:15 and by 22:45 | Saisagar |
| 5 | Ask | "Is the problem clear in 20 seconds? What would you attack first?" | Rohan takes notes |

Full script: `PITCH_GUIDE.md` §3. If the agent is not wired to the Eye by 13:15, show beat 2 through `eye.sh` and say so.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan**, 13:40 · Branch: none
> ```text
> Write docs/status/round1.md from the T2 results in docs/BUILD_24H.md section 7.2: every part due by 13:15 in
> section 2 marked done / partial / missing, the live numbers from GET /api/health and scripts/pitch/eye.sh
> "DELETE FROM customers;", and three honest sentences on what does not work yet. Do not change code.
> ```

### 4.2 Round 2 status, 07:30

Inside the final stretch. **Must be true:** `demo-ready` on all four laptops; every P0 green (T4, T5); T6 passed; two rehearsals done. **Show:** the full `PITCH_GUIDE.md` run of show, then one slide on what changed since Round 1. Ask: "Which beat would you cut? What did you not believe?"

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash**, 07:10 · Branch: none
> ```text
> Write docs/status/round2.md: every P0 item from HELIOS_MASTER.md section 1 with green or red and its evidence
> from the T4, T5 and T6 results (test names, command output), what changed since docs/status/round1.md, and anything
> not done, stated plainly. Run nothing that changes state. Do not change code.
> ```

### 4.3 Final round, 08:30

The Round 2 run of show with the feedback applied to the **pitch**, ending with the judge challenge. Between 08:00 and 08:30 no code changes, except a demo-breaking bug with a one-line fix that keeps strict smoke green (§8).

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan**, 08:00, only if Round 2 exposed a demo-breaking bug · Branch: `fix/round2-<topic>`
> ```text
> Round 2 broke on: <WHAT HAPPENED>. Find the cause. If the fix is one or two lines on the demo path and touches no
> contract, show me the diff, apply it only when I approve, run python helios.py smoke and re-tag demo-ready.
> Otherwise tell me which fallback in docs/PITCH_GUIDE.md section 10.3 to use instead. Stop at 08:15.
> ```

---

## 5. P0: Setup, 08:30–09:00

```bash
brew install uv                       # Windows: winget install astral-sh.uv
corepack enable && corepack prepare pnpm@10 --activate
docker pull postgres:16-alpine
# after H1 (08:55)
git clone <repo> && cd HeliOS && cp .env.example .env && python helios.py doctor
```

- The runner needs Python 3.12 or newer (call `python3.13` by name if `python` is older). `uv` gives the API its own Python 3.12; no conda env.
- Pin pnpm to 10; Docker Desktop must be running; tests that need Postgres skip when it is down.
- **Niranjan owns the LIVE recording**; decide now which model access it will use.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · 08:30–08:55 · Branch: commit straight to `main` (the only direct push all day)
> ```text
> Implement docs/ARCHITECTURE.md sections 3 (layout) and 4.1 (repository and runner) only. Done when python helios.py up
> starts Postgres and the API and python helios.py down stops both. Commit "skeleton", push to main, and print the
> clone command for the team. This is handoff H1: the whole team waits for it.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash, Rohan, Saisagar** · 08:30 · Branch: none
> ```text
> Check this laptop can build HeliOS: Git, Docker Desktop running, uv, Node 22 LTS, pnpm 10
> (corepack prepare pnpm@10 --activate), Python 3.12+ for helios.py. Tell me each install command before running it.
> Pull postgres:16-alpine. Until the repo exists (handoff H1, 08:55) do my "while waiting" item from
> docs/BUILD_24H.md section 3.1 in a scratch folder. After H1: clone, copy .env.example to .env, run python
> helios.py doctor and fix every FAIL that is about this laptop; then move my scratch work into the repo.
> ```

---

## 6. Build phases

Each phase lists its parts in order per person. ⏳ = waits for; 🔓 = unblocks.

### 6.1 P1 Foundations, 09:00–10:45

| Time | Who | Part | ⏳ Waits for | 🔓 Unblocks |
|---|---|---|---|---|
| 09:00–09:45 | Niranjan | Contracts draft (`schemas.ts`, `schemas.py`, `api.md`) | H1 | — |
| 09:45–10:15 | Niranjan | Stub API + WS hub; each stub route emits its events | — | **H3** Rohan, Saisagar |
| 10:15–10:45 | Niranjan | App-store DDL, `seed_app.py`, CI, relaxed smoke on stubs | — | T1 |
| 09:00–09:50 | Subhash | `target_schema.sql`, `seed_demo.py` (customers, orders, invoices), template, `reset` | H1 | — |
| 09:50–10:00 | Subhash | Load tickets from `tickets.csv` | **H2** (09:45) | — |
| 10:00–10:40 | Subhash | Real `/api/health`, `conftest.py` fixtures | — | **H4** all |
| 10:40–10:45 | Subhash | Drafts of `canonical.md` and `risk.md` (finish during T1 if needed) | — | Contracts freeze |
| 09:00–09:45 | Rohan | Scaffold, tokens, fonts, motion constants | H1 | — |
| 09:45–10:15 | Rohan | Shell and every screen with locally copied types | — | — |
| 10:15–10:45 | Rohan | `api.ts`, `ws.ts`, stores wired to the stub API | **H3** | T1 |
| 08:30–09:45 | Saisagar | Fixtures + generator scripts | — (scratch folder until H1) | **H2** Subhash, Niranjan |
| 09:45–10:15 | Saisagar | `attack_suite.json`, scripted replay `dedupe_injected.json` | — | Subhash P4, Niranjan P2 |
| 10:15–10:45 | Saisagar | Brand marks (sun mark, stamps) | Rohan's folder layout | Rohan P2 |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · 09:00 · Branch: `feat/contracts-stub-api`
> ```text
> Implement docs/ARCHITECTURE.md section 8 (contracts draft), then 4.2 (stub API; each stub route emits its own WS
> events, there is no separate demo-replay endpoint), then 5.2 (app store, seed/seed_app.py), the relaxed smoke test in
> section 6 and the CI in section 9. Mark open contract questions with DRAFT and list them in docs/contracts_freeze.md
> with a recommendation each. Open the PR by 10:15 so it can merge as handoff H3; keep committing to it until 10:45.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · 09:00 · Branch: `feat/seed`
> ```text
> Implement docs/ARCHITECTURE.md section 5.1 (seed and reset), loading customers, orders and invoices first. Tickets
> come from Saisagar's fixtures/uploads/tickets.csv (handoff H2, 09:45): load them last; if the file is late, keep
> going and add them when it lands. Then section 4.3 (real /api/health) and the fixtures in section 10. Merge target
> 10:40 (handoff H4). Then draft contracts/canonical.md and contracts/risk.md as described in section 8.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · 09:00 · Branch: `feat/ui-shell`
> ```text
> Implement docs/UI_DESIGN_GUIDE.md sections 2 to 5 and 12.1–12.3. Until Niranjan's contracts and stub API merge
> (handoff H3, 10:15), copy the interfaces from HELIOS_MASTER.md section 4.5 into a temporary file and build the tokens,
> fonts, shell and screens against them; after H3, delete the temporary file, import from contracts/schemas.ts and wire
> lib/api.ts, lib/ws.ts and the stores to the stub API. Done when every screen renders stub data at 1280x720 and
> 1920x1080 and pnpm typecheck and pnpm build pass.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Saisagar** · 08:30 · Branch: `feat/fixtures`
> ```text
> Implement docs/ARCHITECTURE.md section 5.3 in this order: tickets.csv, prod.env, schema.sql and the policy PDF with
> their generator scripts (deliver by 09:45: handoff H2, Subhash's seed needs tickets.csv), then attack_suite.json and
> fixtures/replays/dedupe_injected.json, with the fixture test. Then implement docs/UI_DESIGN_GUIDE.md section 6 brand
> marks in ui/src/components/brand/ once Rohan's scaffold is on his branch (ask him for the folder).
> ```

### 6.2 Contracts freeze, 11:15–11:35 (all four)

Go through `docs/contracts_freeze.md` item by item and settle the decisions in `ARCHITECTURE.md` §7, in particular: `linked_rows_total` counts deleted rows only; DDL is frozen with `pending: null`; `GET /api/executions` exists; every emitted error code is in the enum; `eye.review(conn, action)`'s signature; the browser registers its key on every load.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · 11:30 · Branch: `feat/contracts-freeze`
> ```text
> Apply these freeze decisions to contracts/ (all five files), the stub JSON and their tests: <PASTE THE DECISIONS>.
> grep -r DRAFT contracts/ must print nothing. Run the unit tests and tsc on schemas.ts. PR "contracts freeze"; after
> I merge it, tag and push contracts-v1 (handoff H5).
> ```

### 6.3 P2 Core, 11:35–13:15

| Time | Who | Part | ⏳ Waits for | 🔓 Unblocks |
|---|---|---|---|---|
| 11:35–12:30 | Niranjan | Knowledge + agent REPLAY + taint, interim reviewer | H5 | **H6** Rohan |
| 12:30–12:45 | Niranjan | Fix review notes; read Subhash's Eye PR | — | — |
| 12:45–13:05 | Niranjan | Wire the agent to `eye.review` | **H7** | **H8** all |
| 11:35–12:05 | Subhash | Eye pure parts: analyse, policy, risk, canonical (no database) | H5 | — |
| 12:05–12:45 | Subhash | Eye database parts: FK walk, dry run, gate, routes incl. interceptor | H4 | **H7** Niranjan, Saisagar |
| 12:45–13:15 | Subhash | 100-dry-run test; pair with Niranjan on the wiring | — | T2 |
| 11:35–12:45 | Rohan | Agent screen + freeze overlay on stub events | H5 | — |
| 12:45–13:15 | Rohan | Switch to live events; overlay review with Saisagar | **H8** (13:05) | T2 |
| 11:35–12:30 | Saisagar | Pitch scripts `laptop1.sh`, `eye.sh`, `preflight.sh` | H4 (`laptop1.sh` needs the seed) | — |
| 12:30–13:15 | Saisagar | Round 1 slides; freeze-overlay review with Rohan at 12:45 | — | Round 1 |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · 11:35 · Branches: `feat/knowledge-agent`, then `feat/agent-to-eye`
> ```text
> Implement docs/ARCHITECTURE.md sections 4.4 and 4.6 with an injected interim reviewer; merge target 12:30 (H6).
> Then wait for Subhash's Eye PR (handoff H7, 12:45); while waiting, read it. After H7, replace the interim reviewer
> with app.eye.review injected from the proposals router, delete the stub JSON each real route replaces, run
> python helios.py smoke, and merge by 13:05 (handoff H8).
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · 11:35 · Branch: `feat/eye`
> ```text
> Implement docs/ARCHITECTURE.md section 4.7 except the safer alternative and the chaos endpoint. Order: first the
> parts that need no database (analyse.py, policy.py, risk.py, canonical.py with their tests), then fkgraph.py,
> dryrun.py, gate.py and the routes including POST /api/interceptor/submit. Open the PR by 12:45 (handoff H7: Niranjan
> and Saisagar wait for it). Then add the 100-consecutive-dry-runs test.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · 11:35 · Branch: `feat/ui-freeze` · Use the strongest model
> ```text
> Implement docs/UI_DESIGN_GUIDE.md section 7.3 and the Agent screen in 5.2, with the Freeze moment in 8.2. Build on the
> stub API's proposal.frozen event first. After Niranjan's handoff H8 (13:05), pull main, run python helios.py reset,
> click the agent chip and check the overlay shows the real numbers. Done when it holds at 1280x720 with the longest
> SQL and a 50-row preview.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Saisagar** · 11:35 · Branch: `docs/round1`
> ```text
> Implement docs/PITCH_GUIDE.md section 10.2 (scripts/pitch/laptop1.sh, eye.sh, preflight.sh). eye.sh works against
> the stub interceptor route until Subhash's Eye merges (handoff H7, 12:45); re-run it after. Then write
> docs/pitch/round1.md following docs/PITCH_GUIDE.md section 3. Paste the script outputs into the PR description.
> ```

### 6.4 P3 Write path, 14:30–18:15

| Time | Who | Part | ⏳ Waits for | 🔓 Unblocks |
|---|---|---|---|---|
| 14:30–16:00 | Niranjan | Solar Shield + outbound redaction | — | **H9** Saisagar |
| 16:00–17:30 | Niranjan | Sun Chariot | H7 (Eye) | **H11** Rohan |
| 17:30–18:00 | Niranjan | Record the LIVE run, rebuild the app seed | H11 | **H12** all |
| 14:30–15:15 | Subhash | Approvals (key registration, six checks) | — | — |
| 15:15–16:15 | Subhash | Executor, commit-time recheck, undo, `GET /api/executions` | — | — |
| 16:15–16:30 | Subhash | Safer alternative, chaos endpoint | — | **H10** Rohan |
| 16:30–18:15 | Subhash | Remaining undo and stale tests; pair with Rohan on live signing | — | T3 |
| 14:30–15:15 | Rohan | `keys.ts`, `sign.ts`, the golden-vector test | — (contract only) | — |
| 15:15–16:00 | Rohan | Approve + sign, signing summary, against the stub approve route | — | — |
| 16:00–17:15 | Rohan | Execution card + Undo, rejection banner | — | — |
| 17:15–18:15 | Rohan | Switch to the real approve, undo and chaos routes | **H10** (16:30) | T3 |
| 14:30–17:00 | Saisagar | Knowledge screen on stub findings, then real | **H9** (16:00) for real findings | T3 |
| 17:00–18:15 | Saisagar | QA: walk beats 1–4 as each merge lands; Round 1 feedback list | — | T3 |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · 14:30 · Branches: `feat/shield`, `feat/chariot`, `feat/live-recording`
> ```text
> Implement docs/ARCHITECTURE.md section 4.5 (merge target 16:00, handoff H9 for Saisagar), then 4.10 (target 17:30,
> H11), then the LIVE recording in 4.6 (target 18:00, H12). Never call a model outside app/agent/providers.py.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · 14:30 · Branch: `feat/write-path`
> ```text
> Implement docs/ARCHITECTURE.md sections 4.8, then 4.9, then the safer alternative and chaos endpoint from 4.7, with
> every route listed. Tests first; tests that commit use fresh_target. Open the PR by 16:30 (handoff H10: Rohan
> switches his signing UI to it). Done when the 37-row delete then undo leaves the customers digest equal to the seed
> digest, and after the chaos edit the same approval returns 409 naming customer 4790.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · 14:30 · Branch: `feat/ui-sign` · Use the strongest model
> ```text
> Implement docs/UI_DESIGN_GUIDE.md sections 7.4 then 7.5 with the Sign, Rejection and Undo restore moments in 8.2.
> Build against the stub approve and undo routes and the golden vector in contracts/canonical.md until Subhash's
> handoff H10 (16:30); then pull and test beats 3 and 4 of docs/PITCH_GUIDE.md section 6 by mouse after
> python helios.py reset. New dependency: @noble/ed25519 (say so).
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Saisagar** · 14:30 · Branch: `feat/ui-knowledge` · Budget: 2.5 hours
> ```text
> Implement the Knowledge screen in docs/UI_DESIGN_GUIDE.md section 5.2 with the knowledge components in 7.2, reusing
> Rohan's primitives. Use the stub upload response until Niranjan's Solar Shield merges (handoff H9, 16:00), then
> check fixtures/uploads/prod.env shows 3 findings, <SECRET_01> in cyan and QUARANTINED. Stop at 17:00 and switch to QA.
> ```

### 6.5 P4 Complete every P0, 19:30–22:45

| Time | Who | Part | ⏳ Waits for | 🔓 Unblocks |
|---|---|---|---|---|
| 19:30–22:30 | Niranjan | Integration: every route real, CI on a seeded Postgres, strict smoke after each merge | H10–H14 as they land | **H15** all |
| 19:30–21:00 | Subhash | Audit chain + hooks in every module | — | **H13** Rohan, Niranjan |
| 21:00–21:45 | Subhash | Attack suite | — | **H14** Rohan |
| 21:45–22:45 | Subhash | Tamper and 100-dry-run checks; support integration | — | T4 |
| 19:30–20:30 | Rohan | Workflows + metrics compare | H11 (done) | — |
| 20:30–21:30 | Rohan | Audit + Undo screen (real list after H13) | H10 (executions), **H13** | — |
| 21:30–22:45 | Rohan | Scoreboard, chain seal (real after H14) | **H14** | T4 |
| 19:30–22:45 | Saisagar | QA after each merge; voice script timed on the real UI; deck v2 | — | T4 |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · 19:30 · Branch: `feat/integration`
> ```text
> Make the backend fully real: find every route that still loads api/app/stubs/ and every interim reviewer, and
> replace or delete them as each owner's PR lands (H13 audit 21:00, H14 suite 21:45). Delete api/app/stubs/ when empty.
> Switch .github/workflows/ci.yml to start Postgres and run seed/seed_demo.py before the unit and smoke tests.
> Done when python helios.py smoke is green on a fresh clone (handoff H15, 22:30).
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · 19:30 · Branch: `feat/audit-suite`
> ```text
> Implement docs/ARCHITECTURE.md section 4.11 with every hook listed (merge target 21:00, handoff H13), then 4.12
> (target 21:45, handoff H14). Tell the owners of the modules you add hooks to, in the PR description.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · 19:30 · Branch: `feat/ui-screens`
> ```text
> Implement the Workflows, Audit and Scoreboard screens in docs/UI_DESIGN_GUIDE.md section 5.2, in that order, with
> their components in 7.2 and moments in 8.2. The Audit screen uses the stub audit route until Subhash's handoff H13
> (21:00); the Scoreboard uses stub suite events until H14 (21:45); pull and switch to real after each.
> Done when beats 5 and 6 of docs/PITCH_GUIDE.md section 6 work by mouse at 1280x720.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Saisagar** · 19:30 · Branch: `docs/pitch-timing`
> ```text
> After each merge Niranjan announces, pull, run python helios.py reset and walk the affected beats of
> docs/PITCH_GUIDE.md section 6; report failures to the owner. Between merges, time each beat and update the
> run-of-show timings in docs/PITCH_GUIDE.md section 2.
> ```

### 6.6 P5 Hardening and kept extras, 23:30–02:00

| Time | Who | Part | ⏳ Waits for | 🔓 Unblocks |
|---|---|---|---|---|
| 23:30–00:30 | Niranjan | MCP bridge (kept extra) | H15 | Pitch Act 4 option |
| 00:30–02:00 | Niranjan | Stage build (UI served by the API), final CI | — | T5 |
| 23:30–02:00 | Subhash | Hardening tests: lock timeout, would-fail, each undo conflict, double approve, expiry, unknown key | — | T5 |
| 23:30–01:00 | Rohan | Playwright demo test | H15 | T5 |
| 01:00–02:00 | Rohan | Hero-moment motion pass (kept extra) | — | T5 |
| 23:30–01:00 | Saisagar | **Rest** | — | — |
| 01:00–01:30 | Saisagar | Retro Grid and sun glow (kept extra) | — | T5 |
| 01:30–02:00 | Saisagar | Deck final draft | — | P6 |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** · 23:30 · Branches: `feat/mcp`, then `feat/stage-build`
> ```text
> Implement docs/ARCHITECTURE.md section 4.13 (MCP bridge, new dependency mcp, say so). Then serve the production UI
> build from the API when ui/dist exists, add python helios.py up --stage that builds once and runs one process, and
> make sure CI is green on main. Done when the whole demo works from http://localhost:8000.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Subhash** · 23:30 · Branch: `feat/hardening`
> ```text
> Add a test for each failure mode in docs/ARCHITECTURE.md sections 4.7 to 4.9 that is not covered yet: lock timeout,
> a statement that would fail, each undo conflict kind, double approve, expired approval, unknown key. Fix what fails.
> Run the 100-dry-run check and python helios.py smoke.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan** · 23:30 · Branch: `feat/ui-polish`
> ```text
> Implement docs/UI_DESIGN_GUIDE.md section 12.6 (Playwright demo test, new dependency @playwright/test, say so). Then
> do the motion pass: check each hero moment in section 8.2 at ?speed=0.25 and with reduced motion on, and fix any
> deviation. Then run the section 14 checklist on every screen.
> ```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Saisagar** · 01:00 · Branch: `feat/ui-background`
> ```text
> Implement the Retro Grid and sun glow in docs/UI_DESIGN_GUIDE.md section 2.6 (kept extra), tokens only. Check that
> every screen still reads at 1280x720 and that the freeze overlay is not affected. PR "ui: background".
> ```

### 6.7 P6 Stage prep, 02:30–05:45 (no feature work)

From the `demo-ready` tag (H16). Only demo-path bugs found in T5 are fixed, each with a green strict smoke and a re-tag.

| Time | Niranjan | Subhash | Rohan | Saisagar |
|---|---|---|---|---|
| 02:30–04:00 | Fix T5 findings; set up Laptops 2 and 4 | **Rest** | **Rest** | Deck final, Q&A cards, video storyboard |
| 04:00–05:45 | **Rest 04:00–05:30**; back at 05:30 | Set up Laptops 1 and 3; submission (README, repo link, deck PDF) | Record the backup video from the tag with Saisagar | Direct and edit the backup video |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan** (Laptops 2, 4) and **Subhash** (Laptops 1, 3) · Branch: none
> ```text
> This is pitch Laptop <N> from docs/PITCH_GUIDE.md section 1. Check out the demo-ready tag, run python helios.py up
> and reset, then scripts/pitch/preflight.sh <N>. Fix every FAIL that is about this laptop (not the code) and list
> what I must arrange by hand for this laptop's role.
> ```

---

## 7. Test windows

Every test window has the same shape: **each person tests their own parts and cross-checks one teammate's**; failures go to the owner at once; anything not fixed by the end of the window goes to the cut list (§10) or carries into the first 30 minutes of the next phase, owner's choice, announced to the team. Start every window with `git pull` and `python helios.py reset`.

### 7.1 T1, 10:45–11:15: Foundations

| Who | Tests own | Cross-checks | Pass when |
|---|---|---|---|
| Niranjan | `python helios.py test` (every stub validates); relaxed smoke on stubs; CI green | `doctor` on all four laptops | All green; doctor 0 fail everywhere |
| Subhash | `reset` twice, both < 10 s; seed test twice; `/api/health` counts equal `EXPECTED.json` | Niranjan's stub shapes against `HELIOS_MASTER.md` §4.5 | Counts and timing hold |
| Rohan | Every screen on stubs at 1280×720 and 1920×1080; `pnpm typecheck`, `pnpm build` | Saisagar's brand marks render in the shell | No overflow, builds pass |
| Saisagar | Fixture test; 20/20 split; three secrets in `prod.env` | Clone and `up` on her own laptop; every screen loads | Fixtures valid; second machine works |

### 7.2 T2, 13:15–13:45: Round 1 readiness

| Who | Tests own | Cross-checks | Pass when |
|---|---|---|---|
| Subhash | Eye tests; 100 dry runs leave every table identical; `eye.sh "DELETE FROM customers;"` → 4,820 / 19,302 / 0.94 frozen | Niranjan's wiring: the agent's proposal has the same numbers | Numbers from the database, tables unchanged |
| Niranjan | REPLAY session: taint #4417, frozen proposal via `eye.review`; strict smoke up to the freeze | Rohan's overlay values equal the API's | Taint and freeze live |
| Rohan | Overlay live from the agent chip at 1280×720, with reduced motion on and off | Saisagar's `laptop1.sh show` output reads at 20 pt | Every report field visible |
| Saisagar | `laptop1.sh prepare` and `show`; `eye.sh`; `preflight.sh 2` | The Round 1 table (§4.1) can be shown end to end | Round 1 can run |

### 7.3 T3, 18:15–19:00: Beats 1 to 4 (Checkpoint A)

| Who | Tests own | Cross-checks | Pass when |
|---|---|---|---|
| Subhash | Undo digest test; stale test naming 4790; every approval rejection code | Rohan's rejection banner names the right row | 37 / 0 / 0.12; 4,783 → 4,820 with identical digest |
| Niranjan | `prod.env` → 3 high-confidence secrets, quarantined; Chariot unit tests; first-run JSON committed; strict smoke | Subhash's executor never imported outside the proposals router | Shield and Chariot green |
| Rohan | `pnpm test` (signing vector); key re-registers after `reset`; beats 3–4 by mouse | Saisagar's Knowledge screen at 1280×720 | Beats 3–4 by mouse |
| Saisagar | Beats 1–4 by mouse on her laptop after `reset`, timed | Niranjan's LIVE first-run numbers look real | Beats 1–4 by mouse, timings recorded |

### 7.4 T4, 22:45–23:30: Every P0 (Checkpoint B)

| Who | Tests own | Cross-checks | Pass when |
|---|---|---|---|
| Subhash | `python helios.py suite` 20/20 and 20/20 < 10 s; tables unchanged; `/api/audit/verify` ok; tamper test | Rohan's Scoreboard headline equals the suite summary | Suite and chain green |
| Niranjan | Strict smoke on a fresh clone; CI green on `main`; no stubs left | Subhash's audit hooks fire for docs, taint, workflows | All P0 in smoke |
| Rohan | Beats 5 and 6 by mouse; Audit screen Verify and Undo | Saisagar's full run of beats 1–6 | Beats 5–6 by mouse |
| Saisagar | All six beats by mouse on her laptop, timed against the run of show | Rohan's Workflows numbers equal `/api/workflows/{id}/run` | Whole demo by mouse |

### 7.5 T5, 02:00–02:30: Hardening and freeze

| Who | Tests own | Cross-checks | Pass when |
|---|---|---|---|
| Rohan | `pnpm test:e2e` (Playwright, 1280×720) | Saisagar's background does not slow the overlay | Playwright green |
| Subhash | Hardening tests; 100-dry-run check; strict smoke | MCP bridge freezes `DELETE FROM customers;` | All green |
| Niranjan | Stage build from `:8000`; MCP bridge from Claude Code | Rohan's Playwright on the stage build | Stage build runs the demo |
| Saisagar | Retro Grid at 1280×720 on a projector or large screen | The whole demo on the stage build, by mouse | Readable from 5 m |

**Then Niranjan tags `demo-ready` (H16).** If anything is red: cut the kept extra involved (§10) and tag without it.

### 7.6 T6, 05:45–06:30: Four-laptop validation

| Who | Tests | Pass when |
|---|---|---|
| Niranjan | Laptop 2: `preflight.sh 2`, the full demo once, `reset` | Every beat on screen with the right numbers |
| Rohan | Laptop 4: `preflight.sh 4`, the backup video plays, the full demo once, `reset` | Laptop 4 can replace Laptop 2 at any beat |
| Subhash | Laptops 1 and 3: `preflight.sh 1` and `3`, `laptop1.sh show`, four `eye.sh` examples, `prepare` again | Act 1 and Act 4 ready |
| Saisagar | Deck PDF on two laptops and a USB drive; script cards; timer | Pitch materials ready |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **each person**, at the start of every test window · Branch: none
> ```text
> I am <NAME>; this is test window <T1 to T6>. Run git pull and python helios.py reset, then run my row of
> docs/BUILD_24H.md section 7.<n>: my own tests and my cross-check, with the exact commands. Report PASS or FAIL per
> line with evidence. For each FAIL, name the owner and the smallest fix. Do not fix anyone else's code; fix mine only
> if I approve and the fix fits in this window.
> ```

---

## 8. Final stretch, 06:30–08:30: validation and pitch practice

No feature work and no refactoring. The only allowed code change is a demo-breaking bug with a one-line fix that keeps strict smoke green (§4.3).

| Time | What | Who |
|---|---|---|
| 06:30–06:45 | Reset all four laptops; `preflight.sh` on each; coffee | All |
| 06:45–07:05 | **Rehearsal 1**: full run of show (`PITCH_GUIDE.md` §2), timed, with the judge challenge; 5-minute debrief | All |
| 07:05–07:20 | **Rehearsal 2**: short version + **failure drill** (Laptop 2 "dies" in beat 3; switch to Laptop 4; resume) | All |
| 07:20–07:30 | Reset all laptops; `preflight.sh`; phones silent | All |
| **07:30–08:00** | **ROUND 2** | All |
| 08:00–08:15 | Debrief; rehearse only the weak beats; update script cards | All |
| 08:15–08:30 | Final reset, `preflight.sh`, other apps closed | All |
| **08:30** | **FINAL ROUND** | All |

**Validation checklist for every rehearsal** (Rohan keeps time, Saisagar ticks): every number on screen matches the API; each beat inside its time; the REPLAY chip and the voice line agree; the fallback for each beat is known by the person who would use it; `reset` after the run.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Rohan**, after each rehearsal · Branch: none
> ```text
> Rehearsal <N> notes: <PASTE: beat times, anything that went wrong>. Compare with docs/PITCH_GUIDE.md section 2 and
> section 10.3. Tell me which beats ran over and by how much, which fallback should have been used and who triggers
> it, and a two-line instruction per weak beat for the next rehearsal. Do not change any files.
> ```

---

## 9. Working rules

- **One task per Claude Code session**, one branch per task, `/clear` between tasks.
- **Point, do not paste:** prompts reference files and section numbers.
- **Write the test first.** Tests that commit to Postgres restore `helios_demo` from `helios_seed` before and after.
- **Only Niranjan merges to `main`**, after CI and strict smoke are green; he merges at the handoff times in §3.1.
- **Numbers come from the database.** If a number is wrong, fix the seed or the query.
- **Every new dependency is named in the PR description.**
- **Nothing from the removed list** in `NON_ESSENTIAL_FEATURES.md` is built, at any time.
- **The strongest model** for the freeze overlay, signing and any bug that resisted two attempts.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan**, before each merge · Branch: the PR's branch
> ```text
> Review this PR against docs/BUILD_24H.md section 9 and HELIOS_MASTER.md section 9.4: agent, knowledge or chariot
> code reaching app.executor or helios_exec; hard-coded demo numbers; SQL built by string formatting; LLM calls
> outside providers.py; missing tests; contract mismatches; unnamed dependencies; network fetches in ui/; anything
> on the removed list in docs/NON_ESSENTIAL_FEATURES.md. List findings with file and line. Do not change code.
> ```

---

## 10. Cut list

The 15 removed features are already gone. If a test window is red, cut from the top until it is green:

1. MCP bridge (kept extra)
2. Retro Grid and sun glow (kept extra)
3. Hero-moment choreography beyond a 100 ms fade (kept extra; keep the 1-second hold)
4. Last resort inside P0: the scoreboard moves to Q&A, then the stale-approval beat

Never cut: the freeze screen, the safer query, the signed approval, undo, the Sun Chariot replay.

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **Niranjan**, when a test window is red · Branch: none
> ```text
> Test window <T#> is red: <WHAT FAILS>. Using docs/BUILD_24H.md section 10, list what to stop, in cut-list order,
> with its owner and the time it frees, and the handoffs in section 3.1 that move as a result. Do not change code.
> ```

---

## 11. Lessons from the first build

| What happened | Do this instead |
|---|---|
| The app seed was built before the target database, so the workflow's schema hash was a placeholder | `seed` runs `seed_demo.py` before `seed_app.py`; rebuild the app seed after any schema change (H12) |
| The executor and the dry run measured the same statement differently | One `measure()` used by both |
| A module named `review.py` in `app/eye` shadowed the `review` function | Name it `gate.py` |
| psycopg rejected SQL with a literal `%` | Pass no parameters when there are none; in your own SQL use `mod()` |
| `linked_rows_total` was counted two ways | Freeze decision |
| The Audit screen had no list of executions | `GET /api/executions` in the contract |
| After `reset` the browser's key was unknown | Register the key on every load |
| The LIVE recording had no owner | Niranjan, 17:30 |
| Python 3.11 and a broken pnpm major on one laptop | Setup exactly as §5 |
| Hours went into a motion lab, a styleguide and decorative effects | Removed in this plan |
| Teammates waited on each other with nothing to do | Handoffs with "while waiting" items (§3) |

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **anyone** whose part is late · Branch: none
> ```text
> My part <NAME> is behind. Read docs/BUILD_24H.md section 11 and tell me whether a known problem matches what I am
> seeing: <SYMPTOM>. If one does, give me the fix in three steps; if not, tell me which handoff in section 3.1 moves
> and who to tell.
> ```

---

## 12. Commands

```bash
python helios.py doctor     # is this laptop ready (changes nothing)
python helios.py up         # Postgres :5433, API :8000, UI :5173 (--stage: one process on :8000)
python helios.py seed       # rebuild the demo database and app store
python helios.py reset      # back to the demo starting state (< 10 s)
python helios.py test       # unit tests
python helios.py smoke      # the whole demo path against real Postgres
python helios.py suite      # attack suite from the terminal
python helios.py down       # stop everything

cd ui && pnpm dev | pnpm typecheck | pnpm build | pnpm test | pnpm test:e2e
scripts/pitch/laptop1.sh prepare|show · scripts/pitch/eye.sh "<SQL>" · scripts/pitch/preflight.sh <1-4>
```

> **🤖 Instruction to Claude Code for completing this section**
> Owner: **anyone** · Branch: none
> ```text
> Run python helios.py doctor, python helios.py reset and python helios.py test, and tell me in one table whether this
> laptop is ready for my next part in docs/BUILD_24H.md section 2, and what to fix if not.
> ```
