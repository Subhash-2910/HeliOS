/**
 * The gate (contracts/api.md, "Gate"): REST helpers, the live feed store and
 * the small pure helpers the Interceptor cards share.
 *
 * Verdicts are made by the API from fixed rules. Nothing here decides
 * anything: these helpers only shape what the API sent for the screen.
 */
import { create } from "zustand";
import type {
  AgentListResponse,
  GateAction,
  GateActionListResponse,
  GateActionStatus,
  GateCategory,
  GateDecision,
  GateRequest,
  GateVerdict,
  IncidentSummary,
  RunAccepted,
  SignedApproval,
} from "@contracts/schemas";
import { type CallOptions, isApiError, request } from "@/lib/api";
import { registerKey, signHash } from "@/lib/keys";
import { isRulesTestSession } from "@/lib/rules";
import { wsClient } from "@/lib/ws";

/** The API's upper bound for one page of the feed. */
const FEED_LIMIT = 200;

const actionPath = (id: string) => `/api/gate/actions/${encodeURIComponent(id)}`;

export const gateApi = {
  /** Ask the gate for a verdict (the Rules screen's try-it box). */
  submit: (body: GateRequest, o?: CallOptions) => request<GateVerdict>("POST", "/api/gate", { ...o, body }),
  /** Newest first. */
  listActions: (
    params: { session_ref?: string; status?: GateActionStatus; limit?: number } = {},
    o?: CallOptions,
  ) => request<GateActionListResponse>("GET", "/api/gate/actions", { ...o, query: params }),
  getAction: (id: string, o?: CallOptions) => request<GateAction>("GET", actionPath(id), o),
  /** `body.proposal_id` is the gate action id. SQL holds go to /api/proposals/{id}/approve instead. */
  approve: (id: string, body: SignedApproval, o?: CallOptions) =>
    request<GateAction>("POST", `${actionPath(id)}/approve`, { ...o, body }),
  deny: (id: string, o?: CallOptions) => request<GateAction>("POST", `${actionPath(id)}/deny`, o),
  agents: (o?: CallOptions) => request<AgentListResponse>("GET", "/api/agents", o),
  runIncidents: (o?: CallOptions) => request<RunAccepted>("POST", "/api/incidents/run", o),
  /** 404 NOT_FOUND until the incident suite has run once. */
  lastIncidents: (o?: CallOptions) => request<IncidentSummary>("GET", "/api/incidents/last", o),
} as const;

/**
 * The body for POST /api/gate/actions/{id}/approve: the action hash signed
 * with the browser key, in the same message format as a SQL approval.
 */
export async function signGateApproval(action: GateAction): Promise<SignedApproval> {
  const hash = action.verdict.action_hash;
  if (hash === null) throw new Error("This action is not waiting for a signature.");
  const signature = await signHash(hash);
  return {
    proposal_id: action.verdict.action_id,
    action_hash: hash,
    key_id: await registerKey(),
    signature,
  };
}

// ---------------------------------------------------------------- shaping

export const GATE_CATEGORIES: readonly GateCategory[] = ["files", "shell", "leak", "mcp_tool", "sql", "other"];
export const GATE_DECISIONS: readonly GateDecision[] = ["allow", "hold", "block"];

export const CATEGORY_LABEL: Record<GateCategory, string> = {
  files: "Files",
  shell: "Shell",
  leak: "Leak",
  mcp_tool: "MCP tool",
  sql: "SQL",
  other: "Other",
};

export const DECISION_LABEL: Record<GateDecision, string> = {
  allow: "Allowed",
  hold: "Held",
  block: "Blocked",
};

export const STATUS_LABEL: Record<GateActionStatus, string> = {
  allowed: "Allowed",
  held: "Needs you",
  approved: "Approved",
  denied: "Denied",
  blocked: "Blocked",
  expired: "Expired",
};

export function isWaiting(action: GateAction): boolean {
  return action.status === "held";
}

/** Milliseconds until the hold expires; null when the action has no deadline. */
export function remainingMs(action: GateAction, now: number): number | null {
  const expires = action.verdict.expires_at;
  if (expires === null) return null;
  const at = Date.parse(expires);
  return Number.isNaN(at) ? null : at - now;
}

/** 95000 -> "1:35". Never negative. */
export function formatCountdown(remaining: number): string {
  const total = Math.max(0, Math.ceil(remaining / 1000));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

function stringArg(request: GateRequest, ...names: string[]): string | null {
  for (const name of names) {
    const value = request.args[name];
    if (typeof value === "string" && value.length > 0) return value;
  }
  return null;
}

/** The shell command of a request, when it has one. */
export function commandOf(request: GateRequest): string | null {
  return stringArg(request, "command", "cmd");
}

/** The file a request names, when it names one. */
export function pathOf(request: GateRequest): string | null {
  return stringArg(request, "file_path", "path", "notebook_path");
}

/** The raw call, for the "details" toggle: the command when there is one, else the arguments as JSON. */
export function rawCall(request: GateRequest): string {
  return commandOf(request) ?? JSON.stringify(request.args, null, 2);
}

/** Option words of a command ("-rf", "--force"), in order, without repeats. For display only. */
export function flagsOf(command: string): string[] {
  const seen = new Set<string>();
  for (const word of command.split(/\s+/)) {
    if (/^--?[A-Za-z]/.test(word)) seen.add(word.split("=")[0] ?? word);
  }
  return [...seen];
}

/** The program a command starts with ("rm", "curl"). For display only. */
export function programOf(command: string): string | null {
  const first = command.trim().split(/\s+/)[0];
  return first && first.length > 0 ? first : null;
}

/**
 * Whether a listed path looks like one of the default protected paths
 * (contracts/risk.md, `protected_paths`). The API has already decided; this
 * only picks which rows of its list to highlight.
 */
export function looksProtected(path: string): boolean {
  return path.split("/").some(
    (part) =>
      part === ".git" ||
      part === ".ssh" ||
      part === ".aws" ||
      part === ".env" ||
      part.startsWith(".env.") ||
      part.startsWith("id_rsa") ||
      part.endsWith(".pem"),
  );
}

/** "https://collector.example/upload" -> "collector.example"; anything else is returned as it is. */
export function hostOf(ref: string): string {
  try {
    return new URL(ref).host || ref;
  } catch {
    return ref;
  }
}

// ---------------------------------------------------------------- hidden sessions

/** Incident replays (api/app/gate/incidents.py) run under session refs that start with this. */
export const REPLAY_PREFIX = "inc_";

export function isReplaySession(sessionRef: string): boolean {
  return sessionRef.startsWith(REPLAY_PREFIX);
}

const SHOW_REPLAYS_KEY = "helios.interceptor.showReplays";

function readShowReplays(): boolean {
  try {
    return window.localStorage.getItem(SHOW_REPLAYS_KEY) === "1";
  } catch {
    return false;
  }
}

function writeShowReplays(on: boolean): void {
  try {
    if (on) window.localStorage.setItem(SHOW_REPLAYS_KEY, "1");
    else window.localStorage.removeItem(SHOW_REPLAYS_KEY);
  } catch {
    // Storage blocked: the toggle still works for this page.
  }
}

/**
 * Sessions kept out of the live views: the Rules screen's try-it calls always,
 * incident replays unless "Show replays" is on.
 */
export function isHiddenSession(sessionRef: string, showReplays = useGateStore.getState().showReplays): boolean {
  return isRulesTestSession(sessionRef) || (!showReplays && isReplaySession(sessionRef));
}

/**
 * Whether a live `gate.action` opens the freeze screen: a hold still waiting,
 * not SQL (a SQL hold carries its proposal and opens the SQL freeze on
 * `proposal.frozen`), from a real agent session: never a Rules try-it call or
 * an incident replay, even with replays shown.
 */
export function opensFreeze(action: GateAction): boolean {
  const ref = action.request.session_ref;
  return (
    action.verdict.decision === "hold" &&
    action.verdict.proposal_id === null &&
    action.status === "held" &&
    !isRulesTestSession(ref) &&
    !isReplaySession(ref)
  );
}

// ---------------------------------------------------------------- live feed

export type GateFeedStatus = "idle" | "loading" | "ready" | "error";

interface GateFeedState {
  byId: Record<string, GateAction>;
  status: GateFeedStatus;
  error: { code: string; message: string } | null;
  /** Ids being approved or denied right now. */
  busy: Record<string, "approving" | "denying">;
  /** The last refusal per action (BAD_SIGNATURE, EXPIRED, NOT_PENDING, HARD_POLICY). */
  refusals: Record<string, { code: string; message: string }>;
  /** Signatures the API accepted, by action id. */
  signatures: Record<string, string>;
  /** Show incident replay sessions ("inc_...") in the feed. Off by default, remembered per browser. */
  showReplays: boolean;
  setShowReplays: (on: boolean) => void;
  /** The held action on the freeze screen (non-SQL holds only). */
  freezeId: string | null;
  /** Other holds that arrived while one was on screen, oldest first. */
  freezeWaiting: string[];
  /** A new hold: on screen if nothing is, else it waits behind the one showing. */
  queueFreeze: (id: string) => void;
  /** After a decision: the newest waiting hold that is still held, or nothing. */
  nextFreeze: () => void;
  /** "Review later" / Esc: close without deciding; the holds stay in the review queue. */
  dismissFreeze: () => void;
  load: () => Promise<void>;
  upsert: (action: GateAction) => void;
  refresh: (id: string) => Promise<void>;
  approve: (id: string) => Promise<void>;
  deny: (id: string) => Promise<void>;
}

function without<T>(record: Record<string, T>, key: string): Record<string, T> {
  const { [key]: _dropped, ...rest } = record;
  return rest;
}

function refusalOf(cause: unknown): { code: string; message: string } {
  return isApiError(cause)
    ? { code: cause.code, message: cause.message }
    : { code: "NOT_SIGNED", message: cause instanceof Error ? cause.message : "Nothing was sent." };
}

export const useGateStore = create<GateFeedState>((set, get) => ({
  byId: {},
  status: "idle",
  error: null,
  busy: {},
  refusals: {},
  signatures: {},
  showReplays: readShowReplays(),
  freezeId: null,
  freezeWaiting: [],

  setShowReplays: (on) => {
    writeShowReplays(on);
    set((state) => ({
      showReplays: on,
      byId: on
        ? state.byId
        : Object.fromEntries(Object.entries(state.byId).filter(([, a]) => !isReplaySession(a.request.session_ref))),
    }));
    if (on) void get().load();
  },

  queueFreeze: (id) =>
    set((state) => {
      if (state.freezeId === id || state.freezeWaiting.includes(id)) return state;
      if (state.freezeId === null) return { freezeId: id };
      return { freezeWaiting: [...state.freezeWaiting, id] };
    }),

  nextFreeze: () =>
    set((state) => {
      const waiting = state.freezeWaiting.filter((id) => state.byId[id]?.status === "held");
      const next = waiting.at(-1) ?? null;
      return { freezeId: next, freezeWaiting: waiting.filter((id) => id !== next) };
    }),

  dismissFreeze: () => set({ freezeId: null, freezeWaiting: [] }),

  load: async () => {
    set((state) => ({ status: state.status === "ready" ? "ready" : "loading", error: null }));
    try {
      const listed = await gateApi.listActions({ limit: FEED_LIMIT }, { silent: true });
      // Try-it calls from the Rules screen are tests, not agent activity, and incident replays are
      // not live work: keep both out of the feed ("Show replays" brings the replays back).
      const actions = listed.actions.filter((a) => !isHiddenSession(a.request.session_ref, get().showReplays));
      // Rows that arrived over the socket while the list was in flight are kept.
      set((state) => ({
        status: "ready",
        byId: { ...Object.fromEntries(actions.map((a) => [a.verdict.action_id, a])), ...newerThan(state.byId, actions) },
      }));
    } catch (cause) {
      set({ status: "error", error: refusalOf(cause) });
    }
  },

  upsert: (action) => {
    // Rules-screen test calls ("rules-test-...") never enter the feed; replays ("inc_...") only when shown.
    if (isHiddenSession(action.request.session_ref, get().showReplays)) return;
    set((state) => ({ byId: { ...state.byId, [action.verdict.action_id]: action } }));
  },

  refresh: async (id) => {
    try {
      get().upsert(await gateApi.getAction(id, { silent: true }));
    } catch {
      // The next list or event brings it up to date.
    }
  },

  approve: async (id) => {
    const action = get().byId[id];
    if (!action || get().busy[id]) return;
    set((state) => ({ busy: { ...state.busy, [id]: "approving" }, refusals: without(state.refusals, id) }));
    try {
      const body = await signGateApproval(action);
      const approved = await gateApi.approve(id, body, { silent: true });
      set((state) => ({ signatures: { ...state.signatures, [id]: body.signature } }));
      get().upsert(approved);
    } catch (cause) {
      set((state) => ({ refusals: { ...state.refusals, [id]: refusalOf(cause) } }));
      // EXPIRED and NOT_PENDING mean the row on screen is stale.
      if (isApiError(cause)) void get().refresh(id);
    } finally {
      set((state) => ({ busy: without(state.busy, id) }));
    }
  },

  deny: async (id) => {
    if (get().busy[id]) return;
    set((state) => ({ busy: { ...state.busy, [id]: "denying" }, refusals: without(state.refusals, id) }));
    try {
      get().upsert(await gateApi.deny(id, { silent: true }));
    } catch (cause) {
      set((state) => ({ refusals: { ...state.refusals, [id]: refusalOf(cause) } }));
      if (isApiError(cause)) void get().refresh(id);
    } finally {
      set((state) => ({ busy: without(state.busy, id) }));
    }
  },
}));

/** Rows in `known` that the fetched list does not have (they arrived after the query ran). */
function newerThan(known: Record<string, GateAction>, fetched: GateAction[]): Record<string, GateAction> {
  const newest = fetched[0]?.created_at ?? "";
  const ids = new Set(fetched.map((a) => a.verdict.action_id));
  return Object.fromEntries(
    Object.entries(known).filter(([id, action]) => !ids.has(id) && action.created_at >= newest),
  );
}

/** The feed, newest first. */
export function sortedActions(byId: Record<string, GateAction>): GateAction[] {
  return Object.values(byId).sort(
    (a, b) => b.created_at.localeCompare(a.created_at) || b.verdict.action_id.localeCompare(a.verdict.action_id),
  );
}

let feedStarted = false;

/** Load the feed and keep it live over the WebSocket. Safe to call more than once. */
export function initGateFeed(): void {
  if (feedStarted) {
    void useGateStore.getState().load();
    return;
  }
  feedStarted = true;
  wsClient.onGate("gate.action", (event) => {
    const store = useGateStore.getState();
    store.upsert(event.data);
    // Every non-SQL hold opens the freeze screen. While the SQL freeze is up it
    // waits: the gate freeze host draws nothing until that one closes.
    if (opensFreeze(event.data)) store.queueFreeze(event.data.verdict.action_id);
  });
  wsClient.onGate("gate.updated", (event) => useGateStore.getState().upsert(event.data));
  wsClient.onReconnect(() => void useGateStore.getState().load());
  void useGateStore.getState().load();
}
