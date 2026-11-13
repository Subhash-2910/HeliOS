/**
 * Motion constants from HELIOS_MASTER.md §6.2, scaled by a global speed
 * multiplier (applies app-wide).
 *
 * Durations below are in milliseconds at 1x. Never use them raw in a
 * transition: go through `secs()` (Framer Motion), `ms()` (CSS, NumberFlow,
 * timers) or `spring()` so the speed setting reaches every animation.
 */

export const SPEEDS = [1, 0.5, 0.25, 0.1] as const;
export type Speed = (typeof SPEEDS)[number];

let multiplier: Speed = 1;

export function setSpeedMultiplier(speed: Speed): void {
  multiplier = speed;
}

export function getSpeedMultiplier(): Speed {
  return multiplier;
}

export function isSpeed(value: unknown): value is Speed {
  return SPEEDS.some((s) => s === value);
}

export const DURATION = {
  /** Freeze: screen dims to 40%. */
  dim: 150,
  /** Freeze: one pulse of the red ring (it pulses twice). */
  ringPulse: 400,
  /** FROZEN / REJECTED / RESTORED / VERIFIED stamp lands. */
  stamp: 180,
  /** Freeze: time the 260 / 22 spring needs to settle (within 2%). */
  freezeSettle: 400,
  /** Freeze: numbers start this long after the overlay settles. */
  numberDelay: 150,
  /** Number reveal and live counters. */
  numberReveal: 600,
  /** Risk dial arc sweep. */
  dial: 700,
  /** Indicator chips, left to right. */
  chipStagger: 60,
  /** A single chip fading in. */
  chipIn: 160,
  /** Sign: press-and-hold fill (safety interaction, stays under reduced motion). */
  signHold: 1000,
  signDrain: 150,
  shimmer: 400,
  signResolve: 200,
  /** Rejection banner. */
  bannerSlide: 200,
  shake: 250,
  colourShift: 200,
  /** Undo: restored rows flash ok. */
  undoFlash: 400,
  /** Sun Chariot metrics. */
  metricStagger: 120,
  metricGlow: 300,
  /** Scoreboard. */
  tileFlip: 300,
  tileMinGap: 40,
  verifiedGlow: 400,
  /** Audit: the verify sweep down the visible rows. */
  verifySweep: 700,
  /** Audit: one row's check mark fading in as the sweep passes. */
  verifyMark: 160,
  /** Border Beam: one lap around the pending card. */
  beamLap: 6000,
  /** Reduced motion: everything becomes a fade of this length. */
  reducedFade: 100,
} as const;

export type DurationName = keyof typeof DURATION;

/** Distance of the rejection shake, px. */
export const SHAKE_PX = 6;

export const EASE = {
  out: [0.16, 1, 0.3, 1],
  inOut: [0.65, 0, 0.35, 1],
  /** Stamp landing: fast in, hard stop. */
  stamp: [0.3, 0, 0.1, 1],
  linear: "linear",
} as const;

export const EASE_CSS = {
  out: "cubic-bezier(0.16, 1, 0.3, 1)",
  inOut: "cubic-bezier(0.65, 0, 0.35, 1)",
  linear: "linear",
} as const;

export const SPRING = {
  /** Freeze overlay 0.96 -> 1. */
  freeze: { stiffness: 260, damping: 22 },
} as const;

/** Milliseconds at the current speed. For CSS, NumberFlow and timers. */
export function ms(duration: number): number {
  return duration / multiplier;
}

/** Seconds at the current speed. For Framer Motion `duration` and `delay`. */
export function secs(duration: number): number {
  return duration / 1000 / multiplier;
}

/**
 * A spring slowed by the speed multiplier. Stretching time by 1/m is the same
 * as multiplying stiffness by m^2 and damping by m, so the curve keeps its shape.
 */
export function spring(config: { stiffness: number; damping: number }): {
  type: "spring";
  stiffness: number;
  damping: number;
} {
  return {
    type: "spring",
    stiffness: config.stiffness * multiplier * multiplier,
    damping: config.damping * multiplier,
  };
}
