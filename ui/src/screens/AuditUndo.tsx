import { ClockCounterClockwise, SealCheck } from "@phosphor-icons/react";
import { useEffect, useMemo, useState } from "react";
import { AuditTable, type VerifySweep } from "@/components/audit/AuditTable";
import { ExecutionRow } from "@/components/audit/ExecutionRow";
import { listExecutions, sessionUndoTarget } from "@/components/audit/model";
import { useListMotion } from "@/components/motion/list";
import { SessionUndo } from "@/components/audit/SessionUndo";
import { ChainVerifiedChip } from "@/components/ChainVerifiedChip";
import { EmptyState } from "@/components/EmptyState";
import { Facts, Pane, PaneSection, TwoPane } from "@/components/shell/TwoPane";
import { Stamp } from "@/components/Stamp";
import { Button } from "@/components/ui/button";
import { formatNumber } from "@/lib/format";
import { useAuditStore, useChainStatus, useProposalStore, useSessionStore } from "@/lib/store";
import { DURATION } from "@/theme/motion";

const ALL_EVENTS = "all";

/** Chain verification, executions and undo on the left; the audit log in the wide pane on the right. */
export function AuditUndo() {
  const entries = useAuditStore((s) => s.entries);
  const hasMore = useAuditStore((s) => s.hasMore);
  const loadingMore = useAuditStore((s) => s.loadingMore);
  const load = useAuditStore((s) => s.load);
  const loadMore = useAuditStore((s) => s.loadMore);
  const loadTo = useAuditStore((s) => s.loadTo);
  const verify = useAuditStore((s) => s.verify);
  const verifying = useAuditStore((s) => s.verifying);
  const runVerify = useAuditStore((s) => s.runVerify);
  const lastAppended = useAuditStore((s) => s.lastAppended);

  const storeExecutions = useProposalStore((s) => s.executions);
  const undoneIds = useProposalStore((s) => s.undoneIds);
  const restored = useProposalStore((s) => s.restored);
  const proposals = useProposalStore((s) => s.byId);
  const undoingId = useProposalStore((s) => s.undoingId);
  const undoFailures = useProposalStore((s) => s.undoFailures);
  const undo = useProposalStore((s) => s.undo);
  const sessionUndoingId = useProposalStore((s) => s.sessionUndoingId);
  const lastSessionUndo = useProposalStore((s) => s.lastSessionUndo);
  const sessionUndoFailure = useProposalStore((s) => s.sessionUndoFailure);
  const undoSession = useProposalStore((s) => s.undoSession);
  const openSessionId = useSessionStore((s) => s.session?.id ?? null);

  const chain = useChainStatus();
  const executionMotion = useListMotion({ layout: true });
  const [filter, setFilter] = useState(ALL_EVENTS);
  const [sweep, setSweep] = useState<VerifySweep | null>(null);

  // Reload the newest page on mount, when the WebSocket announces an entry, and
  // when an undo finishes (that covers a dropped socket).
  const undoRunning = undoingId !== null || sessionUndoingId !== null;
  useEffect(() => {
    if (!undoRunning) void load().catch(() => undefined);
  }, [load, lastAppended, undoRunning]);

  const executions = useMemo(() => {
    const proposalSessions: Record<string, string | null> = {};
    for (const [id, record] of Object.entries(proposals)) proposalSessions[id] = record.proposal.session_id;
    return listExecutions({ entries, executions: storeExecutions, undoneIds, proposalSessions });
  }, [entries, storeExecutions, undoneIds, proposals]);
  const sessionTarget = useMemo(() => sessionUndoTarget(executions, openSessionId), [executions, openSessionId]);

  const eventTypes = useMemo(() => [...new Set(entries.map((entry) => entry.event))].sort(), [entries]);
  const activeFilter = eventTypes.includes(filter) ? filter : ALL_EVENTS;
  const visible = activeFilter === ALL_EVENTS ? entries : entries.filter((entry) => entry.event === activeFilter);

  const badSeq = typeof verify?.first_bad_seq === "number" ? verify.first_bad_seq : null;
  const badLoaded = badSeq !== null && entries.some((entry) => entry.seq === badSeq);

  async function verifyChain() {
    try {
      const result = await runVerify();
      setSweep((previous) => ({
        run: (previous?.run ?? 0) + 1,
        ok: result.ok,
        badSeq: typeof result.first_bad_seq === "number" ? result.first_bad_seq : null,
        through: useAuditStore.getState().entries[0]?.seq ?? 0,
      }));
    } catch {
      // api.ts has shown the toast with the error code.
    }
  }

  async function showEntry(seq: number) {
    setFilter(ALL_EVENTS);
    try {
      await loadTo(seq);
    } catch {
      return; // api.ts has shown the toast.
    }
    window.requestAnimationFrame(() => {
      document.querySelector(`[data-seq="${seq}"]`)?.scrollIntoView({ block: "center" });
    });
  }

  return (
    <TwoPane
      title="Audit"
      left={
        <Pane
          title="Verify and undo"
          actions={
            <Button size="sm" disabled={verifying} onClick={() => void verifyChain()}>
              <SealCheck size={14} weight="bold" aria-hidden="true" />
              Verify
            </Button>
          }
        >
          <PaneSection title="Hash chain">
            <div className="flex min-h-9 items-center justify-between gap-3 px-4 pt-1">
              <ChainVerifiedChip {...chain} />
              {sweep?.ok && chain.state === "verified" ? (
                // Lands once the sweep has run down the log.
                <Stamp key={sweep.run} kind="VERIFIED" size="sm" delay={DURATION.verifySweep} />
              ) : null}
            </div>
            <Facts
              items={[
                { label: "Entries checked", value: verify ? formatNumber(verify.entries) : "—" },
                {
                  label: "First bad entry",
                  value:
                    badSeq === null ? (
                      "none"
                    ) : (
                      <span className="flex items-center gap-2">
                        <span className="font-mono text-danger">seq {formatNumber(badSeq)}</span>
                        <Button size="sm" variant="ghost" onClick={() => void showEntry(badSeq)}>
                          {badLoaded ? "Show" : "Load and show"}
                        </Button>
                      </span>
                    ),
                },
              ]}
            />
          </PaneSection>
          <PaneSection title={`Executions (${formatNumber(executions.length)})`}>
            <SessionUndo
              target={sessionTarget}
              result={lastSessionUndo}
              undoing={sessionUndoingId !== null}
              disabled={undoingId !== null}
              failure={sessionUndoFailure}
              onUndo={(sessionId) => void undoSession(sessionId)}
            />
            {executions.length > 0 ? (
              <ul className="m-0 list-none p-0">
                {executions.map((execution, index) => (
                  <ExecutionRow
                    key={execution.id}
                    rowMotion={executionMotion(index)}
                    execution={execution}
                    restored={restored[execution.id] ?? null}
                    undoing={undoingId === execution.id}
                    disabled={undoRunning}
                    failure={undoFailures[execution.id] ?? null}
                    onUndo={() => void undo(execution.id)}
                  />
                ))}
              </ul>
            ) : (
              <p className="m-0 px-4 pb-3 pt-1 text-sm text-text-dim">
                {hasMore ? "No executions in the loaded entries." : "Nothing has been executed yet."}
              </p>
            )}
          </PaneSection>
        </Pane>
      }
      right={
        <Pane
          title="Audit log"
          meta={
            activeFilter === ALL_EVENTS
              ? `${formatNumber(entries.length)}${hasMore ? " loaded" : ""}`
              : `${formatNumber(visible.length)} of ${formatNumber(entries.length)}`
          }
          actions={
            <select
              aria-label="Filter by event type"
              value={activeFilter}
              onChange={(event) => setFilter(event.target.value)}
              className="h-8 max-w-56 cursor-pointer rounded-chip border border-line bg-bg-2 px-2 text-sm text-text"
            >
              <option value={ALL_EVENTS}>All events</option>
              {eventTypes.map((type) => (
                <option key={type} value={type}>
                  {type}
                </option>
              ))}
            </select>
          }
        >
          {visible.length > 0 ? (
            <AuditTable entries={visible} sweep={sweep} />
          ) : (
            <EmptyState icon={ClockCounterClockwise} title="No audit entries yet" className="m-4" />
          )}
          {hasMore ? (
            <div className="flex justify-center border-t border-line p-3">
              <Button size="sm" disabled={loadingMore} onClick={() => void loadMore().catch(() => undefined)}>
                {loadingMore ? "Loading" : "Load older entries"}
              </Button>
            </div>
          ) : null}
        </Pane>
      }
    />
  );
}
