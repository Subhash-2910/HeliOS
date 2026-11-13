# Task briefs

The plan is in [`docs/PIVOT.md`](../PIVOT.md): HeliOS as a safety layer between any agent and everything it
touches. Run W0 first, then W1 to W5 in parallel, one session and one branch each. Cut-off 6:00 AM.

| Prompt | Task | Owner | Depends on | Status |
|---|---|---|---|---|
| [W0](W0_contracts.md) | contracts: action and verdict format, endpoints, events, tables (one PR, all agree) | Niranjan | nothing | TODO |
| [W1](W1_engine.md) | gate engine: `/api/gate`, session memory, leak rule, SQL to the Eye, hold and approve, incident runner | Subhash | W0 | TODO |
| [W2](W2_connectors.md) | Claude Code hook, MCP proxy, sandbox demo project | Niranjan | W0, W1 | TODO |
| [W3](W3_checkers.md) | shell, file, http and MCP-tool checkers, injection-marker scanner | Rohan | W0, W1 `base.py` | TODO |
| [W4](W4_dashboard.md) | Agents tab, Interceptor tab (feed, review queue, cards), Scoreboard incidents | Fable account holder | W0 (mock API first) | TODO |
| [W5](W5_redteam.md) | incident and harmless fixtures, PR cross-examination, state-machine review, pitch | Codex account holder | W0 | TODO |

## Rules for every session

- **One module per session.** Start with `CLAUDE.md` loaded and one brief from here. Nobody edits another owner's directory.
- **`/clear` between tasks.** Do not carry one task's context into the next.
- **Point, do not paste.** Reference `contracts/*.md` by path and `HELIOS_MASTER.md` by section number.
- **Before merging** AI-written code, run the review checklist in `HELIOS_MASTER.md` section 9.4.
