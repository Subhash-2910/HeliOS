import { ArrowCounterClockwise, CheckCircle, CircleNotch } from "@phosphor-icons/react";
import { motion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import type { Execution } from "@contracts/schemas";
import { BigNumber } from "@/components/BigNumber";
import { ErrorState } from "@/components/ErrorState";
import { Stamp } from "@/components/Stamp";
import { Button } from "@/components/ui/button";
import { formatDuration, formatNumber } from "@/lib/format";
import { type UndoFailure, useMotionSettings, useProposalStore, useSystemStore } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, secs } from "@/theme/motion";

/** Past tense for the headline; anything else reads "affected". */
const VERB: Record<string, string> = {
  DELETE: "deleted",
  UPDATE: "updated",
  INSERT: "inserted",
};

const CONFLICT_REASON: Record<string, string> = {
  key_exists: "a row with this key exists again",
  row_changed: "the row was edited after the execution",
  row_missing: "the row is gone",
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
  failure?: UndoFailure | null;
  onUndo: () => void;
  className?: string;
}

/**
 * What an approved action did, with Undo (§6.2 Undo restore). After the undo:
 * the card flashes ok, the counters roll back with the top bar, and the
 * RESTORED stamp lands once they settle.
 */
export function ExecutionResultCard({
  execution,
  statementType,
  targetTable,
  liveCount,
  restored,
  undoing = false,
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
  const table = headlineTable(counts, targetTable);
  const rows = table === null ? null : (counts[table] ?? null);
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
      className={cn(
        "relative flex flex-col gap-3 overflow-hidden rounded-card border px-4 py-3 transition-colors",
        undone ? "border-ok/40 bg-ok/5" : "border-line bg-bg-2",
        className,
      )}
    >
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
        </div>
      </div>

      <p className="relative m-0 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-xs text-text-dim">
        <span className="inline-flex items-center gap-1.5">
          <CheckCircle size={14} weight="fill" className={undone ? "text-ok" : "text-text-dim"} aria-hidden="true" />
          {undone
            ? "Undone"
            : `Committed${execution.duration_ms !== null ? ` in ${formatDuration(execution.duration_ms)}` : ""}`}
        </span>
        {others.map(([name, value]) => (
          <span key={name} className="tabular-nums">
            {name} {formatNumber(value)}
          </span>
        ))}
        <span className="ml-auto">{execution.id}</span>
      </p>

      {failure ? (
        <div role="alert" className="relative rounded-chip border border-danger/40 bg-danger/5 px-3 py-2">
          <p className="m-0 font-mono text-sm font-medium text-danger">{failure.code}</p>
          <p className="m-0 text-sm text-text">{failure.message}</p>
          {failure.conflicts.length > 0 ? (
            <ul className="m-0 mt-1 flex list-none flex-col gap-0.5 p-0 font-mono text-xs text-text-dim">
              {failure.conflicts.slice(0, 4).map((conflict) => (
                <li key={`${conflict.table}:${conflict.pk}`}>
                  {conflict.table} {conflict.pk}: {CONFLICT_REASON[conflict.reason] ?? conflict.reason}
                </li>
              ))}
              {failure.conflicts.length > 4 ? (
                <li>and {formatNumber(failure.conflicts.length - 4)} more</li>
              ) : null}
            </ul>
          ) : null}
        </div>
      ) : null}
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
      failure={failure}
      onUndo={() => void undo(executionId)}
      {...(className === undefined ? {} : { className })}
    />
  );
}
