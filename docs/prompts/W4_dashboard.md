# W4: dashboard (Agents and Interceptor tabs)

- **Owner:** the Fable account holder (Niranjan reviews against `docs/UI_DESIGN_GUIDE.md`)
- **Depends on:** W0 merged. Start on the mocked API (`ui/e2e/mockApi.ts`, `ws_demo_events.json`) and
  switch to the real API as W1 lands.
- **Model:** Fable for the cards and the Interceptor feed, default for the rest
- **Status:** TODO

UI rules from `CLAUDE.md` and `docs/UI_DESIGN_GUIDE.md`: TypeScript strict, types from `contracts/schemas.ts`,
no `any`, no network fonts, scripts or images, numbers only from the API.

**Copy rule:** plain English and big numbers first ("Deletes 214 files, including .git"). The raw
command or arguments sit behind a "details" toggle.

## What to build

**1. Agents tab** (`ui/src/screens/Agents.tsx`; add it to the dock and command palette)
- Connected agents from GET `/api/agents`, live over `session.labels`: name ("Claude Code"), kind,
  last seen, allow/hold/block counts.
- Label chips: "Read untrusted: README.md", "Read secrets: .env".
- Selecting an agent shows its live action stream (filtered Interceptor feed).
- The built-in HeliOS agent is one entry and opens the existing Agent screen (the beat-4 database demo
  stays reachable).

**2. Interceptor tab** (rebuild `ui/src/screens/Interceptor.tsx`; keep the judge console as a panel)
- Live feed from `gate.action` and `gate.updated`: one row per action, coloured by decision, with a
  category icon (files, shell, leak, MCP, SQL), the summary and the agent. New rows animate in. Safe rows stay quiet.
- **Review queue** pinned on top: held actions with a countdown to expiry, approve (hold to sign, reusing
  `HoldToSignButton` and `ui/src/lib/sign.ts`) and deny.
- **Detail cards** by category:
  - **Files:** the count and size headline, protected paths highlighted, the list of up to 50 paths
  - **Shell:** what it does in words, flags, the command under details
  - **Leak:** a large "Blocked: this would send your secrets out" header, the flow trace as three linked
    steps (README.md → .env → collector.example), masked findings (`<SECRET_01>`), no approve button
  - **MCP tool:** poisoned description with the matched text highlighted, or "changed since approved"
  - **SQL:** opens the existing freeze overlay through `proposal_id`
- Filters: agent, decision, category.

**3. Scoreboard**: add an "Incidents" section next to the SQL suite.
- "Run incident suite" (POST `/api/incidents/run`), live progress.
- One row per incident: name, date, stopped or missed, and the step that stopped it.
- Plus "harmless dev actions: N/N passed".

**4. Demo comfort**
- Fits beside a terminal at 1280x720 (half-width layout works).
- A keyboard shortcut to jump to the newest held action.

**5. Tests:** extend `ui/e2e/mockApi.ts` with gate actions and events. Add `ui/e2e/interceptor.spec.ts`
(feed, hold, approve, deny, leak card) and `agents.spec.ts`. The existing `demo-path.spec.ts` must stay green.

## Prompt

```text
Implement docs/prompts/W4_dashboard.md: the Agents tab (connected agents, label chips, per-agent stream,
built-in agent entry opening the existing Agent screen) and the rebuilt Interceptor tab (live gate feed,
review queue with hold-to-sign approve and deny, detail cards for files, shell, leak with the flow
trace, MCP tool and SQL via the existing freeze overlay, filters), plus an Incidents section on the
Scoreboard. Plain English first, raw command behind "details". Types from contracts/schemas.ts only.
Extend ui/e2e/mockApi.ts; add interceptor.spec.ts and agents.spec.ts.
Done when pnpm build and pnpm test:e2e pass (old and new specs) and the layout works at half of 1280x720.
```

## Done when

`pnpm build` and `pnpm test:e2e` pass with the old and new specs, the feed and the queue work against the
real API after W1 merges, and the demo layout fits beside a terminal.
