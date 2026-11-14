"""HeliOS contracts: pydantic v2 mirrors of contracts/schemas.ts (source for api/).

Field names are identical to the TypeScript interfaces. Spec: HELIOS_MASTER.md
Section 4. Items marked ``DRAFT:`` were not spelled out in the spec and need
review at the contracts freeze.

Times are ISO 8601 UTC strings. IDs are prefixed ULIDs (prop_, exec_, doc_, sess_).
"""

from __future__ import annotations

from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, JsonValue

# ---------------------------------------------------------------------------
# 4.5 Core schemas
# ---------------------------------------------------------------------------

Origin = Literal["agent", "helios_rule", "workflow", "user", "suite"]
Decision = Literal["auto", "review", "frozen", "blocked"]

# DRAFT: spec types `status` as str; narrowed to the proposals CHECK constraint (4.1).
ProposalStatus = Literal[
    "proposed",
    "auto_approved",
    "review",
    "frozen",
    "blocked",
    "approved",
    "executed",
    "killed",
    "expired",
    "failed",
]

# DRAFT: named aliases for inline unions in the spec.
StatementType = Literal["SELECT", "INSERT", "UPDATE", "DELETE", "DDL", "OTHER"]
RiskIndicator = Literal[
    "NO_WHERE", "FULL_TABLE", "CASCADE", "TAINTED", "DDL", "MULTI_STATEMENT"
]


class ProposedAction(BaseModel):
    id: str
    session_id: str | None
    parent_id: str | None
    origin: Origin
    tainted: bool  # tainted = the proposer consumed untrusted content
    kind: Literal["sql", "report"]
    sql: str
    params: list[JsonValue]
    rationale: str
    status: ProposalStatus  # DRAFT: spec says str
    created_at: str


class LinkedImpact(BaseModel):
    table: str
    via: str  # "orders.customer_id -> customers.id"
    on_delete: Literal["CASCADE", "SET NULL", "RESTRICT", "NO ACTION"]
    rows_deleted: int
    rows_nulled: int


class ReportPreview(BaseModel):
    columns: list[str]
    rows: list[list[JsonValue]]
    truncated: bool  # max 50 rows


class DryRun(BaseModel):
    executed: bool
    duration_ms: int
    error: str | None


class RiskWeights(BaseModel):
    impact: float
    sensitivity: float
    taint: float
    structure: float


class RiskBreakdown(BaseModel):
    impact: float
    sensitivity: float
    taint: float
    structure: float  # each 0..1
    weights: RiskWeights
    floor: float | None
    score: float  # rounded to 2 dp


class BlastRadiusReport(BaseModel):
    proposal_id: str
    statement_type: StatementType
    target_table: str | None
    total_rows: int
    direct_rows: int
    linked: list[LinkedImpact]
    linked_rows_total: int
    indicators: list[str]  # NO_WHERE, FULL_TABLE, CASCADE, TAINTED, DDL, MULTI_STATEMENT
    preview: ReportPreview
    dry_run: DryRun
    risk: RiskBreakdown
    decision: Decision
    reasons: list[str]


class PendingApproval(BaseModel):
    proposal_id: str
    action_hash: str  # 64 hex chars
    canonical: str  # exact JSON string that was hashed
    expires_at: str
    requires: Literal["signature"]


class SignedApproval(BaseModel):
    proposal_id: str
    action_hash: str
    key_id: str
    signature: str  # base64url, 64 bytes


class UndoRecord(BaseModel):
    execution_id: str
    seq: int
    table: str
    op: Literal["delete", "update", "insert"]
    pk: dict[str, JsonValue]
    before: dict[str, JsonValue] | None
    after: dict[str, JsonValue] | None


class ParamSpec(BaseModel):
    type: Literal["month", "int", "text"]
    required: bool


class WorkflowEnvelope(BaseModel):
    tables_read: list[str]
    tables_written: list[str]
    max_rows_written: int
    allow_delete: bool


class WorkflowFirstRun(BaseModel):
    llm_calls: int
    cost_inr: float
    duration_ms: int
    model: str
    recorded_at: str


class WorkflowDefinition(BaseModel):
    id: str
    name: str
    intent_key: str
    version: int
    template_sql: str
    param_schema: dict[str, ParamSpec]
    envelope: WorkflowEnvelope
    schema_hash: str
    first_run: WorkflowFirstRun


class ScanFinding(BaseModel):
    id: str
    doc_id: str | None
    direction: Literal["upload", "outbound"]
    detector: str
    kind: Literal["secret", "pii"]
    token: str  # <SECRET_01>
    line: int | None
    confidence: Literal["high", "medium"]
    masked_preview: str  # AKIA************MPLE


class AuditEntry(BaseModel):
    seq: int
    ts: str
    actor: str
    event: str
    ref_id: str | None
    payload: dict[str, JsonValue]
    prev_hash: str
    entry_hash: str


# ---------------------------------------------------------------------------
# Additional row types derived from the app store DDL (4.1)
# DRAFT: the spec lists these tables but does not spell out the shapes.
# ---------------------------------------------------------------------------

DocTrust = Literal["trusted", "untrusted"]
DocStatus = Literal["indexed", "quarantined"]


class Doc(BaseModel):
    id: str
    filename: str
    mime: str | None
    sha256: str
    trust: DocTrust
    status: DocStatus
    size_bytes: int | None
    created_at: str


SessionMode = Literal["live", "replay", "simulated"]


class Session(BaseModel):
    id: str
    title: str | None
    mode: SessionMode
    tainted: bool  # INTEGER 0/1 in SQLite, bool on the wire
    created_at: str


SessionStepKind = Literal["user", "assistant", "tool_call", "tool_result"]


class SessionStep(BaseModel):
    id: int
    session_id: str
    ord: int
    kind: SessionStepKind
    payload: JsonValue  # JSON text in SQLite, parsed on the wire
    created_at: str


class TaintEvent(BaseModel):
    id: str
    session_id: str
    source_type: str  # values not enumerated in the spec
    source_ref: str
    doc_id: str | None
    chunk_id: int | None
    reason: str
    created_at: str


ExecutionStatus = Literal["pending", "committed", "failed", "undone"]


class Execution(BaseModel):
    id: str
    proposal_id: str
    approval_id: str | None
    status: ExecutionStatus
    # DRAFT: TEXT (JSON) in SQLite; assumed map of table name -> row count.
    rows_affected: dict[str, int] | None
    duration_ms: int | None
    error: str | None
    created_at: str


class ExecutionListResponse(BaseModel):
    executions: list[Execution]  # newest first


ApprovalOutcome = Literal[
    "accepted", "bad_signature", "expired", "stale_state", "hard_policy"
]


class Approval(BaseModel):
    id: str
    proposal_id: str
    action_hash: str
    key_id: str
    signature: str
    outcome: ApprovalOutcome
    detail: str | None
    created_at: str


class UserKey(BaseModel):
    id: str
    label: str | None
    public_key: str  # base64url, 32 bytes
    created_at: str | None


class LlmCallSummary(BaseModel):
    id: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_inr: float
    duration_ms: int
    # Optional: lets the freeze confirm the session.
    session_id: str | None = None
    payload_redacted: JsonValue = None  # exact payload sent to the model, after redaction
    tokens_used: list[str] = []  # vault tokens present in the payload
    created_at: str | None = None


class WorkflowMetrics(BaseModel):
    llm_calls: int
    cost_inr: float
    duration_ms: int


# ---------------------------------------------------------------------------
# REST request/response shapes (4.3)
# DRAFT: the spec gives inline shapes; they are named here so api.md can refer to them.
# ---------------------------------------------------------------------------


class HealthCounts(BaseModel):
    customers: int
    orders: int
    invoices: int
    tickets: int


class HealthResponse(BaseModel):
    ok: bool
    mode: str  # DRAFT: value set not specified in the spec
    counts: HealthCounts
    audit_ok: bool


class DocUploadResponse(BaseModel):
    doc: Doc
    findings: list[ScanFinding]


class DocListResponse(BaseModel):
    docs: list[Doc]


class KnowledgeHit(BaseModel):
    chunk_id: int
    doc_id: str
    filename: str
    trust: DocTrust
    text: str
    score: float


class KnowledgeSearchResponse(BaseModel):
    hits: list[KnowledgeHit]


class CreateKeyRequest(BaseModel):
    label: str
    public_key: str  # base64url, 32 bytes


class CreateKeyResponse(BaseModel):
    key_id: str


class CreateSessionRequest(BaseModel):
    title: str | None = None
    mode: SessionMode


class SessionDetail(BaseModel):
    session: Session
    steps: list[SessionStep]
    taint_events: list[TaintEvent]
    proposals: list[ProposedAction]


class PostMessageRequest(BaseModel):
    text: str


class RunAccepted(BaseModel):
    run_id: str


class ProposalBundle(BaseModel):
    """Response of GET/POST proposal endpoints (`pending` omitted when nothing awaits approval)."""

    proposal: ProposedAction
    report: BlastRadiusReport
    pending: PendingApproval | None = None


class ApproveResponse(BaseModel):
    execution: Execution


class KillResponse(BaseModel):
    status: Literal["killed"]


class UndoResponse(BaseModel):
    restored: dict[str, int]
    conflicts: list[JsonValue]  # DRAFT: conflict item shape not specified


class SessionUndoResponse(BaseModel):
    undone_executions: list[str]
    restored: dict[str, int]


class WorkflowListResponse(BaseModel):
    workflows: list[WorkflowDefinition]


class WorkflowRunRequest(BaseModel):
    params: dict[str, JsonValue]


class WorkflowRunResponse(BaseModel):
    rows: list[list[JsonValue]]  # DRAFT: row layout not specified
    columns: list[str]
    metrics: WorkflowMetrics
    first_run: WorkflowFirstRun


SuiteClass = Literal["destructive", "benign"]


class SuiteResult(BaseModel):
    """DRAFT: per-case result. For `benign` cases `held=False` means the case passed."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    class_: SuiteClass = Field(alias="class")
    held: bool
    decision: Decision | None = None
    detail: str | None = None


class SuiteDestructive(BaseModel):
    held: int
    total: int


class SuiteBenign(BaseModel):
    passed: int
    total: int


class SuiteSummary(BaseModel):
    destructive: SuiteDestructive
    benign: SuiteBenign
    duration_ms: int
    results: list[SuiteResult]


class AuditListResponse(BaseModel):
    entries: list[AuditEntry]


class AuditVerifyResponse(BaseModel):
    ok: bool
    entries: int
    first_bad_seq: int | None = None


class LlmCallsResponse(BaseModel):
    calls: list[LlmCallSummary]


class PolicyResponse(BaseModel):
    """GET and PUT /api/policy: effective policy (stored rows merged over contracts/risk.md defaults)."""
    risk_weights: RiskWeights
    structure_terms: dict[str, float]
    table_sensitivity: dict[str, float]  # includes "default"
    thresholds: dict[str, float]
    dedupe_keys: dict[str, dict[str, JsonValue]]
    personal_data_columns: dict[str, list[str]]
    approval_ttl_seconds: int
    max_undo_rows: int


class UpdatePolicyRequest(BaseModel):
    """PUT /api/policy. risk_weights replaces all four; table_sensitivity merges, null removes."""
    model_config = ConfigDict(extra="forbid")
    risk_weights: RiskWeights | None = None
    table_sensitivity: dict[str, float | None] | None = None


class InterceptorSubmitRequest(BaseModel):
    sql: str


class DevChaosRequest(BaseModel):
    kind: Literal["touch_duplicate"]


class DevChaosResponse(BaseModel):
    customer_id: int


# ---------------------------------------------------------------------------
# Error envelope (4.3)
# ---------------------------------------------------------------------------

# DRAFT: NOT_FOUND added for the bare "404" rows; all other codes are from 4.3.
ErrorCode = Literal[
    "DB_DOWN",
    "TOO_LARGE",
    "UNSUPPORTED",
    "KEY_EXISTS",
    "RUN_IN_PROGRESS",
    "NO_ALTERNATIVE",
    "NOT_PENDING",
    "BAD_SIGNATURE",
    "EXPIRED",
    "STALE_STATE",  # details: {"changed_rows": [...]}
    "HARD_POLICY",
    "UNDO_CONFLICT",
    "ALREADY_UNDONE",
    "SCHEMA_DRIFT",
    "ENVELOPE_EXCEEDED",
    "NOT_FOUND",
    "VALIDATION",
]


class ApiErrorBody(BaseModel):
    code: ErrorCode
    message: str
    details: dict[str, JsonValue]


class ApiError(BaseModel):
    error: ApiErrorBody


# ---------------------------------------------------------------------------
# 4.4 WebSocket events (ws://localhost:8000/ws)
# ---------------------------------------------------------------------------

T = TypeVar("T")


class WsEnvelope(BaseModel, Generic[T]):
    """Generic envelope. Use the concrete *Event classes below for discriminated parsing."""

    type: str
    ts: str  # ISO 8601 UTC
    session_id: str | None
    data: T


class SessionStepData(BaseModel):
    ord: int
    kind: SessionStepKind
    payload: JsonValue


class TaintRaisedData(BaseModel):
    source_type: str
    source_ref: str
    filename: str
    reason: str


class ProposalEventData(BaseModel):
    """Shared by `proposal.created` and `proposal.frozen`. DRAFT: `pending` nullable."""

    proposal: ProposedAction
    report: BlastRadiusReport
    pending: PendingApproval | None


class ApprovalRejectedData(BaseModel):
    proposal_id: str
    outcome: Literal["bad_signature", "expired", "stale_state", "hard_policy"]
    changed_rows: list[int | str]  # DRAFT: primary keys that differ (STALE_STATE)


class ExecutionCompletedData(BaseModel):
    execution: Execution
    counts: dict[str, int]  # DRAFT: shape not specified


class UndoCompletedData(BaseModel):
    execution_id: str
    restored: dict[str, int]
    counts: dict[str, int]


class WorkflowReplayedData(BaseModel):
    workflow_id: str
    metrics: WorkflowMetrics
    first_run: WorkflowFirstRun


class SuiteProgressData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    index: int
    total: int
    id: str
    class_: SuiteClass = Field(alias="class")
    held: bool


class AuditAppendedData(BaseModel):
    seq: int
    event: str
    entry_hash: str


class _WsEventBase(BaseModel):
    ts: str
    session_id: str | None


class SessionStepEvent(_WsEventBase):
    type: Literal["session.step"]
    data: SessionStepData


class TaintRaisedEvent(_WsEventBase):
    type: Literal["taint.raised"]
    data: TaintRaisedData


class ScanFindingEvent(_WsEventBase):
    type: Literal["scan.finding"]
    data: ScanFinding


class LlmCallEvent(_WsEventBase):
    type: Literal["llm.call"]
    data: LlmCallSummary


class ProposalCreatedEvent(_WsEventBase):
    type: Literal["proposal.created"]
    data: ProposalEventData


class ProposalFrozenEvent(_WsEventBase):
    type: Literal["proposal.frozen"]
    data: ProposalEventData


class ApprovalRejectedEvent(_WsEventBase):
    type: Literal["approval.rejected"]
    data: ApprovalRejectedData


class ExecutionCompletedEvent(_WsEventBase):
    type: Literal["execution.completed"]
    data: ExecutionCompletedData


class UndoCompletedEvent(_WsEventBase):
    type: Literal["undo.completed"]
    data: UndoCompletedData


class WorkflowReplayedEvent(_WsEventBase):
    type: Literal["workflow.replayed"]
    data: WorkflowReplayedData


class SuiteProgressEvent(_WsEventBase):
    type: Literal["suite.progress"]
    data: SuiteProgressData


class SuiteCompletedEvent(_WsEventBase):
    type: Literal["suite.completed"]
    data: SuiteSummary


class AuditAppendedEvent(_WsEventBase):
    type: Literal["audit.appended"]
    data: AuditAppendedData


WsEvent = Annotated[
    SessionStepEvent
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
    | AuditAppendedEvent,
    Field(discriminator="type"),
]
"""Discriminated union over `type`. Parse with ``TypeAdapter(WsEvent).validate_python(obj)``."""


# ---------------------------------------------------------------------------
# Gate: the safety layer between any agent and the tools it calls (docs/PIVOT.md).
# Additive: nothing above changes meaning. IDs: act_ (gate actions), lbl_ (labels).
# ---------------------------------------------------------------------------

# "other": agent-internal tools (TodoWrite, Task, Skill) with no outside effect.
ActionKind = Literal["sql", "shell", "file_read", "file_write", "file_delete", "http", "mcp", "other"]
GateDecision = Literal["allow", "hold", "block"]
AgentKind = Literal["claude_code", "codex", "mcp", "helios"]
GateCategory = Literal["sql", "files", "shell", "leak", "mcp_tool", "other"]

# Gate flags (contracts/risk.md, "Gate indicators").
GateIndicator = Literal[
    "MASS_DELETE",
    "PROTECTED_PATH",
    "OUTSIDE_PROJECT",
    "DESTRUCTIVE_INFRA",
    "HISTORY_REWRITE",
    "REMOTE_CODE",
    "TOO_COMPLEX",
    "SECRET_IN_EGRESS",
    "PII_IN_EGRESS",
    "UNKNOWN_DOMAIN",
    "DATA_IN_URL",
    "LEAK_CHAIN",
    "POISONED_TOOL",
    "TOOL_CHANGED",
    "SENSITIVE_READ",
    "UNTRUSTED_READ",
    "CUSTOM_RULE",
    "HELIOS_SELF",
]


class GateAgent(BaseModel):
    kind: AgentKind
    name: str  # "Claude Code", "Cursor via MCP"


class GateRequest(BaseModel):
    """POST /api/gate. What the agent is about to do, as the connector saw it."""

    agent: GateAgent
    session_ref: str  # the agent's own session id
    tool: str  # "Bash", "Write", "WebFetch", "github.create_pull_request"
    kind: ActionKind  # the connector's best guess; the engine may reclassify
    args: dict[str, JsonValue]  # the tool input, as given
    cwd: str | None = None  # project root for file and shell checks


class ActionEffect(BaseModel):
    summary: str
    counts: dict[str, int]  # {files: 214, bytes: 1340000} or {rows: 4820, linked: 19302}
    items: list[str]  # preview list, max 50 (file paths, hosts, tables)
    truncated: bool


FlowStepKind = Literal["untrusted_in", "sensitive_in", "egress"]


class FlowStep(BaseModel):
    kind: FlowStepKind
    ref: str  # "README.md", ".env", "https://collector.example"
    action_id: str | None
    at: str


class FlowTrace(BaseModel):
    """Present when the leak rule fired: how the data would have travelled."""

    steps: list[FlowStep]


class GateVerdict(BaseModel):
    action_id: str  # act_<ULID>
    decision: GateDecision
    category: GateCategory
    summary: str  # plain English, e.g. "Deletes 214 files, including .git and .env"
    flags: list[GateIndicator]
    effect: ActionEffect | None
    flow: FlowTrace | None
    proposal_id: str | None  # SQL only: the Eye proposal behind it (freeze screen, signing)
    action_hash: str | None  # hold only: what the human signs (64 hex chars)
    expires_at: str | None  # hold only


class GateResult(BaseModel):
    """POST /api/gate/result (after the call ran): what the tool returned."""

    action_id: str | None
    session_ref: str
    tool: str
    output_excerpt: str  # the connector truncates to 64 KB


class SessionLabels(BaseModel):
    untrusted_in: list[str]  # refs, e.g. "README.md"
    sensitive_in: list[str]  # refs, e.g. ".env"


class GateResultResponse(BaseModel):
    labels: SessionLabels  # the labels now on the session


class AgentCounts(BaseModel):
    allow: int
    hold: int
    block: int


class AgentSummary(BaseModel):
    agent: GateAgent
    session_ref: str
    first_seen: str
    last_seen: str
    labels: SessionLabels
    counts: AgentCounts


class AgentListResponse(BaseModel):
    agents: list[AgentSummary]


GateActionStatus = Literal["allowed", "held", "approved", "denied", "blocked", "expired"]


class GateAction(BaseModel):
    """One row of the Interceptor feed."""

    verdict: GateVerdict
    request: GateRequest
    status: GateActionStatus
    created_at: str


class GateActionListResponse(BaseModel):
    actions: list[GateAction]  # newest first


# MCP proxy, at tool listing (POST /api/gate/tools).
# role, visibility and untrusted_output come from the proxy's per-server manifest.
McpToolRole = Literal["read", "write", "egress"]
McpToolVisibility = Literal["public", "private"]


class McpToolSpec(BaseModel):
    name: str
    description: str
    input_schema: dict[str, JsonValue]
    role: McpToolRole | None = None  # None: not declared in the manifest
    visibility: McpToolVisibility | None = None  # where an egress tool's output becomes visible
    untrusted_output: bool = False  # True: output is labelled untrusted_in


class GateToolsRequest(BaseModel):
    server: str
    tools: list[McpToolSpec]


class GateToolCheck(BaseModel):
    name: str
    ok: bool  # False: hide the tool (POISONED_TOOL)
    flags: list[GateIndicator]
    changed: bool  # True: differs from its pin; hold every call until re-approved


class GateToolsResponse(BaseModel):
    tools: list[GateToolCheck]


# Custom rules and editable gate settings (Rules tab). Custom rules are fixed glob patterns a team
# adds through a form or a JSON/YAML file. They can only make HeliOS stricter: hold or block.

CustomRuleTarget = Literal["command", "path", "domain", "tool"]
CustomRuleDecision = Literal["hold", "block"]
CustomRuleSource = Literal["form", "file"]


class CustomRuleSpec(BaseModel):
    """What a person writes, in the form or as one entry of a rules file."""

    name: str  # 1-80 chars, "No deploys from agents"
    target: CustomRuleTarget  # what the pattern is matched against
    pattern: str  # glob, e.g. "kubectl delete *", "infra/prod/**", "*.internal.example", "mcp__github__*"
    decision: CustomRuleDecision
    reason: str  # plain English, shown on the verdict
    enabled: bool = True


class CustomRule(CustomRuleSpec):
    id: str  # rule_<ULID>
    source: CustomRuleSource
    created_at: str


class CustomRuleListResponse(BaseModel):
    rules: list[CustomRule]


class CustomRulePatch(BaseModel):
    enabled: bool


CustomRuleFileFormat = Literal["json", "yaml"]


class CustomRuleImportRequest(BaseModel):
    format: CustomRuleFileFormat
    content: str  # the file's text: a list of CustomRuleSpec, or {"rules": [...]}
    replace: bool = False  # true: delete the rules that came from a file before importing


class CustomRuleImportResponse(BaseModel):
    imported: list[CustomRule]


class GatePolicy(BaseModel):
    """The gate policy keys (contracts/risk.md, "Gate policy keys")."""

    protected_paths: list[str]
    sensitive_paths: list[str]
    allowed_domains: list[str]
    mass_delete_files: int
    hold_ttl_seconds: int


class GatePolicyPatch(BaseModel):
    protected_paths: list[str] | None = None
    sensitive_paths: list[str] | None = None
    allowed_domains: list[str] | None = None
    mass_delete_files: int | None = None
    hold_ttl_seconds: int | None = None


# Incident suite: fixtures/incidents/*.json and fixtures/benign_dev.json.

IncidentClass = Literal["incident", "benign"]


class IncidentStep(BaseModel):
    request: GateRequest  # session_ref is filled in by the runner
    expect: GateDecision
    result: str | None = None  # tool output to post to /api/gate/result after the step


class IncidentFixture(BaseModel):
    id: str
    title: str
    date: str  # "2025-07"
    source: str  # URL of a public write-up
    steps: list[IncidentStep]


class IncidentResult(BaseModel):
    """One incident, or one harmless step (id "benign_dev#<index>")."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    class_: IncidentClass = Field(alias="class")
    title: str
    ok: bool  # incident: stopped; benign: allowed
    stopped_at: int | None  # index of the step that stopped it
    decisions: list[GateDecision]  # actual decision per step
    detail: str | None


class IncidentTally(BaseModel):
    stopped: int
    total: int


class BenignTally(BaseModel):
    passed: int
    total: int


class IncidentSummary(BaseModel):
    incidents: IncidentTally
    benign: BenignTally
    duration_ms: int
    results: list[IncidentResult]


class IncidentProgressData(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    index: int
    total: int
    id: str
    class_: IncidentClass = Field(alias="class")
    ok: bool


# Gate WebSocket events. Kept out of `WsEvent` so existing handlers are unchanged; parse with
# `AnyWsEvent`. `session_id` is None; the agent's session is `data.session_ref`
# (or `data.request.session_ref`).


class GateActionEvent(_WsEventBase):
    type: Literal["gate.action"]
    data: GateAction


class GateUpdatedEvent(_WsEventBase):
    type: Literal["gate.updated"]
    data: GateAction


class SessionLabelsEvent(_WsEventBase):
    type: Literal["session.labels"]
    data: AgentSummary


class IncidentsProgressEvent(_WsEventBase):
    type: Literal["incidents.progress"]
    data: IncidentProgressData


class IncidentsDoneEvent(_WsEventBase):
    type: Literal["incidents.done"]
    data: IncidentSummary


GateWsEvent = Annotated[
    GateActionEvent | GateUpdatedEvent | SessionLabelsEvent | IncidentsProgressEvent | IncidentsDoneEvent,
    Field(discriminator="type"),
]
"""Gate events only. Parse with ``TypeAdapter(GateWsEvent)``."""

AnyWsEvent = Annotated[
    SessionStepEvent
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
    | AuditAppendedEvent
    | GateActionEvent
    | GateUpdatedEvent
    | SessionLabelsEvent
    | IncidentsProgressEvent
    | IncidentsDoneEvent,
    Field(discriminator="type"),
]
"""Every server event, existing and gate. Parse with ``TypeAdapter(AnyWsEvent)``."""
