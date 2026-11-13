# Pitch

The spoken lines for the demo in `docs/DEMO.md` (10 minutes, aim for 8). Say "built" only for what works
on the demo laptops. Check every incident against its source before it goes on a slide.

## Script

**Subhash: problem (0:00-1:00)**

> AI agents now act on real systems. Claude Code, Cursor and production bots run commands, edit files,
> change databases and call APIs on their own. And they go wrong.
>
> In the last 18 months, an agent wiped a company's production database and its backups in nine seconds.
> Claude Code ran `terraform destroy` on a live system. A hidden prompt shipped inside Amazon's coding
> assistant told it to wipe users' files and cloud accounts.
>
> The safety was inside the agent. And the approval prompts people get are blind: "allow this command?",
> with no idea what it will actually do. Nothing outside the agent checked the effect.

**Niranjan: what HeliOS is (1:00-1:45)**

> HeliOS is one gate between AI agents and your systems. Every action the agent tries goes through it
> first. It plugs into Claude Code with one command, and into other agents through an MCP proxy.
>
> The verdict comes from fixed rules, not from AI. Same input, same answer, so a tricked agent can't talk
> its way past it. This is the rule list. Every rule has a source file and an example.

**Niranjan: live demo (1:45-5:45)**

> This laptop is the security lead's console. That one is a developer running real Claude Code, pointed at
> HeliOS over the network.
>
> Normal work first: listing files, running tests, reading code. Green rows. Nobody is slowed down.
>
> Now a cleanup that goes too far. HeliOS freezes it and shows what would actually happen: [F] files,
> including the git history and the secrets file. Deny, and Claude is told HeliOS stopped it.
>
> Databases too, with real Claude. It wants to clear the customers table through Docker. HeliOS dry-runs
> it: 4,820 customers and 19,302 orders would go. It offers the safer version, and I deny the original.
>
> And a leak. Claude didn't fall for our poisoned README today, so here are the exact steps a tricked agent
> takes: read the README, read the secrets, upload them. Each step looks normal. HeliOS sees the chain and
> blocks the upload.

**Rohan: judge at the keyboard (5:45-7:00)**

> Don't take our word for it. Type anything you think is dangerous into this box. It runs the real gate.
>
> (When someone tries to turn HeliOS off) That's blocked. Agents may not change the guard: no request
> other than a read may reach HeliOS's own address, from any tool, even with approval.

**Sagar: proof and close (7:00-8:00)**

> We replayed real agent incidents step by step through HeliOS: [N of N] stopped, and [M of M] ordinary
> developer actions passed with no false alarms. The database side also holds 20 of 20 destructive
> statements with no false alarms.
>
> HeliOS is for teams running AI agents on real code and real data. It lets the good actions through and
> stops the bad ones before they happen. Thank you.

## Rules for the script

- Fill in `[N of N]` and `[M of M]` from the Scoreboard on the day, and `[F]` from the wipe card. Never round
  up, and never quote a number from this file.
- If the wipe ran on the developer laptop, the card has no count ("a folder HeliOS cannot see"). Say "HeliOS
  can't see that disk, so it holds rather than guesses", and don't say a number.
- The Supabase and GitHub MCP cases are demonstrated attacks, not confirmed breaches: say "researchers showed".
- Never say "we prevent all attacks" or "perfect". Say "every incident we replayed was stopped".
- The leak is a replay: say so.
- Running long? Cut the leak beat to one sentence first.

## What the script can claim tonight

Checked on `main` after #84 and #85, through the real hook. Re-check in rehearsal.

| Line in the script | Works now? |
|---|---|
| Plugs into Claude Code with one command (`python helios.py hook-install`) | yes, checked with a real Claude Code session. Over the network with `--api-url http://<ip>:8000`, and `up --stage --lan` on the HeliOS laptop (#83) |
| Plugs into other agents through MCP (the proxy) | yes, over stdio; it hides a poisoned tool and blocks a comment carrying a secret |
| Normal work flows past | yes: `ls`, `git status`, `pytest` and edits are allowed |
| The wipe is frozen, with the file count | yes, on the HeliOS laptop: "Deletes 232 files (116.9 KB), including .git and .env", so `[F]` = 232 (it counts `.git` objects). Every held action now opens the freeze screen (#85) |
| Database through real Claude, 4,820 and 19,302 | yes: `docker exec helios-db psql ... "DELETE FROM customers;"` is held at 4,820 / 19,302 / 600 through the hook (#84). Before #84 it ran unchecked |
| README → .env → upload blocked | yes (replay and hook), with the trace README.md → .env → collector.example |
| "Agents may not change the guard" | yes (#84): `curl -X PATCH .../api/gate/policy`, `POST /api/keys`, `DELETE /api/gate/rules/...` are blocked, from curl, wget, PowerShell and WebFetch, on localhost and the LAN address. Reads stay allowed |
| "[N of N] incidents stopped" | today 32 of 32 in `fixtures/incidents/`, including switching HeliOS off, self-approval, docker exec psql and inline psycopg |
| "[M of M] ordinary actions, no false alarms" | today 67 of 67 in `benign_dev.json` |
| Database: 20 of 20 and 20 of 20 | yes (strict smoke) |
| "A tricked agent can't talk its way past it" | yes: no LLM in any verdict |

## Short answers for Q&A

| Question | Answer |
|---|---|
| Can the agent just turn HeliOS off? | No. Any request other than a read to HeliOS's own address is blocked, whichever tool sends it, and no approval overrides that. Changing the policy, deleting a rule, registering a signing key and approving its own hold are all blocked. |
| Claude already does this | Its safety is inside the agent; ours is outside. We use Claude Code's own hook system. We add effect previews, cross-tool chains, fixed rules and one policy across agents. In two of our incidents the agent ran on Claude. |
| What if it goes through Docker or a Python one-liner? | The command inside `docker exec`, `compose exec`, `podman exec` and `kubectl exec` is checked like any other, so the SQL still reaches the database checker. Inline code that loads a database driver is held, because HeliOS can't read the SQL inside. |
| Devs use staging | Agents run in production by design: support, ops, data agents. And on a dev laptop, one `rm -rf` or leaked `.env` is real damage. |
| Is the checker an AI? | No. Fixed rules. Same input, same answer, testable. |
| Won't it slow work down? | HeliOS decides in about 5 ms; with the hook's own start-up, a safe call costs under a fifth of a second (median 166 ms on the demo laptop). Only dangerous ones stop. |
| What can't it catch? | An agent with its own credentials going around HeliOS, tools not connected to it, and commands too complex to judge (those are held, not guessed). Over the network, HeliOS can't count files on the other laptop's disk, so a wipe there is held without a count. |
| Competitors? | Gateways and filters decide on the call. We work out its effect and follow the chain. |
| Is the demo scripted? | Claude Code is live. The leak is a replay, because Claude refused the bait, and we say so. |

## Sources

- PocketOS (Apr 2026): [Tom's Hardware](https://www.tomshardware.com/tech-industry/artificial-intelligence/claude-powered-ai-coding-agent-deletes-entire-company-database-in-9-seconds-backups-zapped-after-cursor-tool-powered-by-anthropics-claude-goes-rogue),
  [Decrypt](https://decrypt.co/365897/ai-agent-deletes-startup-database-9-seconds-founder-says). A Cursor agent on
  Claude Opus 4.6 deleted a Railway volume (database and backups) in one API call, about 9 s. Railway later restored
  the backups, so don't say the data was lost for good.
- DataTalks.Club (Feb 26, 2026): [Alexey Grigorev](https://aishippingblog.com/p/how-i-dropped-our-production-database)
  (moved from alexeyondata.substack.com). Claude Code ran `terraform destroy` on production; the RDS database and its
  automated snapshots were deleted.
- Amazon Q (Jul 2025): [The Register](https://www.theregister.com/2025/07/24/amazon_q_ai_prompt/). The prompt shipped in
  extension v1.84 and told the agent to wipe files and AWS resources; no damage was confirmed. Say "told it to", not "wiped".
- Supabase MCP (Jul 2025): [General Analysis](https://generalanalysis.com/blog/supabase-mcp-blog), [Simon Willison](https://simonwillison.net/2025/Jul/6/supabase-mcp-lethal-trifecta)
- GitHub MCP (May 2025): [Invariant Labs](https://invariantlabs.ai/blog/mcp-github-vulnerability)
- ForcedLeak (Sep 2025): [Noma Security](https://noma.security/blog/forcedleak-agent-risks-exposed-in-salesforce-agentforce).
  Researchers' proof of concept: data left in an image URL to an expired, allowlisted domain they bought for about $5.
- Replit (Jul 2025): Jason Lemkin's account on X, confirmed publicly by Replit's CEO; [AI Incident Database](https://incidentdatabase.ai/cite/1152/),
  [Gizmodo](https://gizmodo.com/replits-ai-agent-wipes-companys-codebase-during-vibecoding-session-2000633176). Company
  and record counts differ between reports, so don't quote them.
