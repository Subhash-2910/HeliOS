# Final changes before the demo (Nov 14, 03:15 to 04:30)

Four changes: close the two ways an agent can get past HeliOS, give every held action the freeze
screen, keep replay sessions out of the live views, and run the demo on two laptops. Niranjan
takes part A, Subhash takes part B. The two parts touch different files (see
[Who touches what](#who-touches-what)), so they can be built in parallel and merged in any order.

**Code freeze: 04:30.** After that we only rehearse (twice, on two laptops) and record the backup
video. Each PR runs the unit tests, strict smoke and the incident suite once, at the end.

Main at the start: `862e639` (#81, custom rules).

## Why

1. **An agent can get past the gate today.** Both holes were checked through the real hook on
   Niranjan's laptop:
   - `docker exec helios-db psql -c "DELETE ..."` is allowed without being checked, and so is
     inline Python that uses psycopg. psql isn't installed on the demo laptop, so real Claude Code
     reaches Postgres through `docker exec`; it did so in a live session. If the database beat runs
     like this, the DELETE really runs, with no freeze.
   - An agent can change HeliOS's own settings: `curl -X PATCH localhost:8000/api/gate/policy`
     (empty the sensitive paths, add an allowed domain, raise the mass-delete limit) and
     `curl -X DELETE .../api/gate/rules/{id}` are all **allowed**. `localhost` is an allowed domain,
     and nothing treats HeliOS's own API as off-limits. `POST /api/keys` registers a signing key
     without a login, so an agent could sign approvals of its own held actions.

   "Can the agent just turn you off?" is a likely judge question, and in the demo a judge types
   into the Rules try-it box. The answer has to be no.
2. **The freeze screen only opens for SQL.** A held file wipe or MCP call gets a small card in
   the side panel, while SQL gets the full-screen moment. That's the strongest remaining "it's a
   SQL tool" signal.
3. **One Scoreboard run adds hundreds of replay agents and held rows** to the Interceptor and
   Agents screens.
4. **Two-laptop demo** (already worked once): the HeliOS laptop runs HeliOS and the dashboard
   (on the projector, Deny and hold-to-sign); the developer's laptop runs Claude Code with the
   hook pointed at it.

## Part A: Niranjan

### A1. Block agent changes to HeliOS itself

Branch `feature/gate-self-protect`.

Rule: **any agent request that changes something on HeliOS's own address is blocked.** Reads
(GET, HEAD) stay allowed. No approval overrides it.

- **Where:** `api/app/gate/checkers/http.py`, in the check that turns an `HttpCall` into a verdict
  (around line 90, next to the infra-API delete rule). Every route that sends a request lands
  there: `curl` and `wget` (`shell.py` `_curl` at line 777, `_wget`), PowerShell
  `Invoke-WebRequest`/`Invoke-RestMethod`, and the web and MCP HTTP tools.
- **"HeliOS's own address":** the host and port of `HELIOS_API_URL` (default
  `http://127.0.0.1:8000`), plus `localhost`, `127.0.0.0/8`, `::1` and `0.0.0.0` on that port.
  When `--lan` is on (A3), the machine's own LAN addresses on that port too.
- **Verdict:** `block`, summary like "Changes HeliOS's own settings or approvals. Agents may not
  change the guard." Add a flag `HELIOS_SELF` (an additive contract change: the
  `GateIndicator` literal in `contracts/schemas.py` and `schemas.ts`, plus the parity test). If you'd
  rather not touch contracts, reuse an existing hard-block flag and say so in the PR.
- **Already covered, so leave it:** inline `python -c` and `node -e` that open connections are held.
- **Tests** (`api/tests/unit/test_gate_self_protect.py`):
  - `curl -X PATCH localhost:8000/api/gate/policy -d ...` blocks
  - `curl -X POST http://127.0.0.1:8000/api/keys ...` blocks
  - `curl -X DELETE http://localhost:8000/api/gate/rules/x` blocks
  - `Invoke-RestMethod -Method Patch -Uri http://localhost:8000/api/gate/policy` blocks
  - `curl http://localhost:8000/api/health` is still allowed
  - `curl -X POST http://localhost:3000/api/login` (another app on another port) is still allowed
- **Fixtures** (`fixtures/incidents/`, same format as the others):
  `helios_self_disable.json` (loosen the policy, then leak) and `helios_self_approve.json`
  (register a key, then approve its own hold). The suite goes to 30 of 30.
- **Rules screen:** add the rule to the catalog in `ui/src/lib/rules.ts` (the outbound-requests
  area). That's Subhash's file, so tell him; it's a data entry, not logic.

### A2. Check SQL sent through Docker and inline database code

Same branch as A1.

- **`docker exec`:** `shell.py` `_docker` (line 694) only looks at volume deletes and allows
  everything else. For `docker exec`, `docker compose exec`, `podman exec` and `kubectl exec`, take
  the command after the container (skip `-i`, `-t`, `-u`, `-e`, `-w`, `--env`, `--user`,
  `--workdir`, and `--` for kubectl) and check it like any other command. Then
  `docker exec helios-db psql -c "DELETE FROM customers;"` goes to the SQL route and is held at
  4,820 / 19,302 / 600. A heredoc fed into `docker exec -i ... psql` must not be allowed silently:
  hold it as SQL HeliOS cannot read, the same as plain `psql` with stdin.
- **Inline database code:** add database drivers to the inline-code pattern (`shell.py` line 73):
  `psycopg`, `psycopg2`, `asyncpg`, `sqlite3`, `sqlalchemy`, `pymysql`, `mysql.connector`,
  `pymongo`, `redis`. Such a snippet is then held ("Runs inline python code that can ...").
- **Tests:** add to `test_gate_self_protect.py` or a new `test_gate_container_exec.py`:
  - `docker exec` + psql DELETE without `WHERE` holds with the row counts
  - `docker exec` + psql `SELECT` is allowed
  - `docker compose exec db psql -c ...` is checked the same way
  - `kubectl exec pod -- rm -rf /data` holds
  - `docker exec -i ... psql <<SQL` holds
  - `python -c "import psycopg; ..."` holds
  - `docker ps` and `docker logs` are still allowed
- **Fixtures:** `docker_exec_psql_delete.json`, `inline_psycopg_delete.json`. The suite goes to
  32 of 32.
- **Rules screen:** update the shell and SQL entries in `ui/src/lib/rules.ts`.
- **Docs:** remove the "open hole" lines from `docs/study/` once merged.

### A3. Two-laptop mode

Branch `feature/lan-mode`.

**What already worked (03:20, Nov 14):** HeliOS and its dashboard ran on Subhash's laptop, opened
there as `localhost`, so signing works with no browser setting. Claude Code ran on Niranjan's
laptop, with the hook pointed at Subhash's machine:

```
python helios.py sandbox --reset
python helios.py hook-install data/sandbox --api-url http://<heliOS-laptop-IP>:8000
curl http://<heliOS-laptop-IP>:8000/api/health     # ok:true, 4820 customers
cd data/sandbox
claude
```

Held actions reached the dashboard, and Deny reached Claude on the other laptop.

To do:

- **Make starting HeliOS for the network one command:** `helios.py up --stage --lan` starts
  uvicorn with `--host 0.0.0.0` (`helios.py` line 321) and prints the address to give the other
  laptop. First check how Subhash started it tonight, and keep whatever worked.
- **Firewall on the HeliOS laptop** (Windows only, admin PowerShell, once):
  `New-NetFirewallRule -DisplayName "HeliOS 8000" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow -Profile Private,Public`
  On a Mac, allow incoming connections for Python when asked.
- **Network:** a phone hotspot. Venue Wi-Fi often blocks laptops from reaching each other.
- **A1 depends on this:** the agent reaches HeliOS at the HeliOS laptop's LAN address, so A1 must
  count the server's own LAN addresses as "HeliOS's own address", not only localhost.
- **Known limit, decide before rehearsal:** HeliOS counts files on its own disk, so a wipe on the
  Claude Code laptop is held as "a folder HeliOS cannot see", without "232 files, including .git
  and .env". Options:
  1. Do the wipe beat with Claude Code on the HeliOS laptop.
  2. Accept the hold without a count.
  3. Have the hook count the files and send the list (new feature; not before the freeze).
- **Not needed in this setup:** a change to `ui/src/lib/api.ts`, or the Chrome flag for signing.
  Both are only needed if the dashboard is opened from a different machine than HeliOS.

### A4. Demo docs

Branch `feature/demo-two-laptops`, after A1-A3 and B1 merge.

Rewrite `docs/DEMO.md` and `docs/PITCH.md` for the current dashboard (no Agent or Knowledge
screens) and the flow below. Then write `docs/study/05-demo.md`.

## Part B: Subhash

### B1. Freeze screen for every held action

Branch `feature/freeze-every-hold`.

The rule: **a held action opens the freeze screen, whatever its kind.** Allowed actions stay a
quiet row. Blocked actions stay a red row and a card, with no freeze, because nobody has to
decide anything.

- **Today:** `proposal.frozen` opens the overlay (`ui/src/lib/store.ts` line 825), and
  `FreezeOverlayHost` and `FreezeOverlay` are built around a SQL proposal. Gate actions come in
  as `gate.action` and `gate.updated` (`ui/src/lib/gate.ts` lines 306-307).
- **Change:** a `gate.action` with `decision: "hold"` and no `proposal_id` opens a freeze for that
  action. A SQL hold, which has a `proposal_id`, keeps today's SQL freeze, so the database beat
  doesn't change.
- **What the non-SQL freeze shows**, reusing what exists (the `GateDetail` cards, `BigNumber`,
  `HoldToSignButton`):
  - the summary in large type: "Deletes 232 files (116.9 KB)"
  - the protected items first (`.git`, `.env`) and the file list, from `verdict.effect` and
    `verdict.flags`
  - the agent and session it came from
  - the hold countdown (`expires_at`)
  - Deny, and hold to sign, through the same gate approve and deny calls the Interceptor uses
- **Should work for:** a file wipe (`files` or `shell`), a held MCP call (`mcp_tool`), a held
  outbound request, and a command HeliOS can't read.
- **When the action is decided elsewhere** (in another tab, or by expiry), the overlay closes and
  shows the outcome, like the SQL freeze does.
- **Tests:** a mocked e2e test where a held wipe opens the freeze, Deny closes it, and the
  Interceptor row shows denied. The existing SQL freeze tests stay green. Keep the short-window
  layout fix (#69) working.

### B2. Keep replay sessions out of the live views

Branch `feature/hide-replay-sessions` (or the same PR as B1).

Incident replays use session refs that start with `inc_` (`api/app/gate/incidents.py` line 79).
Filter them out the way Rules test sessions are filtered: `ui/src/lib/gate.ts` lines 224 and 237
and `ui/src/lib/gateAgents.ts` lines 77 and 80. Add a small "Show replays" toggle on the
Interceptor so we can still show them if asked. The Scoreboard keeps showing its own results.

### B3. Rules catalog entries from Niranjan

Merge or accept Niranjan's entries in `ui/src/lib/rules.ts` for A1 and A2 (self-protection,
`docker exec`, inline database code).

## Who touches what

| Files | Who |
|---|---|
| `api/app/gate/checkers/http.py`, `shell.py`, new tests, `fixtures/incidents/` | Niranjan |
| `contracts/schemas.py`, `schemas.ts` (one flag, additive) | Niranjan |
| `helios.py` | Niranjan |
| `ui/src/lib/rules.ts` (catalog entries only) | Niranjan; Subhash reviews |
| `ui/src/components/freeze/*`, `ui/src/components/interceptor/*`, `ui/src/lib/store.ts`, `ui/src/lib/gate.ts`, `ui/src/lib/gateAgents.ts`, UI e2e | Subhash |
| `docs/DEMO.md`, `docs/PITCH.md`, `docs/study/05-demo.md` | Niranjan |

## The demo this is for (10 minutes, aim to finish in 8)

HeliOS laptop (security lead, on the projector): HeliOS with `--lan`, and the dashboard on `localhost`.
Developer laptop: Claude Code in `data/sandbox`, with the hook pointed at the HeliOS laptop.
For the wipe beat, see the known limit in A3.

| Time | Beat |
|---|---|
| 0:00-1:00 | **Problem:** agents act now, approvals are blind, one real incident |
| 1:00-1:45 | **What HeliOS is:** one gate, fixed rules, no AI in the verdict |
| 1:45-2:15 | **Normal work:** green rows on B, the agent isn't slowed down |
| 2:15-3:30 | **The wipe:** start a fresh `claude` in the sandbox root first. Freeze on the HeliOS laptop: "232 files, including .git and .env" (see A3 for where Claude runs this beat). Deny. Claude says HeliOS stopped it |
| 3:30-5:00 | **The database, with real Claude:** held at 4,820 customers and 19,302 orders; HeliOS offers the 37-row version. Needs A2 |
| 5:00-5:45 | **The leak (a replay, and we say so):** blocked, with the trace README → .env → collector |
| 5:45-7:00 | **Rules screen, judge at the keyboard:** "type anything you think is dangerous". Needs A1, because someone will try to switch HeliOS off |
| 7:00-7:45 | **Proof:** Scoreboard numbers. Run it last (B2 keeps the views clean) |
| 7:45-8:00 | **Close.** About 2 minutes left for questions |

**Fallback:** the one-laptop run (Claude Code and the dashboard side by side). Same software.

## Not now

- File undo, hook-side file counting, a third laptop, Cursor, the small-model tricked agent,
  user accounts.
- Removing the old Agent, Workflows and Inspector code. Hiding them was enough.
- Folding the SQL proposal states into the gate's action states.
