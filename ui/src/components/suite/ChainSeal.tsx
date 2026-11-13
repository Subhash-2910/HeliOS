import { motion } from "framer-motion";
import { ChainVerifiedChip, type ChainVerifiedChipProps } from "@/components/ChainVerifiedChip";
import { Stamp } from "@/components/Stamp";
import { useMotionSettings } from "@/lib/store";
import { DURATION, EASE, secs } from "@/theme/motion";

export interface ChainSealProps extends ChainVerifiedChipProps {
  /** Land the VERIFIED stamp (only when the chain really verified). */
  stamp: boolean;
}

/**
 * The audit chain chip, and the last beat of the scoreboard moment (§6.2):
 * when every tile is done and the chain verifies, the VERIFIED stamp lands on
 * the chip with one brand-glow pulse. To replay it, remount with a new `key`.
 */
export function ChainSeal({ stamp, ...chip }: ChainSealProps) {
  const { reduced } = useMotionSettings();
  const land = stamp && chip.state === "verified";
  return (
    <span className="relative inline-flex items-center gap-3">
      <span className="relative inline-flex">
        {land ? (
          <motion.span
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 rounded-chip shadow-glow-brand"
            initial={{ opacity: 0 }}
            animate={{ opacity: reduced ? 0 : [0, 1, 0] }}
            transition={{ duration: secs(DURATION.verifiedGlow), delay: secs(DURATION.stamp), ease: EASE.out }}
          />
        ) : null}
        <ChainVerifiedChip {...chip} />
      </span>
      {land ? <Stamp kind="VERIFIED" size="sm" /> : null}
    </span>
  );
}
