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

  // Motion pass: the calm, everyday motion outside the hero moments.
  /** Base duration: a screen fading and sliding in. */
  base: 200,
  /** A screen fading out before the next one comes in (quicker than the enter). */
  screenOut: 80,
  /** Lists: delay between rows on first enter (only the first LIST_STAGGER_CAP rows wait). */
  listStagger: 40,
  /** Lists: one row fading and sliding in. */
  listIn: 200,
  /** Layout: an element sliding to its new place when content around it changes size. */
  layout: 220,
  /** Buttons: press scale (CSS, via --dur-press). */
  press: 100,
  /** Primary buttons: hover glow and lift (CSS, via --dur-hover). */
  hover: 150,
  /** Copy buttons: icon morph to the check and back. */
  copyMorph: 150,
  /** Copy buttons: how long the check stays. */
  copiedHold: 1200,
  /** Dialogs (command palette): panel fading and scaling in. */
  dialogIn: 160,
  /** A banner or panel leaving (fade only). */
  exit: 120,
} as const;

export type DurationName = keyof typeof DURATION;

/**
 * Rejection choreography start times, ms at 1x, from the banner mounting
 * (§6.2 hero table, in order): slide, shake, REJECTED stamp, then the signed
 * button drains from violet to danger while "Re-run preview" takes focus.
 */
export const REJECT_AT = {
  slide: 0,
  shake: DURATION.bannerSlide,
  stamp: DURATION.bannerSlide + DURATION.shake,
  colour: DURATION.bannerSlide + DURATION.shake + DURATION.stamp,
  focus: DURATION.bannerSlide + DURATION.shake + DURATION.stamp,
} as const;

/** Distance of the rejection shake, px. */
export const SHAKE_PX = 6;

/** Screen switch: how far the new screen slides up as it fades in, px. */
export const SCREEN_SLIDE_PX = 8;
/** Lists: how far a row slides up as it fades in, px. */
export const LIST_SLIDE_PX = 8;
/** Lists: rows past this index enter with the last row's delay, so a long list is not slow. */
export const LIST_STAGGER_CAP = 10;
/** Buttons: scale while pressed. */
export const PRESS_SCALE = 0.97;
/** Chips: scale a chip pops from when it appears or changes value. */
export const CHIP_POP_FROM = 0.85;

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
  /** Chips popping in or on a new value: small overshoot, settles in about 200 ms. */
  chipPop: { stiffness: 520, damping: 26 },
} as const;

/**
 * CSS custom properties for the motion that lives in CSS (button press and
 * hover). tokens.css divides them by --motion-speed, so the lab speed reaches
 * them too. Set once, from these constants, so CSS has no duration of its own.
 */
export function exposeDurationsToCss(root: HTMLElement): void {
  root.style.setProperty("--dur-press", `${DURATION.press}ms`);
  root.style.setProperty("--dur-hover", `${DURATION.hover}ms`);
  root.style.setProperty("--dur-reduced", `${DURATION.reducedFade}ms`);
  root.style.setProperty("--press-scale", String(PRESS_SCALE));
}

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
