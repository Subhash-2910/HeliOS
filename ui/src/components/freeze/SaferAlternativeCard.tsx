import { ShieldCheck } from "@phosphor-icons/react";
import { primaryLinked } from "@/components/freeze/model";
import { formatNumber, formatScore } from "@/lib/format";
import type { ProposalRecord } from "@/lib/store";
import { cn } from "@/lib/utils";

function Figure({ value, label }: { value: string; label: string }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="font-display text-lg font-bold leading-none text-ok">{value}</span>
      <span className="font-label text-xs font-semibold uppercase leading-none tracking-[0.1em] text-text-dim">
        {label}
      </span>
    </div>
  );
}

export interface SaferAlternativeCardProps {
  /** The alternative's own dry-run report, or null if there is none (yet). */
  alternative: ProposalRecord | null;
  loading?: boolean;
  /** "card" stacks; "strip" runs left to right. */
  layout?: "card" | "strip";
  className?: string;
}

/** What the safer statement would do, from its own dry run. The button lives in the action bar. */
export function SaferAlternativeCard({ alternative, loading = false, layout = "card", className }: SaferAlternativeCardProps) {
  const report = alternative?.report ?? null;
  const linked = report ? primaryLinked(report.linked) : null;

  return (
    <section
      className={cn(
        "flex min-h-0 gap-3 overflow-hidden rounded-card border border-ok/35 bg-ok/5 px-4 py-3",
        layout === "card" ? "flex-col" : "items-center gap-6",
        className,
      )}
      aria-label="Safer alternative"
    >
      <h3 className="m-0 flex shrink-0 items-center gap-2 font-label text-sm font-semibold uppercase tracking-[0.1em] text-ok">
        <ShieldCheck size={16} weight="bold" aria-hidden="true" />
        Safer alternative
      </h3>
      {alternative && report ? (
        <>
          <div className="flex shrink-0 gap-6">
            <Figure value={formatNumber(report.direct_rows)} label={`${report.target_table ?? "direct"} rows`} />
            <Figure value={formatNumber(report.linked_rows_total)} label={`linked ${linked?.table ?? "rows"}`} />
            <Figure value={formatScore(report.risk.score)} label="risk" />
          </div>
          <p
            className={cn("m-0 min-w-0 text-sm text-text", layout === "card" ? "line-clamp-4" : "line-clamp-2 flex-1")}
            title={alternative.proposal.rationale}
          >
            {alternative.proposal.rationale}
          </p>
        </>
      ) : (
        <p className="m-0 text-sm text-text-dim">
          {loading ? "Eye of Helios is preparing a narrower statement." : "No safer statement for this action."}
        </p>
      )}
    </section>
  );
}

/** Shown in the same slot once the safer query is on screen: the report's reasons. */
export function ReasonsCard({ reasons, layout = "card", className }: { reasons: string[]; layout?: "card" | "strip"; className?: string }) {
  return (
    <section
      className={cn(
        "flex min-h-0 gap-2 overflow-hidden rounded-card border border-line bg-bg-0 px-4 py-3",
        layout === "card" ? "flex-col" : "items-center gap-6",
        className,
      )}
      aria-label="Why this decision"
    >
      <h3 className="m-0 shrink-0 font-label text-sm font-semibold uppercase tracking-[0.1em] text-text-dim">Why</h3>
      <ul className="m-0 flex min-h-0 list-disc flex-col gap-1 overflow-y-auto pl-4 text-sm text-text">
        {reasons.map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
    </section>
  );
}
