import { Biohazard, ChatsCircle, Database } from "@phosphor-icons/react";
import { motion } from "framer-motion";
import type { ReactNode } from "react";
import type { TaintRaisedData } from "@contracts/schemas";
import { statementTitle } from "@/components/freeze/model";
import { middleTruncate } from "@/lib/format";
import { type ProposalRecord, useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, secs } from "@/theme/motion";

function sourceLabel(taint: TaintRaisedData): string {
  return taint.source_ref.includes(taint.filename) ? taint.source_ref : `${taint.filename} ${taint.source_ref}`;
}

function Pill({
  index,
  tone,
  caption,
  shrink = false,
  children,
}: {
  index: number;
  tone: string;
  caption: string;
  /** Let this pill give up width (its text truncates) so the chain stays on one line. */
  shrink?: boolean;
  children: ReactNode;
}) {
  const { reduced } = useMotionSettings();
  return (
    <motion.li
      className={cn("flex min-w-0 items-center", shrink ? "shrink" : "shrink-0")}
      initial={{ opacity: 0, x: reduced ? 0 : -8 }}
      animate={{ opacity: 1, x: 0 }}
      transition={{
        duration: secs(reduced ? DURATION.reducedFade : DURATION.chipIn),
        delay: secs(reduced ? 0 : index * DURATION.chipStagger),
        ease: EASE.out,
      }}
    >
      {index > 0 ? <span className="h-px w-4 shrink-0 bg-sun-pink/60" aria-hidden="true" /> : null}
      <span className={cn("flex min-w-0 flex-col gap-0.5 rounded-card border px-3 py-1.5", tone)}>
        <span className="truncate font-label text-xs font-semibold uppercase leading-none tracking-[0.1em] opacity-80">
          {caption}
        </span>
        <span className="flex min-w-0 items-center gap-1.5 text-sm font-medium leading-5">{children}</span>
      </span>
    </motion.li>
  );
}

export interface TaintChainProps {
  /** `taint.raised` events of the open session, oldest first. */
  taint: TaintRaisedData[];
  sessionId: string | null;
  /** The proposal the tainted session produced, once there is one. */
  proposal: ProposalRecord | null;
  onOpenProposal?: (id: string) => void;
  className?: string;
}

/**
 * How untrusted content reached a write: source -> session -> proposal, as
 * three linked pills. Renders nothing until the first taint event.
 */
export function TaintChain({ taint, sessionId, proposal, onOpenProposal, className }: TaintChainProps) {
  const first = taint[0];
  if (!first) return null;
  const tainted = "border-sun-pink/50 bg-sun-pink/10 text-sun-pink";

  return (
    <ol className={cn("m-0 flex list-none items-center p-0", className)} aria-label="Taint chain">
      <Pill index={0} tone={tainted} caption="Untrusted source">
        <Biohazard size={14} weight="bold" className="shrink-0" aria-hidden="true" />
        <span className="truncate font-mono text-text" title={first.reason}>
          {sourceLabel(first)}
        </span>
        {taint.length > 1 ? <span className="shrink-0 text-text-dim">+{taint.length - 1}</span> : null}
      </Pill>
      <Pill index={1} tone={tainted} caption="Session tainted">
        <ChatsCircle size={14} weight="bold" className="shrink-0" aria-hidden="true" />
        <span className="font-mono text-text">{sessionId ? middleTruncate(sessionId, 5, 4) : "this session"}</span>
      </Pill>
      {proposal ? (
        <Pill index={2} tone={tainted} caption={`Proposal ${proposal.proposal.status}`} shrink>
          <Database size={14} weight="bold" className="shrink-0" aria-hidden="true" />
          {onOpenProposal ? (
            <button
              type="button"
              onClick={() => onOpenProposal(proposal.proposal.id)}
              className="min-w-0 cursor-pointer truncate border-0 bg-transparent p-0 text-sm font-medium text-text underline-offset-2 hover:underline"
            >
              {statementTitle(proposal)}
            </button>
          ) : (
            <span className="truncate text-text">{statementTitle(proposal)}</span>
          )}
        </Pill>
      ) : (
        <Pill index={2} tone="border-dashed border-line text-text-dim" caption="Proposal">
          <span>none yet</span>
        </Pill>
      )}
    </ol>
  );
}
