import { Swap } from "@/components/motion/Swap";
import { chipBase, cn } from "@/lib/utils";

const DOT: Record<string, string> = {
  live: "bg-sun-gold",
  replay: "bg-text-dim",
  simulated: "bg-sun-orange",
};

export interface ModeChipProps {
  /** `session.mode` or `health.mode`. `null` while unknown. */
  mode: string | null;
  /** Drop the "Agent" word where space is tight (the freeze overlay header). */
  compact?: boolean;
  className?: string;
}

/** Shows how the agent is running: LIVE, REPLAY or SIMULATED. Pops when the mode changes. */
export function ModeChip({ mode, compact = false, className }: ModeChipProps) {
  return (
    <Swap swapKey={mode ?? ""} className={cn(chipBase, "border-line bg-bg-1 text-text", className)}>
      <span
        className={cn("size-1.5 rounded-full", mode ? (DOT[mode] ?? "bg-text-dim") : "bg-line")}
        aria-hidden="true"
      />
      {compact ? <span className="sr-only">Agent</span> : <span className="text-text-dim">Agent</span>}
      <span>{mode ?? "—"}</span>
    </Swap>
  );
}
