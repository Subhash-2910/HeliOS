import { Swap } from "@/components/motion/Swap";
import { formatScore } from "@/lib/format";
import { RISK_BAND_LABEL, RISK_BAND_VAR, RISK_BANDS, riskBand } from "@/lib/risk";
import { chipBase, cn } from "@/lib/utils";

export interface RiskChipProps {
  /** 0..1 from `report.risk.score`. */
  score: number;
  className?: string;
}

/**
 * Risk score with a three-step sunlight meter (gold, ember, danger). The
 * number of lit steps carries the band, so it reads without colour on a
 * washed-out projector. A new score cross-fades with a small pop.
 */
export function RiskChip({ score, className }: RiskChipProps) {
  const band = riskBand(score);
  const lit = RISK_BANDS.indexOf(band);
  const colour = RISK_BAND_VAR[band];

  return (
    <Swap
      swapKey={formatScore(score)}
      className={cn(chipBase, "bg-bg-1", className)}
      style={{ borderColor: `color-mix(in srgb, ${colour} 55%, transparent)` }}
      aria-label={`Risk ${formatScore(score)}, ${RISK_BAND_LABEL[band]}`}
    >
      <span className="text-text-dim">Risk</span>
      <span className="font-mono text-sm font-medium tabular-nums tracking-normal" style={{ color: colour }}>
        {formatScore(score)}
      </span>
      <span className="flex items-end gap-0.5" aria-hidden="true">
        {RISK_BANDS.map((step, index) => (
          <span
            key={step}
            className="w-1 rounded-full"
            style={{
              height: 6 + index * 3,
              background: index <= lit ? RISK_BAND_VAR[step] : "var(--line)",
            }}
          />
        ))}
      </span>
    </Swap>
  );
}
