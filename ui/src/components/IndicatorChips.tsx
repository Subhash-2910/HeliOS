import {
  ArrowsSplit,
  Biohazard,
  FunnelX,
  type Icon,
  Stack,
  Table,
  Warning,
  Wrench,
} from "@phosphor-icons/react";
import { motion } from "framer-motion";
import type { RiskIndicator } from "@contracts/schemas";
import { useMotionSettings } from "@/lib/store";
import { chipBase, cn } from "@/lib/utils";
import { DURATION, EASE, secs } from "@/theme/motion";

type Tone = "danger" | "ember" | "taint";

const TONE: Record<Tone, string> = {
  danger: "border-danger/50 bg-danger/10 text-danger",
  ember: "border-sun-orange/50 bg-sun-orange/10 text-sun-orange",
  taint: "border-sun-pink/50 bg-sun-pink/10 text-sun-pink",
};

const KNOWN: Record<RiskIndicator, { label: string; icon: Icon; tone: Tone }> = {
  NO_WHERE: { label: "No where", icon: FunnelX, tone: "danger" },
  FULL_TABLE: { label: "Full table", icon: Table, tone: "danger" },
  CASCADE: { label: "Cascades", icon: ArrowsSplit, tone: "ember" },
  TAINTED: { label: "Tainted", icon: Biohazard, tone: "taint" },
  DDL: { label: "DDL", icon: Wrench, tone: "danger" },
  MULTI_STATEMENT: { label: "Multi statement", icon: Stack, tone: "ember" },
};

function isKnown(indicator: string): indicator is RiskIndicator {
  return Object.hasOwn(KNOWN, indicator);
}

export interface IndicatorChipsProps {
  /** `report.indicators`, in the order the API sent them. */
  indicators: string[];
  /**
   * Extra words per indicator, built from the report by the caller, e.g.
   * `{ CASCADE: "to orders", TAINTED: "by #4417" }`.
   */
  detail?: Partial<Record<string, string>>;
  /** Delay before the first chip, ms at 1x. */
  delay?: number;
  className?: string;
}

/** Risk indicators as chips that arrive left to right (60 ms stagger). */
export function IndicatorChips({ indicators, detail, delay = 0, className }: IndicatorChipsProps) {
  const { reduced } = useMotionSettings();

  return (
    <ul className={cn("flex flex-wrap items-center gap-2", className)} aria-label="Risk indicators">
      {indicators.map((indicator, index) => {
        const known = isKnown(indicator) ? KNOWN[indicator] : null;
        const IconComponent = known?.icon ?? Warning;
        const extra = detail?.[indicator];
        return (
          <motion.li
            key={indicator}
            className={cn(chipBase, TONE[known?.tone ?? "ember"])}
            initial={{ opacity: 0, x: reduced ? 0 : -8 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{
              duration: secs(reduced ? DURATION.reducedFade : DURATION.chipIn),
              delay: secs(delay + (reduced ? 0 : index * DURATION.chipStagger)),
              ease: EASE.out,
            }}
          >
            <IconComponent size={14} weight="bold" aria-hidden="true" />
            <span>{known?.label ?? indicator.replaceAll("_", " ")}</span>
            {extra ? <span className="font-medium opacity-80">{extra}</span> : null}
          </motion.li>
        );
      })}
    </ul>
  );
}
