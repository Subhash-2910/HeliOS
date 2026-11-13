/**
 * Agents tab and Scoreboard incidents: REST helpers and two small stores.
 * Live data arrives over the gate WebSocket events (session.labels,
 * incidents.progress, incidents.done). Numbers come only from the API.
 */
import type {
  AgentListResponse,
  AgentSummary,
  GateActionListResponse,
  IncidentProgressData,
  IncidentSummary,
  RunAccepted,
} from "@contracts/schemas";
import { create } from "zustand";
import { API_BASE_URL, ApiError, type ApiErrorCode } from "@/lib/api";
import { isHiddenSession } from "@/lib/gate";
import { wsClient } from "@/lib/ws";

interface ErrorBody {
  error?: { code?: string; message?: string };
}

/** A small JSON call. Failures throw ApiError; the screens render them, so no toast. */
async function call<T>(method: "GET" | "POST", path: string, query?: Record<string, string>): Promise<T> {
  const url = new URL(`${API_BASE_URL}${path}`);
  for (const [key, value] of Object.entries(query ?? {})) url.searchParams.set(key, value);
  let response: Response;
  try {
    response = await fetch(url.toString(), { method });
  } catch {
    throw new ApiError("NETWORK", "The HeliOS API is not reachable.", 0);
  }
  const text = await response.text();
  let payload: unknown = null;
  try {
    payload = text ? JSON.parse(text) : null;
  } catch {
    throw new ApiError("BAD_RESPONSE", "The API sent a response that is not JSON.", response.status);
  }
  if (!response.ok) {
    const body = (payload ?? {}) as ErrorBody;
    const code = (body.error?.code ?? "BAD_RESPONSE") as ApiErrorCode;
    throw new ApiError(code, body.error?.message ?? `The API answered ${response.status}.`, response.status);
  }
  return payload as T;
}

export const gateAgentsApi = {
  listAgents: () => call<AgentListResponse>("GET", "/api/agents"),
  agentActions: (sessionRef: string, limit = 20) =>
    call<GateActionListResponse>("GET", "/api/gate/actions", { session_ref: sessionRef, limit: String(limit) }),
  runIncidents: () => call<RunAccepted>("POST", "/api/incidents/run"),
  incidentsLast: () => call<IncidentSummary>("GET", "/api/incidents/last"),
};

// ---------------------------------------------------------------------------
// agents
// ---------------------------------------------------------------------------

interface AgentsState {
  agents: AgentSummary[];
  loaded: boolean;
  load: () => Promise<void>;
  upsert: (agent: AgentSummary) => void;
}

function byRecent(a: AgentSummary, b: AgentSummary): number {
  return b.last_seen.localeCompare(a.last_seen);
}

export const useAgentsStore = create<AgentsState>((set) => ({
  agents: [],
  loaded: false,
  load: async () => {
    const { agents } = await gateAgentsApi.listAgents();
    // Rules try-it sessions ("rules-test-...") are tests and incident replays ("inc_...") are not live agents: hide them.
    set({ agents: agents.filter((a) => !isHiddenSession(a.session_ref)).sort(byRecent), loaded: true });
  },
  upsert: (agent) =>
    set((s) => isHiddenSession(agent.session_ref) ? s : ({
      agents: [...s.agents.filter((a) => a.session_ref !== agent.session_ref), agent].sort(byRecent),
      loaded: true,
    })),
}));

// ---------------------------------------------------------------------------
// incidents
// ---------------------------------------------------------------------------

interface IncidentsState {
  running: boolean;
  progress: IncidentProgressData[];
  summary: IncidentSummary | null;
  run: () => Promise<void>;
  loadLast: () => Promise<void>;
}

export const useIncidentsStore = create<IncidentsState>((set) => ({
  running: false,
  progress: [],
  summary: null,
  run: async () => {
    set({ running: true, progress: [], summary: null });
    try {
      await gateAgentsApi.runIncidents();
    } catch (error) {
      set({ running: false });
      throw error;
    }
  },
  loadLast: async () => {
    try {
      set({ summary: await gateAgentsApi.incidentsLast() });
    } catch (error) {
      // 404 means no run yet: the empty state.
      if (error instanceof ApiError && error.status === 404) return;
      throw error;
    }
  },
}));

wsClient.onGate("session.labels", (event) => useAgentsStore.getState().upsert(event.data));
wsClient.onGate("incidents.progress", (event) =>
  useIncidentsStore.setState((s) => ({ running: true, progress: [...s.progress, event.data] })));
wsClient.onGate("incidents.done", (event) => useIncidentsStore.setState({ running: false, summary: event.data }));
