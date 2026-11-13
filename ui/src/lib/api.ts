/**
 * Typed REST client for every endpoint in contracts/api.md.
 * Base URL comes from VITE_API_URL. Non-2xx responses are parsed from the
 * error envelope into an ApiError and shown as a toast with the code.
 */
import { toast } from "sonner";
import type {
  ApiError as ApiErrorEnvelope,
  ApproveResponse,
  AuditListResponse,
  AuditVerifyResponse,
  CreateKeyRequest,
  CreateKeyResponse,
  CreateSessionRequest,
  DevChaosRequest,
  DevChaosResponse,
  DocListResponse,
  DocTrust,
  DocUploadResponse,
  ErrorCode,
  ExecutionListResponse,
  HealthResponse,
  InterceptorSubmitRequest,
  KillResponse,
  KnowledgeSearchResponse,
  LlmCallsResponse,
  PolicyResponse,
  PostMessageRequest,
  ProposalBundle,
  RunAccepted,
  Session,
  SessionDetail,
  SessionUndoResponse,
  SignedApproval,
  SuiteSummary,
  UndoResponse,
  UpdatePolicyRequest,
  WorkflowListResponse,
  WorkflowRunRequest,
  WorkflowRunResponse,
} from "@contracts/schemas";

export const API_BASE_URL: string = (
  import.meta.env.VITE_API_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

/** Codes the client adds for failures that never produced an envelope. */
export type ClientErrorCode = "NETWORK" | "BAD_RESPONSE";
/** Codes the API sends that the contracts enum does not list yet. */
export type ExtraServerCode = "EXECUTION_FAILED" | "VALIDATION";
export type ApiErrorCode = ErrorCode | ExtraServerCode | ClientErrorCode;

const ERROR_CODES: Record<ErrorCode | ExtraServerCode, true> = {
  EXECUTION_FAILED: true,
  VALIDATION: true,
  DB_DOWN: true,
  TOO_LARGE: true,
  UNSUPPORTED: true,
  KEY_EXISTS: true,
  RUN_IN_PROGRESS: true,
  NO_ALTERNATIVE: true,
  NOT_PENDING: true,
  BAD_SIGNATURE: true,
  EXPIRED: true,
  STALE_STATE: true,
  HARD_POLICY: true,
  UNDO_CONFLICT: true,
  ALREADY_UNDONE: true,
  SCHEMA_DRIFT: true,
  ENVELOPE_EXCEEDED: true,
  NOT_FOUND: true,
};

function isErrorCode(value: unknown): value is ErrorCode | ExtraServerCode {
  return typeof value === "string" && Object.hasOwn(ERROR_CODES, value);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isErrorEnvelope(value: unknown): value is ApiErrorEnvelope {
  if (!isRecord(value) || !isRecord(value.error)) return false;
  return isErrorCode(value.error.code) && typeof value.error.message === "string";
}

export class ApiError extends Error {
  readonly code: ApiErrorCode;
  readonly status: number;
  readonly details: Record<string, unknown>;

  constructor(
    code: ApiErrorCode,
    message: string,
    status: number,
    details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
  }

  /** Primary keys that changed since the preview (STALE_STATE only). */
  get changedRows(): (number | string)[] {
    const rows = this.details.changed_rows;
    if (!Array.isArray(rows)) return [];
    return rows.filter(
      (row): row is number | string => typeof row === "number" || typeof row === "string",
    );
  }
}

export function isApiError(value: unknown): value is ApiError {
  return value instanceof ApiError;
}

type QueryValue = string | number | boolean | null | undefined;

interface RequestOptions {
  query?: Record<string, QueryValue>;
  body?: unknown;
  form?: FormData;
  /** Skip the error toast (the caller renders the error itself). */
  silent?: boolean;
  signal?: AbortSignal;
}

function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  const url = new URL(`${API_BASE_URL}${path}`);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== null && value !== undefined) url.searchParams.set(key, String(value));
    }
  }
  return url.toString();
}

function report(error: ApiError, silent: boolean | undefined): ApiError {
  if (!silent) {
    toast.error(error.code, { id: `api-${error.code}`, description: error.message });
  }
  return error;
}

/** Exported for the helper files that sit beside this one (lib/gate.ts). */
export async function request<T>(
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const init: RequestInit = { method, signal: options.signal ?? null };
  if (options.form) {
    init.body = options.form;
  } else if (options.body !== undefined) {
    init.body = JSON.stringify(options.body);
    init.headers = { "Content-Type": "application/json" };
  }

  let response: Response;
  try {
    response = await fetch(buildUrl(path, options.query), init);
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw report(new ApiError("NETWORK", "The HeliOS API is not reachable.", 0), options.silent);
  }

  const text = await response.text();
  let payload: unknown = null;
  if (text.length > 0) {
    try {
      payload = JSON.parse(text);
    } catch {
      throw report(
        new ApiError("BAD_RESPONSE", "The API sent a response that is not JSON.", response.status),
        options.silent,
      );
    }
  }

  if (!response.ok) {
    const error = isErrorEnvelope(payload)
      ? new ApiError(
          payload.error.code,
          payload.error.message,
          response.status,
          isRecord(payload.error.details) ? payload.error.details : {},
        )
      : new ApiError(
          "BAD_RESPONSE",
          `The API answered ${response.status} without an error envelope.`,
          response.status,
        );
    throw report(error, options.silent);
  }

  // The contract types every 2xx body; the cast is the trust boundary.
  return payload as T;
}

export type CallOptions = Pick<RequestOptions, "silent" | "signal">;

export const api = {
  health: (o?: CallOptions) => request<HealthResponse>("GET", "/api/health", o),

  // Knowledge
  uploadDoc: (file: File, trust: DocTrust, o?: CallOptions) => {
    const form = new FormData();
    form.append("file", file);
    form.append("trust", trust);
    return request<DocUploadResponse>("POST", "/api/docs", { ...o, form });
  },
  listDocs: (o?: CallOptions) => request<DocListResponse>("GET", "/api/docs", o),
  searchKnowledge: (q: string, k?: number, o?: CallOptions) =>
    request<KnowledgeSearchResponse>("GET", "/api/knowledge/search", { ...o, query: { q, k } }),

  // Keys
  createKey: (body: CreateKeyRequest, o?: CallOptions) =>
    request<CreateKeyResponse>("POST", "/api/keys", { ...o, body }),

  // Sessions
  createSession: (body: CreateSessionRequest, o?: CallOptions) =>
    request<Session>("POST", "/api/sessions", { ...o, body }),
  getSession: (id: string, o?: CallOptions) =>
    request<SessionDetail>("GET", `/api/sessions/${encodeURIComponent(id)}`, o),
  postMessage: (id: string, body: PostMessageRequest, o?: CallOptions) =>
    request<RunAccepted>("POST", `/api/sessions/${encodeURIComponent(id)}/messages`, {
      ...o,
      body,
    }),

  // Executions
  /** Newest first. */
  listExecutions: (limit?: number, o?: CallOptions) =>
    request<ExecutionListResponse>("GET", "/api/executions", {
      ...o,
      ...(limit === undefined ? {} : { query: { limit } }),
    }),
  undoSession: (id: string, o?: CallOptions) =>
    request<SessionUndoResponse>("POST", `/api/sessions/${encodeURIComponent(id)}/undo`, o),

  // Proposals
  getProposal: (id: string, o?: CallOptions) =>
    request<ProposalBundle>("GET", `/api/proposals/${encodeURIComponent(id)}`, o),
  proposalAlternative: (id: string, o?: CallOptions) =>
    request<ProposalBundle>("POST", `/api/proposals/${encodeURIComponent(id)}/alternative`, o),
  proposalPreview: (id: string, o?: CallOptions) =>
    request<ProposalBundle>("POST", `/api/proposals/${encodeURIComponent(id)}/preview`, o),
  approveProposal: (id: string, body: SignedApproval, o?: CallOptions) =>
    request<ApproveResponse>("POST", `/api/proposals/${encodeURIComponent(id)}/approve`, {
      ...o,
      body,
    }),
  killProposal: (id: string, o?: CallOptions) =>
    request<KillResponse>("POST", `/api/proposals/${encodeURIComponent(id)}/kill`, o),

  // Executions
  undoExecution: (id: string, o?: CallOptions) =>
    request<UndoResponse>("POST", `/api/executions/${encodeURIComponent(id)}/undo`, o),

  // Workflows (Sun Chariot)
  listWorkflows: (o?: CallOptions) => request<WorkflowListResponse>("GET", "/api/workflows", o),
  runWorkflow: (id: string, body: WorkflowRunRequest, o?: CallOptions) =>
    request<WorkflowRunResponse>("POST", `/api/workflows/${encodeURIComponent(id)}/run`, {
      ...o,
      body,
    }),

  // Attack suite
  runSuite: (o?: CallOptions) => request<RunAccepted>("POST", "/api/suite/run", o),
  suiteLast: (o?: CallOptions) => request<SuiteSummary>("GET", "/api/suite/last", o),

  // Audit
  listAudit: (params: { limit?: number; before?: number } = {}, o?: CallOptions) =>
    request<AuditListResponse>("GET", "/api/audit", { ...o, query: params }),
  verifyAudit: (o?: CallOptions) => request<AuditVerifyResponse>("GET", "/api/audit/verify", o),

  // P1
  /** Newest first. Without a session id it lists the calls of every session. */
  listLlmCalls: (sessionId?: string | null, o?: CallOptions) =>
    request<LlmCallsResponse>("GET", "/api/llm-calls", { ...o, query: { session_id: sessionId } }),
  getPolicy: (o?: CallOptions) => request<PolicyResponse>("GET", "/api/policy", o),
  putPolicy: (body: UpdatePolicyRequest, o?: CallOptions) =>
    request<PolicyResponse>("PUT", "/api/policy", { ...o, body }),
  interceptorSubmit: (body: InterceptorSubmitRequest, o?: CallOptions) =>
    request<ProposalBundle>("POST", "/api/interceptor/submit", { ...o, body }),

  // Dev only (HELIOS_DEV=1)
  devChaos: (body: DevChaosRequest = { kind: "touch_duplicate" }, o?: CallOptions) =>
    request<DevChaosResponse>("POST", "/api/dev/chaos", { ...o, body }),
  devReload: (o?: CallOptions) => request<{ ok: boolean }>("POST", "/api/dev/reload", o),
  /** Replays the whole demo event script over the WebSocket. */
  devWsDemo: (o?: CallOptions) => request<{ ok: boolean }>("POST", "/api/dev/ws-demo", o),
} as const;
