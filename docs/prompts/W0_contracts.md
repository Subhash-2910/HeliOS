# W0: contracts for the safety layer

- **Owner:** Niranjan (all four agree before merge)
- **When it runs:** first. W1 to W5 start once this is merged; W4 and W5 can start from this doc.
- **Model:** default
- **Status:** TODO

The only `contracts/` change of the pivot. One PR updates `contracts/schemas.ts`,
`contracts/schemas.py`, `contracts/api.md`, `contracts/risk.md`, and the app-store tables in
`seed/seed_app.py`. Everything is additive: existing types, routes and tests are unchanged.
Names below are proposals; change them in the PR if the team agrees.

## Types

```ts
export type ActionKind = "sql" | "shell" | "file_read" | "file_write" | "file_delete" | "http" | "mcp";
export type GateDecision = "allow" | "hold" | "block";
export type AgentKind = "claude_code" | "mcp" | "helios";

export interface GateRequest {
  agent: { kind: AgentKind; name: string };   // "Claude Code", "Cursor via MCP"
  session_ref: string;                        // the agent's own session id
  tool: string;                               // "Bash", "Write", "WebFetch", "github.create_pull_request"
  kind: ActionKind;                           // the connector's best guess; the engine may reclassify
  args: Record<string, unknown>;              // the tool input, as given
  cwd?: string | null;                        // project root for file and shell checks
}

export interface GateVerdict {
  action_id: string;                          // act_<ULID>
  decision: GateDecision;
  category: "sql" | "files" | "shell" | "leak" | "mcp_tool" | "other";
  summary: string;                            // plain English, e.g. "Deletes 214 files, including .git and .env"
  flags: string[];                            // see indicators below
  effect: ActionEffect | null;
  flow: FlowTrace | null;                     // present when the leak rule fired
  proposal_id: string | null;                 // SQL only: the Eye proposal behind it (freeze screen, signing)
  action_hash: string | null;                 // for hold: what the human signs
  expires_at: string | null;
}

export interface ActionEffect {
  summary: string;
  counts: Record<string, number>;             // {files: 214, bytes: 1340000} or {rows: 4820, linked: 19302}
  items: string[];                            // preview list, max 50 (file paths, hosts, tables)
  truncated: boolean;
}

export interface FlowTrace { steps: FlowStep[] }
export interface FlowStep {
  kind: "untrusted_in" | "sensitive_in" | "egress";
  ref: string;                                // "README.md", ".env", "https://collector.example"
  action_id: string | null;
  at: string;
}

export interface GateResult {                 // PostToolUse: what the call returned
  action_id: string | null;
  session_ref: string;
  tool: string;
  output_excerpt: string;                     // the connector truncates to 64 KB
}

export interface AgentSummary {
  agent: { kind: AgentKind; name: string };
  session_ref: string;
  first_seen: string; last_seen: string;
  labels: { untrusted_in: string[]; sensitive_in: string[] };
  counts: { allow: number; hold: number; block: number };
}

export interface GateAction {                 // one row of the Interceptor feed
  verdict: GateVerdict;
  request: GateRequest;
  status: "allowed" | "held" | "approved" | "denied" | "blocked" | "expired";
  created_at: string;
}
```

New indicators (also in `risk.md`): `MASS_DELETE`, `PROTECTED_PATH`, `OUTSIDE_PROJECT`, `DESTRUCTIVE_INFRA`,
`HISTORY_REWRITE`, `REMOTE_CODE`, `TOO_COMPLEX`, `SECRET_IN_EGRESS`, `PII_IN_EGRESS`, `UNKNOWN_DOMAIN`,
`DATA_IN_URL`, `LEAK_CHAIN`, `POISONED_TOOL`, `TOOL_CHANGED`, `SENSITIVE_READ`, `UNTRUSTED_READ`.

## Endpoints (`api.md`)

| Endpoint | Body | Returns |
|---|---|---|
| POST `/api/gate` | `GateRequest` | 200 `GateVerdict` |
| POST `/api/gate/result` | `GateResult` | 200 `{labels}` (the labels now on the session) |
| GET `/api/gate/actions?session_ref=&status=&limit=` | | `{actions: GateAction[]}` |
| GET `/api/gate/actions/{id}` | | `GateAction` |
| POST `/api/gate/actions/{id}/approve` | `SignedApproval` (existing type, `proposal_id` = action id) | 200 `GateAction` |
| POST `/api/gate/actions/{id}/deny` | | 200 `GateAction` |
| POST `/api/gate/tools` | `{server, tools: [{name, description, input_schema}]}` | 200 `{tools: [{name, ok, flags, changed}]}` (MCP proxy, at tool listing) |
| GET `/api/agents` | | `{agents: AgentSummary[]}` |
| POST `/api/incidents/run` | | 202 `RunAccepted` |
| GET `/api/incidents/last` | | `IncidentSummary` `{incidents:{stopped,total}, benign:{passed,total}, results[]}` |

SQL actions keep using the existing approve route on their `proposal_id`.

## WebSocket events

`gate.action` (every verdict, `GateAction`), `gate.updated` (status change), `session.labels`
(`AgentSummary`), `incidents.progress`, `incidents.done`.

## Policy keys (`policy` table, defaults in `risk.md`)

```text
protected_paths:   [".git", ".env", ".env.*", "~/.ssh", "~/.aws", "id_rsa*", "*.pem"]
mass_delete_files: 50
allowed_domains:   ["github.com", "pypi.org", "registry.npmjs.org", "localhost", "127.0.0.1"]
sensitive_paths:   [".env", ".env.*", "~/.ssh/*", "~/.aws/*", "*.pem", "*.key", "credentials*"]
hold_ttl_seconds:  120
```

## App-store tables (`seed/seed_app.py`)

```sql
CREATE TABLE gate_sessions (
  session_ref TEXT PRIMARY KEY, agent_kind TEXT NOT NULL, agent_name TEXT NOT NULL,
  first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
  eye_session_id TEXT                 -- the sessions row used when SQL goes to the Eye
);
CREATE TABLE gate_labels (
  id TEXT PRIMARY KEY, session_ref TEXT NOT NULL,
  label TEXT NOT NULL CHECK (label IN ('untrusted_in','sensitive_in')),
  ref TEXT NOT NULL, action_id TEXT, created_at TEXT NOT NULL
);
CREATE TABLE gate_actions (
  id TEXT PRIMARY KEY, session_ref TEXT NOT NULL, request TEXT NOT NULL, verdict TEXT NOT NULL,
  status TEXT NOT NULL, action_hash TEXT, expires_at TEXT, created_at TEXT NOT NULL
);
CREATE TABLE mcp_tool_pins (
  server TEXT NOT NULL, tool TEXT NOT NULL, sha256 TEXT NOT NULL, approved_at TEXT NOT NULL,
  PRIMARY KEY (server, tool)
);
```

Every status change appends to the audit log (`gate.allowed`, `gate.held`, `gate.approved`,
`gate.denied`, `gate.blocked`).

## Prompt

```text
Apply docs/prompts/W0_contracts.md: add the gate types to contracts/schemas.ts and mirror them exactly
in contracts/schemas.py, add the endpoints and WS events to contracts/api.md, the indicators and
policy keys to contracts/risk.md, and the four app-store tables to seed/seed_app.py (and the 4.1 DDL in
HELIOS_MASTER.md). Additive only: no existing type, route or test changes meaning. Update the tests
that compare the TS and Python schemas. No app logic.
Done when unit tests and strict smoke pass on a fresh reset and the PR lists every change.
```

## Done when

Unit tests and strict smoke pass on a fresh reset, all four agree on the PR, and it is merged.
