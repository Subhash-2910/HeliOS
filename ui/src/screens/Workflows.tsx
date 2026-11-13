import { FlowArrow } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import type { WorkflowMetrics } from "@contracts/schemas";
import { EmptyState } from "@/components/EmptyState";
import { type PlainColumn, PlainTable } from "@/components/PlainTable";
import { Facts, Pane, PaneSection, TwoPane } from "@/components/shell/TwoPane";
import { SqlBlock } from "@/components/SqlBlock";
import { MetricsCompare, type WorkflowFirstRun } from "@/components/workflows/MetricsCompare";
import { WorkflowCard } from "@/components/workflows/WorkflowCard";
import { formatNumber, LOCALE, shortHash } from "@/lib/format";
import { useWorkflowsStore } from "@/lib/store";

type ReportRow = { key: string; cells: unknown[] };

const decimalFormat = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

function cellText(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "number") return Number.isInteger(value) ? formatNumber(value) : decimalFormat.format(value);
  return String(value);
}

/** Columns for whatever the report returned: numbers right-aligned, in tabular figures. */
function reportColumns(columns: string[], rows: unknown[][]): PlainColumn<ReportRow>[] {
  return columns.map((name, index) => {
    const numeric = rows.length > 0 && rows.every((r) => typeof r[index] === "number");
    return {
      id: name,
      header: name.replaceAll("_", " "),
      align: numeric ? "right" : "left",
      mono: numeric,
      cell: (row) => cellText(row.cells[index]),
    };
  });
}

/** Counts up each time the thing it watches changes, so an animation can be remounted. */
function useChangeCount(value: unknown): number {
  const [count, setCount] = useState(0);
  const previous = useRef(value);
  useEffect(() => {
    if (previous.current !== value) {
      previous.current = value;
      setCount((c) => c + 1);
    }
  }, [value]);
  return count;
}

/** Sun Chariot: compiled workflows on the left; the replayed report and its metrics on the right. */
export function Workflows() {
  const workflows = useWorkflowsStore((s) => s.workflows);
  const runs = useWorkflowsStore((s) => s.runs);
  const replays = useWorkflowsStore((s) => s.replays);
  const runningId = useWorkflowsStore((s) => s.runningId);
  const run = useWorkflowsStore((s) => s.run);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const selected = workflows.find((w) => w.id === selectedId) ?? workflows[0] ?? null;

  // A run started here has the report rows. A replay announced over the WebSocket has the
  // metrics only.
  const result = selected ? (runs[selected.id] ?? null) : null;
  const announced = selected ? (replays[selected.id] ?? Object.values(replays).at(-1) ?? null) : null;
  const compare: { metrics: WorkflowMetrics; first_run: WorkflowFirstRun } | null = result ?? announced;
  const replayCount = useChangeCount(compare);

  function start(id: string, params: Record<string, unknown>) {
    setSelectedId(id);
    // A failure is already shown as a toast with the API error code (lib/api.ts).
    void run(id, params).catch(() => undefined);
  }

  const rows: ReportRow[] = result ? result.rows.map((cells, index) => ({ key: String(index), cells })) : [];

  return (
    <TwoPane
      title="Workflows"
      left={
        <Pane title="Sun Chariot workflows" meta={formatNumber(workflows.length)}>
          {workflows.length > 0 ? (
            <div className="flex flex-col gap-3 p-3">
              {workflows.map((workflow) => (
                <WorkflowCard
                  key={workflow.id}
                  workflow={workflow}
                  selected={workflow.id === selected?.id}
                  running={runningId === workflow.id}
                  onSelect={() => setSelectedId(workflow.id)}
                  onRun={(params) => start(workflow.id, params)}
                />
              ))}
            </div>
          ) : (
            <EmptyState
              icon={FlowArrow}
              title="No workflows compiled yet"
              hint="An approved report becomes a workflow that replays without a model."
              className="m-4"
            />
          )}
        </Pane>
      }
      right={
        <Pane title={selected?.name ?? "Report"} meta={selected ? `v${formatNumber(selected.version)}` : undefined}>
          {selected ? (
            <>
              {compare ? (
                <div className="border-b border-line p-4">
                  <MetricsCompare key={replayCount} firstRun={compare.first_run} metrics={compare.metrics} />
                </div>
              ) : null}
              {result ? (
                <PaneSection title={`Report (${formatNumber(rows.length)} rows)`}>
                  <PlainTable
                    caption={`${selected.name}: replayed report`}
                    columns={reportColumns(result.columns, result.rows)}
                    rows={rows}
                    rowKey={(row) => row.key}
                    motionRows="enter"
                  />
                </PaneSection>
              ) : (
                <EmptyState
                  icon={FlowArrow}
                  title={compare ? "Replayed elsewhere" : "Not run yet"}
                  hint={
                    compare
                      ? "Press Run to see the report rows here."
                      : "Press Run. The report replays as a script, with no model call."
                  }
                  className="m-4"
                />
              )}
              <details className="group border-t border-line">
                <summary className="cursor-pointer select-none px-4 py-3 font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim hover:text-text">
                  Definition and envelope
                </summary>
                <div className="px-4 pb-2">
                  <SqlBlock sql={selected.template_sql} label="Template" maxHeight={140} />
                </div>
                <Facts
                  items={[
                    { label: "Reads", value: selected.envelope.tables_read.join(", ") || "—" },
                    { label: "Writes", value: selected.envelope.tables_written.join(", ") || "none" },
                    { label: "Max rows written", value: formatNumber(selected.envelope.max_rows_written) },
                    { label: "Delete allowed", value: selected.envelope.allow_delete ? "yes" : "no" },
                    {
                      label: "Schema hash",
                      value: <span className="font-mono">{shortHash(selected.schema_hash, 16)}</span>,
                    },
                  ]}
                />
              </details>
            </>
          ) : (
            <EmptyState icon={FlowArrow} title="No workflow selected" className="m-4" />
          )}
        </Pane>
      }
    />
  );
}
