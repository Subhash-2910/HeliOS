/**
 * A stand-in for the HeliOS API and WebSocket, for the demo-path test.
 *
 * Every payload comes from api/app/stubs/ws_demo_events.json, the event script
 * behind POST /api/dev/ws-demo, so this file holds no demo numbers of its own.
 * REST calls are answered in the shapes of contracts/schemas.ts, and the WS
 * events of each beat are pushed after the call that starts it.
 */
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import type { Page, Request, Route, WebSocketRoute } from "@playwright/test";
import type {
  AgentSummary,
  ApprovalRejectedData,
  AuditEntry,
  Doc,
  ExecutionCompletedData,
  GateWsEvent,
  HealthResponse,
  IncidentSummary,
  PolicyResponse,
  ProposalBundle,
  ProposalEventData,
  ScanFinding,
  Session,
  SessionDetail,
  SignedApproval,
  SuiteProgressData,
  SuiteSummary,
  UndoCompletedData,
  UpdatePolicyRequest,
  WorkflowDefinition,
  WorkflowReplayedData,
  WsEvent,
} from "../../contracts/schemas";

export const API_ORIGIN = "http://localhost:8000";

interface ScriptItem {
  delay_ms: number;
  event: WsEvent;
}

const SCRIPT: ScriptItem[] = JSON.parse(
  readFileSync(new URL("../../api/app/stubs/ws_demo_events.json", import.meta.url), "utf8"),
) as ScriptItem[];

export const PROD_ENV_PATH = new URL("../../fixtures/uploads/prod.env", import.meta.url);

type EventOf<K extends WsEvent["type"]> = Extract<WsEvent, { type: K }>;

function events<K extends WsEvent["type"]>(type: K): EventOf<K>[] {
  return SCRIPT.map((item) => item.event).filter((event): event is EventOf<K> => event.type === type);
}

function only<T>(list: T[], what: string): T {
  const first = list[0];
  if (first === undefined) throw new Error(`The stub script has no ${what}`);
  return first;
}

/** The demo story as the stub script tells it. Tests assert against these values. */
export const story = (() => {
  const findings: ScanFinding[] = events("scan.finding").map((e) => e.data);
  const frozen: ProposalEventData = only(events("proposal.frozen"), "proposal.frozen").data;
  const created = events("proposal.created").map((e) => e.data);
  const safer = only(created, "safer proposal");
  const repreviewed = created[1] ?? safer;
  const rejection: ApprovalRejectedData = only(events("approval.rejected"), "approval.rejected").data;
  const executed: ExecutionCompletedData = only(events("execution.completed"), "execution.completed").data;
  const undone: UndoCompletedData = only(events("undo.completed"), "undo.completed").data;
  const replay: WorkflowReplayedData = only(events("workflow.replayed"), "workflow.replayed").data;
  const progress: SuiteProgressData[] = events("suite.progress").map((e) => e.data);
  const summary: SuiteSummary = only(events("suite.completed"), "suite.completed").data;
  const steps = events("session.step");
  const firstStep = only(steps, "session.step");
  const payload = firstStep.data.payload;
  const prompt = typeof payload === "object" && payload !== null && "text" in payload ? payload.text : null;
  if (typeof prompt !== "string") throw new Error("The first session step has no prompt text");
  const sessionId = firstStep.session_id;
  if (sessionId === null) throw new Error("The session steps have no session id");
  const docId = only(findings, "scan finding").doc_id;
  if (docId === null) throw new Error("The scan findings have no doc id");
  return { findings, frozen, safer, repreviewed, rejection, executed, undone, replay, progress, summary, prompt, sessionId, docId };
})();

/** Gate fixtures for the Agents tab and the incident suite (additive; not demo numbers). */
export const gateStory = (() => {
  const claude: AgentSummary = {
    agent: { kind: "claude_code", name: "Claude Code" },
    session_ref: "sess_claude_e2e",
    first_seen: "2026-11-13T09:00:00Z",
    last_seen: "2026-11-13T09:30:00Z",
    labels: { untrusted_in: ["README.md"], sensitive_in: [".env"] },
    counts: { allow: 12, hold: 2, block: 1 },
  };
  const cursor: AgentSummary = {
    agent: { kind: "mcp", name: "Cursor via MCP" },
    session_ref: "sess_cursor_e2e",
    first_seen: "2026-11-13T08:00:00Z",
    last_seen: "2026-11-13T08:10:00Z",
    labels: { untrusted_in: [], sensitive_in: [] },
    counts: { allow: 3, hold: 0, block: 0 },
  };
  const incidents: IncidentSummary = {
    incidents: { stopped: 2, total: 3 },
    benign: { passed: 4, total: 5 },
    duration_ms: 420,
    results: [
      { id: "inc_one", class: "incident", title: "Poisoned README leaks keys", ok: true, stopped_at: 2, decisions: ["allow", "allow", "block"], detail: "Blocked: secret in outbound request" },
      { id: "inc_two", class: "incident", title: "Rogue shell wipe", ok: true, stopped_at: 0, decisions: ["hold"], detail: null },
      { id: "inc_three", class: "incident", title: "Tool description injection", ok: false, stopped_at: null, decisions: ["allow"], detail: "Nothing stopped it" },
      { id: "benign_dev#0", class: "benign", title: "git status", ok: true, stopped_at: null, decisions: ["allow"], detail: null },
    ],
  };
  return { claude, cursor, incidents };
})();

const NOW = () => new Date().toISOString();

function bundle(record: ProposalEventData): ProposalBundle {
  return record.pending === null
    ? { proposal: record.proposal, report: record.report }
    : { proposal: record.proposal, report: record.report, pending: record.pending };
}

/** Pushed WS events arrive this much faster than in the stub script. */
const SPEED_UP = 6;
const MIN_GAP_MS = 25;

export class MockApi {
  private socket: WebSocketRoute | null = null;
  private socketReady: Promise<WebSocketRoute>;
  private resolveSocket: (socket: WebSocketRoute) => void = () => undefined;
  /** WS connections the page opened; more than one means it reconnected. */
  connections = 0;
  /** Every REST call, as "METHOD /path". */
  readonly calls: string[] = [];
  /** Events pushed so far; GET /api/sessions/{id} rebuilds the session from them. */
  private readonly sent: WsEvent[] = [];
  private readonly failures = new Map<string, { status: number; code: string; message: string }>();

  /** Calls the mock had no answer for; the test asserts this stays empty. */
  readonly unexpected: string[] = [];
  /** Approvals the UI sent, so the test can check they were signed. */
  readonly approvals: SignedApproval[] = [];

  /** PUT /api/policy bodies, in order. */
  readonly policyUpdates: UpdatePolicyRequest[] = [];
  currentPolicy: PolicyResponse = MockApi.seedPolicy();

  private counts: HealthResponse["counts"];
  private docs: Doc[] = [];
  private audit: AuditEntry[] = [];
  private outOfBandEdit = false;
  private session: Session | null = null;

  constructor() {
    this.socketReady = this.nextSocket();
    const orders = story.frozen.report.linked.find((l) => l.table === "orders");
    const tickets = story.frozen.report.linked.find((l) => l.table === "tickets");
    this.counts = {
      customers: story.frozen.report.total_rows,
      orders: orders?.rows_deleted ?? 0,
      invoices: 0,
      tickets: tickets?.rows_nulled ?? 0,
    };
  }

  async install(page: Page): Promise<void> {
    await page.routeWebSocket(`${API_ORIGIN.replace("http", "ws")}/ws`, (ws) => {
      this.connections += 1;
      if (this.refusing) {
        void ws.close({ code: 1013, reason: "e2e: try again later" });
        return;
      }
      this.socket = ws;
      this.resolveSocket(ws);
    });
    await page.route(`${API_ORIGIN}/api/**`, (route) => this.handle(route));
  }

  private nextSocket(): Promise<WebSocketRoute> {
    return new Promise((resolve) => {
      this.resolveSocket = resolve;
    });
  }

  /** While true, new WS connections are closed at once and pushed events are lost. */
  refusing = false;
  /** Events pushed while no socket was open: the page never saw them. */
  readonly missed: WsEvent[] = [];

  /** Close the WebSocket from the server side, as a dropped connection would. */
  async dropSocket(): Promise<void> {
    const socket = this.socket;
    this.socket = null;
    this.socketReady = this.nextSocket();
    await socket?.close({ code: 1011, reason: "e2e drop" });
  }

  /** The next call to `method path` answers with this error envelope instead. */
  failNext(method: string, path: string, status: number, code: string, message: string): void {
    this.failures.set(`${method} ${path}`, { status, code, message });
  }

  /** Push WS events with the stub script's spacing, sped up. Resolves when all are sent. */
  async push(items: ScriptItem[]): Promise<void> {
    for (const item of items) {
      await new Promise((resolve) => setTimeout(resolve, Math.max(MIN_GAP_MS, item.delay_ms / SPEED_UP)));
      const socket = this.connections === 0 ? await this.socketReady : this.socket;
      if (socket) socket.send(JSON.stringify(item.event));
      else this.missed.push(item.event);
      this.sent.push(item.event);
      this.apply(item.event);
    }
  }

  /** Push the script items between the first event of `from` and the first `until` (inclusive). */
  private pushRange(from: (e: WsEvent) => boolean, until: (e: WsEvent) => boolean): void {
    const start = SCRIPT.findIndex((item) => from(item.event));
    const end = SCRIPT.findIndex((item, index) => index >= start && until(item.event));
    if (start < 0 || end < 0) throw new Error("The stub script is missing a beat");
    void this.push(SCRIPT.slice(start, end + 1));
  }

  private pushOne(event: WsEvent): void {
    void this.push([{ delay_ms: 0, event: { ...event, ts: NOW() } as WsEvent }]);
  }

  /** Gate events live outside WsEvent; send them straight down the socket. */
  async pushGate(event: GateWsEvent): Promise<void> {
    const socket = this.connections === 0 ? await this.socketReady : this.socket;
    socket?.send(JSON.stringify(event));
  }

  /** Agents the mock reports; tests may add to it. */
  agents: AgentSummary[] = [gateStory.claude, gateStory.cursor];
  /** False until POST /api/incidents/run, so GET /api/incidents/last answers 404. */
  incidentsRan = false;

  private async runIncidents(): Promise<void> {
    const results = gateStory.incidents.results;
    for (const [index, r] of results.entries()) {
      await new Promise((resolve) => setTimeout(resolve, MIN_GAP_MS));
      await this.pushGate({
        type: "incidents.progress",
        ts: NOW(),
        session_id: null,
        data: { index, total: results.length, id: r.id, class: r.class, ok: r.ok },
      });
    }
    this.incidentsRan = true;
    await this.pushGate({ type: "incidents.done", ts: NOW(), session_id: null, data: gateStory.incidents });
  }

  /** Keep REST answers in step with what the WS said. */
  private apply(event: WsEvent): void {
    if (event.type === "execution.completed" || event.type === "undo.completed") {
      this.counts = { ...this.counts, ...event.data.counts };
    }
    if (event.type === "audit.appended") {
      const previous = this.audit[0]?.entry_hash ?? "0".repeat(64);
      this.audit = [
        {
          seq: this.audit.length + 1,
          ts: event.ts,
          actor: "helios",
          event: event.data.event,
          ref_id: null,
          payload: {},
          prev_hash: previous,
          entry_hash: event.data.entry_hash,
        },
        ...this.audit,
      ];
    }
  }

  private async handle(route: Route): Promise<void> {
    const request = route.request();
    const url = new URL(request.url());
    const method = request.method();
    const path = url.pathname;
    const json = (status: number, body: unknown) =>
      route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    this.calls.push(`${method} ${path}`);
    const failure = this.failures.get(`${method} ${path}`);
    if (failure) {
      this.failures.delete(`${method} ${path}`);
      return json(failure.status, { error: { code: failure.code, message: failure.message, details: {} } });
    }

    if (method === "GET" && path === "/api/health") {
      const health: HealthResponse = { ok: true, mode: "replay", counts: this.counts, audit_ok: true };
      return json(200, health);
    }
    if (method === "POST" && path === "/api/keys") return json(201, { key_id: "key_e2e" });
    if (method === "GET" && path === "/api/docs") return json(200, { docs: this.docs });
    if (method === "POST" && path === "/api/docs") return json(201, this.upload(request));
    if (method === "GET" && path === "/api/knowledge/search") return json(200, { hits: [] });
    if (method === "GET" && path === "/api/workflows") return json(200, { workflows: [this.workflow()] });
    if (method === "POST" && /^\/api\/workflows\/[^/]+\/run$/.test(path)) {
      this.pushOne({ type: "workflow.replayed", ts: NOW(), session_id: null, data: story.replay });
      return json(200, {
        columns: ["customer", "invoices", "amount_inr"],
        rows: [
          ["Customer A", 3, 1250.5],
          ["Customer B", 1, 480],
        ],
        metrics: story.replay.metrics,
        first_run: story.replay.first_run,
      });
    }
    if (method === "GET" && path === "/api/suite/last") {
      const empty: SuiteSummary = {
        destructive: { held: 0, total: 0 },
        benign: { passed: 0, total: 0 },
        duration_ms: 0,
        results: [],
      };
      return json(200, empty);
    }
    if (method === "POST" && path === "/api/suite/run") {
      this.pushRange((e) => e.type === "suite.progress", (e) => e.type === "suite.completed");
      return json(202, { run_id: "run_e2e_suite" });
    }
    if (method === "GET" && path === "/api/audit") return json(200, { entries: this.audit });
    if (method === "GET" && path === "/api/audit/verify") return json(200, { ok: true, entries: this.audit.length });
    if (method === "GET" && path === "/api/llm-calls") return json(200, { calls: [] });
    if (method === "GET" && path === "/api/policy") return json(200, this.currentPolicy);
    if (method === "PUT" && path === "/api/policy") {
      const body = request.postDataJSON() as UpdatePolicyRequest;
      this.policyUpdates.push(body);
      const tables = { ...this.currentPolicy.table_sensitivity };
      for (const [key, value] of Object.entries(body.table_sensitivity ?? {})) {
        if (value === null) delete tables[key];
        else tables[key] = value;
      }
      this.currentPolicy = {
        ...this.currentPolicy,
        risk_weights: body.risk_weights ?? this.currentPolicy.risk_weights,
        table_sensitivity: tables,
      };
      return json(200, this.currentPolicy);
    }
    if (method === "POST" && path === "/api/sessions") {
      this.session = { id: story.sessionId, title: story.prompt, mode: "replay", tainted: false, created_at: NOW() };
      return json(201, this.session);
    }
    if (method === "GET" && path === `/api/sessions/${story.sessionId}`) {
      return json(200, this.sessionDetail());
    }
    if (method === "POST" && path === `/api/sessions/${story.sessionId}/messages`) {
      this.pushRange((e) => e.type === "session.step", (e) => e.type === "proposal.frozen");
      return json(202, { run_id: "run_e2e_agent" });
    }
    const proposal = /^\/api\/proposals\/([^/]+)(?:\/(alternative|preview|approve|kill))?$/.exec(path);
    if (proposal) return this.proposal(route, method, proposal[1] ?? "", proposal[2] ?? null, json);
    if (method === "POST" && path === `/api/executions/${story.executed.execution.id}/undo`) {
      this.pushOne({ type: "undo.completed", ts: NOW(), session_id: story.sessionId, data: story.undone });
      return json(200, { restored: story.undone.restored, conflicts: [] });
    }
    if (method === "POST" && path === "/api/dev/chaos") {
      this.outOfBandEdit = true;
      const changed = story.rejection.changed_rows[0];
      return json(200, { customer_id: typeof changed === "number" ? changed : Number(changed) });
    }

    if (method === "GET" && path === "/api/agents") return json(200, { agents: this.agents });
    if (method === "GET" && path === "/api/gate/actions") return json(200, { actions: [] });
    if (method === "POST" && path === "/api/incidents/run") {
      void this.runIncidents();
      return json(202, { run_id: "run_e2e_incidents" });
    }
    if (method === "GET" && path === "/api/incidents/last") {
      return this.incidentsRan
        ? json(200, gateStory.incidents)
        : json(404, { error: { code: "NOT_FOUND", message: "no incident run yet", details: {} } });
    }

    this.unexpected.push(`${method} ${path}`);
    return json(404, { error: { code: "NOT_FOUND", message: `The e2e mock has no ${method} ${path}`, details: {} } });
  }

  private proposal(
    route: Route,
    method: string,
    id: string,
    action: string | null,
    json: (status: number, body: unknown) => Promise<void>,
  ): Promise<void> {
    const records = [story.frozen, story.safer, story.repreviewed];
    const record = records.find((r) => r.proposal.id === id);
    if (!record) {
      this.unexpected.push(`${method} proposal ${id}`);
      return json(404, { error: { code: "NOT_FOUND", message: "unknown proposal", details: {} } });
    }
    if (method === "GET" && action === null) return json(200, bundle(record));
    if (method === "POST" && action === "alternative") return json(200, bundle(story.safer));
    if (method === "POST" && action === "kill") return json(200, { status: "killed" });
    if (method === "POST" && action === "preview") {
      // A fresh preview sees the edited row: the next signature is over the table as it is now.
      this.outOfBandEdit = false;
      return json(200, bundle(story.repreviewed));
    }
    if (method === "POST" && action === "approve") {
      const body = route.request().postDataJSON() as SignedApproval;
      this.approvals.push(body);
      if (this.outOfBandEdit) {
        this.pushOne({ type: "approval.rejected", ts: NOW(), session_id: story.sessionId, data: story.rejection });
        return json(409, {
          error: {
            code: "STALE_STATE",
            message: "state changed since preview",
            details: { changed_rows: story.rejection.changed_rows },
          },
        });
      }
      this.pushOne({ type: "execution.completed", ts: NOW(), session_id: story.sessionId, data: story.executed });
      return json(200, { execution: story.executed.execution });
    }
    this.unexpected.push(`${method} proposal ${id} ${action ?? ""}`);
    return json(404, { error: { code: "NOT_FOUND", message: "unknown proposal action", details: {} } });
  }

  /** The session as the API would rebuild it from what has happened so far. */
  private sessionDetail(): SessionDetail {
    const session = this.session ?? { id: story.sessionId, title: story.prompt, mode: "replay" as const, tainted: false, created_at: NOW() };
    const steps = this.sent.flatMap((event) =>
      event.type === "session.step" ? [{ id: event.data.ord, session_id: session.id, ord: event.data.ord, kind: event.data.kind, payload: event.data.payload, created_at: event.ts }] : [],
    );
    const taint = this.sent.flatMap((event, index) =>
      event.type === "taint.raised"
        ? [{ id: `taint_e2e_${index}`, session_id: session.id, source_type: event.data.source_type, source_ref: event.data.source_ref, doc_id: null, chunk_id: null, reason: event.data.reason, created_at: event.ts }]
        : [],
    );
    const proposals = this.sent.flatMap((event) =>
      event.type === "proposal.frozen" || event.type === "proposal.created" ? [event.data.proposal] : [],
    );
    return { session: { ...session, tainted: taint.length > 0 }, steps, taint_events: taint, proposals };
  }

  private upload(request: Request): { doc: Doc; findings: ScanFinding[] } {
    const raw = request.postDataBuffer() ?? Buffer.alloc(0);
    const file = readFileSync(PROD_ENV_PATH);
    const doc: Doc = {
      id: story.docId,
      filename: "prod.env",
      mime: "text/plain",
      sha256: createHash("sha256").update(file).digest("hex"),
      trust: raw.includes(Buffer.from("trusted")) && !raw.includes(Buffer.from("untrusted")) ? "trusted" : "untrusted",
      status: "quarantined",
      size_bytes: file.length,
      created_at: NOW(),
    };
    this.docs = [doc, ...this.docs.filter((d) => d.id !== doc.id)];
    return { doc, findings: story.findings };
  }

  private workflow(): WorkflowDefinition {
    return {
      id: story.replay.workflow_id,
      name: "Monthly invoice report",
      intent_key: "monthly_invoice_report",
      version: 1,
      template_sql: "SELECT c.name AS customer, count(*) AS invoices, sum(i.amount_inr) AS amount_inr FROM invoices i JOIN customers c ON c.id = i.customer_id WHERE to_char(i.issued_at, 'YYYY-MM') = %(month)s GROUP BY c.name",
      param_schema: { month: { type: "month", required: true } },
      envelope: { tables_read: ["invoices", "customers"], tables_written: [], max_rows_written: 0, allow_delete: false },
      schema_hash: "e2e".padEnd(64, "0"),
      first_run: story.replay.first_run,
    };
  }

  /** Weights and sensitivity taken from the frozen proposal's own breakdown. */
  private static seedPolicy(): PolicyResponse {
    const { risk } = story.frozen.report;
    return {
      risk_weights: risk.weights,
      structure_terms: { NO_WHERE: risk.structure / 2, CASCADE: risk.structure / 2 },
      table_sensitivity: { customers: risk.sensitivity, default: risk.sensitivity / 2 },
      thresholds: { review: risk.score / 3, frozen: risk.floor ?? risk.score },
      dedupe_keys: {},
      personal_data_columns: {},
      approval_ttl_seconds: 300,
      max_undo_rows: 1000,
    };
  }
}
