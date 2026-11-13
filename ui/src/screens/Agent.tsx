import { Robot } from "@phosphor-icons/react";
import { useNavigate } from "react-router-dom";
import { StepStream } from "@/components/agent/StepStream";
import { SuggestionChips } from "@/components/agent/SuggestionChips";
import { TaintChain } from "@/components/agent/TaintChain";
import { EmptyState } from "@/components/EmptyState";
import { ModeChip } from "@/components/ModeChip";
import { type PlainColumn, PlainTable } from "@/components/PlainTable";
import { RiskChip } from "@/components/RiskChip";
import { Pane, PaneSection, TwoPane } from "@/components/shell/TwoPane";
import { Tag } from "@/components/Tag";
import { formatDuration, formatINR, formatNumber } from "@/lib/format";
import { PROPOSAL_STATUS_TONE } from "@/lib/status";
import { type ProposalRecord, useProposalStore, useSessionStore, useSystemStore } from "@/lib/store";

const PROPOSAL_COLUMNS: PlainColumn<ProposalRecord>[] = [
  {
    id: "status",
    header: "Status",
    width: "112px",
    cell: (r) => <Tag tone={PROPOSAL_STATUS_TONE[r.proposal.status] ?? "neutral"}>{r.proposal.status}</Tag>,
  },
  { id: "risk", header: "Risk", width: "156px", cell: (r) => <RiskChip score={r.report.risk.score} /> },
  { id: "sql", header: "Statement", mono: true, cell: (r) => <span title={r.proposal.sql}>{r.proposal.sql}</span> },
];

/**
 * Beat 2 (§2.1): a suggestion chip starts the run, the steps stream in on the
 * left, and the right pane shows how the taint travelled and what was
 * proposed. Proposal rows open the freeze overlay.
 */
export function Agent() {
  const navigate = useNavigate();
  const session = useSessionStore((s) => s.session);
  const steps = useSessionStore((s) => s.steps);
  const taint = useSessionStore((s) => s.taint);
  const llmCalls = useSessionStore((s) => s.llmCalls);
  const running = useSessionStore((s) => s.running);
  const healthMode = useSystemStore((s) => s.health?.mode ?? null);
  const proposalsById = useProposalStore((s) => s.byId);
  const overlayId = useProposalStore((s) => s.overlayId);
  const openOverlay = useProposalStore((s) => s.openOverlay);
  const proposals = Object.values(proposalsById).sort((a, b) =>
    a.proposal.created_at.localeCompare(b.proposal.created_at),
  );
  const taintedProposal = proposals.find((r) => r.proposal.tainted) ?? null;

  return (
    <TwoPane
      title="Agent"
      left={
        <Pane
          title="Steps"
          meta={running ? "running" : formatNumber(steps.length)}
          actions={<ModeChip mode={session?.mode ?? healthMode} className="bg-bg-2" />}
          bodyClassName="flex flex-col overflow-y-hidden"
        >
          <SuggestionChips className="shrink-0 border-b border-line px-4 py-3" />
          {steps.length > 0 ? (
            <StepStream steps={steps} className="flex-1" />
          ) : (
            <EmptyState
              icon={Robot}
              title={running ? "Starting the run" : "No session running"}
              hint={running ? "Steps appear here as the agent works." : "Pick the prompt above to start."}
              className="m-4"
            />
          )}
        </Pane>
      }
      right={
        <Pane title="Session">
          <PaneSection title={`Taint (${formatNumber(taint.length)})`}>
            {taint.length > 0 ? (
              <TaintChain
                className="px-4 pb-3 pt-1"
                taint={taint}
                sessionId={session?.id ?? null}
                proposal={taintedProposal}
                onOpenProposal={openOverlay}
              />
            ) : (
              <p className="m-0 px-4 pb-3 text-sm text-text-dim">No untrusted content read.</p>
            )}
          </PaneSection>
          <PaneSection title={`Proposals (${formatNumber(proposals.length)})`}>
            {proposals.length > 0 ? (
              <PlainTable
                caption="Proposals from this session. Select one to open its report."
                columns={PROPOSAL_COLUMNS}
                rows={proposals}
                rowKey={(record) => record.proposal.id}
                motionRows="layout"
                selectedKey={overlayId}
                onSelect={(record) => openOverlay(record.proposal.id)}
              />
            ) : (
              <p className="m-0 px-4 pb-3 text-sm text-text-dim">Nothing proposed yet.</p>
            )}
          </PaneSection>
          <PaneSection title={`LLM calls (${formatNumber(llmCalls.length)})`}>
            {llmCalls.length > 0 ? (
              <PlainTable
                caption="LLM calls"
                columns={[
                  { id: "model", header: "Model", mono: true, cell: (c) => c.model },
                  { id: "cost", header: "Cost", width: "96px", align: "right", cell: (c) => formatINR(c.cost_inr) },
                  { id: "time", header: "Time", width: "96px", align: "right", cell: (c) => formatDuration(c.duration_ms) },
                ]}
                rows={llmCalls}
                rowKey={(call) => call.id}
                motionRows="layout"
                // The inspector shows the redacted payload of each call.
                onSelect={() => navigate("/inspector")}
              />
            ) : (
              <p className="m-0 px-4 pb-3 text-sm text-text-dim">No model calls in this session.</p>
            )}
          </PaneSection>
        </Pane>
      }
    />
  );
}
