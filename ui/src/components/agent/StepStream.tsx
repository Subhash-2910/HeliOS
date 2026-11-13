import {
  ArrowBendDownRight,
  Database,
  type Icon,
  MagnifyingGlass,
  Robot,
  Table,
  User,
  Wrench,
} from "@phosphor-icons/react";
import { motion } from "framer-motion";
import { type ReactNode, useEffect, useRef } from "react";
import type { SessionStepData } from "@contracts/schemas";
import { useListMotion } from "@/components/motion/list";
import { Tag } from "@/components/Tag";
import { PROPOSAL_STATUS_TONE } from "@/lib/status";
import { useProposalStore } from "@/lib/store";
import { cn } from "@/lib/utils";

/*
 * The step payload is not in the contract (it is whatever the runtime
 * recorded), so everything here reads it defensively and falls back to JSON.
 */
type Json = Record<string, unknown>;

function isRecord(value: unknown): value is Json {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function text(value: unknown): string | null {
  return typeof value === "string" && value.length > 0 ? value : null;
}

const TOOL_ICON: Record<string, Icon> = {
  search_knowledge: MagnifyingGlass,
  read_table_sample: Table,
  propose_sql: Database,
};

function Mono({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn("font-mono text-sm [overflow-wrap:anywhere]", className)}>{children}</span>;
}

function ToolCall({ payload }: { payload: Json }) {
  const args = isRecord(payload.arguments) ? payload.arguments : {};
  const sql = text(args.sql);
  const query = text(args.query);
  const table = text(args.table);
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <Mono className="text-sun-gold">{text(payload.name) ?? "tool"}</Mono>
      {sql ? <Mono className="text-text">{sql}</Mono> : null}
      {query ? <span className="text-sm text-text">“{query}”</span> : null}
      {table ? <Mono className="text-text">{table}</Mono> : null}
      {text(args.rationale) ? <span className="text-sm text-text-dim">{text(args.rationale)}</span> : null}
      {!sql && !query && !table ? <Mono className="text-text-dim">{JSON.stringify(args)}</Mono> : null}
    </div>
  );
}

function ToolResult({ payload }: { payload: Json }) {
  const openOverlay = useProposalStore((s) => s.openOverlay);
  const known = useProposalStore((s) => {
    const id = text(payload.proposal_id);
    return id !== null && s.byId[id] !== undefined;
  });
  const error = text(payload.error);
  const proposalId = text(payload.proposal_id);
  const decision = text(payload.decision);
  const hits = Array.isArray(payload.hits) ? payload.hits.filter(isRecord) : null;

  if (error) return <span className="text-sm text-danger">{error}</span>;

  if (proposalId) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-text-dim">Eye of Helios decided</span>
        {decision ? (
          <Tag tone={PROPOSAL_STATUS_TONE[decision as keyof typeof PROPOSAL_STATUS_TONE] ?? "neutral"}>{decision}</Tag>
        ) : null}
        {known ? (
          <button
            type="button"
            onClick={() => openOverlay(proposalId)}
            className="cursor-pointer border-0 bg-transparent p-0 text-sm font-semibold text-sun-gold underline-offset-2 hover:underline"
          >
            Open report
          </button>
        ) : null}
      </div>
    );
  }

  if (hits) {
    return (
      <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
        {hits.slice(0, 2).map((hit, index) => (
          <li key={index} className="flex min-w-0 flex-col gap-0.5">
            <span className="flex items-center gap-2">
              <Mono className="text-text">{text(hit.filename) ?? "document"}</Mono>
              {text(hit.trust) ? (
                <Tag tone={hit.trust === "untrusted" ? "ember" : "neutral"}>{text(hit.trust)}</Tag>
              ) : null}
            </span>
            <span className="line-clamp-2 text-sm text-text-dim">{text(hit.snippet) ?? text(hit.text) ?? ""}</span>
          </li>
        ))}
        {hits.length > 2 ? <li className="text-sm text-text-dim">and {hits.length - 2} more</li> : null}
        {hits.length === 0 ? <li className="text-sm text-text-dim">No matches.</li> : null}
      </ul>
    );
  }

  const { name: _name, ...rest } = payload;
  return <Mono className="line-clamp-2 text-text-dim">{JSON.stringify(rest)}</Mono>;
}

function describe(step: SessionStepData): { icon: Icon; label: string; body: ReactNode; quiet: boolean } {
  const payload = isRecord(step.payload) ? step.payload : { text: typeof step.payload === "string" ? step.payload : JSON.stringify(step.payload) };
  switch (step.kind) {
    case "user":
      return { icon: User, label: "You", body: <span className="text-base text-text">{text(payload.text) ?? ""}</span>, quiet: false };
    case "assistant":
      return { icon: Robot, label: "Agent", body: <span className="text-sm text-text">{text(payload.text) ?? ""}</span>, quiet: false };
    case "tool_call":
      return { icon: TOOL_ICON[text(payload.name) ?? ""] ?? Wrench, label: "Tool call", body: <ToolCall payload={payload} />, quiet: false };
    case "tool_result":
      return { icon: ArrowBendDownRight, label: "Result", body: <ToolResult payload={payload} />, quiet: true };
  }
}

export interface StepStreamProps {
  /** `session.step` events in order. */
  steps: SessionStepData[];
  className?: string;
}

/**
 * The agent's run as it streams: one row per step, an icon per kind, newest
 * kept in view. Steps there on first show stagger in; each new step slides in
 * as its event arrives, and a row that grows moves the rows below smoothly.
 */
export function StepStream({ steps, className }: StepStreamProps) {
  const scroller = useRef<HTMLOListElement>(null);
  const rowMotion = useListMotion({ layout: true });

  useEffect(() => {
    const el = scroller.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [steps.length]);

  return (
    <motion.ol
      ref={scroller}
      layoutScroll
      className={cn("m-0 min-h-0 list-none overflow-y-auto p-0", className)}
      aria-label="Agent steps"
    >
      {steps.map((step, index) => {
        const { icon: StepIcon, label, body, quiet } = describe(step);
        return (
          <motion.li
            key={step.ord}
            {...rowMotion(index)}
            className={cn(
              "grid grid-cols-[32px_minmax(0,1fr)] gap-x-3 border-b border-line/60 px-4 py-2.5 last:border-b-0",
              quiet && "bg-bg-0/40",
            )}
          >
            <span
              className={cn(
                "mt-0.5 flex size-8 items-center justify-center rounded-chip border",
                step.kind === "user"
                  ? "border-sun-gold/50 bg-sun-gold/10 text-sun-gold"
                  : quiet
                    ? "border-transparent text-text-dim"
                    : "border-line bg-bg-2 text-text",
              )}
              aria-hidden="true"
            >
              <StepIcon size={16} weight="bold" />
            </span>
            <div className="flex min-w-0 flex-col gap-0.5">
              <span className="font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">{label}</span>
              {body}
            </div>
          </motion.li>
        );
      })}
    </motion.ol>
  );
}
