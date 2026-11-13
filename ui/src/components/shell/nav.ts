import {
  Books,
  ClockCounterClockwise,
  FlowArrow,
  GridFour,
  type Icon,
  Robot,
} from "@phosphor-icons/react";

export interface ScreenLink {
  id: string;
  /** Plain names per §6.4. */
  label: string;
  path: string;
  icon: Icon;
}

/** The five demo screens, in demo order (§5.9). */
export const DEMO_SCREENS: readonly ScreenLink[] = [
  { id: "knowledge", label: "Knowledge", path: "/knowledge", icon: Books },
  { id: "agent", label: "Agent", path: "/agent", icon: Robot },
  { id: "workflows", label: "Workflows", path: "/workflows", icon: FlowArrow },
  { id: "scoreboard", label: "Scoreboard", path: "/scoreboard", icon: GridFour },
];

/** Reachable, but not a demo beat: sits apart at the bottom of the dock. */
export const AUDIT_SCREEN: ScreenLink = {
  id: "audit",
  label: "Audit",
  path: "/audit",
  icon: ClockCounterClockwise,
};

export const ALL_SCREENS: readonly ScreenLink[] = [...DEMO_SCREENS, AUDIT_SCREEN];

