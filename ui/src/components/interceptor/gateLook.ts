/** How gate actions look: one icon per category, one chip tone per status. */
import { Database, Files, type Icon, Plugs, ShieldWarning, TerminalWindow, Wrench } from "@phosphor-icons/react";
import type { GateActionStatus, GateCategory } from "@contracts/schemas";
import type { TagTone } from "@/components/Tag";

export const CATEGORY_ICON: Record<GateCategory, Icon> = {
  files: Files,
  shell: TerminalWindow,
  leak: ShieldWarning,
  mcp_tool: Plugs,
  sql: Database,
  other: Wrench,
};

export const STATUS_TONE: Record<GateActionStatus, TagTone> = {
  allowed: "neutral",
  held: "ember",
  approved: "ok",
  denied: "neutral",
  blocked: "danger",
  expired: "neutral",
};

/** The stripe down the left edge of a feed row. Allowed rows have none: safe stays quiet. */
export const STATUS_STRIPE: Record<GateActionStatus, string> = {
  allowed: "border-l-transparent",
  held: "border-l-sun-orange",
  approved: "border-l-ok",
  denied: "border-l-text-dim",
  blocked: "border-l-danger",
  expired: "border-l-line",
};
