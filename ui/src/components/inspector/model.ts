/**
 * Reads what the outbound inspector shows. Neither the redacted LLM
 * payload nor a step's payload has a contract shape (they are whatever the
 * provider and the runtime recorded), so everything is read defensively and
 * anything unrecognised falls back to JSON.
 */
import type { SessionStep } from "@contracts/schemas";

type Json = Record<string, unknown>;

function isRecord(value: unknown): value is Json {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function text(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

function pretty(value: unknown): string {
  if (typeof value === "string") return value;
  try {
    return JSON.stringify(value, null, 2) ?? "";
  } catch {
    return String(value);
  }
}

export type PayloadBlockKind = "text" | "tool_call" | "tool_result" | "other";

export interface PayloadBlock {
  kind: PayloadBlockKind;
  /** Tool name, when the block is a tool call. */
  label: string | null;
  text: string;
}

export interface PayloadMessage {
  role: string;
  blocks: PayloadBlock[];
}

/** One content block: Anthropic style (`type: text | tool_use | tool_result`), else JSON. */
function readBlock(block: unknown): PayloadBlock {
  if (typeof block === "string") return { kind: "text", label: null, text: block };
  if (!isRecord(block)) return { kind: "other", label: null, text: pretty(block) };
  if (block.type === "text" && typeof block.text === "string") {
    return { kind: "text", label: null, text: block.text };
  }
  if (block.type === "tool_use") {
    return { kind: "tool_call", label: text(block.name), text: pretty(block.input ?? {}) };
  }
  if (block.type === "tool_result") {
    const content = Array.isArray(block.content)
      ? block.content.map((part) => readBlock(part).text).join("\n")
      : pretty(block.content ?? "");
    return { kind: "tool_result", label: null, text: content };
  }
  return { kind: "other", label: text(block.type), text: pretty(block) };
}

function readMessage(message: Json): PayloadMessage {
  const role = text(message.role) ?? "message";
  const blocks: PayloadBlock[] = [];
  const content = message.content;
  if (typeof content === "string") {
    if (content.length > 0) blocks.push({ kind: role === "tool" ? "tool_result" : "text", label: null, text: content });
  } else if (Array.isArray(content)) {
    blocks.push(...content.map(readBlock));
  } else if (content !== undefined && content !== null) {
    blocks.push({ kind: "other", label: null, text: pretty(content) });
  }
  // OpenAI style: tool calls sit beside the content.
  if (Array.isArray(message.tool_calls)) {
    for (const call of message.tool_calls) {
      const fn = isRecord(call) && isRecord(call.function) ? call.function : null;
      blocks.push({
        kind: "tool_call",
        label: fn ? text(fn.name) : null,
        text: fn ? pretty(fn.arguments ?? {}) : pretty(call),
      });
    }
  }
  return { role, blocks };
}

/**
 * The payload as chat messages, or null when it is not a list of messages
 * (the caller then shows it as JSON). Accepts a bare list or `{messages: []}`.
 */
export function readPayload(payload: unknown): PayloadMessage[] | null {
  const list = Array.isArray(payload) ? payload : isRecord(payload) && Array.isArray(payload.messages) ? payload.messages : null;
  if (list === null || list.length === 0 || !list.every(isRecord)) return null;
  return list.map(readMessage);
}

export function payloadJson(payload: unknown): string {
  return pretty(payload);
}

/** A model answer the API rehydrated for the local user (runtime: `text` + `text_redacted`). */
export interface RehydratedAnswer {
  ord: number;
  /** What the model wrote: vault tokens, no real values. */
  redacted: string;
  /** The same answer with PII tokens swapped back, on this machine only. */
  shown: string;
}

/** Assistant steps whose answer held tokens that were swapped back locally. */
export function rehydratedAnswers(steps: Pick<SessionStep, "ord" | "kind" | "payload">[]): RehydratedAnswer[] {
  return steps.flatMap((step) => {
    if (step.kind !== "assistant" || !isRecord(step.payload)) return [];
    const shown = text(step.payload.text);
    const redacted = text(step.payload.text_redacted);
    return shown !== null && redacted !== null ? [{ ord: step.ord, redacted, shown }] : [];
  });
}
