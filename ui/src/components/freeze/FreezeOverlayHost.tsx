import { useEffect, useRef, useState } from "react";
import { ExecutionResult } from "@/components/execution/ExecutionResultCard";
import { RejectionBanner } from "@/components/execution/RejectionBanner";
import { FreezeOverlay } from "@/components/freeze/FreezeOverlay";
import type { SignOutcome } from "@/components/freeze/HoldToSignButton";
import { isHeld } from "@/components/freeze/model";
import { api } from "@/lib/api";
import { toRecord, useProposalStore, useSessionStore, useSystemStore } from "@/lib/store";

/**
 * Mounts the freeze overlay in the shell. It opens on `proposal.frozen` (the
 * store sets `overlayId`), and from proposal rows on the Agent screen.
 * "Use safer query" swaps the same overlay to the alternative; Kill tells the
 * API and closes it; Esc closes it without a decision.
 *
 * A rejection shows as a banner over the overlay, and an execution turns the
 * card into the result with Undo. Either one can arrive for the other half of
 * the pair on screen (the safer query while the original is showing); the
 * overlay then moves to the proposal the outcome belongs to.
 */
export function FreezeOverlayHost() {
  const overlayId = useProposalStore((s) => s.overlayId);
  const byId = useProposalStore((s) => s.byId);
  const openOverlay = useProposalStore((s) => s.openOverlay);
  const closeOverlay = useProposalStore((s) => s.closeOverlay);
  const kill = useProposalStore((s) => s.kill);
  const taintRef = useSessionStore((s) => s.taint[0]?.source_ref ?? null);
  const sessionMode = useSessionStore((s) => s.session?.mode ?? null);
  const healthMode = useSystemStore((s) => s.health?.mode ?? null);
  const rejection = useProposalStore((s) => s.rejection);
  const executions = useProposalStore((s) => s.executions);
  const previewingId = useProposalStore((s) => s.previewingId);
  const repreview = useProposalStore((s) => s.repreview);
  const approve = useProposalStore((s) => s.approve);
  const approvingId = useProposalStore((s) => s.approvingId);
  const signatures = useProposalStore((s) => s.signatures);
  const approvalFailures = useProposalStore((s) => s.approvalFailures);

  const record = overlayId ? (byId[overlayId] ?? null) : null;
  const originalId = record ? (record.proposal.parent_id ?? record.proposal.id) : null;
  const alternative =
    originalId === null
      ? null
      : (Object.values(byId).find((r) => r.proposal.parent_id === originalId) ?? null);

  // Ask for the safer alternative as soon as a held proposal is on screen, so
  // its card shows the alternative's own dry-run numbers before any click.
  const requested = useRef<string | null>(null);
  const [unavailable, setUnavailable] = useState<string | null>(null);
  const needsAlternative = record !== null && isHeld(record) && alternative === null;
  const heldId = needsAlternative ? record.proposal.id : null;

  useEffect(() => {
    if (heldId === null || requested.current === heldId) return;
    requested.current = heldId;
    void api
      .proposalAlternative(heldId, { silent: true })
      .then((bundle) => useProposalStore.getState().put(toRecord(bundle)))
      .catch(() => setUnavailable(heldId));
  }, [heldId]);

  useEffect(() => {
    if (overlayId === null) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") closeOverlay();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [overlayId, closeOverlay]);

  // The outcome (rejection, else execution) for either half of the pair on screen.
  const pairIds = originalId === null ? [] : [originalId, ...(alternative ? [alternative.proposal.id] : [])];
  const rejectedId = rejection && pairIds.includes(rejection.proposal_id) ? rejection.proposal_id : null;
  const executedId =
    Object.values(executions).find((e) => pairIds.includes(e.proposal_id))?.proposal_id ?? null;
  const outcomeId = rejectedId ?? executedId;

  useEffect(() => {
    if (overlayId !== null && outcomeId !== null && outcomeId !== overlayId) openOverlay(outcomeId);
  }, [overlayId, outcomeId, openOverlay]);

  const execution = record
    ? (Object.values(executions).find((e) => e.proposal_id === record.proposal.id) ?? null)
    : null;

  // Flash the row preview when the execution on screen is undone while we watch.
  const executionStatus = execution?.status ?? null;
  const lastStatus = useRef(executionStatus);
  const [restoredFlash, setRestoredFlash] = useState(0);
  useEffect(() => {
    if (executionStatus === "undone" && lastStatus.current === "committed") setRestoredFlash((n) => n + 1);
    lastStatus.current = executionStatus;
  }, [executionStatus]);

  if (!record || originalId === null) return null;
  const rejected = rejection?.proposal_id === record.proposal.id ? rejection : null;
  const proposalId = record.proposal.id;
  const signature = signatures[proposalId] ?? null;
  const signOutcome: SignOutcome | null = rejected
    ? "rejected"
    : approvingId === proposalId
      ? "signing"
      : approvalFailures[proposalId]
        ? "failed"
        : signature
          ? "signed"
          : null;

  return (
    <FreezeOverlay
      // One entrance per frozen proposal; switching to its safer query keeps it mounted.
      key={originalId}
      record={record}
      alternative={alternative}
      alternativeLoading={needsAlternative && unavailable !== record.proposal.id}
      mode={sessionMode ?? healthMode}
      taintRef={taintRef}
      autoFocus
      onDismiss={closeOverlay}
      restoredFlash={restoredFlash}
      {...(rejected
        ? {
            banner: (
              <RejectionBanner
                // A second rejection of the same proposal plays the banner again.
                key={`${rejected.proposal_id}:${rejected.outcome}:${rejected.changed_rows.join(",")}`}
                rejection={rejected}
                table={record.report.target_table}
                busy={previewingId === record.proposal.id}
                onRepreview={() => void repreview(record.proposal.id)}
              />
            ),
          }
        : {})}
      {...(execution
        ? {
            result: (
              <ExecutionResult
                executionId={execution.id}
                statementType={record.report.statement_type}
                targetTable={record.report.target_table}
              />
            ),
          }
        : {})}
      // api.ts shows the error toast; the overlay stays open if the kill fails.
      onKill={() => void kill(record.proposal.id).catch(() => undefined)}
      onUseSafer={() => {
        if (alternative) openOverlay(alternative.proposal.id);
      }}
      signing={{ outcome: signOutcome, signature }}
      onApprove={() => void approve(proposalId)}
    />
  );
}
