import { ArrowCounterClockwise, CircleNotch } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { describeCounts, type SessionUndoTarget } from "@/components/audit/model";
import { UndoFailureNote } from "@/components/execution/UndoFailureNote";
import { Button } from "@/components/ui/button";
import { formatNumber, middleTruncate } from "@/lib/format";
import type { SessionUndoResult, UndoFailure } from "@/lib/store";

export interface SessionUndoProps {
  /** The session with executions still committed; null when there is nothing to undo. */
  target: SessionUndoTarget | null;
  /** The last session undo that worked. */
  result: SessionUndoResult | null;
  undoing?: boolean;
  /** A single undo is running, so this one has to wait. */
  disabled?: boolean;
  failure?: UndoFailure | null;
  onUndo: (sessionId: string) => void;
}

function plural(count: number, noun: string): string {
  return `${formatNumber(count)} ${noun}${count === 1 ? "" : "s"}`;
}

/**
 * "Undo everything this session did": all of a session's committed
 * executions, newest first, all or nothing. It asks once before it runs.
 */
export function SessionUndo({ target, result, undoing = false, disabled = false, failure = null, onUndo }: SessionUndoProps) {
  const [confirming, setConfirming] = useState(false);
  const sessionId = target?.sessionId ?? null;

  // A confirmation is for one session: drop it when the target changes.
  useEffect(() => setConfirming(false), [sessionId]);

  if (target === null && result === null && failure === null) return null;

  return (
    <div className="flex flex-col gap-2 border-b border-line px-4 py-3">
      {target !== null ? (
        <div className="flex items-center gap-3">
          <p className="m-0 min-w-0 flex-1 text-sm text-text">
            {confirming ? (
              <>Put back everything this session changed?</>
            ) : (
              <>
                Session{" "}
                <span className="font-mono" title={target.sessionId}>
                  {middleTruncate(target.sessionId, 9, 4)}
                </span>{" "}
                <span className="text-text-dim">has {plural(target.pending, "execution")} to undo</span>
              </>
            )}
          </p>
          {confirming ? (
            <>
              <Button size="sm" variant="ghost" onClick={() => setConfirming(false)} disabled={undoing}>
                Cancel
              </Button>
              <Button
                size="sm"
                variant="primary"
                disabled={undoing || disabled}
                onClick={() => {
                  setConfirming(false);
                  onUndo(target.sessionId);
                }}
              >
                Undo {plural(target.pending, "execution")}
              </Button>
            </>
          ) : (
            <Button size="sm" onClick={() => setConfirming(true)} disabled={undoing || disabled}>
              {undoing ? (
                <CircleNotch size={14} className="animate-spin" aria-hidden="true" />
              ) : (
                <ArrowCounterClockwise size={14} weight="bold" aria-hidden="true" />
              )}
              Undo session
            </Button>
          )}
        </div>
      ) : null}
      {result !== null && failure === null ? (
        <p className="m-0 text-sm text-ok" role="status">
          {result.executionIds.length > 0
            ? `Session undone: ${describeCounts(result.restored, formatNumber) || "no rows"} restored across ${plural(result.executionIds.length, "execution")}.`
            : "That session had nothing left to undo."}
        </p>
      ) : null}
      {failure ? <UndoFailureNote failure={failure} /> : null}
    </div>
  );
}
