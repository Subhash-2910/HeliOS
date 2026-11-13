import { animate, motion, useMotionValue, useTransform } from "framer-motion";
import { useEffect, useMemo } from "react";
import { BigNumber } from "@/components/BigNumber";
import { formatScore } from "@/lib/format";
import { RISK_BAND_LABEL, RISK_THRESHOLDS, riskBand } from "@/lib/risk";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, secs } from "@/theme/motion";

/** Half-width of the colour blend around each threshold, in score units. */
const BLEND = 0.05;

function token(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function clamp01(value: number): number {
  return Math.min(1, Math.max(0, value));
}

export interface RiskDialProps {
  /** `report.risk.score`, 0..1. */
  score: number;
  /** Width in px. */
  size?: number;
  /** Arc length in degrees: 180 is a sun on the horizon, 270 a gauge. */
  sweep?: 180 | 270;
  stroke?: number;
  /** Delay before the sweep and the number, ms at 1x. */
  delay?: number;
  /** Safer query: the number is shown in the ok colour (the arc stays on the ramp). */
  safe?: boolean;
  /** Faint filled disc behind the arc, in the arc's colour. */
  sun?: boolean;
  numberSize?: "md" | "lg";
  className?: string;
}

/**
 * Risk arc (§6.2): sweeps to the score in 700 ms while its colour moves along
 * the sunlight ramp, gold -> ember -> danger, changing at 0.30 and 0.70.
 * A new score sweeps from the old one, so the safer query visibly falls back.
 */
export function RiskDial({
  score,
  size = 200,
  sweep = 270,
  stroke = 12,
  delay = 0,
  safe = false,
  sun = false,
  numberSize = "lg",
  className,
}: RiskDialProps) {
  const { reduced, speed } = useMotionSettings();
  const target = clamp01(score);
  const progress = useMotionValue(reduced ? target : 0);

  const ramp = useMemo(() => {
    const gold = token("--sun-gold");
    const ember = token("--sun-orange");
    const danger = token("--danger");
    return [gold, gold, ember, ember, danger, danger];
  }, []);
  const { mid, high } = RISK_THRESHOLDS;
  const colour = useTransform(
    progress,
    [0, mid - BLEND, mid + BLEND, high - BLEND, high + BLEND, 1],
    ramp,
  );

  useEffect(() => {
    if (reduced) {
      progress.set(target);
      return;
    }
    const controls = animate(progress, target, {
      duration: secs(DURATION.dial),
      delay: secs(delay),
      ease: EASE.out,
    });
    return () => controls.stop();
  }, [target, delay, reduced, speed, progress]);

  // Geometry. Angles in degrees, clockwise from the positive x axis (SVG y is down).
  const radius = (size - stroke) / 2;
  const cx = size / 2;
  const cy = radius + stroke / 2;
  const startDeg = 270 - sweep / 2;
  const point = (deg: number, r: number): [number, number] => {
    const rad = (deg * Math.PI) / 180;
    return [cx + r * Math.cos(rad), cy + r * Math.sin(rad)];
  };
  const [x0, y0] = point(startDeg, radius);
  const [x1, y1] = point(startDeg + sweep, radius);
  const height = Math.max(y0, cy) + stroke / 2;
  const arc = `M ${x0} ${y0} A ${radius} ${radius} 0 ${sweep > 180 ? 1 : 0} 1 ${x1} ${y1}`;
  const ticks = [mid, high].map((t) => {
    const deg = startDeg + sweep * t;
    return [point(deg, radius - stroke / 2 - 4), point(deg, radius - stroke / 2 - 11)] as const;
  });

  const band = riskBand(target);

  return (
    <div
      className={cn("relative shrink-0", className)}
      style={{ width: size, height }}
      role="img"
      aria-label={`Risk ${formatScore(score)}, ${RISK_BAND_LABEL[band]}`}
    >
      <svg viewBox={`0 0 ${size} ${height}`} width={size} height={height} className="block" aria-hidden="true">
        {sun ? <motion.path d={`${arc} Z`} style={{ fill: colour }} fillOpacity={0.09} /> : null}
        <path d={arc} fill="none" stroke="var(--line)" strokeWidth={stroke} strokeLinecap="round" />
        <motion.path
          d={arc}
          fill="none"
          strokeWidth={stroke}
          strokeLinecap="round"
          style={{ pathLength: progress, stroke: colour }}
        />
        {ticks.map(([[ax, ay], [bx, by]], index) => (
          <line key={index} x1={ax} y1={ay} x2={bx} y2={by} stroke="var(--text-dim)" strokeWidth={1.5} />
        ))}
      </svg>
      <div
        className={cn(
          "absolute inset-x-0 top-0 flex flex-col items-center",
          sweep === 180 ? "justify-end" : "justify-center",
        )}
        style={{ height: sweep === 180 ? height : cy * 2 }}
        aria-hidden="true"
      >
        <span className="font-label text-sm font-semibold uppercase tracking-[0.16em] text-text-dim">Risk</span>
        <BigNumber
          value={score}
          kind="score"
          size={numberSize}
          tone={safe ? "ok" : band === "high" ? "danger" : "default"}
          delay={delay}
          className="items-center gap-0"
        />
      </div>
    </div>
  );
}
