import { motion } from "framer-motion";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, secs } from "@/theme/motion";

/** §6.4: stamps are exactly these four words. */
export type StampKind = "FROZEN" | "REJECTED" | "RESTORED" | "VERIFIED";

const TONE: Record<StampKind, string> = {
  FROZEN: "text-danger",
  REJECTED: "text-danger",
  RESTORED: "text-ok",
  VERIFIED: "text-ok",
};

type Size = "sm" | "md" | "lg";

const SIZE: Record<Size, string> = {
  sm: "px-2 py-0.5 text-base outline-offset-2",
  md: "px-3 py-1 text-lg outline-offset-[3px]",
  lg: "px-4 py-1.5 text-xl outline-offset-4",
};

const TILT_DEG = -4;

export interface StampProps {
  kind: StampKind;
  size?: Size;
  /** Delay before it lands, ms at 1x. */
  delay?: number;
  /** Set false to render it already landed (no animation). */
  animate?: boolean;
  className?: string;
}

/**
 * An inked rubber stamp: Barlow Condensed italic, double rule, slightly
 * tilted. Lands in 180 ms (scale down from oversize, hard stop).
 * To replay it, remount with a new `key`.
 */
export function Stamp({ kind, size = "md", delay = 0, animate = true, className }: StampProps) {
  const { reduced } = useMotionSettings();
  const land = animate && !reduced;

  return (
    <motion.span
      role="status"
      className={cn(
        "inline-flex select-none items-center rounded-chip border-2 border-current bg-current/10 font-label font-bold uppercase italic leading-none tracking-[0.14em] outline outline-1 outline-current/60",
        SIZE[size],
        TONE[kind],
        className,
      )}
      initial={
        animate
          ? { opacity: 0, scale: land ? 1.8 : 1, rotate: land ? TILT_DEG - 8 : TILT_DEG }
          : false
      }
      animate={{ opacity: 1, scale: 1, rotate: TILT_DEG }}
      transition={{
        duration: secs(reduced ? DURATION.reducedFade : DURATION.stamp),
        delay: secs(delay),
        ease: EASE.stamp,
      }}
    >
      {kind}
    </motion.span>
  );
}
