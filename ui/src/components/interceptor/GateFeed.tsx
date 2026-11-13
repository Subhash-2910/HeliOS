import { Database, Timer, X } from "@phosphor-icons/react";
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import type { GateAction, GateCategory, GateDecision } from "@contracts/schemas";
import { HoldToSignButton, type SignOutcome } from "@/components/freeze/HoldToSignButton";
import { CATEGORY_ICON, STATUS_STRIPE, STATUS_TONE } from "@/components/interceptor/gateLook";
import { useListMotion } from "@/components/motion/list";
import { PresenceDiv, useSwapMotion } from "@/components/motion/Swap";
import { Tag } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { formatNumber, formatTime } from "@/lib/format";
import {
  CATEGORY_LABEL,
  DECISION_LABEL,
  formatCountdown,
  GATE_CATEGORIES,
  GATE_DECISIONS,
  remainingMs,
  STATUS_LABEL,
  useGateStore,
} from "@/lib/gate";
import { useProposalStore } from "@/lib/store";
import { cn } from "@/lib/utils";

/** The clock, ticking once a second while `active`. */
export function useNow(active: boolean): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [active]);
  return now;
}

/** Under this much time left, the countdown turns to the danger colour. */
const URGENT_MS = 30_000;

export function Countdown({ action, now }: { action: GateAction; now: number }) {
  const left = remainingMs(action, now);
  if (left === null) return null;
  return (
    <span
      data-testid="gate-countdown"
      className={cn(
        "inline-flex items-center gap-1 font-mono text-sm tabular-nums",
        left <= URGENT_MS ? "text-danger" : "text-sun-orange",
      )}
      aria-label={left > 0 ? `Expires in ${formatCountdown(left)}` : "Expired"}
    >
      <Timer size={14} weight="bold" aria-hidden="true" />
      {left > 0 ? formatCountdown(left) : "expired"}
    </span>
  );
}

function QueueCard({
  action,
  now,
  selected,
  onSelect,
}: {
  action: GateAction;
  now: number;
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  const { verdict, request } = action;
  const id = verdict.action_id;
  const busy = useGateStore((s) => s.busy[id] ?? null);
  const refusal = useGateStore((s) => s.refusals[id] ?? null);
  const approve = useGateStore((s) => s.approve);
  const deny = useGateStore((s) => s.deny);
  const refresh = useGateStore((s) => s.refresh);
  const loadProposal = useProposalStore((s) => s.load);
  const openOverlay = useProposalStore((s) => s.openOverlay);
  const [opening, setOpening] = useState(false);
  const CategoryIcon = CATEGORY_ICON[verdict.category];
  const proposalId = verdict.proposal_id;
  const left = remainingMs(action, now);
  const expired = left !== null && left <= 0;

  // The API marks a hold expired lazily; ask once when the clock runs out.
  const asked = useRef(false);
  useEffect(() => {
    if (!expired || asked.current || proposalId !== null) return;
    asked.current = true;
    void refresh(id);
  }, [expired, proposalId, id, refresh]);

  // "failed": nothing reached the API (no key, storage blocked), so the button resets for another try.
  const outcome: SignOutcome | null =
    busy === "approving" ? "signing" : refusal ? (refusal.code === "NOT_SIGNED" ? "failed" : "rejected") : null;

  async function review() {
    if (proposalId === null || opening) return;
    setOpening(true);
    try {
      if (useProposalStore.getState().byId[proposalId] === undefined) await loadProposal(proposalId);
      openOverlay(proposalId);
    } catch {
      // api.ts has already shown the error toast.
    } finally {
      setOpening(false);
    }
  }

  return (
    <div
      data-testid="gate-hold"
      data-action-id={id}
      className={cn(
        "flex flex-col gap-2 rounded-card border bg-bg-1 px-3 py-2.5",
        selected ? "border-sun-orange" : "border-sun-orange/40",
      )}
    >
      <button
        type="button"
        onClick={() => onSelect(id)}
        className="flex w-full cursor-pointer items-start gap-2 text-left"
        aria-label={`Show details: ${verdict.summary}`}
      >
        <CategoryIcon size={20} className="mt-0.5 shrink-0 text-sun-orange" aria-hidden="true" />
        <span className="min-w-0 flex-1">
          <span className="block font-display text-base font-medium leading-snug text-text">{verdict.summary}</span>
          <span className="mt-0.5 flex flex-wrap items-center gap-x-3 text-sm text-text-dim">
            <span className="truncate">{request.agent.name}</span>
            <Countdown action={action} now={now} />
          </span>
        </span>
      </button>
      {refusal ? (
        <p className="m-0 text-sm text-danger" role="alert">
          <span className="font-mono">{refusal.code}</span> {refusal.message}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center gap-2" data-gate-buttons>
        {proposalId !== null ? (
          <Button variant="primary" size="sm" disabled={opening} onClick={() => void review()}>
            <Database size={14} weight="fill" aria-hidden="true" />
            Review and sign
          </Button>
        ) : (
          <>
            <HoldToSignButton
              hold
              resetKey={verdict.action_hash ?? id}
              outcome={outcome}
              disabled={expired || busy === "denying"}
              onConfirm={() => void approve(id)}
              className="h-10 min-w-52 flex-1"
            />
            <Button variant="danger" size="md" disabled={busy !== null} onClick={() => void deny(id)}>
              <X size={16} weight="bold" aria-hidden="true" />
              Deny
            </Button>
          </>
        )}
      </div>
    </div>
  );
}

export interface ReviewQueueProps {
  held: GateAction[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  /** The key that jumps to the newest hold, shown as a hint. */
  hotkey: string;
}

/** Held actions, pinned above the feed: countdown, approve (hold to sign) and deny. */
export function ReviewQueue({ held, selectedId, onSelect, hotkey }: ReviewQueueProps) {
  const now = useNow(held.length > 0);
  const appear = useSwapMotion("fade");
  if (held.length === 0) return null;
  return (
    <section
      aria-label="Review queue"
      data-testid="review-queue"
      className="flex max-h-[55%] shrink-0 flex-col border-b border-sun-orange/40 bg-sun-orange/5"
    >
      <header className="flex items-center gap-2 px-3 pb-1 pt-2">
        <h3 className="m-0 font-label text-xs font-semibold uppercase tracking-[0.1em] text-sun-orange">
          Needs you <span className="font-mono tabular-nums">{formatNumber(held.length)}</span>
        </h3>
        <span className="ml-auto text-xs text-text-dim">
          Press <kbd className="rounded border border-line bg-bg-2 px-1 font-mono text-xs text-text">{hotkey}</kbd> for
          the newest
        </span>
      </header>
      <div className="flex min-h-0 flex-col gap-2 overflow-y-auto px-3 pb-3">
        <AnimatePresence initial={false}>
          {held.map((action) => (
            <PresenceDiv
              key={action.verdict.action_id}
              initial={appear.initial}
              animate={appear.animate}
              exit={appear.exit}
              transition={appear.transition}
            >
              <QueueCard
                action={action}
                now={now}
                selected={selectedId === action.verdict.action_id}
                onSelect={onSelect}
              />
            </PresenceDiv>
          ))}
        </AnimatePresence>
      </div>
    </section>
  );
}

export interface GateFilters {
  agent: string | null;
  decision: GateDecision | null;
  category: GateCategory | null;
}

export const NO_FILTERS: GateFilters = { agent: null, decision: null, category: null };

export function matchesFilters(action: GateAction, filters: GateFilters): boolean {
  return (
    (filters.agent === null || action.request.agent.name === filters.agent) &&
    (filters.decision === null || action.verdict.decision === filters.decision) &&
    (filters.category === null || action.verdict.category === filters.category)
  );
}

const ALL = "";

function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string | null;
  options: { value: string; label: string }[];
  onChange: (value: string | null) => void;
}) {
  return (
    <select
      aria-label={label}
      value={value ?? ALL}
      onChange={(event) => onChange(event.target.value === ALL ? null : event.target.value)}
      className={cn(
        "h-8 min-w-0 flex-1 cursor-pointer rounded-chip border bg-bg-2 px-2 text-sm text-text focus:border-sun-gold/60 focus:outline-none",
        value === null ? "border-line" : "border-sun-gold/60",
      )}
    >
      <option value={ALL}>{label}: all</option>
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

function isOneOf<T extends string>(list: readonly T[], value: string | null): value is T {
  return value !== null && (list as readonly string[]).includes(value);
}

export function FilterBar({
  agents,
  filters,
  onChange,
}: {
  agents: string[];
  filters: GateFilters;
  onChange: (filters: GateFilters) => void;
}) {
  const showReplays = useGateStore((s) => s.showReplays);
  const setShowReplays = useGateStore((s) => s.setShowReplays);
  return (
    <div className="flex shrink-0 items-center gap-2 border-b border-line px-3 py-2" role="group" aria-label="Filters">
      <FilterSelect
        label="Agent"
        value={filters.agent}
        options={agents.map((name) => ({ value: name, label: name }))}
        onChange={(agent) => onChange({ ...filters, agent })}
      />
      <FilterSelect
        label="Decision"
        value={filters.decision}
        options={GATE_DECISIONS.map((d) => ({ value: d, label: DECISION_LABEL[d] }))}
        onChange={(value) => onChange({ ...filters, decision: isOneOf(GATE_DECISIONS, value) ? value : null })}
      />
      <FilterSelect
        label="Category"
        value={filters.category}
        options={GATE_CATEGORIES.map((c) => ({ value: c, label: CATEGORY_LABEL[c] }))}
        onChange={(value) => onChange({ ...filters, category: isOneOf(GATE_CATEGORIES, value) ? value : null })}
      />
      {/* Incident replays ("inc_..." sessions) stay out of the live feed unless asked for. */}
      <label
        className={cn(
          "flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-chip border bg-bg-2 px-2 text-sm whitespace-nowrap",
          showReplays ? "border-sun-gold/60 text-text" : "border-line text-text-dim",
        )}
        title="Show the incident suite's replay sessions in the feed"
      >
        <input
          type="checkbox"
          checked={showReplays}
          onChange={(event) => setShowReplays(event.target.checked)}
          className="size-3.5 cursor-pointer accent-sun-gold"
        />
        Show replays
      </label>
    </div>
  );
}

export interface FeedListProps {
  actions: GateAction[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

/** One row per action, newest first. Rows that arrive later slide in; allowed rows stay dim. */
export function FeedList({ actions, selectedId, onSelect }: FeedListProps) {
  const itemMotion = useListMotion({ layout: true });
  return (
    <ul className="m-0 list-none p-0" aria-label="Agent actions, newest first">
      {actions.map((action, index) => {
        const { verdict, request } = action;
        const quiet = action.status === "allowed";
        const selected = selectedId === verdict.action_id;
        const CategoryIcon = CATEGORY_ICON[verdict.category];
        return (
          <motion.li key={verdict.action_id} {...itemMotion(index)}>
            <button
              type="button"
              data-testid="gate-row"
              data-action-id={verdict.action_id}
              data-status={action.status}
              data-category={verdict.category}
              aria-current={selected ? "true" : undefined}
              onClick={() => onSelect(verdict.action_id)}
              className={cn(
                "flex w-full cursor-pointer items-center gap-3 border-b border-l-4 border-b-line/60 px-3 text-left hover:bg-bg-2/60",
                STATUS_STRIPE[action.status],
                quiet ? "py-1.5" : "py-2.5",
                selected && "bg-bg-2",
              )}
            >
              <CategoryIcon
                size={quiet ? 16 : 20}
                weight={quiet ? "regular" : "fill"}
                className={cn(
                  "shrink-0",
                  action.status === "blocked" ? "text-danger" : action.status === "held" ? "text-sun-orange" : "text-text-dim",
                )}
                aria-label={CATEGORY_LABEL[verdict.category]}
              />
              <span className="min-w-0 flex-1">
                <span className={cn("block truncate", quiet ? "text-sm text-text-dim" : "text-base font-medium text-text")}>
                  {verdict.summary}
                </span>
                {quiet ? null : (
                  <span className="block truncate text-sm text-text-dim">
                    {request.agent.name} · {request.tool}
                  </span>
                )}
              </span>
              {quiet ? (
                <span className="hidden shrink-0 truncate text-xs text-text-dim @md:inline">{request.agent.name}</span>
              ) : (
                <Tag tone={STATUS_TONE[action.status]}>{STATUS_LABEL[action.status]}</Tag>
              )}
              <span className="shrink-0 font-mono text-xs tabular-nums text-text-dim">{formatTime(action.created_at)}</span>
            </button>
          </motion.li>
        );
      })}
    </ul>
  );
}
