import type { RiskWeights } from "@contracts/schemas";
import { formatScore } from "@/lib/format";
import { estimateScore, WEIGHT_KEYS } from "@/lib/policy";
import type { ProposalRecord } from "@/lib/store";

export interface DraftPreviewProps {
  record: ProposalRecord | null;
  /** Null while a draft weight is not a valid number. */
  weights: RiskWeights | null;
}

/**
 * The newest proposal's stored breakdown re-weighted with the draft weights.
 * An estimate: the terms are the ones the Eye measured; sensitivity edits and
 * the decision rules apply only when the Eye reviews again.
 */
export function DraftPreview({ record, weights }: DraftPreviewProps) {
  if (record === null) {
    return (
      <p className="m-0 px-4 pb-3 pt-1 text-sm text-text-dim">
        No proposal in this tab yet. Run one, then come back to see how the draft weights would score it.
      </p>
    );
  }
  const { risk } = record.report;
  const estimate = weights ? estimateScore(risk, weights) : null;
  const title = `${record.report.statement_type} on ${record.report.target_table ?? "no table"}`;

  return (
    <div className="flex flex-col gap-2 px-4 pb-3 pt-1">
      <p className="m-0 truncate text-sm text-text" title={record.proposal.sql}>
        {title} <span className="font-mono text-text-dim">{record.proposal.id}</span>
      </p>
      <table className="w-full border-collapse text-sm">
        <caption className="sr-only">Risk terms under the stored and the draft weights</caption>
        <thead>
          <tr className="text-left font-label text-xs uppercase tracking-[0.1em] text-text-dim">
            <th scope="col" className="py-1 font-semibold">Term</th>
            <th scope="col" className="py-1 text-right font-semibold">Value</th>
            <th scope="col" className="py-1 text-right font-semibold">Scored</th>
            <th scope="col" className="py-1 text-right font-semibold">Draft</th>
          </tr>
        </thead>
        <tbody className="font-mono tabular-nums">
          {WEIGHT_KEYS.map((key) => (
            <tr key={key} className="border-t border-line">
              <th scope="row" className="py-1 text-left font-sans font-normal text-text">{key}</th>
              <td className="py-1 text-right text-text-dim">{formatScore(risk[key])}</td>
              <td className="py-1 text-right text-text">{formatScore(risk[key] * risk.weights[key])}</td>
              <td className="py-1 text-right text-sun-gold">
                {estimate ? formatScore(estimate.terms[key].draft) : "—"}
              </td>
            </tr>
          ))}
          <tr className="border-t border-line">
            <th scope="row" className="py-1 text-left font-sans font-semibold text-text">Score</th>
            <td className="py-1" />
            <td className="py-1 text-right font-semibold text-text">{formatScore(risk.score)}</td>
            <td className="py-1 text-right font-semibold text-sun-gold">
              {estimate ? formatScore(estimate.score) : "—"}
            </td>
          </tr>
        </tbody>
      </table>
      <p className="m-0 text-sm text-text-dim">
        Estimate with the draft weights{risk.floor !== null ? `, keeping the floor of ${formatScore(risk.floor)}` : ""}.
        The real score comes from the next review or preview.
      </p>
    </div>
  );
}
