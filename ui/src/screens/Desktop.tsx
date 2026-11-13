import { ClockCounterClockwise, Database } from "@phosphor-icons/react";
import type { AuditEntry } from "@contracts/schemas";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { type PlainColumn, PlainTable } from "@/components/PlainTable";
import { Facts, Pane, PaneSection, TwoPane } from "@/components/shell/TwoPane";
import { formatNumber, formatTime } from "@/lib/format";
import { useAuditStore, useChainStatus, useSystemStore } from "@/lib/store";

const RECENT = 12;

type CountRow = [table: string, rows: number];

const COUNT_COLUMNS: PlainColumn<CountRow>[] = [
  { id: "table", header: "Table", mono: true, cell: ([table]) => table },
  { id: "rows", header: "Rows", align: "right", width: "40%", cell: ([, rows]) => formatNumber(rows) },
];

const AUDIT_COLUMNS: PlainColumn<AuditEntry>[] = [
  { id: "seq", header: "Seq", width: "64px", align: "right", cell: (e) => formatNumber(e.seq) },
  { id: "time", header: "Time", width: "108px", mono: true, cell: (e) => formatTime(e.ts) },
  { id: "actor", header: "Actor", width: "112px", cell: (e) => e.actor },
  { id: "event", header: "Event", mono: true, cell: (e) => e.event },
];

/** Home: what the target database holds and what happened last. */
export function Desktop() {
  const health = useSystemStore((s) => s.health);
  const counts = useSystemStore((s) => s.counts);
  const healthError = useSystemStore((s) => s.healthError);
  const loadHealth = useSystemStore((s) => s.loadHealth);
  const wsStatus = useSystemStore((s) => s.wsStatus);
  const entries = useAuditStore((s) => s.entries);
  const chain = useChainStatus();
  const countRows: CountRow[] = Object.entries(counts);

  return (
    <TwoPane
      title="Desktop"
      left={
        <Pane title="Target database" meta={`${formatNumber(countRows.length)} tables`}>
          {countRows.length > 0 ? (
            <PlainTable
              caption="Live row counts per table"
              columns={COUNT_COLUMNS}
              rows={countRows}
              rowKey={([table]) => table}
            />
          ) : healthError ? (
            <ErrorState
              code="NETWORK"
              message={healthError}
              onRetry={() => void loadHealth()}
              className="m-4"
            />
          ) : (
            <EmptyState icon={Database} title="Waiting for the API" className="m-4" />
          )}
          <PaneSection title="System">
            <Facts
              items={[
                { label: "Agent mode", value: health?.mode ?? "—" },
                { label: "Live updates", value: wsStatus },
                { label: "Audit chain", value: chain.state },
              ]}
            />
          </PaneSection>
        </Pane>
      }
      right={
        <Pane title="Recent activity" meta={`last ${formatNumber(Math.min(RECENT, entries.length))}`}>
          {entries.length > 0 ? (
            <PlainTable
              caption="Most recent audit entries"
              columns={AUDIT_COLUMNS}
              rows={entries.slice(0, RECENT)}
              rowKey={(entry) => String(entry.seq)}
              motionRows="layout"
            />
          ) : (
            <EmptyState icon={ClockCounterClockwise} title="No audit entries yet" className="m-4" />
          )}
        </Pane>
      }
    />
  );
}
