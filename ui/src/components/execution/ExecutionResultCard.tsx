import { ArrowCounterClockwise, CheckCircle, CircleNotch, Signature } from "@phosphor-icons/react";
import { motion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import type { Execution } from "@contracts/schemas";
import { BigNumber } from "@/components/BigNumber";
import { ErrorState } from "@/components/ErrorState";
import { UndoFailureNote } from "@/components/execution/UndoFailureNote";
import { Swap } from "@/components/motion/Swap";
import { Stamp } from "@/components/Stamp";
import { Button } from "@/components/ui/button";
import { formatDuration, formatNumber, middleTruncate } from "@/lib/format";
import { type UndoFailure, useMotionSettings, useProposalStore, useSystemStore } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, secs } from "@/theme/motion";

/** Past tense for the headline; anything else reads "affected". */
const VERB: Record<string, string> = {
  DELETE: "deleted",
  UPDATE: "updated",
  INSERT: "inserted",
};

/** The table the headline counts: the statement's target if it was touched, else the first one. */
function headlineTable(counts: Record<string, number>, target: string | null): string | null {
  if (target !== null && target in counts) return target;
  return Object.keys(counts)[0] ?? null;
}

export interface ExecutionResultCardProps {
  execution: Execution;
  /** `report.statement_type` and `report.target_table` of the executed proposal. */
  statementType: string | null;
  targetTable: string | null;
  /** Live row count of the target table (top bar value), or null if unknown. */
  liveCount: number | null;
  /** Rows the undo put back, per table; null until it is undone (or if the API did not say). */
  restored: Record<string, number> | null;
  undoing?: boolean;
  /** The signature that approved it, if this browser made it. */
  signature?: string | null;
  failure?: UndoFailure | null;
  onUndo: () => void;
  className?: string;
}

/**
 * What an approved action did, with Undo (§6.2 Undo restore). After the undo:
 * the card flashes ok, the counters roll back with the top bar, and the
 * RESTORED stamp lands once they settle. Committed -> undone cross-fades the
 * card's border and wash, the Undo button into the stamp, and the status line.
 */
export function ExecutionResultCard({
  execution,
  statementType,
  targetTable,
  liveCount,
  restored,
  undoing = false,
  signature = null,
  failure = null,
  onUndo,
  className,
}: ExecutionResultCardProps) {
  const { reduced } = useMotionSettings();
  const undone = execution.status === "undone";
  const committed = execution.status === "committed";

  // The flash and the stamp play when the card sees the undo happen, not when
  // it mounts on something that was undone earlier.
  const wasUndone = useRef(undone);
  const [justRestored, setJustRestored] = useState(false);
  useEffect(() => {
    if (undone && !wasUndone.current) setJustRestored(true);
    wasUndone.current = undone;
  }, [undone]);

  const affected = execution.rows_affected ?? {};
  const counts = undone ? (restored ?? affected) : affected;
  // An execution that touched nothing has empty counts: still name the target, with 0.
  const table = headlineTable(counts, targetTable) ?? targetTable;
  const rows = table === null ? null : (counts[table] ?? 0);
  const others = Object.entries(counts).filter(([name, value]) => name !== table && value > 0);
  const verb = undone ? "restored" : (VERB[statementType ?? ""] ?? "affected");

  if (!committed && !undone) {
    return (
      <ErrorState
        code={`EXECUTION ${execution.status.toUpperCase()}`}
        message={execution.error ?? "The statement did not commit. Nothing was changed."}
        {...(className === undefined ? {} : { className })}
      />
    );
  }

  return (
    <section
      aria-label="Execution result"
      // The 1 px border is drawn by the two layers below (padding + 1 px keeps the layout).
      className={cn("relative flex flex-col gap-3 overflow-hidden rounded-card px-[17px] py-[13px]", className)}
    >
      {(["committed", "undone"] as const).map((look) => (
        <motion.div
          key={look}
          aria-hidden="true"
          className={cn(
            "pointer-events-none absolute inset-0 rounded-[inherit] border",
            look === "undone" ? "border-ok/40 bg-ok/5" : "border-line bg-bg-2",
          )}
          initial={false}
          animate={{ opacity: (look === "undone") === undone ? 1 : 0 }}
          transition={{ duration: secs(reduced ? DURATION.reducedFade : DURATION.colourShift), ease: EASE.out }}
        />
      ))}
      {justRestored && !reduced ? (
        <motion.div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-ok"
          initial={{ opacity: 0 }}
          animate={{ opacity: [0, 0.3, 0] }}
          transition={{ duration: secs(DURATION.undoFlash), ease: EASE.out }}
        />
      ) : null}

      <div className="relative flex items-center gap-6">
        <BigNumber
          value={rows}
          label={`${table ?? "rows"} rows ${verb}`}
          size="md"
          tone={undone ? "ok" : "default"}
          reveal={false}
        />
        <span className="h-10 w-px shrink-0 bg-line" aria-hidden="true" />
        <BigNumber
          value={liveCount}
          label={`${targetTable ?? table ?? "rows"} now`}
          size="md"
          tone={undone ? "ok" : "gold"}
          reveal={false}
        />

        <div className="ml-auto flex shrink-0 items-center gap-3">
          {/* The Undo button fades out; the stamp is already there, landing once the counters settle. */}
          <Swap swapKey={undone ? "undone" : "committed"} variant="fade" className="inline-flex">
            {undone ? (
              <Stamp
                kind="RESTORED"
                // Lands once the counters have rolled back.
                delay={justRestored ? DURATION.numberReveal : 0}
                animate={justRestored}
              />
            ) : (
              <Button variant="secondary" size="lg" onClick={onUndo} disabled={undoing}>
                {undoing ? (
                  <CircleNotch size={18} className="animate-spin" aria-hidden="true" />
                ) : (
                  <ArrowCounterClockwise size={18} weight="bold" aria-hidden="true" />
                )}
                Undo
              </Button>
            )}
          </Swap>
        </div>
      </div>

      <p className="relative m-0 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-xs text-text-dim">
        <Swap swapKey={undone ? "undone" : "committed"} variant="fade" className="inline-flex items-center gap-1.5">
          <CheckCircle size={14} weight="fill" className={undone ? "text-ok" : "text-text-dim"} aria-hidden="true" />
          {undone
            ? "Undone"
            : `Committed${execution.duration_ms !== null ? ` in ${formatDuration(execution.duration_ms)}` : ""}`}
        </Swap>
        {others.map(([name, value]) => (
          <span key={name} className="tabular-nums">
            {name} {formatNumber(value)}
          </span>
        ))}
        {signature ? (
          // Violet marks the signature on the icon; the text stays readable on bg-2 (violet is 4.35:1 there).
          <span className="inline-flex items-center gap-1.5 text-text" title={signature}>
            <Signature size={14} weight="bold" className="text-violet" aria-hidden="true" />
            signed {middleTruncate(signature)}
          </span>
        ) : null}
        <span className="ml-auto">{execution.id}</span>
      </p>

      {failure ? <UndoFailureNote failure={failure} /> : null}
    </section>
  );
}

export interface ExecutionResultProps {
  executionId: string;
  statementType: string | null;
  targetTable: string | null;
  className?: string;
}

/** The card wired to the stores: live count from the top bar, undo through the API. */
export function ExecutionResult({ executionId, statementType, targetTable, className }: ExecutionResultProps) {
  const execution = useProposalStore((s) => s.executions[executionId] ?? null);
  const restored = useProposalStore((s) => s.restored[executionId] ?? null);
  const undoing = useProposalStore((s) => s.undoingId === executionId);
  const failure = useProposalStore((s) => s.undoFailures[executionId] ?? null);
  const signature = useProposalStore((s) => {
    const proposalId = s.executions[executionId]?.proposal_id;
    return proposalId ? (s.signatures[proposalId] ?? null) : null;
  });
  const undo = useProposalStore((s) => s.undo);
  const liveCount = useSystemStore((s) => (targetTable === null ? null : (s.counts[targetTable] ?? null)));

  if (!execution) return null;
  return (
    <ExecutionResultCard
      execution={execution}
      statementType={statementType}
      targetTable={targetTable}
      liveCount={liveCount}
      restored={restored}
      undoing={undoing}
      signature={signature}
      failure={failure}
      onUndo={() => void undo(executionId)}
      {...(className === undefined ? {} : { className })}
    />
  );
}
