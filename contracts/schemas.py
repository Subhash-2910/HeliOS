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
