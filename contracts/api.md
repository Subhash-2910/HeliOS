# HeliOS API contract (REST + WebSocket)

Source: HELIOS_MASTER.md Sections 4.3 and 4.4. Types named below refer to
`contracts/schemas.ts` (TypeScript) and `contracts/schemas.py` (pydantic).

## Base URLs

| Channel | URL |
|---|---|
| REST API | `http://localhost:8000` (all paths below start with `/api`) |
| WebSocket | `ws://localhost:8000/ws` |

All bodies are JSON unless stated. Times are ISO 8601 UTC. IDs are prefixed
ULIDs (`prop_`, `exec_`, `doc_`, `sess_`).

Notes on type names:

- Request and response shapes that the spec writes inline have named types in
  `schemas.ts` (for example `HealthResponse`, `DocUploadResponse`,
  `ProposalBundle`, `SessionDetail`). <!-- DRAFT: these names are new; review at the contracts freeze. -->
- `ProposalBundle` = `{proposal: ProposedAction, report: BlastRadiusReport, pending?: PendingApproval}`.
- In the Python mirror, the `class` field of `SuiteResult` and `SuiteProgressData`
  is `class_` with alias `class`. Serialise with `by_alias=True`.

## Error envelope

Every non-2xx response uses this shape (`ApiError`):

```json
{"error": {"code": "STALE_STATE", "message": "Rows changed since preview", "details": {"changed_rows": [4784]}}}
```

`code` is one of `ErrorCode`:

`DB_DOWN`, `TOO_LARGE`, `UNSUPPORTED`, `KEY_EXISTS`, `RUN_IN_PROGRESS`,
`NO_ALTERNATIVE`, `NOT_PENDING`, `BAD_SIGNATURE`, `EXPIRED`, `STALE_STATE`,
`HARD_POLICY`, `UNDO_CONFLICT`, `ALREADY_UNDONE`, `SCHEMA_DRIFT`,
`ENVELOPE_EXCEEDED`, `NOT_FOUND`, `VALIDATION`.

`VALIDATION` (422): the body does not match the contract (`details.errors[]`) or breaks a
semantic rule (`details.field`, `details.reason`).

<!-- DRAFT: NOT_FOUND is added for the bare "404" rows in the spec, which name no code. -->

| HTTP | Code |
|---|---|
| 401 | `BAD_SIGNATURE` |
| 403 | `HARD_POLICY` |
| 404 | `NOT_FOUND` (DRAFT) |
| 409 | `KEY_EXISTS`, `RUN_IN_PROGRESS`, `NOT_PENDING`, `STALE_STATE`, `UNDO_CONFLICT`, `ALREADY_UNDONE`, `SCHEMA_DRIFT`, `ENVELOPE_EXCEEDED` |
| 410 | `EXPIRED` |
| 413 | `TOO_LARGE` |
| 415 | `UNSUPPORTED` |
| 422 | `NO_ALTERNATIVE`, `VALIDATION` |
| 503 | `DB_DOWN` |

`STALE_STATE` carries `details.changed_rows[]` (the differing primary keys).

## REST endpoints

| Method and path | Request | Response | Errors |
|---|---|---|---|
| GET `/api/health` | none | `HealthResponse` `{ok, mode, counts:{customers,orders,invoices,tickets}, audit_ok}` | 503 `DB_DOWN` |
| POST `/api/docs` | multipart: `file`, `trust` | 201 `DocUploadResponse` `{doc: Doc, findings: ScanFinding[]}` | 413 `TOO_LARGE`, 415 `UNSUPPORTED` |
| GET `/api/docs` | none | `DocListResponse` `{docs: Doc[]}` | |
| GET `/api/knowledge/search?q=&k=` | none | `KnowledgeSearchResponse` `{hits:[{chunk_id, doc_id, filename, trust, text, score}]}` | |
| POST `/api/keys` | `CreateKeyRequest` `{label, public_key}` (base64url, 32 bytes) | 201 `CreateKeyResponse` `{key_id}` | 409 `KEY_EXISTS` |
| POST `/api/sessions` | `CreateSessionRequest` `{title?, mode}` | 201 `Session` | |
| GET `/api/sessions/{id}` | none | `SessionDetail` `{session, steps[], taint_events[], proposals[]}` | 404 |
| POST `/api/sessions/{id}/messages` | `PostMessageRequest` `{text}` | 202 `RunAccepted` `{run_id}`; progress over WS | 409 `RUN_IN_PROGRESS` |
| GET `/api/proposals/{id}` | none | `ProposalBundle` `{proposal: ProposedAction, report: BlastRadiusReport, pending: PendingApproval?}` | 404 |
| POST `/api/proposals/{id}/alternative` | none | 201 `ProposalBundle`, new proposal with `parent_id` | 422 `NO_ALTERNATIVE` |
| POST `/api/proposals/{id}/preview` | none | 200 `ProposalBundle`, fresh `action_hash` and `expires_at` | 409 `NOT_PENDING` |
| POST `/api/proposals/{id}/approve` | `SignedApproval` | 200 `ApproveResponse` `{execution: Execution}` | 401 `BAD_SIGNATURE`, 410 `EXPIRED`, 409 `STALE_STATE` (details: `changed_rows[]`), 403 `HARD_POLICY` |
| POST `/api/proposals/{id}/kill` | none | 200 `KillResponse` `{status:"killed"}` | |
| GET `/api/executions?limit=` | none | 200 `ExecutionListResponse` `{executions: Execution[]}`, newest first, `limit` 1–200 (default 50) | |
| POST `/api/executions/{id}/undo` | none | 200 `UndoResponse` `{restored:{table:count}, conflicts:[]}` | 409 `UNDO_CONFLICT`, 409 `ALREADY_UNDONE` |
| POST `/api/sessions/{id}/undo` (P1) | none | 200 `SessionUndoResponse` `{undone_executions:[], restored:{}}` | |
| GET `/api/workflows` | none | `WorkflowListResponse` `{workflows: WorkflowDefinition[]}` | |
| POST `/api/workflows/{id}/run` | `WorkflowRunRequest` `{params}` | 200 `WorkflowRunResponse` `{rows, columns, metrics:{llm_calls, cost_inr, duration_ms}, first_run}` | 409 `SCHEMA_DRIFT`, 409 `ENVELOPE_EXCEEDED` (P1) |
| POST `/api/suite/run` | none | 202 `RunAccepted` `{run_id}`; progress over WS | |
| GET `/api/suite/last` | none | `SuiteSummary` `{destructive:{held,total}, benign:{passed,total}, duration_ms, results[]}` | |
| GET `/api/audit?limit=&before=` | none | `AuditListResponse` `{entries: AuditEntry[]}` | |
| GET `/api/audit/verify` | none | `AuditVerifyResponse` `{ok, entries, first_bad_seq?}` | |
| GET `/api/llm-calls?session_id=` (P1) | none | `LlmCallsResponse` `{calls:[...]}` | |
| GET `/api/policy` | none | `PolicyResponse` (effective policy: stored rows over risk.md defaults) | |
| PUT `/api/policy` | `UpdatePolicyRequest` `{risk_weights?, table_sensitivity?}` | 200 `PolicyResponse` | 422 `VALIDATION` |
| POST `/api/interceptor/submit` (P1) | `InterceptorSubmitRequest` `{sql}` | 201 `ProposalBundle`, `origin:"user"` | |
| POST `/api/dev/chaos` (only if `HELIOS_DEV=1`) | `DevChaosRequest` `{kind:"touch_duplicate"}` | 200 `DevChaosResponse` `{customer_id}` | |
| POST `/api/dev/reload` (only if `HELIOS_DEV=1`) | none | 200 | |

PUT `/api/policy` rules: only `risk_weights` and `table_sensitivity` are editable.
`risk_weights` replaces all four weights; each in [0,1], sum 1.0 (±1e-6).
`table_sensitivity` merges per key: keys are `"default"` or a lowercase table name,
values in [0,1]; `null` removes a table's override (`"default"` cannot be removed).
Thresholds and floors are not editable. A change appends audit event `policy.updated`
`{changed: {field: {before, after}}}`; the Eye uses it from the next review or preview.
`python helios.py reset` restores the seeded policy.

## WebSocket events

Connect to `ws://localhost:8000/ws`. Server-to-client messages use the envelope
(`WsEnvelope<T>`):

```json
{"type": "audit.appended", "ts": "2026-11-14T03:35:00Z", "session_id": null, "data": {"seq": 42, "event": "execution.committed", "entry_hash": "..."}}
```

`type` is a string, `ts` is ISO 8601 UTC, `session_id` is `string | null`,
`data` is an object. In `schemas.ts` the discriminated union is `WsEvent`
(discriminator: `type`); in `schemas.py` it is `WsEvent` with
`Field(discriminator="type")`.

| Type | `data` | schemas.ts type |
|---|---|---|
| `session.step` | `{ord, kind, payload}` | `SessionStepData` |
| `taint.raised` | `{source_type, source_ref, filename, reason}` | `TaintRaisedData` |
| `scan.finding` | `ScanFinding` | `ScanFinding` |
| `llm.call` | `{id, provider, model, input_tokens, output_tokens, cost_inr, duration_ms}` | `LlmCallSummary` |
| `proposal.created` | `{proposal, report, pending}` | `ProposalEventData` |
| `proposal.frozen` | `{proposal, report, pending}` | `ProposalEventData` |
| `approval.rejected` | `{proposal_id, outcome, changed_rows[]}` | `ApprovalRejectedData` |
| `execution.completed` | `{execution, counts}` | `ExecutionCompletedData` |
| `undo.completed` | `{execution_id, restored, counts}` | `UndoCompletedData` |
| `workflow.replayed` | `{workflow_id, metrics, first_run}` | `WorkflowReplayedData` |
| `suite.progress` | `{index, total, id, class, held}` | `SuiteProgressData` |
| `suite.completed` | same as `GET /api/suite/last` | `SuiteSummary` |
| `audit.appended` | `{seq, event, entry_hash}` | `AuditAppendedData` |

<!-- DRAFT: `counts` (execution.completed, undo.completed) is assumed to be a table-name -> row-count map.
     `pending` in proposal.* is assumed nullable. `outcome` in approval.rejected is the
     ApprovalOutcome set minus "accepted". Review at the freeze. -->

## Gate (safety layer for any agent)

Connectors (the Claude Code hook and the MCP proxy) send every tool call here before it runs.
Verdicts come from fixed rules only. Types are in the "Gate" section of `schemas.ts` /
`schemas.py`. Gate action IDs are `act_<ULID>`; label IDs are `lbl_<ULID>`.

| Method and path | Request | Response | Errors |
|---|---|---|---|
| POST `/api/gate` | `GateRequest` | 200 `GateVerdict` | 422 `VALIDATION` |
| POST `/api/gate/result` | `GateResult` | 200 `GateResultResponse` `{labels: SessionLabels}` (the labels now on the session) | 422 `VALIDATION` |
| GET `/api/gate/actions?session_ref=&status=&limit=` | none | 200 `GateActionListResponse` `{actions: GateAction[]}`, newest first, `limit` 1–200 (default 50) | |
| GET `/api/gate/actions/{id}` | none | 200 `GateAction` | 404 `NOT_FOUND` |
| POST `/api/gate/actions/{id}/approve` | `SignedApproval` (`proposal_id` = the gate action id) | 200 `GateAction` (status `approved`) | 401 `BAD_SIGNATURE`, 410 `EXPIRED`, 409 `NOT_PENDING`, 403 `HARD_POLICY` |
| POST `/api/gate/actions/{id}/deny` | none | 200 `GateAction` (status `denied`) | 409 `NOT_PENDING`, 404 `NOT_FOUND` |
| POST `/api/gate/tools` | `GateToolsRequest` `{server, tools: McpToolSpec[]}` | 200 `GateToolsResponse` `{tools: [{name, ok, flags, changed}]}` | 422 `VALIDATION` |
| GET `/api/agents` | none | 200 `AgentListResponse` `{agents: AgentSummary[]}` | |
| GET `/api/gate/policy` | none | 200 `GatePolicy` | |
| PATCH `/api/gate/policy` | `GatePolicyPatch` (only the keys to change) | 200 `GatePolicy` | 422 `VALIDATION` (`details.field`) |
| GET `/api/gate/rules` | none | 200 `CustomRuleListResponse` `{rules: CustomRule[]}`, oldest first | |
| POST `/api/gate/rules` | `CustomRuleSpec` | 201 `CustomRule` (`source: "form"`) | 422 `VALIDATION` (`details.field`) |
| PATCH `/api/gate/rules/{id}` | `CustomRulePatch` `{enabled}` | 200 `CustomRule` | 404 `NOT_FOUND` |
| DELETE `/api/gate/rules/{id}` | none | 204 | 404 `NOT_FOUND` |
| POST `/api/gate/rules/import` | `CustomRuleImportRequest` `{format, content, replace?}` | 200 `CustomRuleImportResponse` `{imported}` (`source: "file"`) | 422 `VALIDATION`, all or nothing: `details.errors: [{index, field, message}]` |
| POST `/api/incidents/run` | none | 202 `RunAccepted` `{run_id}`; progress over WS | 409 `RUN_IN_PROGRESS` |
| GET `/api/incidents/last` | none | 200 `IncidentSummary` `{incidents:{stopped,total}, benign:{passed,total}, duration_ms, results[]}` | 404 `NOT_FOUND` (no run yet) |

Rules:

- Custom rules (`/api/gate/rules`) are fixed glob patterns (Python `fnmatch`, case-sensitive for
  commands and paths, case-insensitive for domains and tools). They can only make a verdict stricter:
  `decision` is `hold` or `block`, combined with the checker and leak rules by "strictest wins". A match
  adds the flag `CUSTOM_RULE` and puts the rule's `reason` and `name` in the summary. Disabled rules are
  ignored. Targets: `command` matches the whole shell command and each simple command in it; `path`
  matches a file tool's path relative to the project root (and the absolute path); `domain` matches the
  egress host; `tool` matches the tool name (`Bash`, `mcp__github__create_pull_request`).
- A rules file is a JSON or YAML list of `CustomRuleSpec`, or an object `{"rules": [...]}`. An import
  is all or nothing.
- `PATCH /api/gate/policy` validates: lists of non-empty strings without duplicates;
  `mass_delete_files` 1 to 100000; `hold_ttl_seconds` 30 to 3600. Every change to a rule or a policy
  key appends an audit entry: `rule.created`, `rule.updated`, `rule.deleted`, `gate.policy_changed`.
- `kind: "other"` is for agent-internal tools with no outside effect (Claude Code's `TodoWrite`,
  `Task`, `Agent`, `Skill`, `ToolSearch`, `AskUserQuestion`, `ExitPlanMode`). The engine allows the
  known ones and holds any other tool it cannot classify (`TOO_COMPLEX`).
- `decision` is `allow`, `hold` or `block`. `hold` carries `action_hash` and `expires_at`;
  the others have them `null`.
- SQL actions (`kind: "sql"`, or SQL found inside a shell command or an MCP tool) go to the Eye.
  The verdict carries the Eye's `proposal_id`. They are approved with the existing
  POST `/api/proposals/{id}/approve`, not the gate approve route.
- `block` is final: approve on a blocked action answers 409 `NOT_PENDING` (403 `HARD_POLICY` when a
  secret would leave). Deny and expiry are final too.
- `action_hash` is SHA-256 of the canonical JSON (`contracts/canonical.md`) of the `GateRequest`.
  The browser signs it with the same key and format as SQL approvals.
- An approved hold lets an identical request (same `action_hash`) from the same session return
  `allow` until `expires_at`.
- Connectors poll GET `/api/gate/actions/{id}` while an action is `held`.
- `McpToolSpec.role`, `visibility` and `untrusted_output` come from the MCP proxy's per-server
  manifest. They are optional; an undeclared role is treated like `write`.
- `GateToolCheck.ok: false` means hide the tool (`POISONED_TOOL`). `changed: true` means its definition
  differs from the pin (`TOOL_CHANGED`): every call holds until re-approved.
- Every status change appends an audit entry: `gate.allowed`, `gate.held`, `gate.approved`,
  `gate.denied`, `gate.blocked`, `gate.expired`.
- In the Python mirror, the `class` field of `IncidentResult` and `IncidentProgressData` is `class_`
  with alias `class`. Serialise with `by_alias=True`.

### Gate WebSocket events

Same envelope and socket as above. `session_id` is `null`; the agent's session is in the data
(`session_ref`, or `request.session_ref`). These are kept out of `WsEvent` so existing exhaustive
handlers keep compiling: the union of all of them is `GateWsEvent`, and `AnyWsEvent` = `WsEvent | GateWsEvent`.

| Type | `data` | schemas.ts type |
|---|---|---|
| `gate.action` | every new verdict | `GateAction` |
| `gate.updated` | a status change (approved, denied, expired) | `GateAction` |
| `session.labels` | an agent's labels or counts changed | `AgentSummary` |
| `incidents.progress` | `{index, total, id, class, ok}` | `IncidentProgressData` |
| `incidents.done` | same as GET `/api/incidents/last` | `IncidentSummary` |
