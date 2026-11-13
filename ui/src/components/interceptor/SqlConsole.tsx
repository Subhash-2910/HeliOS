import { Eye } from "@phosphor-icons/react";
import { motion } from "framer-motion";
import type { ReactNode } from "react";
import type { Decision, LinkedImpact } from "@contracts/schemas";
import { BigNumber } from "@/components/BigNumber";
import { EmptyState } from "@/components/EmptyState";
import { ExecutionResult } from "@/components/execution/ExecutionResultCard";
import { RejectionBanner } from "@/components/execution/RejectionBanner";
import { isHeld } from "@/components/freeze/model";
import { IndicatorChips } from "@/components/IndicatorChips";
import { JudgeConsole } from "@/components/interceptor/JudgeConsole";
import { layoutTransition } from "@/components/motion/list";
import { useSwapMotion } from "@/components/motion/Swap";
import { type PlainColumn, PlainTable } from "@/components/PlainTable";
import { RiskChip } from "@/components/RiskChip";
import { Facts, Pane, PaneSection, TwoPane } from "@/components/shell/TwoPane";
import { SqlBlock } from "@/components/SqlBlock";
import { Tag, type TagTone } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { formatDuration, formatNumber, formatTime, middleTruncate } from "@/lib/format";
import { PROPOSAL_STATUS_TONE } from "@/lib/status";
import { type ProposalRecord, useMotionSettings, useProposalStore } from "@/lib/store";

const DECISION_TONE: Record<Decision, TagTone> = {
  auto: "neutral",
  review: "ember",
  frozen: "danger",
  blocked: "danger",
};

const LIST_COLUMNS: PlainColumn<ProposalRecord>[] = [
  {
    id: "status",
    header: "Status",
    // Wide enough for "auto approved", which the judge console makes common.
    width: "144px",
    cell: (r) => (
      <Tag tone={PROPOSAL_STATUS_TONE[r.proposal.status] ?? "neutral"}>{r.proposal.status.replaceAll("_", " ")}</Tag>
    ),
  },
  {
    id: "what",
    header: "Statement",
    cell: (r) => `${r.report.statement_type} on ${r.report.target_table ?? "no table"}`,
  },
  { id: "risk", header: "Risk", width: "156px", cell: (r) => <RiskChip score={r.report.risk.score} /> },
];

const LINKED_COLUMNS: PlainColumn<LinkedImpact>[] = [
  { id: "table", header: "Table", width: "112px", mono: true, cell: (l) => l.table },
  { id: "via", header: "Via", mono: true, cell: (l) => <span title={l.via}>{l.via}</span> },
  { id: "rule", header: "On delete", width: "104px", cell: (l) => l.on_delete },
  { id: "deleted", header: "Deleted", width: "88px", align: "right", cell: (l) => formatNumber(l.rows_deleted) },
  { id: "nulled", header: "Nulled", width: "80px", align: "right", cell: (l) => formatNumber(l.rows_nulled) },
];

function Detail({ record }: { record: ProposalRecord }) {
  const { proposal, report, pending } = record;
  const rejection = useProposalStore((s) => s.rejection);
  const executions = useProposalStore((s) => s.executions);
  const previewingId = useProposalStore((s) => s.previewingId);
  const repreview = useProposalStore((s) => s.repreview);
  // The freeze overlay shows the same banner; only one of them takes focus.
  const overlayOpen = useProposalStore((s) => s.overlayId !== null);
  const openOverlay = useProposalStore((s) => s.openOverlay);
  const execution = Object.values(executions).find((e) => e.proposal_id === proposal.id) ?? null;
  const rejected = rejection?.proposal_id === proposal.id ? rejection : null;
  // Still waiting on a human: the freeze overlay is where it is killed, swapped or signed.
  const waiting = execution === null && proposal.status !== "killed" && (isHeld(record) || pending !== null);
  // When the banner or the result appears above, the report below slides down instead of jumping.
  const { reduced } = useMotionSettings();
  const appear = useSwapMotion("fade");
  const shift = reduced ? {} : { layout: "position" as const, transition: { layout: layoutTransition() } };

  return (
    <>
      <div className="flex flex-col gap-4 overflow-hidden border-b border-line p-4">
        {rejected ? (
          <RejectionBanner
            key={`${rejected.proposal_id}:${rejected.outcome}:${rejected.changed_rows.join(",")}`}
            rejection={rejected}
            table={report.target_table}
            busy={previewingId === proposal.id}
            autoFocus={!overlayOpen}
            onRepreview={() => void repreview(proposal.id)}
          />
        ) : null}
        {execution ? (
          <motion.div initial={appear.initial} animate={appear.animate} transition={appear.transition}>
            <ExecutionResult
              executionId={execution.id}
              statementType={report.statement_type}
              targetTable={report.target_table}
            />
          </motion.div>
        ) : null}
        <motion.div className="flex flex-col gap-4" {...shift}>
        <div className="flex flex-wrap items-center gap-2">
          <Tag tone={DECISION_TONE[report.decision]}>{report.decision}</Tag>
          <span className="font-display text-lg font-medium">
            {report.statement_type} on {report.target_table ?? "no table"}
          </span>
          <span className="ml-auto flex items-center gap-2">
            {proposal.tainted ? <Tag tone="pink">Tainted</Tag> : null}
            <RiskChip score={report.risk.score} />
            {waiting ? (
              <Button size="sm" onClick={() => openOverlay(proposal.id)}>
                Review
              </Button>
            ) : null}
          </span>
        </div>

        <div className="grid grid-cols-3 gap-px overflow-hidden rounded-card border border-line bg-line">
          <div className="bg-bg-1 px-4 py-3">
            <BigNumber value={report.direct_rows} label="Direct rows" size="md" reveal={false} />
          </div>
          <div className="bg-bg-1 px-4 py-3">
            <BigNumber value={report.linked_rows_total} label="Linked rows" size="md" reveal={false} />
          </div>
          <div className="bg-bg-1 px-4 py-3">
            <BigNumber value={report.total_rows} label="Rows in table" size="md" reveal={false} tone="dim" />
          </div>
        </div>

        {report.indicators.length > 0 ? <IndicatorChips indicators={report.indicators} /> : null}
        <SqlBlock sql={proposal.sql} label="Proposed statement" maxHeight={132} />
        {proposal.rationale ? <p className="m-0 text-sm text-text-dim">{proposal.rationale}</p> : null}
        </motion.div>
      </div>

      {report.reasons.length > 0 ? (
        <PaneSection title="Why">
          <ul className="m-0 list-disc px-4 pb-3 pl-8 text-sm text-text">
            {report.reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        </PaneSection>
      ) : null}

      {report.linked.length > 0 ? (
        <PaneSection title="Linked records">
          <PlainTable
            caption="Rows in other tables this statement would touch"
            columns={LINKED_COLUMNS}
            rows={report.linked}
            rowKey={(linked) => `${linked.table}:${linked.via}`}
          />
        </PaneSection>
      ) : null}

      <PaneSection title="Record">
        <Facts
          items={[
            { label: "Proposal", value: <span className="font-mono">{proposal.id}</span> },
            { label: "Origin", value: proposal.origin },
            { label: "Status", value: proposal.status },
            { label: "Created", value: formatTime(proposal.created_at) },
            {
              label: "Dry run",
              value: report.dry_run.executed ? formatDuration(report.dry_run.duration_ms) : "not run",
            },
            ...(pending
              ? [
                  {
                    label: "Awaiting",
                    value: (
                      <span className="font-mono">
                        signature for {middleTruncate(pending.action_hash, 8, 6)}
                      </span>
                    ),
                  },
                ]
              : []),
            ...(execution
              ? [
                  {
                    label: "Execution",
                    value: (
                      <span>
                        {execution.status}
                        {execution.rows_affected
                          ? `, ${Object.entries(execution.rows_affected)
                              .map(([table, rows]) => `${formatNumber(rows)} ${table}`)
                              .join(", ")}`
                          : ""}
                      </span>
                    ),
                  },
                ]
              : []),
          ]}
        />
      </PaneSection>
    </>
  );
}

/**
 * The SQL view of the Interceptor: the judge console and the proposals on the
 * left, the Eye of Helios report for the selected one on the right.
 */
export function SqlConsole({ actions }: { actions?: ReactNode }) {
  const byId = useProposalStore((s) => s.byId);
  const activeId = useProposalStore((s) => s.activeId);
  const setActive = useProposalStore((s) => s.setActive);
  const records = Object.values(byId).sort((a, b) =>
    a.proposal.created_at.localeCompare(b.proposal.created_at),
  );
  const active = (activeId ? byId[activeId] : undefined) ?? records[0] ?? null;

  return (
    <TwoPane
      title="Interceptor: SQL console"
      left={
        <Pane title="Proposals" meta={formatNumber(records.length)} actions={actions}>
          <JudgeConsole />
          {records.length > 0 ? (
            <PlainTable
              caption="Proposals reviewed by Eye of Helios"
              columns={LIST_COLUMNS}
              rows={records}
              rowKey={(record) => record.proposal.id}
              motionRows="layout"
              selectedKey={active?.proposal.id ?? null}
              onSelect={(record) => setActive(record.proposal.id)}
            />
          ) : (
            <EmptyState
              icon={Eye}
              title="Nothing intercepted yet"
              hint="Proposals appear here when the agent suggests a change, or when you submit SQL above."
              className="m-4"
            />
          )}
        </Pane>
      }
      right={
        <Pane title="Eye of Helios report" meta={active ? formatTime(active.proposal.created_at) : undefined}>
          {active ? (
            <Detail record={active} />
          ) : (
            <EmptyState icon={Eye} title="No proposal selected" className="m-4" />
          )}
        </Pane>
      }
    />
  );
}
