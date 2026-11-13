import { ArrowCounterClockwise, CircleNotch } from "@phosphor-icons/react";
import { motion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import { type AuditExecution, describeCounts } from "@/components/audit/model";
import type { ListItemMotion } from "@/components/motion/list";
import { Swap } from "@/components/motion/Swap";
import { UndoFailureNote } from "@/components/execution/UndoFailureNote";
import { Tag } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { formatNumber, formatTime, middleTruncate } from "@/lib/format";
import { type UndoFailure, useMotionSettings } from "@/lib/store";
import { DURATION, EASE, secs } from "@/theme/motion";

export interface ExecutionRowProps {
  execution: AuditExecution;
  /** Rows the undo put back, per table, if this tab saw it. */
  restored?: Record<string, number> | null;
  undoing?: boolean;
  /** Another undo is running, so this one has to wait. */
  disabled?: boolean;
  failure?: UndoFailure | null;
  onUndo: () => void;
  /** Enter and shift motion from the list (useListMotion). */
  rowMotion?: ListItemMotion;
}

/**
 * One execution in the Audit screen's list, with its Undo. When the row sees
 * the undo happen it flashes ok (§6.2 Undo); a row that was undone earlier
 * just shows the tag.
 */
export function ExecutionRow({
  execution,
  restored = null,
  undoing = false,
  disabled = false,
  failure = null,
  onUndo,
  rowMotion,
}: ExecutionRowProps) {
  const { reduced } = useMotionSettings();
  const wasUndone = useRef(execution.undone);
  const [justRestored, setJustRestored] = useState(false);
  useEffect(() => {
    if (execution.undone && !wasUndone.current) setJustRestored(true);
    wasUndone.current = execution.undone;
  }, [execution.undone]);

  const counts = describeCounts(execution.undone ? (restored ?? execution.rows) : execution.rows, formatNumber);

  return (
    <motion.li className="relative border-b border-line px-4 py-2.5 last:border-b-0" {...rowMotion}>
      {justRestored && !reduced ? (
        <motion.div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-ok"
          initial={{ opacity: 0 }}
          animate={{ opacity: [0, 0.3, 0] }}
          transition={{ duration: secs(DURATION.undoFlash), ease: EASE.out }}
        />
      ) : null}
      <div className="relative flex items-center gap-3">
        <div className="min-w-0 flex-1">
          <p className="m-0 truncate font-mono text-sm text-text" title={execution.id}>
            {middleTruncate(execution.id, 10, 6)}
          </p>
          <p className="m-0 truncate text-sm text-text-dim">
            <span className="tabular-nums">
              {counts ? `${counts} ${execution.undone ? "restored" : "changed"}` : "No rows changed"}
            </span>
            <span className="font-mono text-xs"> · {formatTime(execution.ts)}</span>
          </p>
        </div>
        {/* executed -> undone: the Undo button cross-fades into the tag. */}
        <Swap swapKey={execution.undone ? "undone" : "committed"} className="inline-flex">
          {execution.undone ? (
            <Tag tone="ok">Undone</Tag>
          ) : (
            <Button size="sm" onClick={onUndo} disabled={undoing || disabled}>
              {undoing ? (
                <CircleNotch size={14} className="animate-spin" aria-hidden="true" />
              ) : (
                <ArrowCounterClockwise size={14} weight="bold" aria-hidden="true" />
              )}
              Undo
            </Button>
          )}
        </Swap>
      </div>
      {failure && !execution.undone ? <UndoFailureNote failure={failure} className="mt-2" /> : null}
    </motion.li>
  );
}
