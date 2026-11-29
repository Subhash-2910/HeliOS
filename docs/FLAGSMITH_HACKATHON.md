# HeliOS × Flagsmith

## Toggle Wars submission — AI Agents and Feature Flags

**One line:** HeliOS puts a human approval boundary around an AI agent's Flagsmith changes, so a rollout
is understandable, reviewable and auditable before it reaches users.

## The problem

An AI agent can turn a feature on, change targeting or roll a winning experiment out in seconds. That is
useful until the agent picks the wrong environment, changes the wrong flag, or follows an untrusted
instruction. A raw tool-call confirmation does not tell a reviewer enough to make a confident decision.

## What HeliOS contributes

HeliOS already sits between agents and the tools they use. Its MCP proxy provides the integration point:
the included configuration starts the official Flagsmith MCP Server as a downstream server. That server
uses the Flagsmith Management API, so the agent can inspect flags and prepare a change. Before the demo,
import
[`fixtures/rules/flagsmith_rollout_review.json`](../fixtures/rules/flagsmith_rollout_review.json) in
**Rules → Your rules → Upload rules file**. It holds every `flagsmith.*` MCP call for a person, so the
same deterministic policy and human-approval workflow applies to every Flagsmith action.

The person in charge remains the decision maker. HeliOS never silently promotes a rollout.

| Step | Agent does | HeliOS does | Human does |
|---|---|---|---|
| 1. Understand | Reads the feature request and the relevant flag context | Records the tool activity and detects unsafe chains | Checks the proposed objective |
| 2. Prepare | Proposes a Flagsmith rollout or experiment change through MCP | Holds consequential changes for review and preserves the exact request | Reviews the target, environment and proposed value |
| 3. Approve | Waits | Binds approval to that exact action and records it in the audit chain | Approves or denies |
| 4. Execute | Sends only the approved change | Reports the result and retains the decision trail | Verifies the rollout |

## Demo flow

1. Start HeliOS and open the dashboard.
2. In the HeliOS dashboard, import
   [`fixtures/rules/flagsmith_rollout_review.json`](../fixtures/rules/flagsmith_rollout_review.json).
3. In PowerShell, set credentials only for the current terminal. Never commit them:

   ```powershell
   $env:FLAGSMITH_API_URL = "https://api.flagsmith.com"
   $env:FLAGSMITH_API_TOKEN = Read-Host "Flagsmith organisation API key"
   $env:TRANSPORT = "stdio"
   cd api
   uv run python -m app.connectors.mcp_proxy --config ../fixtures/flagsmith_mcp_proxy.example.json
   ```

4. Point an MCP-capable coding agent at that HeliOS proxy process. It exposes the downstream tools as
   `flagsmith__<tool-name>`.
5. Ask the agent: “Prepare a staged rollout for `<flag>` in the staging environment. Do not change
   production.”
6. Show the proposed Flagsmith tool call in HeliOS. Confirm the flag, environment, targeting and value
   with the reviewer before approval.
7. Approve it in HeliOS, then show the execution result and the audit entry.
8. Repeat with an intentionally unsafe request — for example, a broad production toggle embedded in an
   untrusted document. Deny it and show the preserved trace.

Use a dedicated Flagsmith test environment and test flags for the demo. Never use production credentials
or present simulated output as a completed Flagsmith change.

## Why this fits the track

- **Flagsmith is at the center:** the agent's consequential work is a Flagsmith flag or rollout change.
- **It saves real time:** teams can let an agent gather context and prepare a precise change instead of
  manually translating every request into dashboard clicks.
- **A person approves changes:** no rollout proceeds merely because an agent suggested it.
- **Output is clear:** HeliOS shows the exact action and leaves a tamper-evident audit trail of approval,
  denial and execution.

## Scope and honest claims

HeliOS is provider-neutral by design. The existing implementation supplies the agent hook, MCP proxy,
deterministic gate, signed approvals and audit chain; it does not replace Flagsmith or claim to compute
experiment winners. Flagsmith remains the system of record for flag state and experimentation. HeliOS is
the guardrail around the agent that asks Flagsmith to make a change. The supplied review rule deliberately
holds all calls from the downstream server named `flagsmith`; rename its pattern if your proxy uses a
different server name. The proxy fixture uses the official Flagsmith MCP Server's stdio command; it
inherits the three environment variables from the shell so API credentials stay out of the repository.

## Submission form copy — Track 2

**How does your agent work with Flagsmith?**

HeliOS uses the official Flagsmith MCP Server, which exposes the Flagsmith Management API to an agent.
We run that MCP server behind HeliOS's provider-neutral MCP proxy. The agent can inspect a requested flag
and prepare a staged rollout; before the call reaches Flagsmith, HeliOS holds it for a human reviewer.
The reviewer confirms the flag, environment, targeting and value in the HeliOS dashboard, then approves
or denies the exact request. HeliOS records the decision and the resulting tool output in its audit chain.

This saves the back-and-forth of manually translating a feature request into flag-dashboard changes while
keeping a person in control of every Flagsmith action. Our demo uses a dedicated test environment and
test flags.

**Which parts of Flagsmith did you use?**

The Flagsmith MCP Server and, through it, the Flagsmith Management API for feature-flag reads and
rollout changes. Flagsmith remains the source of truth for flag state; HeliOS provides the agent-side
approval and audit guardrail.

## Judge-ready answers

**Why not let the agent change Flagsmith directly?** A flag can be a production deployment control. HeliOS
makes the requested change inspectable and requires a person for a consequential action.

**What happens if the agent is prompt-injected?** HeliOS evaluates the tool action outside the model.
Untrusted content, secret reads and outbound actions are tracked as a chain, and the guard can block or
hold the final call rather than trusting the agent's explanation.

**What is new here?** The approval is not a generic “allow?” prompt. It is bound to the exact proposed
operation, expires, and becomes part of a hash-chained audit record.
