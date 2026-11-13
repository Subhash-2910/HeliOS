import { CircleNotch, LinkBreak, LinkSimple, SealCheck } from "@phosphor-icons/react";
import { Swap } from "@/components/motion/Swap";
import { formatNumber } from "@/lib/format";
import { chipBase, cn } from "@/lib/utils";

export type ChainState = "verified" | "broken" | "checking" | "unknown";

const LOOK: Record<ChainState, { label: string; className: string }> = {
  verified: { label: "Chain verified", className: "border-ok/50 bg-ok/10 text-ok" },
  broken: { label: "Chain broken", className: "border-danger/60 bg-danger/10 text-danger" },
  checking: { label: "Verifying", className: "border-line bg-bg-1 text-text-dim" },
  unknown: { label: "Chain", className: "border-line bg-bg-1 text-text-dim" },
};

export interface ChainVerifiedChipProps {
  state: ChainState;
  /** Entries checked, from GET /api/audit/verify. */
  entries?: number;
  /** First bad sequence number when the chain is broken. */
  firstBadSeq?: number;
  className?: string;
}

/** Audit hash-chain status for the top bar and the scoreboard. A new state cross-fades with a small pop. */
export function ChainVerifiedChip({ state, entries, firstBadSeq, className }: ChainVerifiedChipProps) {
  const look = LOOK[state];
  return (
    <Swap swapKey={state} className={cn(chipBase, look.className, className)}>
      {state === "verified" ? <SealCheck size={14} weight="fill" aria-hidden="true" /> : null}
      {state === "broken" ? <LinkBreak size={14} weight="bold" aria-hidden="true" /> : null}
      {state === "checking" ? (
        <CircleNotch size={14} weight="bold" className="animate-spin" aria-hidden="true" />
      ) : null}
      {state === "unknown" ? <LinkSimple size={14} weight="bold" aria-hidden="true" /> : null}
      <span>{look.label}</span>
      {state === "verified" && entries !== undefined ? (
        <span className="font-mono text-xs font-medium tabular-nums tracking-normal opacity-80">
          {formatNumber(entries)}
        </span>
      ) : null}
      {state === "broken" && firstBadSeq !== undefined ? (
        <span className="font-mono text-xs font-medium tabular-nums tracking-normal opacity-80">
          seq {formatNumber(firstBadSeq)}
        </span>
      ) : null}
    </Swap>
  );
}
