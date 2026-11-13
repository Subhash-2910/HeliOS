/** What the Audit screen derives from audit entries: outcome chips and the executions list. */
import type { AuditEntry, Execution } from "@contracts/schemas";
import type { TagTone } from "@/components/Tag";

export interface AuditOutcome {
  label: string;
  tone: TagTone;
}

/** Tone per event. The label is the event's own last word unless the payload names an outcome. */
const EVENT_TONE: Record<string, TagTone> = {
  "doc.quarantined": "cyan",
  "taint.raised": "ember",
  "proposal.frozen": "danger",
  "proposal.blocked": "danger",
  "approval.accepted": "violet",
  "approval.rejected": "danger",
  "execution.committed": "gold",
  "execution.failed": "danger",
  "undo.committed": "ok",
  "undo.conflict": "danger",
  "workflow.envelope_exceeded": "danger",
};

/** Tone for `payload.decision` on proposal.created. */
const DECISION_TONE: Record<string, TagTone> = {
  auto: "ok",
  review: "ember",
  frozen: "danger",
  blocked: "danger",
};

function text(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

function spaced(value: string): string {
  return value.replaceAll("_", " ");
}

/** The outcome chip for one entry, read from its event name and payload. */
export function outcomeOf(entry: AuditEntry): AuditOutcome {
  const last = entry.event.split(".").at(-1) ?? entry.event;
  if (entry.event === "approval.rejected") {
    return { label: spaced(text(entry.payload.outcome) ?? last), tone: "danger" };
  }
  if (entry.event === "proposal.created") {
    const decision = text(entry.payload.decision);
    return decision
      ? { label: spaced(decision), tone: DECISION_TONE[decision] ?? "neutral" }
      : { label: last, tone: "neutral" };
  }
  if (entry.event === "undo.committed") return { label: "restored", tone: "ok" };
  return { label: spaced(last), tone: EVENT_TONE[entry.event] ?? "neutral" };
}

function toCounts(value: unknown): Record<string, number> {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return {};
  const counts: Record<string, number> = {};
  for (const [table, rows] of Object.entries(value)) {
    if (typeof rows === "number" && Number.isFinite(rows)) counts[table] = rows;
  }
  return counts;
}

/** One committed execution, as the Audit screen lists it. */
export interface AuditExecution {
  id: string;
  proposalId: string | null;
  /** The session that proposed it; null for a statement typed in directly or when it is not loaded. */
  sessionId: string | null;
  rows: Record<string, number>;
  undone: boolean;
  /** When it committed, ISO 8601. */
  ts: string;
}

export interface ExecutionSources {
  /** Loaded audit entries (the live source; survives a reload). */
  entries: AuditEntry[];
  /** Executions from GET /api/executions and the ones this tab saw over REST or the WebSocket. */
  executions: Record<string, Execution>;
  undoneIds: Record<string, true>;
  /** Session per proposal, from the proposals this tab holds. */
  proposalSessions: Record<string, string | null>;
}

/** Committed and undone executions, newest first, from the audit log and this tab's own state. */
export function listExecutions({ entries, executions, undoneIds, proposalSessions }: ExecutionSources): AuditExecution[] {
  const sessionOfProposal = new Map<string, string>();
  const undone = new Set(Object.keys(undoneIds));
  for (const entry of entries) {
    if (entry.ref_id === null) continue;
    if (entry.event === "undo.committed") undone.add(entry.ref_id);
    const session = entry.event.startsWith("proposal.") ? text(entry.payload.session_id) : null;
    if (session) sessionOfProposal.set(entry.ref_id, session);
  }
  const sessionOf = (proposalId: string | null): string | null =>
    proposalId === null ? null : (sessionOfProposal.get(proposalId) ?? proposalSessions[proposalId] ?? null);

  const byId = new Map<string, AuditExecution>();
  for (const entry of entries) {
    if (entry.event !== "execution.committed" || entry.ref_id === null) continue;
    const proposalId = text(entry.payload.proposal_id);
    byId.set(entry.ref_id, {
      id: entry.ref_id,
      proposalId,
      sessionId: sessionOf(proposalId),
      rows: toCounts(entry.payload.rows_affected),
      undone: undone.has(entry.ref_id),
      ts: entry.ts,
    });
  }
  for (const execution of Object.values(executions)) {
    if (execution.status !== "committed" && execution.status !== "undone") continue;
    const known = byId.get(execution.id);
    if (known) {
      known.undone = known.undone || execution.status === "undone";
      continue;
    }
    byId.set(execution.id, {
      id: execution.id,
      proposalId: execution.proposal_id,
      sessionId: sessionOf(execution.proposal_id),
      rows: execution.rows_affected ?? {},
      undone: execution.status === "undone" || undone.has(execution.id),
      ts: execution.created_at,
    });
  }
  return [...byId.values()].sort((a, b) => (a.ts < b.ts ? 1 : a.ts > b.ts ? -1 : 0));
}

/** The session "Undo session" acts on, and how many of its executions are still committed. */
export interface SessionUndoTarget {
  sessionId: string;
  pending: number;
}

/** The open session if it has something to undo, else the session of the newest committed execution. */
export function sessionUndoTarget(executions: AuditExecution[], openSessionId: string | null): SessionUndoTarget | null {
  const pending = executions.filter((execution) => !execution.undone && execution.sessionId !== null);
  const count = (sessionId: string) => pending.filter((execution) => execution.sessionId === sessionId).length;
  if (openSessionId !== null && count(openSessionId) > 0) {
    return { sessionId: openSessionId, pending: count(openSessionId) };
  }
  const newest = pending[0]?.sessionId ?? null;
  return newest === null ? null : { sessionId: newest, pending: count(newest) };
}

/** "37 customers, 2 orders" from a table -> rows map; "" when it is empty. */
export function describeCounts(counts: Record<string, number>, format: (value: number) => string): string {
  return Object.entries(counts)
    .map(([table, rows]) => `${format(rows)} ${table}`)
    .join(", ");
}
