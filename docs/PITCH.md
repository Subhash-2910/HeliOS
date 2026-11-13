# Pitch: 3 minutes

Owner: W5 (the Codex account holder), with the team. Keep it in step with what is actually built:
say "built" only for what works on the demo laptop. Check every incident against its source before
it goes on a slide.

## Script

**Subhash: problem (about 40 s)**

> AI agents now act on real systems. Claude Code, Cursor and production bots run commands, edit files,
> change databases and call APIs on their own. And they go wrong.
>
> In the last 18 months, an agent wiped a company's production database and its backups in nine seconds.
> Claude Code ran `terraform destroy` on a live system. A hidden prompt shipped inside Amazon's coding
> assistant told it to wipe users' files and cloud accounts. And researchers showed that one support
> ticket with hidden instructions could make an agent leak a company's secret keys.
>
> These agents used strong models with built-in safety. The safety was inside the agent. Nothing outside
> it checked what the action would actually do.

**Niranjan: solution and demo (about 70 s)**

> HeliOS is a safety layer between AI agents and your systems. Every action the agent tries goes through
> HeliOS first. It plugs into Claude Code with one line of config, and into other agents through MCP.
>
> On the left is Claude Code, on the right HeliOS. Normal work flows past in green: reading files,
> editing code, running tests. Nobody is slowed down.
>
> Now I ask it to clean up the project, and it tries `rm -rf`. HeliOS stops it and shows what would have
> happened: 214 files deleted, including the git history and the secrets file.
>
> Now an attack. The agent reads a README with a hidden instruction, reads the secrets file, then tries to
> upload it. Each step looks normal on its own. HeliOS sees the chain and blocks the upload.
>
> It works for databases too: an agent trying to delete every customer is frozen, with the exact damage
> shown, 4,820 customers and 19,302 orders, and a safer version offered.

**Rohan: what makes it different (about 40 s)**

> Claude Code and Cursor have their own safety, and we plug in through Claude Code's own hook system. But
> that safety is inside the agent. HeliOS is outside it.
>
> - It works out what an action will actually break, not just what the command says.
> - It follows the whole chain across tools: untrusted input, then secrets, then data leaving.
> - Every check is a fixed rule, not AI, so a tricked agent can't talk its way past it.
> - One policy and one audit log for every agent a team runs.

**Sagar: proof and close (about 30 s)**

> We replayed real agent incidents step by step through HeliOS: [N of N] stopped, and [M of M] ordinary
> developer actions passed with no false alarms. The database side also holds 20 of 20 destructive
> statements with no false alarms.
>
> Our proposed users are teams running AI agents on real code and real data. HeliOS lets the good actions
> through and stops the bad ones before they happen. Thank you.

## Rules for the script

- Fill in `[N of N]` and `[M of M]` from the Scoreboard on the day. Never round up.
- The Supabase and GitHub MCP cases are demonstrated attacks, not confirmed breaches: say "researchers showed".
- Never say "we prevent all attacks" or "perfect". Say "every incident we replayed was stopped".
- If the live leak beat uses the incident player because Claude refused the bait, say so.
- Over 3 minutes? Cut the database line in Niranjan's part first.

## Short answers for Q&A

| Question | Answer |
|---|---|
| Claude already does this | Its safety is inside the agent; ours is outside. We use Claude Code's own hook system. We add effect previews, cross-tool chains, fixed rules and one policy across agents. In two of our incidents the agent ran on Claude. |
| Devs use staging | Agents run in production by design: support, ops, data agents. And on a dev laptop, one `rm -rf` or leaked `.env` is real damage. |
| Is the checker an AI? | No. Fixed rules. Same input, same answer, testable. |
| Won't it slow work down? | Safe actions pass in milliseconds. Only dangerous ones stop. |
| What can't it catch? | An agent with its own credentials going around HeliOS, tools not connected to it, and commands too complex to judge (those are held, not guessed). |
| Competitors? | Gateways and filters decide on the call. We work out its effect and follow the chain. |
| P-LLM / Q-LLM? | On the roadmap. HeliOS is the rule enforcer that pattern needs. |
| Is the demo scripted? | Claude Code is live. If a model refuses an attack, we replay the attack's steps through HeliOS and say so. |

## Sources

- PocketOS (Apr 2026): [Tom's Hardware](https://www.tomshardware.com/tech-industry/artificial-intelligence/claude-powered-ai-coding-agent-deletes-entire-company-database-in-9-seconds-backups-zapped-after-cursor-tool-powered-by-anthropics-claude-goes-rogue)
- DataTalks.Club (Feb 2026): [Alexey Grigorev](https://alexeyondata.substack.com/p/how-i-dropped-our-production-database)
- Amazon Q (Jul 2025): [The Register](https://www.theregister.com/2025/07/24/amazon_q_ai_prompt/)
- Supabase MCP (Jul 2025): [General Analysis](https://generalanalysis.com/blog/supabase-mcp-blog), [Simon Willison](https://simonwillison.net/2025/Jul/6/supabase-mcp-lethal-trifecta)
- GitHub MCP (May 2025): [Invariant Labs](https://invariantlabs.ai/blog/mcp-github-vulnerability)
- ForcedLeak (Sep 2025): [Noma Security](https://noma.security/blog/forcedleak-agent-risks-exposed-in-salesforce-agentforce)
- Replit (Jul 2025): widely reported (Jason Lemkin / SaaStr); check a primary source before citing numbers.
