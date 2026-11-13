# HeliOS — Round 1 pitch plan

**Team:** Dr Doom  
**One-liner:** HeliOS is a safety layer that previews the potential impact of an AI agent’s action before it reaches a real system.

## Four-minute schedule

| Time | Speaker | Purpose |
|---|---|---|
| 0:00–0:35 | Sai Sagar | Problem and hook |
| 0:35–1:20 | Niranjan | Solution and example |
| 1:20–1:55 | Rohan | Prototype and next steps |
| 1:55–2:35 | Subhash | Business model and closing |
| 2:35–4:00 | Whole team | Judge questions; keep answers to 20–30 seconds |

Rehearse once with a timer. If the judges interrupt, answer directly and use the remaining time to cover the business model and close. If Q&A is outside the four minutes, use the extra time for a short demo.

## Pitch script

### 0:00–0:35 — Problem

“Good morning judges. We are team Dr Doom, and our project is HeliOS.

Imagine asking an AI agent to clean up old customer records. It generates a database command—but that command could affect active customers and their linked orders. By the time someone notices, the damage may already be done.

AI agents can now interact with databases, files and APIs. A mistake, hallucination or malicious instruction in a document can turn an ordinary task into data loss or exposure. A simple ‘Allow?’ popup does not tell the user what is actually at risk.”

### 0:35–1:20 — Solution

“HeliOS is our proposed safety layer between an AI agent and the systems it uses. Before a supported action executes, HeliOS intercepts it, checks its potential impact and presents a meaningful approval decision.

Take the database example. Instead of just showing the SQL command, HeliOS can preview the affected customer records and linked orders—the action’s blast radius. The user can then approve or reject the proposed action. We also intend to scan for secrets and personal information, record actions for audit, and support undo where the system can capture the required data.

Our key idea is simple: show people what an agent’s action may affect before they give it permission.”

### 1:20–1:55 — Prototype and roadmap

“Our submission describes a prototype with knowledge upload and search, secret and personal-data scanning, database impact analysis, an approval flow, an audit trail, one compiled workflow and database undo. We will demonstrate the parts that are working in our current build.

Our immediate focus is a narrow database workflow: propose an action, preview its impact, get approval and execute it. Next, we plan to extend protection to files, browsers and scripts, then add team approvals and more integrations.”

### 1:55–2:35 — Business and closing

“Our first customers would be startups and small businesses using AI agents with customer databases, especially engineering teams that lack dedicated security staff. The user is the developer or operations team; the buyer could be the engineering lead or business owner.

We propose a subscription: a free developer tier for trying a limited integration, and a paid team tier for shared policies, approvals and audit history. Pricing is a hypothesis we will validate through customer interviews and pilots.

We would start with database-connected agents, measure whether teams catch risky actions and how much review time the product adds, and expand to other tools. HeliOS helps teams use AI agents with clearer oversight before an action becomes an incident. Thank you.”

## If you can show a demo

Only demo a working path. Use **test data**, not a production database. Show an agent proposing a database change, the affected records and linked records, and an approve or reject decision. If execution and undo work reliably, show them; otherwise describe them honestly. Have a screenshot ready in case the live demo fails. Keep the demo within the pitch time, replacing some of the spoken example.

## Judge questions: short answers

**What makes this different from an approval popup?**  
“The intended difference is an impact preview. For a supported database action, we aim to show affected rows and related records, so the reviewer can make an informed decision.”

**How do you calculate the blast radius?**  
“For supported database operations, we inspect the proposed operation and database relationships to estimate affected records before execution. The accuracy depends on the connector, schema and available information; unknown impact should be shown as unknown.”

**Can you prevent every harmful action or prompt injection?**  
“No. HeliOS adds a control at supported action boundaries; it cannot guarantee detection of every unsafe request. We would block or require review when an action cannot be evaluated, and combine this with least-privilege access.”

**What stops an agent from bypassing HeliOS?**  
“The protected agent must be configured to use HeliOS-controlled tools or credentials, and direct access must be restricted. Actions outside that boundary are not protected.”

**Can every action be undone?**  
“No. Database undo requires captured prior state and can be complicated by later changes. External actions such as sent emails may be irreversible. Our first focus is supported database operations, with clear limitations.”

**How do you handle sensitive data?**  
“The design includes scanning for secrets and personal information. We want to minimize what leaves the local environment, but the exact guarantees depend on the deployed architecture and model configuration. We would not claim perfect detection or automatic legal compliance.”

**Who pays and why?**  
“An engineering lead or business owner would pay for team oversight: actionable impact previews, shared policies and audit history. The value hypothesis is reduced incident risk and less time investigating agent actions; we need pilot results to quantify it.”

**How much will it cost?**  
“We have not validated a price yet. We propose a free developer tier and a paid team subscription, with pricing informed by customer interviews, integration and support costs, and usage.”

**Why would customers choose you over existing security or agent tools?**  
“Our focus is the combination of an agent action boundary and a human-readable, schema-aware impact preview. Existing permissions, backups and security tools are complementary. We still need to test the differentiation against alternatives with customers.”

**How will you acquire customers?**  
“Start with developer communities and direct outreach to startups already experimenting with database-connected agents. Offer a small pilot, learn from its results, and convert teams that find ongoing value.”

**How do you measure success?**  
“In a pilot, track the percentage of supported risky test actions surfaced, false alerts, review time, and how often teams use the product. Later, measure paid conversion and retention. These are proposed metrics, not results we have already achieved.”

**Does replay eliminate AI costs?**  
“A previously approved, deterministic workflow may be replayed without another model call for that step. It still has infrastructure and maintenance costs, and changed inputs or permissions may require a fresh review.”

**What is built today?**  
“Our deck lists database impact analysis, approval, audit, scanning, a compiled workflow and database undo among the prototype features. We will be precise about which of these work end to end in the current build and which are partial.”

## Last-minute team checklist

- Agree on what is working **right now**; replace any prototype claim above that is not accurate.
- Pick the person answering technical questions and the person answering business questions. Avoid talking over each other.
- Practise the database example and the one-line business model once each.
- Do not present hypothetical prices, customer demand, savings or impact as validated facts.
- Keep the opening and closing ready even if the judges interrupt.
