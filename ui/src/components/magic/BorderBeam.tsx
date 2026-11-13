import { motion } from "framer-motion";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, secs } from "@/theme/motion";

export interface BorderBeamProps {
  /** Length of the beam in px. */
  size?: number;
  /** Border thickness in px. */
  width?: number;
  /** CSS colours; defaults run danger -> ember for the pending frozen card. */
  from?: string;
  to?: string;
  className?: string;
}

/**
 * Border Beam, local copy adapted from Magic UI. A light that travels around
 * the border of its parent and loops until the parent unmounts it (§6.2: on
 * the pending frozen card, until a decision). The parent needs `relative` and
 * a border radius. With reduced motion it is a steady coloured border.
 */
export function BorderBeam({
  size = 140,
  width = 1.5,
  from = "var(--danger)",
  to = "var(--sun-orange)",
  className,
}: BorderBeamProps) {
  const { reduced, speed } = useMotionSettings();

  if (reduced) {
    return (
      <div
        aria-hidden="true"
        className={cn("pointer-events-none absolute inset-0 rounded-[inherit]", className)}
        style={{ border: `${width}px solid ${from}` }}
      />
    );
  }

  return (
    <div
      aria-hidden="true"
      className={cn(
        "pointer-events-none absolute inset-0 rounded-[inherit] border-transparent [mask-clip:padding-box,border-box] [mask-composite:intersect] [mask-image:linear-gradient(transparent,transparent),linear-gradient(black,black)]",
        className,
      )}
      style={{ borderWidth: width, borderStyle: "solid" }}
    >
      <motion.div
        // Remount when the lab speed changes so the loop restarts at the new pace.
        key={speed}
        className="absolute aspect-square"
        style={{
          width: size,
          offsetPath: `rect(0 auto auto 0 round ${size}px)`,
          background: `linear-gradient(to left, ${from}, ${to}, transparent)`,
        }}
        initial={{ offsetDistance: "0%" }}
        animate={{ offsetDistance: "100%" }}
        transition={{ duration: secs(DURATION.beamLap), ease: "linear", repeat: Infinity }}
      />
    </div>
  );
}
