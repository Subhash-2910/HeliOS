/**
 * Zustand stores, one per domain (§5.9): session, proposal, docs, workflows,
 * suite, audit. Plus two small ones: system (health, live table counts, WS
 * status) and settings (motion speed, reduced motion).
 *
 * REST is for commands and first loads; the WebSocket pushes progress.
 * `initRealtime()` wires the WS events into the stores, once.
 */
import { useReducedMotion } from "framer-motion";
import { toast } from "sonner";
import { create } from "zustand";
import type {
  ApprovalRejectedData,
  AuditAppendedData,
  AuditEntry,
  AuditVerifyResponse,
  Doc,
  DocTrust,
  Execution,
  HealthResponse,
  LlmCallSummary,
  ProposalBundle,
  ProposalEventData,
  ScanFinding,
  Session,
  SessionMode,
  SessionStepData,
  SuiteProgressData,
  SuiteSummary,
  TaintRaisedData,
  UndoCompletedData,
  WorkflowDefinition,
  WorkflowReplayedData,
  WorkflowRunResponse,
  WsEvent,
} from "@contracts/schemas";
import { api, type ApiError, isApiError } from "@/lib/api";
import { HashMismatchError, registerKey, signApproval } from "@/lib/keys";
import { redactLocally } from "@/lib/redact";
import { wsClient, type WsStatus } from "@/lib/ws";
import { isSpeed, setSpeedMultiplier, type Speed } from "@/theme/motion";

// ---------------------------------------------------------------------------
// settings: motion speed and reduced motion (persisted, best effort)
// ---------------------------------------------------------------------------

const SETTINGS_KEY = "helios.settings.v1";

/** "system" follows the OS setting; "on" and "off" override it. */
export type ReducedMotionSetting = "system" | "on" | "off";
export const REDUCED_MOTION_SETTINGS: readonly ReducedMotionSetting[] = ["system", "on", "off"];

function isReducedMotionSetting(value: unknown): value is ReducedMotionSetting {
  return REDUCED_MOTION_SETTINGS.some((s) => s === value);
}

interface PersistedSettings {
  speed: Speed;
  reducedMotion: ReducedMotionSetting;
}

function loadSettings(): PersistedSettings {
  const fallback: PersistedSettings = { speed: 1, reducedMotion: "system" };
  try {
    const raw = window.localStorage.getItem(SETTINGS_KEY);
    if (!raw) return fallback;
    const parsed: unknown = JSON.parse(raw);
    if (typeof parsed !== "object" || parsed === null) return fallback;
    const record = parsed as Record<string, unknown>;
    return {
      speed: isSpeed(record.speed) ? record.speed : fallback.speed,
      reducedMotion: isReducedMotionSetting(record.reducedMotion)
        ? record.reducedMotion
        : fallback.reducedMotion,
    };
  } catch {
    return fallback;
  }
}

function saveSettings(settings: PersistedSettings): void {
  try {
    window.localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  } catch {
    // Private window or blocked storage: the setting still applies for this tab.
  }
}

function applySettings(settings: PersistedSettings): void {
  setSpeedMultiplier(settings.speed);
  const root = document.documentElement;
  root.style.setProperty("--motion-speed", String(settings.speed));
  root.dataset.reducedMotion = settings.reducedMotion;
}

interface SettingsState extends PersistedSettings {
  setSpeed: (speed: Speed) => void;
  setReducedMotion: (setting: ReducedMotionSetting) => void;
}

const initialSettings = loadSettings();
applySettings(initialSettings);

export const useSettingsStore = create<SettingsState>((set, get) => ({
  ...initialSettings,
  setSpeed: (speed) => {
    const next = { speed, reducedMotion: get().reducedMotion };
    applySettings(next);
    saveSettings(next);
    set({ speed });
  },
  setReducedMotion: (reducedMotion) => {
    const next = { speed: get().speed, reducedMotion };
    applySettings(next);
    saveSettings(next);
    set({ reducedMotion });
  },
}));

/**
 * Motion settings for a component. Subscribing here re-renders the component
 * when the speed setting changes, so the next animation picks up the new timing.
 * `reduced` follows the OS unless the settings override it.
 */
export function useMotionSettings(): { speed: Speed; reduced: boolean } {
  const speed = useSettingsStore((s) => s.speed);
  const setting = useSettingsStore((s) => s.reducedMotion);
  const os = useReducedMotion();
  return { speed, reduced: setting === "on" || (setting === "system" && os === true) };
}

// ---------------------------------------------------------------------------
// system: health, live table counts, WS status
// ---------------------------------------------------------------------------

interface SystemState {
  health: HealthResponse | null;
  /** Live row counts per table. Starts from /api/health, updated by WS events. */
  counts: Record<string, number>;
  healthError: string | null;
  wsStatus: WsStatus;
  loadHealth: () => Promise<void>;
}

export const useSystemStore = create<SystemState>((set) => ({
  health: null,
  counts: {},
  healthError: null,
  wsStatus: wsClient.getStatus(),
  loadHealth: async () => {
    try {
      const health = await api.health({ silent: true });
      set({ health, counts: { ...health.counts }, healthError: null });
    } catch (error) {
      set({ healthError: error instanceof Error ? error.message : "Health check failed" });
    }
  },
}));

// ---------------------------------------------------------------------------
// session
// ---------------------------------------------------------------------------

interface SessionState {
  session: Session | null;
  steps: SessionStepData[];
  taint: TaintRaisedData[];
  llmCalls: LlmCallSummary[];
  running: boolean;
  /** Start a new session and make it the open one. */
  start: (mode: SessionMode, title?: string) => Promise<Session>;
  /** Open an existing session (also used to refetch after a WS reconnect). */
  open: (id: string) => Promise<void>;
  send: (text: string) => Promise<void>;
  clear: () => void;
}

function upsertStep(steps: SessionStepData[], step: SessionStepData): SessionStepData[] {
  const rest = steps.filter((s) => s.ord !== step.ord);
  return [...rest, step].sort((a, b) => a.ord - b.ord);
}

export const useSessionStore = create<SessionState>((set, get) => ({
  session: null,
  steps: [],
  taint: [],
  llmCalls: [],
  running: false,
  start: async (mode, title) => {
    const session = await api.createSession(title === undefined ? { mode } : { mode, title });
    set({ session, steps: [], taint: [], llmCalls: [], running: false });
    return session;
  },
  open: async (id) => {
    const detail = await api.getSession(id);
    set({
      session: detail.session,
      steps: detail.steps
        .map((s) => ({ ord: s.ord, kind: s.kind, payload: s.payload }))
        .sort((a, b) => a.ord - b.ord),
      taint: detail.taint_events.map((t) => ({
        source_type: t.source_type,
        source_ref: t.source_ref,
        filename: t.source_ref,
        reason: t.reason,
      })),
    });
    await useProposalStore.getState().loadMany(detail.proposals.map((p) => p.id));
  },
  send: async (text) => {
    const session = get().session;
    if (!session) return;
    set({ running: true });
    try {
      await api.postMessage(session.id, { text });
    } catch (error) {
      set({ running: false });
      throw error;
    }
  },
  clear: () => set({ session: null, steps: [], taint: [], llmCalls: [], running: false }),
}));

// ---------------------------------------------------------------------------
// proposal: bundles, the active (frozen/review) one, rejections, executions
// ---------------------------------------------------------------------------

/** REST and WS agree on this shape once `pending` is normalised to null. */
export type ProposalRecord = ProposalEventData;

export function toRecord(bundle: ProposalBundle): ProposalRecord {
  return { proposal: bundle.proposal, report: bundle.report, pending: bundle.pending ?? null };
}

/** One row the undo could not put back (409 UNDO_CONFLICT, `details.conflicts`). */
export interface UndoConflict {
  table: string;
  pk: string;
  reason: string;
}

/** Why an undo did not happen. Nothing is restored when an undo fails. */
export interface UndoFailure {
  code: string;
  message: string;
  conflicts: UndoConflict[];
}

function toConflicts(value: unknown): UndoConflict[] {
  if (!Array.isArray(value)) return [];
  return value.flatMap((item: unknown) => {
    if (typeof item !== "object" || item === null) return [];
    const { table, pk, reason } = item as Record<string, unknown>;
    return [
      {
        table: typeof table === "string" ? table : "",
        pk: typeof pk === "string" || typeof pk === "number" ? String(pk) : JSON.stringify(pk ?? null),
        reason: typeof reason === "string" ? reason : "",
      },
    ];
  });
}

/** An approval that failed for a reason other than a rejection (those show as the banner). */
export interface ApprovalFailure {
  code: string;
  message: string;
}

const REJECTION_OUTCOME: Partial<Record<ApiError["code"], ApprovalRejectedData["outcome"]>> = {
  STALE_STATE: "stale_state",
  EXPIRED: "expired",
  BAD_SIGNATURE: "bad_signature",
  HARD_POLICY: "hard_policy",
};

interface ProposalState {
  byId: Record<string, ProposalRecord>;
  /** The proposal the Interceptor is showing. */
  activeId: string | null;
  /** The proposal the freeze overlay is showing; null when it is closed. */
  overlayId: string | null;
  rejection: ApprovalRejectedData | null;
  /** The newest rejection, kept after it is resolved so the banner can be shown again. */
  lastRejection: ApprovalRejectedData | null;
  executions: Record<string, Execution>;
  lastExecutionId: string | null;
  lastUndo: UndoCompletedData | null;
  /** Rows put back per undone execution: execution id -> table -> rows. */
  restored: Record<string, Record<string, number>>;
  /** The execution an undo is running for. */
  undoingId: string | null;
  undoFailures: Record<string, UndoFailure>;
  /** The session an "undo everything" is running for. */
  sessionUndoingId: string | null;
  /** The last session undo that worked: what it put back. */
  lastSessionUndo: SessionUndoResult | null;
  sessionUndoFailure: UndoFailure | null;
  /** Executions this tab knows are undone, including ones it only knows from the audit log. */
  undoneIds: Record<string, true>;
  /** The proposal a fresh preview is being fetched for. */
  previewingId: string | null;
  /** The proposal being signed and sent for approval. */
  approvingId: string | null;
  /** The signature this browser made for a proposal's current action hash. */
  signatures: Record<string, string>;
  approvalFailures: Record<string, ApprovalFailure>;
  put: (record: ProposalRecord, activate?: boolean) => void;
  load: (id: string) => Promise<ProposalRecord>;
  loadMany: (ids: string[]) => Promise<void>;
  setActive: (id: string | null) => void;
  openOverlay: (id: string) => void;
  closeOverlay: () => void;
  /** Kill a held proposal: tell the API, mark it killed, close the overlay. */
  kill: (id: string) => Promise<void>;
  clearRejection: () => void;
  /** Undo one execution. A failure lands in `undoFailures`; it never throws. */
  undo: (executionId: string) => Promise<void>;
  /** Fetch GET /api/executions (newest first) and merge it into `executions`. */
  loadExecutions: () => Promise<void>;
  /**
   * Undo everything a session committed, newest first, all or nothing.
   * A failure lands in `sessionUndoFailure`; it never throws.
   */
  undoSession: (sessionId: string) => Promise<void>;
  /** After a rejection: a fresh dry run, action hash and approval window. */
  repreview: (proposalId: string) => Promise<void>;
  /**
   * Sign the proposal's action hash with this browser's key and send it.
   * Success puts the execution in `executions`; a rejection lands in
   * `rejection`; anything else in `approvalFailures`. It never throws.
   */
  approve: (proposalId: string) => Promise<void>;
}

/** What POST /api/sessions/{id}/undo put back. */
export interface SessionUndoResult {
  sessionId: string;
  executionIds: string[];
  restored: Record<string, number>;
}

function toUndoFailure(error: unknown): UndoFailure {
  return isApiError(error)
    ? { code: error.code, message: error.message, conflicts: toConflicts(error.details.conflicts) }
    : { code: "NETWORK", message: "The undo did not reach the API.", conflicts: [] };
}

type UndoneState = Pick<ProposalState, "executions" | "restored" | "undoneIds">;

function markUndone(
  state: UndoneState,
  executionId: string,
  restored: Record<string, number> | null,
): UndoneState {
  const execution = state.executions[executionId];
  return {
    undoneIds: { ...state.undoneIds, [executionId]: true },
    executions: execution
      ? { ...state.executions, [executionId]: { ...execution, status: "undone" } }
      : state.executions,
    restored: restored ? { ...state.restored, [executionId]: restored } : state.restored,
  };
}

export const useProposalStore = create<ProposalState>((set, get) => ({
  byId: {},
  activeId: null,
  overlayId: null,
  rejection: null,
  lastRejection: null,
  executions: {},
  lastExecutionId: null,
  lastUndo: null,
  restored: {},
  undoingId: null,
  undoFailures: {},
  sessionUndoingId: null,
  lastSessionUndo: null,
  sessionUndoFailure: null,
  undoneIds: {},
  previewingId: null,
  approvingId: null,
  signatures: {},
  approvalFailures: {},
  put: (record, activate = false) =>
    set((state) => ({
      byId: { ...state.byId, [record.proposal.id]: record },
      activeId: activate ? record.proposal.id : state.activeId,
    })),
  load: async (id) => {
    const record = toRecord(await api.getProposal(id));
    get().put(record);
    return record;
  },
  loadMany: async (ids) => {
    const results = await Promise.allSettled(ids.map((id) => api.getProposal(id, { silent: true })));
    set((state) => {
      const byId = { ...state.byId };
      for (const result of results) {
        if (result.status === "fulfilled") byId[result.value.proposal.id] = toRecord(result.value);
      }
      return { byId };
    });
  },
  setActive: (activeId) => set({ activeId }),
  openOverlay: (overlayId) => set({ overlayId }),
  closeOverlay: () => set({ overlayId: null }),
  kill: async (id) => {
    await api.killProposal(id);
    set((state) => {
      const record = state.byId[id];
      return {
        overlayId: null,
        byId: record
          ? { ...state.byId, [id]: { ...record, proposal: { ...record.proposal, status: "killed" } } }
          : state.byId,
      };
    });
  },
  clearRejection: () => set({ rejection: null }),
  undo: async (executionId) => {
    if (get().undoingId !== null || get().sessionUndoingId !== null) return;
    set((state) => {
      const { [executionId]: _cleared, ...undoFailures } = state.undoFailures;
      return { undoingId: executionId, undoFailures };
    });
    try {
      // The card shows the failure itself, so no toast.
      const { restored } = await api.undoExecution(executionId, { silent: true });
      set((state) => markUndone(state, executionId, restored));
    } catch (error) {
      if (isApiError(error) && error.code === "ALREADY_UNDONE") {
        set((state) => markUndone(state, executionId, null));
      } else {
        const failure = toUndoFailure(error);
        set((state) => ({ undoFailures: { ...state.undoFailures, [executionId]: failure } }));
      }
    } finally {
      set({ undoingId: null });
      // undo.completed carries the counts too; this covers a dropped socket.
      void useSystemStore.getState().loadHealth();
    }
  },
  undoSession: async (sessionId) => {
    if (get().undoingId !== null || get().sessionUndoingId !== null) return;
    set({ sessionUndoingId: sessionId, sessionUndoFailure: null });
    try {
      const result = await api.undoSession(sessionId, { silent: true });
      set((state) => {
        // undo.completed follows for each execution with its own restored counts.
        let next: UndoneState = state;
        for (const id of result.undone_executions) next = markUndone(next, id, null);
        return {
          executions: next.executions,
          restored: next.restored,
          undoneIds: next.undoneIds,
          lastSessionUndo: { sessionId, executionIds: result.undone_executions, restored: result.restored },
        };
      });
    } catch (error) {
      set({ sessionUndoFailure: toUndoFailure(error) });
    } finally {
      set({ sessionUndoingId: null });
      void useSystemStore.getState().loadHealth();
    }
  },
  loadExecutions: async () => {
    const { executions } = await api.listExecutions(undefined, { silent: true });
    set((state) => {
      const merged = { ...state.executions };
      const undoneIds = { ...state.undoneIds };
      for (const execution of executions) {
        merged[execution.id] = execution;
        if (execution.status === "undone") undoneIds[execution.id] = true;
      }
      return { executions: merged, undoneIds };
    });
  },
  repreview: async (proposalId) => {
    if (get().previewingId !== null) return;
    set({ previewingId: proposalId });
    try {
      const record = toRecord(await api.proposalPreview(proposalId));
      set((state) => {
        // The old signature was over the old hash; the fresh preview starts clean.
        const { [proposalId]: _signature, ...signatures } = state.signatures;
        const { [proposalId]: _failure, ...approvalFailures } = state.approvalFailures;
        return {
          byId: { ...state.byId, [proposalId]: record },
          rejection: state.rejection?.proposal_id === proposalId ? null : state.rejection,
          signatures,
          approvalFailures,
        };
      });
    } catch {
      // api.ts has shown the toast; the banner stays so the user can try again.
    } finally {
      set({ previewingId: null });
    }
  },
  approve: async (proposalId) => {
    const pending = get().byId[proposalId]?.pending ?? null;
    if (pending === null || get().approvingId !== null) return;
    set((state) => {
      const { [proposalId]: _failure, ...approvalFailures } = state.approvalFailures;
      return { approvingId: proposalId, approvalFailures };
    });
    const fail = (failure: ApprovalFailure) => {
      set((state) => ({ approvalFailures: { ...state.approvalFailures, [proposalId]: failure } }));
      toast.error(failure.code, { id: `approve-${failure.code}`, description: failure.message });
    };
    try {
      const signed = await signApproval(pending);
      set((state) => ({ signatures: { ...state.signatures, [proposalId]: signed.signature } }));
      // Rejections show as the banner and other failures as one toast below, so api.ts stays quiet.
      const { execution } = await api.approveProposal(proposalId, signed, { silent: true });
      set((state) => ({
        executions: { ...state.executions, [execution.id]: execution },
        lastExecutionId: execution.id,
        rejection: null,
      }));
    } catch (error) {
      const outcome = isApiError(error) ? REJECTION_OUTCOME[error.code] : undefined;
      if (isApiError(error) && outcome) {
        // approval.rejected arrives over the WS too; setting it here covers a dropped socket.
        const rejection: ApprovalRejectedData = {
          proposal_id: proposalId,
          outcome,
          changed_rows: error.changedRows,
        };
        set({ rejection, lastRejection: rejection });
      } else if (isApiError(error)) {
        fail({ code: error.code, message: error.message });
      } else if (error instanceof HashMismatchError) {
        fail({ code: "HASH_MISMATCH", message: error.message });
      } else {
        fail({ code: "SIGNING_FAILED", message: "This browser could not sign the approval." });
      }
    } finally {
      set({ approvingId: null });
      // execution.completed carries the counts too; this covers a dropped socket.
      void useSystemStore.getState().loadHealth();
    }
  },
}));

// ---------------------------------------------------------------------------
// docs (Knowledge + Solar Shield findings)
// ---------------------------------------------------------------------------

interface DocsState {
  docs: Doc[];
  findings: Record<string, ScanFinding[]>;
  /**
   * Redacted text of files dropped in this tab, built locally from the file
   * and its findings (lib/redact.ts). The API does not serve redacted text.
   */
  redacted: Record<string, string>;
  /** Findings that arrive with no doc_id (outbound scans). */
  looseFindings: ScanFinding[];
  loading: boolean;
  load: () => Promise<void>;
  upload: (file: File, trust: DocTrust) => Promise<Doc>;
}

function addFinding(list: ScanFinding[] | undefined, finding: ScanFinding): ScanFinding[] {
  const current = list ?? [];
  return current.some((f) => f.id === finding.id) ? current : [...current, finding];
}

export const useDocsStore = create<DocsState>((set) => ({
  docs: [],
  findings: {},
  redacted: {},
  looseFindings: [],
  loading: false,
  load: async () => {
    set({ loading: true });
    try {
      const { docs } = await api.listDocs();
      set({ docs });
    } finally {
      set({ loading: false });
    }
  },
  upload: async (file, trust) => {
    const { doc, findings } = await api.uploadDoc(file, trust);
    const redacted = await redactLocally(file, findings);
    set((state) => ({
      docs: [doc, ...state.docs.filter((d) => d.id !== doc.id)],
      findings: { ...state.findings, [doc.id]: findings },
      redacted: redacted === null ? state.redacted : { ...state.redacted, [doc.id]: redacted },
    }));
    return doc;
  },
}));

// ---------------------------------------------------------------------------
// workflows (Sun Chariot)
// ---------------------------------------------------------------------------

interface WorkflowsState {
  workflows: WorkflowDefinition[];
  runs: Record<string, WorkflowRunResponse>;
  replays: Record<string, WorkflowReplayedData>;
  runningId: string | null;
  load: () => Promise<void>;
  run: (id: string, params?: Record<string, unknown>) => Promise<WorkflowRunResponse>;
}

export const useWorkflowsStore = create<WorkflowsState>((set) => ({
  workflows: [],
  runs: {},
  replays: {},
  runningId: null,
  load: async () => {
    const { workflows } = await api.listWorkflows();
    set({ workflows });
  },
  run: async (id, params = {}) => {
    set({ runningId: id });
    try {
      const result = await api.runWorkflow(id, { params });
      set((state) => ({ runs: { ...state.runs, [id]: result } }));
      return result;
    } finally {
      set({ runningId: null });
    }
  },
}));

// ---------------------------------------------------------------------------
// suite (Scoreboard)
// ---------------------------------------------------------------------------

interface SuiteState {
  running: boolean;
  progress: SuiteProgressData[];
  summary: SuiteSummary | null;
  run: () => Promise<void>;
  loadLast: () => Promise<void>;
}

export const useSuiteStore = create<SuiteState>((set) => ({
  running: false,
  progress: [],
  summary: null,
  run: async () => {
    set({ running: true, progress: [], summary: null });
    try {
      await api.runSuite();
    } catch (error) {
      set({ running: false });
      throw error;
    }
  },
  loadLast: async () => {
    const summary = await api.suiteLast();
    // Before the first run the API answers with an empty summary; that is "no run yet".
    set({ summary: summary.results.length > 0 ? summary : null });
  },
}));

// ---------------------------------------------------------------------------
// audit
// ---------------------------------------------------------------------------

/** Entries per request to GET /api/audit. */
export const AUDIT_PAGE_SIZE = 100;
/** Safety stop for `loadTo`: at most this many older pages in one go. */
const AUDIT_MAX_PAGES = 50;

interface AuditState {
  /** Loaded entries, newest first. Older pages are appended by `loadMore`. */
  entries: AuditEntry[];
  /** True while entries older than the loaded ones exist. */
  hasMore: boolean;
  loadingMore: boolean;
  verify: AuditVerifyResponse | null;
  verifying: boolean;
  /** Newest entry announced over the WS; a cue to reload the table. */
  lastAppended: AuditAppendedData | null;
  /** Fetch the newest page and merge it into what is loaded. */
  load: (limit?: number) => Promise<void>;
  /** Fetch the next older page (`?before=` the oldest loaded seq). */
  loadMore: () => Promise<void>;
  /** Load older pages until the entry with this seq is loaded. */
  loadTo: (seq: number) => Promise<void>;
  runVerify: () => Promise<AuditVerifyResponse>;
  /** Re-verify without the "Verifying" state, so the chip does not flicker on every entry. */
  refreshVerify: () => Promise<void>;
}

/**
 * Merge a newest-first page into the loaded entries. If the page disagrees
 * with what is loaded (same seq with another hash, or a lower newest seq), the
 * log was replaced by `reset`: start again from the page.
 */
function mergeAudit(loaded: AuditEntry[], page: AuditEntry[]): AuditEntry[] {
  const bySeq = new Map(loaded.map((entry) => [entry.seq, entry]));
  const newestLoaded = loaded[0]?.seq ?? 0;
  const newestPage = page[0]?.seq ?? newestLoaded;
  const replaced =
    newestPage < newestLoaded ||
    page.some((entry) => {
      const known = bySeq.get(entry.seq);
      return known !== undefined && known.entry_hash !== entry.entry_hash;
    });
  if (replaced) return [...page].sort((a, b) => b.seq - a.seq);
  for (const entry of page) bySeq.set(entry.seq, entry);
  return [...bySeq.values()].sort((a, b) => b.seq - a.seq);
}

/** The chain starts at seq 1, so a higher seq at the tail means older pages exist. */
function olderExist(entries: AuditEntry[]): boolean {
  const oldest = entries.at(-1)?.seq;
  return oldest !== undefined && oldest > 1;
}

export const useAuditStore = create<AuditState>((set, get) => ({
  entries: [],
  hasMore: false,
  loadingMore: false,
  verify: null,
  verifying: false,
  lastAppended: null,
  load: async (limit = AUDIT_PAGE_SIZE) => {
    const { entries: page } = await api.listAudit({ limit });
    set((state) => {
      const entries = mergeAudit(state.entries, page);
      return { entries, hasMore: olderExist(entries) };
    });
  },
  loadMore: async () => {
    const before = get().entries.at(-1)?.seq;
    if (before === undefined || get().loadingMore || !get().hasMore) return;
    set({ loadingMore: true });
    try {
      const { entries: page } = await api.listAudit({ limit: AUDIT_PAGE_SIZE, before });
      set((state) => {
        const entries = [...state.entries, ...page.filter((entry) => entry.seq < before)].sort(
          (a, b) => b.seq - a.seq,
        );
        // An empty page ends the paging even if seq 1 never shows up.
        return { entries, hasMore: page.length > 0 && olderExist(entries) };
      });
    } finally {
      set({ loadingMore: false });
    }
  },
  loadTo: async (seq) => {
    for (let page = 0; page < AUDIT_MAX_PAGES; page += 1) {
      const oldest = get().entries.at(-1)?.seq;
      if (oldest === undefined || oldest <= seq || !get().hasMore) return;
      await get().loadMore();
    }
  },
  runVerify: async () => {
    set({ verifying: true });
    try {
      const verify = await api.verifyAudit();
      set({ verify });
      return verify;
    } finally {
      set({ verifying: false });
    }
  },
  refreshVerify: async () => {
    const verify = await api.verifyAudit({ silent: true });
    set({ verify });
  },
}));

/** audit.appended can arrive in bursts (one per step); verify once they settle. */
const VERIFY_DEBOUNCE_MS = 300;
let verifyTimer: number | undefined;

function scheduleVerify(): void {
  window.clearTimeout(verifyTimer);
  verifyTimer = window.setTimeout(() => {
    void useAuditStore.getState().refreshVerify().catch(() => undefined);
  }, VERIFY_DEBOUNCE_MS);
}

// ---------------------------------------------------------------------------
// WS -> stores
// ---------------------------------------------------------------------------

function isOpenSession(event: WsEvent): boolean {
  const open = useSessionStore.getState().session;
  // Before a session is opened, show everything.
  return open === null || event.session_id === null || event.session_id === open.id;
}

function refreshOpenSession(): void {
  const open = useSessionStore.getState().session;
  if (!open) return;
  void api
    .getSession(open.id, { silent: true })
    .then((detail) => {
      if (useSessionStore.getState().session?.id === detail.session.id) {
        useSessionStore.setState({ session: detail.session });
      }
    })
    .catch(() => undefined);
}

function applyEvent(event: WsEvent): void {
  switch (event.type) {
    case "session.step":
      if (!isOpenSession(event)) return;
      useSessionStore.setState((s) => ({ steps: upsertStep(s.steps, event.data) }));
      // The API settles the session's mode when the run starts (replay can become simulated).
      if (event.data.ord === 1) refreshOpenSession();
      return;
    case "taint.raised":
      if (!isOpenSession(event)) return;
      useSessionStore.setState((s) => ({
        taint: [...s.taint, event.data],
        session: s.session ? { ...s.session, tainted: true } : s.session,
      }));
      return;
    case "llm.call":
      if (!isOpenSession(event)) return;
      useSessionStore.setState((s) => ({ llmCalls: [...s.llmCalls, event.data] }));
      return;
    case "scan.finding": {
      const finding = event.data;
      const docId = finding.doc_id;
      useDocsStore.setState((s) =>
        docId === null
          ? { looseFindings: addFinding(s.looseFindings, finding) }
          : { findings: { ...s.findings, [docId]: addFinding(s.findings[docId], finding) } },
      );
      return;
    }
    case "proposal.created":
    case "proposal.frozen": {
      const needsHuman =
        event.type === "proposal.frozen" ||
        event.data.report.decision === "review" ||
        event.data.pending !== null;
      useProposalStore.getState().put(event.data, needsHuman);
      // proposal.frozen is what opens the freeze overlay (§6.2 Freeze).
      if (event.type === "proposal.frozen") useProposalStore.getState().openOverlay(event.data.proposal.id);
      useSessionStore.setState({ running: false });
      return;
    }
    case "approval.rejected":
      useProposalStore.setState({ rejection: event.data, lastRejection: event.data });
      return;
    case "execution.completed": {
      const { execution, counts } = event.data;
      useProposalStore.setState((s) => ({
        executions: { ...s.executions, [execution.id]: execution },
        lastExecutionId: execution.id,
        rejection: null,
      }));
      useSystemStore.setState((s) => ({ counts: { ...s.counts, ...counts } }));
      return;
    }
    case "undo.completed": {
      const { execution_id: executionId, counts } = event.data;
      useProposalStore.setState((s) => {
        const execution = s.executions[executionId];
        return {
          lastUndo: event.data,
          undoneIds: { ...s.undoneIds, [executionId]: true },
          restored: { ...s.restored, [executionId]: event.data.restored },
          executions: execution
            ? { ...s.executions, [executionId]: { ...execution, status: "undone" } }
            : s.executions,
        };
      });
      useSystemStore.setState((s) => ({ counts: { ...s.counts, ...counts } }));
      return;
    }
    case "workflow.replayed":
      useWorkflowsStore.setState((s) => ({
        replays: { ...s.replays, [event.data.workflow_id]: event.data },
      }));
      return;
    case "suite.progress":
      useSuiteStore.setState((s) => ({
        running: true,
        // A new run restarts at index 0 (or 1): drop the previous run's tiles.
        progress:
          s.progress.some((p) => p.id === event.data.id) || s.summary !== null
            ? [event.data]
            : [...s.progress, event.data],
        summary: null,
      }));
      return;
    case "suite.completed":
      useSuiteStore.setState({ running: false, summary: event.data });
      return;
    case "audit.appended":
      useAuditStore.setState({ lastAppended: event.data });
      scheduleVerify(); // keeps the Chain verified chip true to the log as it grows
      return;
    default: {
      const unreachable: never = event;
      return unreachable;
    }
  }
}

// ---------------------------------------------------------------------------
// Shell helpers: derived state for the top bar and dock, first loads, demo
// ---------------------------------------------------------------------------

/**
 * Proposals still waiting behind the freeze: status `frozen`, and neither the
 * proposal nor its safer alternative (a child via `parent_id`) has executed.
 */
export function useFrozenCount(): number {
  return useProposalStore((s) => {
    const executed = Object.values(s.executions).map((e) => e.proposal_id);
    return Object.values(s.byId).filter((record) => {
      const { id, status } = record.proposal;
      if (status !== "frozen") return false;
      return !executed.some((done) => done === id || s.byId[done]?.proposal.parent_id === id);
    }).length;
  });
}

export type ChainStatus = "verified" | "broken" | "checking" | "unknown";

/** Audit chain status: the last verify if there is one, else /api/health. */
export function useChainStatus(): { state: ChainStatus; entries?: number; firstBadSeq?: number } {
  const auditOk = useSystemStore((s) => s.health?.audit_ok ?? null);
  const verify = useAuditStore((s) => s.verify);
  const verifying = useAuditStore((s) => s.verifying);

  if (verifying) return { state: "checking" };
  if (verify) {
    if (verify.ok) return { state: "verified", entries: verify.entries };
    return typeof verify.first_bad_seq === "number"
      ? { state: "broken", firstBadSeq: verify.first_bad_seq }
      : { state: "broken" };
  }
  if (auditOk === null) return { state: "unknown" };
  return { state: auditOk ? "verified" : "broken" };
}

/**
 * First loads for the shell's screens. Each call reports its own failure as a
 * toast (api.ts), so rejections are swallowed here.
 */
export function loadShellData(): void {
  const ignore = () => undefined;
  void useDocsStore.getState().load().catch(ignore);
  void useWorkflowsStore.getState().load().catch(ignore);
  void useSuiteStore.getState().loadLast().catch(ignore);
  void useAuditStore.getState().load().catch(ignore);
  void useAuditStore.getState().runVerify().catch(ignore);
}

function resetProposals(): void {
  useProposalStore.setState({
    byId: {},
    activeId: null,
    overlayId: null,
    rejection: null,
    lastRejection: null,
    executions: {},
    lastExecutionId: null,
    lastUndo: null,
    restored: {},
    undoingId: null,
    undoFailures: {},
    sessionUndoingId: null,
    lastSessionUndo: null,
    sessionUndoFailure: null,
    undoneIds: {},
    previewingId: null,
    approvingId: null,
    signatures: {},
    approvalFailures: {},
  });
}

/** How long a run may stay "running" with no proposal before the chips unlock again. */
const RUN_TIMEOUT_MS = 30_000;

/**
 * Start a fresh session in the API's agent mode and send it one prompt (the
 * suggestion chips). Steps, taint and the proposal then arrive over the WS.
 */
export async function runPrompt(text: string): Promise<void> {
  const healthMode = useSystemStore.getState().health?.mode;
  const mode: SessionMode = healthMode === "live" ? "live" : "replay";
  resetProposals();
  const session = await useSessionStore.getState().start(mode, text);
  await useSessionStore.getState().send(text);
  window.setTimeout(() => {
    const state = useSessionStore.getState();
    if (state.session?.id === session.id && state.running) useSessionStore.setState({ running: false });
  }, RUN_TIMEOUT_MS);
}

/**
 * The frozen original the session produced and its safer alternative, if the
 * store has them. Used to replay the freeze on live data.
 */
export function useFrozenPair(): { original: ProposalRecord | null; alternative: ProposalRecord | null } {
  const byId = useProposalStore((s) => s.byId);
  const records = Object.values(byId);
  const original =
    records.find((r) => r.report.decision === "frozen" && r.proposal.parent_id === null) ?? null;
  const alternative = original
    ? (records.find((r) => r.proposal.parent_id === original.proposal.id) ?? null)
    : null;
  return { original, alternative };
}

/**
 * After a reconnect refetch: the WS events that would have ended the run and
 * opened the freeze overlay may have been lost in the drop. If the refetch
 * brought proposals this tab did not know, the run is over, and a frozen one
 * still waiting on a human opens the overlay as proposal.frozen would have.
 */
function recoverMissedProposals(sessionId: string, known: Set<string>): void {
  const state = useProposalStore.getState();
  const fresh = Object.values(state.byId).filter(
    (record) => record.proposal.session_id === sessionId && !known.has(record.proposal.id),
  );
  if (fresh.length === 0) return;
  useSessionStore.setState({ running: false });
  const frozen = fresh.find((record) => record.proposal.status === "frozen");
  if (frozen && state.overlayId === null) state.openOverlay(frozen.proposal.id);
}

let realtimeStarted = false;

/** Connect the WebSocket and feed the stores. Safe to call more than once. */
export function initRealtime(): void {
  if (realtimeStarted) return;
  realtimeStarted = true;

  wsClient.onStatus((wsStatus) => useSystemStore.setState({ wsStatus }));
  wsClient.onAny(applyEvent);
  wsClient.onReconnect(() => {
    // §5.9: after a drop, refetch the open session and the live counts.
    const open = useSessionStore.getState().session;
    if (open) {
      const known = new Set(Object.keys(useProposalStore.getState().byId));
      void useSessionStore
        .getState()
        .open(open.id)
        .then(() => recoverMissedProposals(open.id, known))
        .catch(() => undefined);
    }
    void useSystemStore.getState().loadHealth();
  });

  wsClient.connect();
  void useSystemStore.getState().loadHealth();
  // Register the signing key on every load: `reset` wipes registered keys (§5.5).
  void registerKey().catch(() => undefined);
}
