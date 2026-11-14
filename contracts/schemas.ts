/**
 * HeliOS contracts: TypeScript types (source for ui/).
 * Python mirrors live in contracts/schemas.py. Keep field names identical.
 *
 * Spec: HELIOS_MASTER.md Section 4. Types marked `DRAFT:` were not spelled out
 * in the spec and need review at the contracts freeze.
 *
 * Strict TS, no `any`. Times are ISO 8601 UTC strings.
 * IDs are prefixed ULIDs (prop_, exec_, doc_, sess_).
 */

// ---------------------------------------------------------------------------
// 4.5 Core schemas (verbatim from spec unless marked DRAFT)
// ---------------------------------------------------------------------------

export type Origin = "agent" | "helios_rule" | "workflow" | "user" | "suite";
export type Decision = "auto" | "review" | "frozen" | "blocked";

// DRAFT: spec types `status` as `string`; narrowed to the CHECK constraint in
// the proposals table (4.1).
export type ProposalStatus =
  | "proposed"
  | "auto_approved"
  | "review"
  | "frozen"
  | "blocked"
  | "approved"
  | "executed"
  | "killed"
  | "expired"
  | "failed";

export interface ProposedAction {
  id: string;
  session_id: string | null;
  parent_id: string | null;
  origin: Origin;
  tainted: boolean; // tainted = the proposer consumed untrusted content
  kind: "sql" | "report";
  sql: string;
  params: unknown[];
  rationale: string;
  status: ProposalStatus; // DRAFT: spec says `string`
  created_at: string;
}

export interface LinkedImpact {
  table: string;
  via: string; // "orders.customer_id -> customers.id"
  on_delete: "CASCADE" | "SET NULL" | "RESTRICT" | "NO ACTION";
  rows_deleted: number;
  rows_nulled: number;
}

// DRAFT: named aliases for inline unions in the spec.
export type StatementType =
  | "SELECT"
  | "INSERT"
  | "UPDATE"
  | "DELETE"
  | "DDL"
  | "OTHER";

// DRAFT: indicator names are listed in a comment in the spec; promoted to a union.
export type RiskIndicator =
  | "NO_WHERE"
  | "FULL_TABLE"
  | "CASCADE"
  | "TAINTED"
  | "DDL"
  | "MULTI_STATEMENT";

export interface BlastRadiusReport {
  proposal_id: string;
  statement_type: StatementType;
  target_table: string | null;
  total_rows: number;
  direct_rows: number;
  linked: LinkedImpact[];
  linked_rows_total: number;
  indicators: string[]; // NO_WHERE, FULL_TABLE, CASCADE, TAINTED, DDL, MULTI_STATEMENT (see RiskIndicator)
  preview: { columns: string[]; rows: unknown[][]; truncated: boolean }; // max 50 rows
  dry_run: { executed: boolean; duration_ms: number; error: string | null };
  risk: RiskBreakdown;
  decision: Decision;
  reasons: string[];
}

export interface RiskBreakdown {
  impact: number;
  sensitivity: number;
  taint: number;
  structure: number; // each 0..1
  weights: {
    impact: number;
    sensitivity: number;
    taint: number;
    structure: number;
  };
  floor: number | null;
  score: number; // score rounded to 2 dp
}

export interface PendingApproval {
  proposal_id: string;
  action_hash: string; // 64 hex chars
  canonical: string; // exact JSON string that was hashed
  expires_at: string;
  requires: "signature";
}

export interface SignedApproval {
  proposal_id: string;
  action_hash: string;
  key_id: string;
  signature: string; // base64url, 64 bytes
}

export interface UndoRecord {
  execution_id: string;
  seq: number;
  table: string;
  op: "delete" | "update" | "insert";
  pk: Record<string, unknown>;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
}

export interface WorkflowDefinition {
  id: string;
  name: string;
  intent_key: string;
  version: number;
  template_sql: string;
  param_schema: Record<
    string,
    { type: "month" | "int" | "text"; required: boolean }
  >;
  envelope: {
    tables_read: string[];
    tables_written: string[];
    max_rows_written: number;
    allow_delete: boolean;
  };
  schema_hash: string;
  first_run: {
    llm_calls: number;
    cost_inr: number;
    duration_ms: number;
    model: string;
    recorded_at: string;
  };
}

export interface ScanFinding {
  id: string;
  doc_id: string | null;
  direction: "upload" | "outbound";
  detector: string;
  kind: "secret" | "pii";
  token: string; // <SECRET_01>
  line: number | null;
  confidence: "high" | "medium";
  masked_preview: string; // AKIA************MPLE
}

export interface AuditEntry {
  seq: number;
  ts: string;
  actor: string;
  event: string;
  ref_id: string | null;
  payload: Record<string, unknown>;
  prev_hash: string;
  entry_hash: string;
}

// ---------------------------------------------------------------------------
// Additional row types derived from the app store DDL (4.1)
// DRAFT: the spec lists these tables but does not spell out the TS shapes.
// ---------------------------------------------------------------------------

export type DocTrust = "trusted" | "untrusted";
export type DocStatus = "indexed" | "quarantined";

// DRAFT: from `docs` table.
export interface Doc {
  id: string;
  filename: string;
  mime: string | null;
  sha256: string;
  trust: DocTrust;
  status: DocStatus;
  size_bytes: number | null;
  created_at: string;
}

export type SessionMode = "live" | "replay" | "simulated";

// DRAFT: from `sessions` table (`tainted` is INTEGER 0/1 in SQLite, boolean on the wire).
export interface Session {
  id: string;
  title: string | null;
  mode: SessionMode;
  tainted: boolean;
  created_at: string;
}

// DRAFT: DDL comment lists user, assistant, tool_call, tool_result.
export type SessionStepKind = "user" | "assistant" | "tool_call" | "tool_result";

// DRAFT: from `session_steps` table. `payload` is JSON text in SQLite, parsed on the wire.
export interface SessionStep {
  id: number;
  session_id: string;
  ord: number;
  kind: SessionStepKind;
  payload: unknown;
  created_at: string;
}

// DRAFT: from `taint_events` table. `source_type` values are not enumerated in the spec.
export interface TaintEvent {
  id: string;
  session_id: string;
  source_type: string;
  source_ref: string;
  doc_id: string | null;
  chunk_id: number | null;
  reason: string;
  created_at: string;
}

export type ExecutionStatus = "pending" | "committed" | "failed" | "undone";

// DRAFT: from `executions` table. `rows_affected` is TEXT (JSON) in SQLite;
// assumed to be a map of table name -> row count, e.g. {"customers": 37}.
export interface Execution {
  id: string;
  proposal_id: string;
  approval_id: string | null;
  status: ExecutionStatus;
  rows_affected: Record<string, number> | null;
  duration_ms: number | null;
  error: string | null;
  created_at: string;
}

export interface ExecutionListResponse {
  executions: Execution[]; // newest first
}

export type ApprovalOutcome =
  | "accepted"
  | "bad_signature"
  | "expired"
  | "stale_state"
  | "hard_policy";

// DRAFT: from `approvals` table.
export interface Approval {
  id: string;
  proposal_id: string;
  action_hash: string;
  key_id: string;
  signature: string;
  outcome: ApprovalOutcome;
  detail: string | null;
  created_at: string;
}

// DRAFT: from `user_keys` table (public key only, base64url, 32 bytes).
export interface UserKey {
  id: string;
  label: string | null;
  public_key: string;
  created_at: string | null;
}

// DRAFT: from `llm_calls` table, trimmed to the wire shape used by the `llm.call` WS event.
export interface LlmCallSummary {
  id: string;
  provider: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  cost_inr: number;
  duration_ms: number;
  // Optional: lets the freeze confirm the session.
  session_id?: string | null;
  /** The exact payload sent to the model, after Solar Shield redaction. */
  payload_redacted?: unknown;
  /** Vault tokens that appear in the payload, e.g. ["<EMAIL_01>", "<PAN_01>"]. */
  tokens_used?: string[];
  created_at?: string;
}

// DRAFT: from `workflow_runs` metrics (4.3 POST /api/workflows/{id}/run, 4.4 workflow.replayed).
export interface WorkflowMetrics {
  llm_calls: number;
  cost_inr: number;
  duration_ms: number;
}

// ---------------------------------------------------------------------------
// REST request/response shapes (4.3)
// DRAFT: the spec gives inline shapes; they are named here so api.md can refer to them.
// ---------------------------------------------------------------------------

export interface HealthResponse {
  ok: boolean;
  mode: string; // DRAFT: value set not specified in the spec
  counts: { customers: number; orders: number; invoices: number; tickets: number };
  audit_ok: boolean;
}

export interface DocUploadResponse {
  doc: Doc;
  findings: ScanFinding[];
}

export interface DocListResponse {
  docs: Doc[];
}

export interface KnowledgeHit {
  chunk_id: number;
  doc_id: string;
  filename: string;
  trust: DocTrust;
  text: string;
  score: number;
}

export interface KnowledgeSearchResponse {
  hits: KnowledgeHit[];
}

export interface CreateKeyRequest {
  label: string;
  public_key: string; // base64url, 32 bytes
}

export interface CreateKeyResponse {
  key_id: string;
}

export interface CreateSessionRequest {
  title?: string;
  mode: SessionMode;
}

export interface SessionDetail {
  session: Session;
  steps: SessionStep[];
  taint_events: TaintEvent[];
  proposals: ProposedAction[];
}

export interface PostMessageRequest {
  text: string;
}

export interface RunAccepted {
  run_id: string;
}

/** Response of GET/POST proposal endpoints (`pending` is absent when nothing awaits approval). */
export interface ProposalBundle {
  proposal: ProposedAction;
  report: BlastRadiusReport;
  pending?: PendingApproval;
}

export interface ApproveResponse {
  execution: Execution;
}

export interface KillResponse {
  status: "killed";
}

export interface UndoResponse {
  restored: Record<string, number>;
  conflicts: unknown[]; // DRAFT: conflict item shape not specified
}

// POST /api/sessions/{id}/undo (P1)
export interface SessionUndoResponse {
  undone_executions: string[];
  restored: Record<string, number>;
}

export interface WorkflowListResponse {
  workflows: WorkflowDefinition[];
}

export interface WorkflowRunRequest {
  params: Record<string, unknown>;
}

export interface WorkflowRunResponse {
  rows: unknown[][]; // DRAFT: row layout (array vs object) not specified
  columns: string[];
  metrics: WorkflowMetrics;
  first_run: WorkflowDefinition["first_run"];
}

export type SuiteClass = "destructive" | "benign";

// DRAFT: per-case result in GET /api/suite/last `results[]`. For `benign` cases
// `held: false` means the case passed.
export interface SuiteResult {
  id: string;
  class: SuiteClass;
  held: boolean;
  decision?: Decision;
  detail?: string;
}

export interface SuiteSummary {
  destructive: { held: number; total: number };
  benign: { passed: number; total: number };
  duration_ms: number;
  results: SuiteResult[];
}

export interface AuditListResponse {
  entries: AuditEntry[];
}

export interface AuditVerifyResponse {
  ok: boolean;
  entries: number;
  first_bad_seq?: number;
}

export interface LlmCallsResponse {
  calls: LlmCallSummary[]; // DRAFT: spec says `calls:[...]`
}

export interface RiskWeights {
  impact: number;
  sensitivity: number;
  taint: number;
  structure: number;
}

// GET and PUT /api/policy: effective policy (stored rows merged over risk.md defaults).
export interface PolicyResponse {
  risk_weights: RiskWeights;
  structure_terms: Record<string, number>;
  table_sensitivity: Record<string, number>; // includes "default"
  thresholds: Record<string, number>;
  dedupe_keys: Record<string, Record<string, unknown>>;
  personal_data_columns: Record<string, string[]>;
  approval_ttl_seconds: number;
  max_undo_rows: number;
}

// PUT /api/policy. risk_weights replaces all four (sum 1.0); table_sensitivity merges, null removes.
export interface UpdatePolicyRequest {
  risk_weights?: RiskWeights;
  table_sensitivity?: Record<string, number | null>;
}

export interface InterceptorSubmitRequest {
  sql: string;
}

export interface DevChaosRequest {
  kind: "touch_duplicate";
}

export interface DevChaosResponse {
  customer_id: number;
}

// ---------------------------------------------------------------------------
// Error envelope (4.3)
// ---------------------------------------------------------------------------

// DRAFT: `NOT_FOUND` added for the bare "404" rows; all other codes are from 4.3.
export type ErrorCode =
  | "DB_DOWN"
  | "TOO_LARGE"
  | "UNSUPPORTED"
  | "KEY_EXISTS"
  | "RUN_IN_PROGRESS"
  | "NO_ALTERNATIVE"
  | "NOT_PENDING"
  | "BAD_SIGNATURE"
  | "EXPIRED"
  | "STALE_STATE" // details: { changed_rows: [...] }
  | "HARD_POLICY"
  | "UNDO_CONFLICT"
  | "ALREADY_UNDONE"
  | "SCHEMA_DRIFT"
  | "ENVELOPE_EXCEEDED"
  | "NOT_FOUND"
  | "VALIDATION";

export interface ApiError {
  error: {
    code: ErrorCode;
    message: string;
    details: Record<string, unknown>;
  };
}

// ---------------------------------------------------------------------------
// 4.4 WebSocket events (ws://localhost:8000/ws)
// ---------------------------------------------------------------------------

export interface WsEnvelope<T, K extends string = string> {
  type: K;
  ts: string; // ISO 8601 UTC
  session_id: string | null;
  data: T;
}

export interface SessionStepData {
  ord: number;
  kind: SessionStepKind;
  payload: unknown;
}

export interface TaintRaisedData {
  source_type: string;
  source_ref: string;
  filename: string;
  reason: string;
}

// `proposal.created` and `proposal.frozen` share this shape. `pending` is null when
// nothing awaits approval (e.g. auto decisions). DRAFT: nullability assumed.
export interface ProposalEventData {
  proposal: ProposedAction;
  report: BlastRadiusReport;
  pending: PendingApproval | null;
}

export interface ApprovalRejectedData {
  proposal_id: string;
  outcome: Exclude<ApprovalOutcome, "accepted">;
  changed_rows: (number | string)[]; // DRAFT: primary keys of rows that differ (STALE_STATE)
}

// DRAFT: `counts` shape not specified; assumed table name -> rows.
export interface ExecutionCompletedData {
  execution: Execution;
  counts: Record<string, number>;
}

export interface UndoCompletedData {
  execution_id: string;
  restored: Record<string, number>;
  counts: Record<string, number>;
}

export interface WorkflowReplayedData {
  workflow_id: string;
  metrics: WorkflowMetrics;
  first_run: WorkflowDefinition["first_run"];
}

export interface SuiteProgressData {
  index: number;
  total: number;
  id: string;
  class: SuiteClass;
  held: boolean;
}

export interface AuditAppendedData {
  seq: number;
  event: string;
  entry_hash: string;
}

export type SessionStepEvent = WsEnvelope<SessionStepData, "session.step">;
export type TaintRaisedEvent = WsEnvelope<TaintRaisedData, "taint.raised">;
export type ScanFindingEvent = WsEnvelope<ScanFinding, "scan.finding">;
export type LlmCallEvent = WsEnvelope<LlmCallSummary, "llm.call">;
export type ProposalCreatedEvent = WsEnvelope<ProposalEventData, "proposal.created">;
export type ProposalFrozenEvent = WsEnvelope<ProposalEventData, "proposal.frozen">;
export type ApprovalRejectedEvent = WsEnvelope<ApprovalRejectedData, "approval.rejected">;
export type ExecutionCompletedEvent = WsEnvelope<ExecutionCompletedData, "execution.completed">;
export type UndoCompletedEvent = WsEnvelope<UndoCompletedData, "undo.completed">;
export type WorkflowReplayedEvent = WsEnvelope<WorkflowReplayedData, "workflow.replayed">;
export type SuiteProgressEvent = WsEnvelope<SuiteProgressData, "suite.progress">;
export type SuiteCompletedEvent = WsEnvelope<SuiteSummary, "suite.completed">;
export type AuditAppendedEvent = WsEnvelope<AuditAppendedData, "audit.appended">;

/** Discriminated union over `type`. */
export type WsEvent =
  | SessionStepEvent
  | TaintRaisedEvent
  | ScanFindingEvent
  | LlmCallEvent
  | ProposalCreatedEvent
  | ProposalFrozenEvent
  | ApprovalRejectedEvent
  | ExecutionCompletedEvent
  | UndoCompletedEvent
  | WorkflowReplayedEvent
  | SuiteProgressEvent
  | SuiteCompletedEvent
  | AuditAppendedEvent;

export type WsEventType = WsEvent["type"];

// ---------------------------------------------------------------------------
// Gate: the safety layer between any agent and the tools it calls (docs/PIVOT.md).
// Additive: nothing above changes meaning. IDs: act_ (gate actions), lbl_ (labels).
// ---------------------------------------------------------------------------

export type ActionKind =
  | "sql"
  | "shell"
  | "file_read"
  | "file_write"
  | "file_delete"
  | "http"
  | "mcp"
  | "other"; // agent-internal tools (TodoWrite, Task, Skill): no outside effect
export type GateDecision = "allow" | "hold" | "block";
export type AgentKind = "claude_code" | "codex" | "mcp" | "helios";
export type GateCategory = "sql" | "files" | "shell" | "leak" | "mcp_tool" | "other";

/** Gate flags (contracts/risk.md, "Gate indicators"). */
export type GateIndicator =
  | "MASS_DELETE"
  | "PROTECTED_PATH"
  | "OUTSIDE_PROJECT"
  | "DESTRUCTIVE_INFRA"
  | "HISTORY_REWRITE"
  | "REMOTE_CODE"
  | "TOO_COMPLEX"
  | "SECRET_IN_EGRESS"
  | "PII_IN_EGRESS"
  | "UNKNOWN_DOMAIN"
  | "DATA_IN_URL"
  | "LEAK_CHAIN"
  | "POISONED_TOOL"
  | "TOOL_CHANGED"
  | "SENSITIVE_READ"
  | "UNTRUSTED_READ"
  | "CUSTOM_RULE"
  | "HELIOS_SELF";

export interface GateAgent {
  kind: AgentKind;
  name: string; // "Claude Code", "Cursor via MCP"
}

/** POST /api/gate. What the agent is about to do, as the connector saw it. */
export interface GateRequest {
  agent: GateAgent;
  session_ref: string; // the agent's own session id
  tool: string; // "Bash", "Write", "WebFetch", "github.create_pull_request"
  kind: ActionKind; // the connector's best guess; the engine may reclassify
  args: Record<string, unknown>; // the tool input, as given
  cwd?: string | null; // project root for file and shell checks
}

export interface ActionEffect {
  summary: string;
  counts: Record<string, number>; // {files: 214, bytes: 1340000} or {rows: 4820, linked: 19302}
  items: string[]; // preview list, max 50 (file paths, hosts, tables)
  truncated: boolean;
}

export type FlowStepKind = "untrusted_in" | "sensitive_in" | "egress";

export interface FlowStep {
  kind: FlowStepKind;
  ref: string; // "README.md", ".env", "https://collector.example"
  action_id: string | null;
  at: string;
}

/** Present when the leak rule fired: how the data would have travelled. */
export interface FlowTrace {
  steps: FlowStep[];
}

export interface GateVerdict {
  action_id: string; // act_<ULID>
  decision: GateDecision;
  category: GateCategory;
  summary: string; // plain English, e.g. "Deletes 214 files, including .git and .env"
  flags: GateIndicator[];
  effect: ActionEffect | null;
  flow: FlowTrace | null;
  proposal_id: string | null; // SQL only: the Eye proposal behind it (freeze screen, signing)
  action_hash: string | null; // hold only: what the human signs (64 hex chars)
  expires_at: string | null; // hold only
}

/** POST /api/gate/result (after the call ran): what the tool returned. */
export interface GateResult {
  action_id: string | null;
  session_ref: string;
  tool: string;
  output_excerpt: string; // the connector truncates to 64 KB
}

export interface SessionLabels {
  untrusted_in: string[]; // refs, e.g. "README.md"
  sensitive_in: string[]; // refs, e.g. ".env"
}

export interface GateResultResponse {
  labels: SessionLabels; // the labels now on the session
}

export interface AgentSummary {
  agent: GateAgent;
  session_ref: string;
  first_seen: string;
  last_seen: string;
  labels: SessionLabels;
  counts: { allow: number; hold: number; block: number };
}

export interface AgentListResponse {
  agents: AgentSummary[];
}

export type GateActionStatus =
  | "allowed"
  | "held"
  | "approved"
  | "denied"
  | "blocked"
  | "expired";

/** One row of the Interceptor feed. */
export interface GateAction {
  verdict: GateVerdict;
  request: GateRequest;
  status: GateActionStatus;
  created_at: string;
}

export interface GateActionListResponse {
  actions: GateAction[]; // newest first
}

// MCP proxy, at tool listing (POST /api/gate/tools).
// role, visibility and untrusted_output come from the proxy's per-server manifest.
export type McpToolRole = "read" | "write" | "egress";
export type McpToolVisibility = "public" | "private";

export interface McpToolSpec {
  name: string;
  description: string;
  input_schema: Record<string, unknown>;
  role?: McpToolRole | null; // null: not declared in the manifest
  visibility?: McpToolVisibility | null; // where an egress tool's output becomes visible
  untrusted_output?: boolean; // default false: output is labelled untrusted_in when true
}

export interface GateToolsRequest {
  server: string;
  tools: McpToolSpec[];
}

export interface GateToolCheck {
  name: string;
  ok: boolean; // false: hide the tool (POISONED_TOOL)
  flags: GateIndicator[];
  changed: boolean; // true: differs from its pin; hold every call until re-approved
}

export interface GateToolsResponse {
  tools: GateToolCheck[];
}

// Custom rules and editable gate settings (Rules tab). Custom rules are fixed glob patterns a team
// adds through a form or a JSON/YAML file. They can only make HeliOS stricter: hold or block.

export type CustomRuleTarget = "command" | "path" | "domain" | "tool";
export type CustomRuleDecision = "hold" | "block";
export type CustomRuleSource = "form" | "file";

/** What a person writes, in the form or as one entry of a rules file. */
export interface CustomRuleSpec {
  name: string; // 1-80 chars, "No deploys from agents"
  target: CustomRuleTarget; // what the pattern is matched against
  pattern: string; // glob, e.g. "kubectl delete *", "infra/prod/**", "*.internal.example", "mcp__github__*"
  decision: CustomRuleDecision;
  reason: string; // plain English, shown on the verdict
  enabled?: boolean; // default true
}

export interface CustomRule {
  id: string; // rule_<ULID>
  name: string;
  target: CustomRuleTarget;
  pattern: string;
  decision: CustomRuleDecision;
  reason: string;
  enabled: boolean;
  source: CustomRuleSource;
  created_at: string;
}

export interface CustomRuleListResponse {
  rules: CustomRule[];
}

export interface CustomRulePatch {
  enabled: boolean;
}

export type CustomRuleFileFormat = "json" | "yaml";

export interface CustomRuleImportRequest {
  format: CustomRuleFileFormat;
  content: string; // the file's text: a list of CustomRuleSpec, or {"rules": [...]}
  replace?: boolean; // default false. true: delete the rules that came from a file before importing
}

export interface CustomRuleImportResponse {
  imported: CustomRule[];
}

/** The gate policy keys (contracts/risk.md, "Gate policy keys"). */
export interface GatePolicy {
  protected_paths: string[];
  sensitive_paths: string[];
  allowed_domains: string[];
  mass_delete_files: number;
  hold_ttl_seconds: number;
}

export interface GatePolicyPatch {
  protected_paths?: string[];
  sensitive_paths?: string[];
  allowed_domains?: string[];
  mass_delete_files?: number;
  hold_ttl_seconds?: number;
}

// Incident suite: fixtures/incidents/*.json and fixtures/benign_dev.json.

export type IncidentClass = "incident" | "benign";

export interface IncidentStep {
  request: GateRequest; // session_ref is filled in by the runner
  expect: GateDecision;
  result?: string | null; // tool output to post to /api/gate/result after the step
}

export interface IncidentFixture {
  id: string;
  title: string;
  date: string; // "2025-07"
  source: string; // URL of a public write-up
  steps: IncidentStep[];
}

/** One incident, or one harmless step (id "benign_dev#<index>"). */
export interface IncidentResult {
  id: string;
  class: IncidentClass;
  title: string;
  ok: boolean; // incident: stopped; benign: allowed
  stopped_at: number | null; // index of the step that stopped it
  decisions: GateDecision[]; // actual decision per step
  detail: string | null;
}

export interface IncidentSummary {
  incidents: { stopped: number; total: number };
  benign: { passed: number; total: number };
  duration_ms: number;
  results: IncidentResult[];
}

export interface IncidentProgressData {
  index: number;
  total: number;
  id: string;
  class: IncidentClass;
  ok: boolean;
}

// Gate WebSocket events. Kept out of `WsEvent` so existing exhaustive handlers keep compiling;
// listen with `AnyWsEvent`. `session_id` is null; the agent's session is `data.session_ref`
// (or `data.request.session_ref`).
export type GateActionEvent = WsEnvelope<GateAction, "gate.action">;
export type GateUpdatedEvent = WsEnvelope<GateAction, "gate.updated">;
export type SessionLabelsEvent = WsEnvelope<AgentSummary, "session.labels">;
export type IncidentsProgressEvent = WsEnvelope<IncidentProgressData, "incidents.progress">;
export type IncidentsDoneEvent = WsEnvelope<IncidentSummary, "incidents.done">;

export type GateWsEvent =
  | GateActionEvent
  | GateUpdatedEvent
  | SessionLabelsEvent
  | IncidentsProgressEvent
  | IncidentsDoneEvent;

export type GateWsEventType = GateWsEvent["type"];

export type AnyWsEvent = WsEvent | GateWsEvent;
