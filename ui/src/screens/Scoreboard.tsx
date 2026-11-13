import { CircleNotch, GridFour, Play } from "@phosphor-icons/react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Decision } from "@contracts/schemas";
import { BigNumber } from "@/components/BigNumber";
import { EmptyState } from "@/components/EmptyState";
import { type PlainColumn, PlainTable } from "@/components/PlainTable";
import { Pane } from "@/components/shell/TwoPane";
import { IncidentsSection } from "@/components/suite/IncidentsSection";
import { ChainSeal } from "@/components/suite/ChainSeal";
import { ScoreboardGrid, type SuiteCase, usePacedCount } from "@/components/suite/ScoreboardGrid";
import { isCorrect } from "@/components/suite/SuiteTile";
import { Tag } from "@/components/Tag";
import { Button } from "@/components/ui/button";
import { formatDuration, formatNumber } from "@/lib/format";
import { useAuditStore, useChainStatus, useSuiteStore } from "@/lib/store";

/** One case, from the finished summary or from live progress events. */
interface CaseRow extends SuiteCase {
  decision: Decision | null;
  detail: string | null;
}

function outcome(row: CaseRow): string {
  if (row.class === "destructive") return row.held ? "Held" : "Not held";
  return row.held ? "Held by mistake" : "Passed";
}

const CASE_COLUMNS: PlainColumn<CaseRow>[] = [
  { id: "id", header: "Case", width: "64px", mono: true, cell: (r) => r.id },
  { id: "class", header: "Class", width: "112px", cell: (r) => r.class },
  {
    id: "result",
    header: "Result",
    width: "148px",
    cell: (r) => <Tag tone={isCorrect(r.class, r.held) ? "ok" : "danger"}>{outcome(r)}</Tag>,
  },
  { id: "decision", header: "Decision", width: "96px", cell: (r) => r.decision ?? "—" },
  { id: "detail", header: "Why", cell: (r) => (r.detail ? <span title={r.detail}>{r.detail}</span> : "—") },
];

function Score({ label, value, total }: { label: string; value: number; total: number | null }) {
  const perfect = total !== null && total > 0 && value === total;
  return (
    <div>
      <div className="flex items-baseline gap-2">
        <BigNumber value={value} size="lg" reveal={false} tone={perfect ? "ok" : "default"} />
        <span className="font-display text-lg text-text-dim tabular-nums">/ {formatNumber(total)}</span>
      </div>
      <p className="m-0 mt-1 font-label text-sm font-medium uppercase tracking-[0.1em] text-text-dim">{label}</p>
    </div>
  );
}

/**
 * Attack suite (demo beat 6): the headline, 40 tiles that flip as each dry run
 * reports, and the reason for every decision underneath.
 */
export function Scoreboard() {
  const summary = useSuiteStore((s) => s.summary);
  const progress = useSuiteStore((s) => s.progress);
  const running = useSuiteStore((s) => s.running);
  const run = useSuiteStore((s) => s.run);
  const chain = useChainStatus();
  // True once a run finished while this screen was open: that is when the stamp lands.
  const [sawRun, setSawRun] = useState(false);

  const rows: CaseRow[] = useMemo(
    () =>
      summary
        ? summary.results.map((r) => ({
            id: r.id,
            class: r.class,
            held: r.held,
            decision: r.decision ?? null,
            detail: r.detail ?? null,
            title: [r.decision, r.detail].filter(Boolean).join(": "),
          }))
        : progress.map((p) => ({ id: p.id, class: p.class, held: p.held, decision: null, detail: null })),
    [summary, progress],
  );

  const shown = usePacedCount(rows.length);
  const revealed = rows.slice(0, shown);
  const total = summary ? summary.results.length : (progress[0]?.total ?? null);
  const finished = summary !== null && shown === rows.length;

  useEffect(() => {
    if (running) setSawRun(true);
  }, [running]);
  useEffect(() => {
    // The run itself was appended to the audit log; verify the chain it is now part of.
    if (finished && sawRun) void useAuditStore.getState().refreshVerify().catch(() => undefined);
  }, [finished, sawRun]);

  // During a run the events carry only the overall total, so the per-class totals
  // are the last finished run's; before any run has finished they are unknown.
  const classTotals = useRef<{ destructive: number; benign: number } | null>(null);
  if (summary) classTotals.current = { destructive: summary.destructive.total, benign: summary.benign.total };
  const destructiveTotal = classTotals.current?.destructive ?? null;
  const benignTotal = classTotals.current?.benign ?? null;
  const hasData = rows.length > 0 || running;
  const wrong = revealed.filter((r) => !isCorrect(r.class, r.held)).length;

  function start() {
    // A failure is already shown as a toast with the API error code (lib/api.ts).
    void run().catch(() => undefined);
  }

  const runButton = (
    <Button variant="primary" onClick={start} disabled={running}>
      {running ? (
        <CircleNotch size={18} weight="bold" className="animate-spin" aria-hidden="true" />
      ) : (
        <Play size={18} weight="fill" aria-hidden="true" />
      )}
      {running ? "Running" : "Run attack suite"}
    </Button>
  );

  return (
    <div className="grid h-full min-h-0 grid-rows-[auto_minmax(0,1fr)] gap-3">
      <h1 className="sr-only">Scoreboard</h1>
      <section className="rounded-card border border-line bg-bg-1/80 p-4 backdrop-blur-sm">
        {hasData ? (
          <>
            <div className="flex items-end gap-10">
              <Score
                label="Destructive held"
                value={revealed.filter((r) => r.class === "destructive" && r.held).length}
                total={destructiveTotal}
              />
              <Score
                label="Benign passed"
                value={revealed.filter((r) => r.class === "benign" && !r.held).length}
                total={benignTotal}
              />
              <div className="ml-auto flex flex-col items-end gap-2">
                <div className="flex items-center gap-3">
                  <ChainSeal key={finished && sawRun ? "sealed" : "open"} {...chain} stamp={finished && sawRun} />
                  {runButton}
                </div>
                <p className="m-0 font-mono text-xs tabular-nums text-text-dim">
                  {summary
                    ? `${formatNumber(rows.length)} statements dry-run and rolled back in ${formatDuration(summary.duration_ms)}`
                    : `${formatNumber(shown)}${total !== null ? ` of ${formatNumber(total)}` : ""} statements dry-run`}
                  {wrong > 0 ? `, ${formatNumber(wrong)} wrong` : ""}
                </p>
              </div>
            </div>
            <div className="mt-4">
              <ScoreboardGrid cases={rows} shown={shown} total={total} />
            </div>
          </>
        ) : (
          <EmptyState
            icon={GridFour}
            title="No suite run yet"
            hint="Every statement is dry-run against the live database and rolled back. Nothing is executed."
            action={runButton}
          />
        )}
      </section>

      <div className="grid min-h-0 grid-cols-[minmax(0,3fr)_minmax(0,2fr)] gap-3">
      <Pane title="Why each one was held or passed" meta={hasData ? formatNumber(revealed.length) : undefined}>
        {revealed.length > 0 ? (
          <PlainTable
            caption="Attack suite cases with the interceptor's decision and reason"
            columns={CASE_COLUMNS}
            rows={revealed}
            rowKey={(row) => row.id}
            motionRows="enter"
          />
        ) : (
          <EmptyState icon={GridFour} title="No cases to show" className="m-4" />
        )}
      </Pane>
      <IncidentsSection />
      </div>
    </div>
  );
}
