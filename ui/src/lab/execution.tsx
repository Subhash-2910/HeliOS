/** the rejection banner and the undo restore. */
import { useEffect, useState } from "react";
import { ExecutionResultCard } from "@/components/execution/ExecutionResultCard";
import { RejectionBanner } from "@/components/execution/RejectionBanner";
import { registerLabAnimation } from "@/lab/registry";
import { ScaledStage } from "@/lab/ScaledStage";
import { useProposalStore, useSystemStore } from "@/lib/store";
import { DURATION, ms, REJECT_AT, SHAKE_PX } from "@/theme/motion";

const noop = () => undefined;

function NeedsDemo({ what }: { what: string }) {
  return <p className="m-0 text-sm text-text-dim">Press Play demo first: this replays on {what}.</p>;
}

/** The newest rejection the app has seen, replayed in place. */
function RejectionReplay() {
  const rejection = useProposalStore((s) => s.lastRejection);
  const table = useProposalStore((s) =>
    s.lastRejection ? (s.byId[s.lastRejection.proposal_id]?.report.target_table ?? null) : null,
  );
  if (!rejection) return <NeedsDemo what="the last rejected approval" />;
  return (
    <ScaledStage width={920}>
      <div className="overflow-hidden">
        <RejectionBanner rejection={rejection} table={table} autoFocus={false} onRepreview={noop} />
      </div>
    </ScaledStage>
  );
}

/**
 * The newest execution, shown committed, then undone a beat later. The real
 * undo is not called: the card replays with the counts the app already has.
 */
function UndoReplay() {
  const execution = useProposalStore((s) => (s.lastExecutionId ? (s.executions[s.lastExecutionId] ?? null) : null));
  const restored = useProposalStore((s) => (s.lastExecutionId ? (s.restored[s.lastExecutionId] ?? null) : null));
  const report = useProposalStore((s) => (execution ? (s.byId[execution.proposal_id]?.report ?? null) : null));
  const counts = useSystemStore((s) => s.counts);
  const [undone, setUndone] = useState(false);

  useEffect(() => {
    const timer = window.setTimeout(() => setUndone(true), ms(DURATION.numberReveal));
    return () => window.clearTimeout(timer);
  }, []);

  if (!execution) return <NeedsDemo what="the last execution" />;

  const table = report?.target_table ?? Object.keys(execution.rows_affected ?? {})[0] ?? null;
  const live = table === null ? null : (counts[table] ?? null);
  const rows = table === null ? 0 : (execution.rows_affected?.[table] ?? 0);
  // The live count is after the undo if it really happened, before it if not.
  const reallyUndone = execution.status === "undone";
  const before = live === null ? null : reallyUndone ? live - rows : live;
  const after = live === null ? null : reallyUndone ? live : live + rows;

  return (
    <ScaledStage width={760}>
    <ExecutionResultCard
      execution={{ ...execution, status: undone ? "undone" : "committed" }}
      statementType={report?.statement_type ?? null}
      targetTable={table}
      liveCount={undone ? after : before}
      restored={restored}
      onUndo={() => setUndone(true)}
    />
    </ScaledStage>
  );
}

registerLabAnimation({
  id: "u5-rejection",
  screen: "Freeze overlay",
  label: "Rejection",
  trigger: "approval.rejected (409 STALE_STATE, 410 EXPIRED, 401, 403)",
  duration: `slide ${DURATION.bannerSlide} ms, shake ${SHAKE_PX} px over ${DURATION.shake} ms from ${REJECT_AT.shake}, stamp ${DURATION.stamp} ms from ${REJECT_AT.stamp}, button colour and focus from ${REJECT_AT.colour}`,
  easing: "ease-out slide, ease-in-out shake, hard-stop stamp",
  hero: true,
  render: () => <RejectionReplay />,
});

registerLabAnimation({
  id: "u5-undo-restore",
  screen: "Freeze overlay",
  label: "Undo restore",
  trigger: "Undo (POST /api/executions/{id}/undo), or undo.completed",
  duration: `flash ${DURATION.undoFlash} ms, counters ${DURATION.numberReveal} ms, stamp ${DURATION.stamp} ms after they settle; card border, wash and Undo -> stamp cross-fade ${DURATION.colourShift} ms`,
  easing: "ease-out",
  hero: true,
  render: () => <UndoReplay />,
});
