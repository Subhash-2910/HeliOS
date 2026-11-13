import { CaretDown, ClockCounterClockwise, X } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import type { GateAction } from "@contracts/schemas";
import { BigNumber } from "@/components/BigNumber";
import { ErrorState } from "@/components/ErrorState";
import { FreezeFrame } from "@/components/freeze/FreezeFrame";
import { HoldToSignButton, type SignOutcome } from "@/components/freeze/HoldToSignButton";
import { FREEZE_AT } from "@/components/freeze/model";
import { CategoryBody, Flags } from "@/components/interceptor/GateDetail";
import { Countdown, useNow } from "@/components/interceptor/GateFeed";
import { CATEGORY_ICON, STATUS_TONE } from "@/components/interceptor/gateLook";
import { Stamp } from "@/components/Stamp";
import { Tag } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { formatBytes, formatNumber } from "@/lib/format";
import { CATEGORY_LABEL, looksProtected, rawCall, remainingMs, STATUS_LABEL } from "@/lib/gate";
import { cn } from "@/lib/utils";

export interface GateFreezeOverlayProps {
  action: GateAction;
  /** Approving or denying right now (from the gate store). */
  busy: "approving" | "denying" | null;
  /** The API's last refusal for this action (BAD_SIGNATURE, NOT_PENDING, EXPIRED, HARD_POLICY). */
  refusal: { code: string; message: string } | null;
  /** The accepted signature, once approved from this browser. */
  signature: string | null;
  /** Other holds waiting behind this one. */
  waiting: number;
  onApprove: () => void;
  onDeny: () => void;
  /** "Review later", Esc or a click on the dimmed screen: the action stays held in the queue. */
  onDismiss: () => void;
  /** The hold ran out on the clock: ask the API, which marks it expired lazily. */
  onExpired: () => void;
}

/** The headline: the effect's own words with the size, "Deletes 232 files (116.9 KB)", else the verdict. */
function headline(action: GateAction): string {
  const effect = action.verdict.effect;
  if (!effect || effect.summary.length === 0) return action.verdict.summary;
  const bytes = effect.counts.bytes;
  return bytes === undefined ? effect.summary : `${effect.summary} (${formatBytes(bytes)})`;
}

/** The first count that is not a size, for the hero figure. */
function heroCount(action: GateAction): [string, number] | null {
  const entries = Object.entries(action.verdict.effect?.counts ?? {});
  return entries.find(([key]) => key !== "bytes") ?? null;
}

/** The paths a file or shell hold would touch, protected ones (.git, .env) first. */
function PathLists({ action }: { action: GateAction }) {
  const effect = action.verdict.effect;
  if (!effect || effect.items.length === 0) return null;
  const guarded = effect.items.filter(looksProtected);
  const rest = effect.items.filter((item) => !looksProtected(item));
  return (
    <div className="flex min-h-0 flex-col gap-3">
      {guarded.length > 0 ? (
        <div data-testid="freeze-protected">
          <p className="m-0 mb-1 font-label text-xs font-semibold uppercase tracking-[0.1em] text-danger">
            Protected <span className="font-mono tabular-nums">{formatNumber(guarded.length)}</span>
          </p>
          <ul className="m-0 list-none overflow-hidden rounded-chip border border-danger/40 bg-danger/10 p-0 font-mono text-sm">
            {guarded.map((item, index) => (
              <li
                key={`${index}:${item}`}
                data-protected="true"
                className="flex items-center gap-2 border-b border-danger/20 px-3 py-1 text-danger last:border-b-0"
              >
                <span className="min-w-0 flex-1 truncate" title={item}>
                  {item}
                </span>
                <span className="shrink-0 font-label text-xs font-semibold uppercase">Protected</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {rest.length > 0 ? (
        <div className="flex min-h-0 flex-col" data-testid="freeze-paths">
          <p className="m-0 mb-1 font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">
            {guarded.length > 0 ? "And" : "Paths"} <span className="font-mono tabular-nums">{formatNumber(rest.length)}</span>
            {effect.truncated ? " shown, there are more" : ""}
          </p>
          <ul className="m-0 min-h-0 list-none overflow-y-auto rounded-chip border border-line bg-bg-0 p-0 font-mono text-sm">
            {rest.map((item, index) => (
              <li key={`${index}:${item}`} className="truncate border-b border-line/60 px-3 py-1 text-text last:border-b-0" title={item}>
                {item}
              </li>
            ))}
          </ul>
        </div>
      ) : effect.truncated ? (
        <p className="m-0 text-sm text-text-dim">There are more than these.</p>
      ) : null}
    </div>
  );
}

/** Stamps are exactly four words (§6.4): approved is VERIFIED, denied is REJECTED; expiry has only its tag. */
function OutcomeMark({ action }: { action: GateAction }) {
  return (
    <span className="flex items-center gap-3" data-testid="freeze-outcome" data-status={action.status}>
      {action.status === "approved" ? <Stamp kind="VERIFIED" size="lg" /> : null}
      {action.status === "denied" ? <Stamp kind="REJECTED" size="lg" /> : null}
      <Tag tone={STATUS_TONE[action.status]}>{STATUS_LABEL[action.status]}</Tag>
    </span>
  );
}

/**
 * The freeze screen for a held action that is not SQL: a file wipe, a shell
 * command, a held MCP call or outbound request, a command HeliOS can't read.
 * Same frame and moment as the SQL freeze; the content is the gate verdict:
 * what it would do, in large type, the protected paths first, who asked, the
 * hold countdown, and Deny or hold to sign through the gate's own calls.
 */
export function GateFreezeOverlay({
  action,
  busy,
  refusal,
  signature,
  waiting,
  onApprove,
  onDeny,
  onDismiss,
  onExpired,
}: GateFreezeOverlayProps) {
  const { verdict, request } = action;
  const held = action.status === "held";
  const now = useNow(held);
  const left = remainingMs(action, now);
  const expired = left !== null && left <= 0;
  const [details, setDetails] = useState(false);
  const CategoryIcon = CATEGORY_ICON[verdict.category];
  const title = headline(action);
  const hero = heroCount(action);
  const bytes = verdict.effect?.counts.bytes;
  const fileLike = (verdict.category === "files" || verdict.category === "shell") && (verdict.effect?.items.length ?? 0) > 0;

  const asked = useRef(false);
  useEffect(() => {
    if (!expired || !held || asked.current) return;
    asked.current = true;
    onExpired();
  }, [expired, held, onExpired]);

  // Same mapping as the review queue: "failed" means nothing reached the API, so the button resets.
  const outcome: SignOutcome | null =
    action.status === "approved"
      ? "signed"
      : busy === "approving"
        ? "signing"
        : refusal
          ? refusal.code === "NOT_SIGNED"
            ? "failed"
            : "rejected"
          : null;

  return (
    <FreezeFrame label={`Frozen: ${verdict.summary}`} safe={action.status === "approved"} autoFocus onDismiss={onDismiss}>
      <div
        className="grid h-full grid-cols-[404px_1fr] grid-rows-[minmax(0,1fr)_auto]"
        data-testid="gate-freeze"
        data-action-id={verdict.action_id}
        data-category={verdict.category}
      >
        {/* Same short-window rule as the SQL freeze: tighten, then scroll, never paint over the action bar. */}
        <aside className="relative isolate flex min-h-0 flex-col gap-4 overflow-y-auto overflow-x-hidden border-r border-line p-6 [@media(max-height:699px)]:gap-2 [@media(max-height:699px)]:py-3">
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 -z-10 bg-linear-to-b from-danger/15 to-transparent" />
          <div className="flex h-11 shrink-0 items-center gap-3">
            {held ? <Stamp kind="FROZEN" size="lg" delay={FREEZE_AT.stamp} /> : <OutcomeMark action={action} />}
            <span className="ml-auto inline-flex items-center gap-1.5 font-label text-sm font-semibold uppercase tracking-[0.08em] text-text-dim">
              <CategoryIcon size={16} aria-hidden="true" />
              {CATEGORY_LABEL[verdict.category]}
            </span>
          </div>
          <h2
            className={cn("m-0 font-display font-medium leading-tight text-text wrap-anywhere", title.length > 32 ? "text-xl" : "text-2xl")}
            data-testid="freeze-headline"
          >
            {title}
          </h2>
          {title !== verdict.summary ? <p className="m-0 text-base text-text-dim">{verdict.summary}</p> : null}

          {hero ? (
            <div className="flex shrink-0 flex-col gap-1.5">
              <BigNumber
                value={hero[1]}
                label={hero[0].replaceAll("_", " ")}
                size="hero"
                tone="danger"
                delay={FREEZE_AT.numbers}
              />
              {bytes !== undefined ? (
                <span className="font-mono text-sm tabular-nums text-text-dim">{formatBytes(bytes)} in all</span>
              ) : null}
            </div>
          ) : null}

          <dl className="m-0 grid shrink-0 grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            <dt className="text-text-dim">Agent</dt>
            <dd className="m-0 truncate text-text">{request.agent.name}</dd>
            <dt className="text-text-dim">Session</dt>
            <dd className="m-0 truncate font-mono text-text" title={request.session_ref}>
              {request.session_ref}
            </dd>
            {verdict.expires_at !== null ? (
              <>
                <dt className="text-text-dim">Waits</dt>
                <dd className="m-0">{held ? <Countdown action={action} now={now} /> : <span className="text-text-dim">decided</span>}</dd>
              </>
            ) : null}
          </dl>

          <div className="mt-auto shrink-0">
            <Flags flags={verdict.flags} />
          </div>
        </aside>

        <div className="relative flex min-h-0 min-w-0 flex-col gap-4 overflow-y-auto p-6 [@media(max-height:699px)]:py-3">
          {refusal ? <ErrorState code={refusal.code} message={refusal.message} className="shrink-0" /> : null}
          {fileLike ? <PathLists action={action} /> : <div className="flex flex-col gap-4"><CategoryBody action={action} /></div>}
          <div className="shrink-0">
            <button
              type="button"
              aria-expanded={details}
              onClick={() => setDetails((value) => !value)}
              className="flex cursor-pointer items-center gap-2 py-1 font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim hover:text-text"
            >
              <CaretDown size={14} weight="bold" className={cn("transition-transform", details ? "" : "-rotate-90")} aria-hidden="true" />
              Details
            </button>
            {details ? (
              <pre
                data-testid="freeze-raw"
                className="m-0 mt-1 max-h-40 overflow-auto whitespace-pre-wrap break-all rounded-chip border border-line bg-bg-0 px-3 py-2 font-mono text-sm leading-6 text-text"
              >
                {rawCall(request)}
              </pre>
            ) : null}
          </div>
        </div>

        <div className="col-span-2 flex items-center gap-3 border-t border-line bg-bg-2 px-6 py-3">
          <Button variant="danger" size="lg" disabled={!held || busy !== null} onClick={onDeny}>
            <X size={18} weight="bold" aria-hidden="true" />
            Deny
          </Button>
          <Button variant="ghost" size="lg" onClick={onDismiss}>
            <ClockCounterClockwise size={18} aria-hidden="true" />
            Review later
          </Button>
          {waiting > 0 ? (
            <span className="text-sm text-text-dim" data-testid="freeze-waiting">
              <span className="font-mono tabular-nums">{formatNumber(waiting)}</span> more waiting
            </span>
          ) : null}
          <span className="ml-auto flex shrink-0 items-center gap-3">
            <HoldToSignButton
              hold
              resetKey={verdict.action_hash ?? verdict.action_id}
              outcome={outcome}
              signature={signature}
              disabled={!held || expired || busy === "denying"}
              onConfirm={onApprove}
            />
          </span>
        </div>
      </div>
    </FreezeFrame>
  );
}
