/**
 * Shared contract and helpers for the freeze overlay. Everything shown comes
 * from the ProposalRecord (report + proposal); nothing here invents a value.
 */
import { type ReactNode, useRef } from "react";
import type { LinkedImpact } from "@contracts/schemas";
import type { SignOutcome } from "@/components/freeze/HoldToSignButton";
import type { ProposalRecord } from "@/lib/store";
import { DURATION } from "@/theme/motion";

export interface FreezeOverlayProps {
  /** The proposal on screen: the frozen original, or its safer alternative. */
  record: ProposalRecord;
  /** The safer alternative, if the API has one, for the card under the original. */
  alternative: ProposalRecord | null;
  alternativeLoading?: boolean;
  /** `session.mode` or `health.mode`. */
  mode: string | null;
  /** `source_ref` of the taint event behind this proposal, e.g. "tickets.csv#4417". */
  taintRef: string | null;
  onKill: () => void;
  onUseSafer: () => void;
  onApprove: () => void;
  /** Esc or a click on the dimmed screen: close without a decision. */
  onDismiss?: () => void;
  /** False skips the entrance (dim, spring, ring, delays): the overlay is simply there. */
  intro?: boolean;
  /** Move keyboard focus into the overlay when it opens (the app overlay). */
  autoFocus?: boolean;
  /** Laid over the top edge of the overlay: the rejection banner. */
  banner?: ReactNode;
  /**
   * Shown once the proposal on screen has executed: the execution result with
   * Undo. It replaces the reasons strip, and the action bar becomes "Done".
   */
  result?: ReactNode;
  /** Increment to flash the row preview ok (undo restore). */
  restoredFlash?: number;
  /** The live signing state. Left out, the button only shows the interaction. */
  signing?: SigningState;
}

/** Where the approval of the proposal on screen stands. */
export interface SigningState {
  outcome: SignOutcome | null;
  /** This browser's signature over the current action hash, once made. */
  signature: string | null;
}

/** True while the Eye is holding the action (frozen or blocked). */
export function isHeld(record: ProposalRecord): boolean {
  return record.report.decision === "frozen" || record.report.decision === "blocked";
}

export function statementTitle(record: ProposalRecord): string {
  return `${record.report.statement_type} on ${record.report.target_table ?? "no table"}`;
}

/** The linked table that names the second big number: the cascade if there is one. */
export function primaryLinked(linked: LinkedImpact[]): LinkedImpact | null {
  return linked.find((l) => l.on_delete === "CASCADE") ?? linked[0] ?? null;
}

/** Extra words for the indicator chips, e.g. "to orders", "by #4417". */
export function chipDetail(record: ProposalRecord, taintRef: string | null): Record<string, string> {
  const detail: Record<string, string> = {};
  const cascades = record.report.linked
    .filter((l) => l.on_delete === "CASCADE" && l.rows_deleted > 0)
    .map((l) => l.table);
  if (cascades.length > 0) detail.CASCADE = `to ${cascades.join(", ")}`;
  if (taintRef) {
    const hash = taintRef.lastIndexOf("#");
    detail.TAINTED = `by ${hash >= 0 ? taintRef.slice(hash) : taintRef}`;
  }
  return detail;
}

/**
 * True while the overlay still shows the proposal it opened with. The entrance
 * delays apply only then; after "Use safer query" values change at once.
 */
export function useIntro(proposalId: string): boolean {
  const first = useRef(proposalId);
  return first.current === proposalId;
}

/** Freeze choreography start times, ms at 1x, from the overlay opening (§6.2 hero table). */
const ring = DURATION.dim;
const numbers = DURATION.freezeSettle + DURATION.numberDelay;
const chips = numbers + DURATION.numberReveal;

export const FREEZE_AT = {
  dim: 0,
  overlay: 0,
  ring,
  /** The stamp lands on the crest of the first ring pulse. */
  stamp: ring + DURATION.ringPulse / 2,
  numbers,
  dial: numbers,
  chips,
  /** After a full row of four chips. */
  beam: chips + 3 * DURATION.chipStagger + DURATION.chipIn,
} as const;
