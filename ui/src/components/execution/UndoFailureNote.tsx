import { formatNumber } from "@/lib/format";
import type { UndoFailure } from "@/lib/store";
import { cn } from "@/lib/utils";

const CONFLICT_REASON: Record<string, string> = {
  key_exists: "a row with this key exists again",
  row_changed: "the row was edited after the execution",
  row_missing: "the row is gone",
};

/** Conflicts listed before the rest collapse into "and N more". */
const SHOWN_CONFLICTS = 4;

export interface UndoFailureNoteProps {
  failure: UndoFailure;
  className?: string;
}

/** Why an undo did not happen: the API code, its message and the rows in the way. */
export function UndoFailureNote({ failure, className }: UndoFailureNoteProps) {
  return (
    <div role="alert" className={cn("relative rounded-chip border border-danger/40 bg-danger/5 px-3 py-2", className)}>
      <p className="m-0 font-mono text-sm font-medium text-danger">{failure.code}</p>
      <p className="m-0 break-words text-sm text-text">{failure.message}</p>
      {failure.conflicts.length > 0 ? (
        <ul className="m-0 mt-1 flex list-none flex-col gap-0.5 p-0 font-mono text-xs text-text-dim">
          {failure.conflicts.slice(0, SHOWN_CONFLICTS).map((conflict) => (
            <li key={`${conflict.table}:${conflict.pk}`}>
              {conflict.table} {conflict.pk}: {CONFLICT_REASON[conflict.reason] ?? conflict.reason}
            </li>
          ))}
          {failure.conflicts.length > SHOWN_CONFLICTS ? (
            <li>and {formatNumber(failure.conflicts.length - SHOWN_CONFLICTS)} more</li>
          ) : null}
        </ul>
      ) : null}
    </div>
  );
}
