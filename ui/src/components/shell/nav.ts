import {
  Books,
  ClockCounterClockwise,
  Eye,
  UsersThree,
  GridFour,
  House,
  ListChecks,
  type Icon,
  Sliders,
} from "@phosphor-icons/react";

export interface ScreenLink {
  id: string;
  /** Plain names per §6.4. */
  label: string;
  path: string;
  icon: Icon;
}

export const DESKTOP_SCREEN: ScreenLink = { id: "desktop", label: "Desktop", path: "/desktop", icon: House };

/** The safety-layer screens, in demo order (§5.9). */
export const DEMO_SCREENS: readonly ScreenLink[] = [
  { id: "knowledge", label: "Knowledge", path: "/knowledge", icon: Books },
  { id: "interceptor", label: "Interceptor", path: "/interceptor", icon: Eye },
  { id: "agents", label: "Agents", path: "/agents", icon: UsersThree },
  { id: "rules", label: "Rules", path: "/rules", icon: ListChecks },
  { id: "scoreboard", label: "Scoreboard", path: "/scoreboard", icon: GridFour },
];

/** Reachable, but not a demo beat: sits apart at the bottom of the dock. */
export const AUDIT_SCREEN: ScreenLink = {
  id: "audit",
  label: "Audit",
  path: "/audit",
  icon: ClockCounterClockwise,
};

/** Risk weights and table sensitivity: a judge and Q&A tool, not a demo beat. */
export const POLICY_SCREEN: ScreenLink = {
  id: "policy",
  label: "Policy",
  path: "/policy",
  icon: Sliders,
};

/** Below the dock's divider, in order. */
export const UTILITY_SCREENS: readonly ScreenLink[] = [POLICY_SCREEN, AUDIT_SCREEN];

export const ALL_SCREENS: readonly ScreenLink[] = [DESKTOP_SCREEN, ...DEMO_SCREENS, ...UTILITY_SCREENS];

/** "⌘" on Apple devices, "Ctrl" elsewhere. */
export const MOD_KEY: string = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl";
