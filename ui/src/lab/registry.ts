/**
 * Motion lab registry (§6.2 replay rule): every animation in the app registers
 * here so it can be replayed on its own from /lab at any speed. An animation
 * that is not registered is not done.
 *
 * Later prompts add theirs with `registerLabAnimation` from a module imported
 * in screens/Lab.tsx (see lab/primitives.tsx for the pattern).
 */
import type { ReactNode } from "react";

/** The groups /lab shows, in order: where in the app each animation plays. */
export const LAB_SCREENS = [
  "Shell",
  "Everywhere",
  "Knowledge",
  "Agent",
  "Freeze overlay",
  "Interceptor",
  "Workflows",
  "Scoreboard",
  "Audit",
] as const;
export type LabScreen = (typeof LAB_SCREENS)[number];

export interface LabAnimation {
  /** Stable id, also the order key. */
  id: string;
  label: string;
  /** The screen it plays on; /lab groups the cards by it. */
  screen: LabScreen;
  /** What fires it in the real flow, e.g. "proposal.frozen". */
  trigger: string;
  /** Human-readable timing at 1x, built from theme/motion.ts constants. */
  duration: string;
  easing: string;
  /** True for the six §6.2 hero moments. */
  hero?: boolean;
  /**
   * Render the animation. The lab remounts the result on every Replay (new
   * React key), so mount animations simply play again. `replay` is the count
   * of replays so far, for components driven by a counter prop.
   */
  render: (context: { replay: number }) => ReactNode;
}

const animations = new Map<string, LabAnimation>();

/** Registering the same id again replaces it (keeps hot reload tidy). */
export function registerLabAnimation(animation: LabAnimation): void {
  animations.set(animation.id, animation);
}

export function getLabAnimations(): LabAnimation[] {
  return [...animations.values()];
}
