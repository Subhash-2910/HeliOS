/**
 * WebSocket client (contracts/api.md, §4.4). One connection for the app.
 * Envelope: {type, ts, session_id, data}. Events are checked against the
 * WsEvent union, logged in dev, and fanned out to typed listeners.
 * Reconnects with exponential backoff; reconnect listeners let the stores
 * refetch the open session (§5.9).
 */
import type { AnyWsEvent, GateWsEvent, GateWsEventType, WsEvent, WsEventType } from "@contracts/schemas";
import { API_BASE_URL } from "@/lib/api";

export const WS_URL: string =
  import.meta.env.VITE_WS_URL ?? `${API_BASE_URL.replace(/^http/, "ws")}/ws`;

export type WsStatus = "idle" | "connecting" | "open" | "reconnecting" | "closed";

type EventOf<K extends WsEventType> = Extract<WsEvent, { type: K }>;
type Listener<K extends WsEventType> = (event: EventOf<K>) => void;
type AnyListener = (event: WsEvent) => void;

const EVENT_TYPES: Record<WsEventType, true> = {
  "session.step": true,
  "taint.raised": true,
  "scan.finding": true,
  "llm.call": true,
  "proposal.created": true,
  "proposal.frozen": true,
  "approval.rejected": true,
  "execution.completed": true,
  "undo.completed": true,
  "workflow.replayed": true,
  "suite.progress": true,
  "suite.completed": true,
  "audit.appended": true,
};

/** Gate events (contracts/api.md, "Gate WebSocket events"): their own channel, see `onGate`. */
type GateEventOf<K extends GateWsEventType> = Extract<GateWsEvent, { type: K }>;
type GateListener = (event: GateWsEvent) => void;

const GATE_EVENT_TYPES: Record<GateWsEventType, true> = {
  "gate.action": true,
  "gate.updated": true,
  "session.labels": true,
  "incidents.progress": true,
  "incidents.done": true,
};

function isGateEvent(event: AnyWsEvent): event is GateWsEvent {
  return Object.hasOwn(GATE_EVENT_TYPES, event.type);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/** Envelope check. The `data` shape per type is trusted from the contract. */
function parseEvent(raw: unknown): AnyWsEvent | null {
  if (typeof raw !== "string") return null;
  let value: unknown;
  try {
    value = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isRecord(value)) return null;
  const { type, ts, session_id: sessionId, data } = value;
  if (typeof type !== "string") return null;
  if (!Object.hasOwn(EVENT_TYPES, type) && !Object.hasOwn(GATE_EVENT_TYPES, type)) return null;
  if (typeof ts !== "string") return null;
  if (sessionId !== null && sessionId !== undefined && typeof sessionId !== "string") return null;
  if (!isRecord(data)) return null;
  return { type, ts, session_id: sessionId ?? null, data } as unknown as AnyWsEvent;
}

const BACKOFF_BASE_MS = 500;
const BACKOFF_MAX_MS = 8000;

export class WsClient {
  private socket: WebSocket | null = null;
  private status: WsStatus = "idle";
  private attempt = 0;
  private hasOpened = false;
  private wanted = false;
  private timer: ReturnType<typeof setTimeout> | null = null;

  private readonly listeners = new Map<WsEventType, Set<AnyListener>>();
  private readonly anyListeners = new Set<AnyListener>();
  private readonly gateListeners = new Map<GateWsEventType, Set<GateListener>>();
  private readonly statusListeners = new Set<(status: WsStatus) => void>();
  private readonly reconnectListeners = new Set<() => void>();

  constructor(private readonly url: string) {}

  /** Idempotent: a second call while connected does nothing. */
  connect(): void {
    this.wanted = true;
    if (this.socket || this.timer) return;
    this.open();
  }

  close(): void {
    this.wanted = false;
    if (this.timer) {
      clearTimeout(this.timer);
      this.timer = null;
    }
    const socket = this.socket;
    this.socket = null;
    socket?.close();
    this.setStatus("closed");
  }

  getStatus(): WsStatus {
    return this.status;
  }

  on<K extends WsEventType>(type: K, listener: Listener<K>): () => void {
    const set = this.listeners.get(type) ?? new Set<AnyListener>();
    this.listeners.set(type, set);
    // Safe: dispatch only calls this set with events of this `type`.
    const wrapped = listener as unknown as AnyListener;
    set.add(wrapped);
    return () => {
      set.delete(wrapped);
    };
  }

  /**
   * Gate events are kept apart from `on` / `onAny`, so the exhaustive handlers
   * over `WsEvent` (the stores, the Lab log) never see a type they do not know.
   */
  onGate<K extends GateWsEventType>(type: K, listener: (event: GateEventOf<K>) => void): () => void {
    const set = this.gateListeners.get(type) ?? new Set<GateListener>();
    this.gateListeners.set(type, set);
    // Safe: dispatch only calls this set with events of this `type`.
    const wrapped = listener as unknown as GateListener;
    set.add(wrapped);
    return () => {
      set.delete(wrapped);
    };
  }

  onAny(listener: AnyListener): () => void {
    this.anyListeners.add(listener);
    return () => {
      this.anyListeners.delete(listener);
    };
  }

  onStatus(listener: (status: WsStatus) => void): () => void {
    this.statusListeners.add(listener);
    return () => {
      this.statusListeners.delete(listener);
    };
  }

  /** Fires when the socket opens again after a drop (not on the first open). */
  onReconnect(listener: () => void): () => void {
    this.reconnectListeners.add(listener);
    return () => {
      this.reconnectListeners.delete(listener);
    };
  }

  private open(): void {
    this.setStatus(this.hasOpened || this.attempt > 0 ? "reconnecting" : "connecting");
    let socket: WebSocket;
    try {
      socket = new WebSocket(this.url);
    } catch {
      this.scheduleReconnect();
      return;
    }
    this.socket = socket;

    socket.onopen = () => {
      if (this.socket !== socket) return;
      const isReconnect = this.hasOpened;
      this.hasOpened = true;
      this.attempt = 0;
      this.setStatus("open");
      if (import.meta.env.DEV) console.debug(`[ws] ${isReconnect ? "reconnected" : "connected"}`, this.url);
      if (isReconnect) for (const listener of this.reconnectListeners) listener();
    };

    socket.onmessage = (message: MessageEvent<unknown>) => {
      if (this.socket !== socket) return;
      const event = parseEvent(message.data);
      if (!event) {
        if (import.meta.env.DEV) console.warn("[ws] dropped a message outside the contract", message.data);
        return;
      }
      if (import.meta.env.DEV) console.debug(`[ws] ${event.type}`, event);
      if (isGateEvent(event)) {
        for (const listener of this.gateListeners.get(event.type) ?? []) listener(event);
        return;
      }
      for (const listener of this.listeners.get(event.type) ?? []) listener(event);
      for (const listener of this.anyListeners) listener(event);
    };

    socket.onclose = () => {
      if (this.socket !== socket) return;
      this.socket = null;
      if (this.wanted) this.scheduleReconnect();
    };

    // onclose always follows onerror; the reconnect is scheduled there.
    socket.onerror = () => undefined;
  }

  private scheduleReconnect(): void {
    if (!this.wanted || this.timer) return;
    this.setStatus("reconnecting");
    const ceiling = Math.min(BACKOFF_MAX_MS, BACKOFF_BASE_MS * 2 ** this.attempt);
    const delay = ceiling / 2 + Math.random() * (ceiling / 2);
    this.attempt += 1;
    this.timer = setTimeout(() => {
      this.timer = null;
      if (this.wanted) this.open();
    }, delay);
  }

  private setStatus(status: WsStatus): void {
    if (this.status === status) return;
    this.status = status;
    for (const listener of this.statusListeners) listener(status);
  }
}

export const wsClient = new WsClient(WS_URL);
