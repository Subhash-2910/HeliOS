import { motion } from "framer-motion";
import type { RiskBreakdown } from "@contracts/schemas";
import { formatScore } from "@/lib/format";
import { RISK_BAND_VAR, riskBand } from "@/lib/risk";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, secs } from "@/theme/motion";

const TERMS = ["impact", "sensitivity", "taint", "structure"] as const;

export interface RiskBreakdownBarsProps {
  risk: RiskBreakdown;
  /** Delay before the bars grow, ms at 1x. */
  delay?: number;
  className?: string;
}

/**
 * The four terms of the risk formula. Each track is as long as the term's
 * weight (its largest possible share of the score); the fill is how much of
 * that the term used. The figure is the share itself: value x weight.
 */
export function RiskBreakdownBars({ risk, delay = 0, className }: RiskBreakdownBarsProps) {
  const { reduced } = useMotionSettings();
  const maxWeight = Math.max(...TERMS.map((term) => risk.weights[term]), Number.EPSILON);
  // One colour for all four bars, the same band as the dial: a high single term
  // inside a low score (sensitivity on the safer query) must not read as an alarm.
  const colour = RISK_BAND_VAR[riskBand(risk.score)];

  return (
    <dl className={cn("m-0 grid grid-cols-[auto_1fr_auto] items-center gap-x-3 gap-y-2", className)}>
      {TERMS.map((term, index) => {
        const value = Math.min(1, Math.max(0, risk[term]));
        const weight = risk.weights[term];
        return (
          <div key={term} className="contents">
            <dt className="font-label text-sm font-semibold uppercase leading-none tracking-[0.1em] text-text-dim">
              {term}
            </dt>
            <dd className="m-0" title={`${formatScore(value)} of weight ${formatScore(weight)}`}>
              <div
                className="h-1.5 overflow-hidden rounded-full bg-line"
                style={{ width: `${(weight / maxWeight) * 100}%` }}
              >
                <motion.div
                  className="h-full origin-left rounded-full transition-colors duration-200"
                  style={{ width: `${value * 100}%`, background: colour }}
                  initial={{ scaleX: reduced ? 1 : 0, opacity: reduced ? 0 : 1 }}
                  animate={{ scaleX: 1, opacity: 1 }}
                  transition={{
                    duration: secs(reduced ? DURATION.reducedFade : DURATION.dial),
                    delay: secs(delay + (reduced ? 0 : index * DURATION.chipStagger)),
                    ease: EASE.out,
                  }}
                />
              </div>
            </dd>
            <dd className="m-0 text-right font-mono text-sm leading-none tabular-nums text-text">
              {formatScore(value * weight)}
            </dd>
          </div>
        );
      })}
      {risk.floor !== null ? (
        <div className="col-span-3 font-mono text-xs leading-none text-text-dim">
          floor {formatScore(risk.floor)}
        </div>
      ) : null}
    </dl>
  );
}
