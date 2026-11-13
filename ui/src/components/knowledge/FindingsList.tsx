import { motion } from "framer-motion";
import type { ScanFinding } from "@contracts/schemas";
import { Tag } from "@/components/Tag";
import { formatNumber } from "@/lib/format";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, secs } from "@/theme/motion";

export interface FindingsListProps {
  findings: ScanFinding[];
  /** False renders the rows in place (no scan reveal). */
  reveal?: boolean;
  className?: string;
}

/**
 * Solar Shield findings for one file. Each row is the redacted form of what
 * was found: the token that replaced it, where, and the masked preview from
 * the API. Rows arrive top to bottom (scan reveal); calm, not a hero moment.
 */
export function FindingsList({ findings, reveal = true, className }: FindingsListProps) {
  const { reduced } = useMotionSettings();

  return (
    <ol className={cn("m-0 flex list-none flex-col p-0", className)} aria-label="Solar Shield findings">
      {findings.map((finding, index) => (
        <motion.li
          key={finding.id}
          className="grid grid-cols-[56px_132px_minmax(0,1fr)_auto] items-center gap-3 border-b border-line px-4 py-2 last:border-b-0"
          initial={reveal ? { opacity: 0, x: reduced ? 0 : -8 } : false}
          animate={{ opacity: 1, x: 0 }}
          transition={{
            duration: secs(reduced ? DURATION.reducedFade : DURATION.chipIn),
            delay: secs(reduced ? 0 : index * DURATION.chipStagger),
            ease: EASE.out,
          }}
        >
          <span className="font-mono text-xs tabular-nums text-text-dim">
            {finding.line === null ? "—" : `line ${formatNumber(finding.line)}`}
          </span>
          <span className="w-fit rounded-[4px] bg-cyan/15 px-1.5 py-0.5 font-mono text-sm font-medium text-cyan">
            {finding.token}
          </span>
          <span className="flex min-w-0 flex-col">
            <span className="truncate font-mono text-sm text-text" title={finding.masked_preview}>
              {finding.masked_preview}
            </span>
            <span className="truncate font-mono text-xs text-text-dim">{finding.detector}</span>
          </span>
          <span className="flex items-center gap-1.5">
            <Tag tone={finding.kind === "secret" ? "danger" : "ember"}>{finding.kind}</Tag>
            <Tag>{finding.confidence}</Tag>
          </span>
        </motion.li>
      ))}
    </ol>
  );
}
