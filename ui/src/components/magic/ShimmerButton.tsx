import { motion } from "framer-motion";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, secs } from "@/theme/motion";

export interface ShimmerButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  /**
   * Increase this number to play one shimmer sweep (§6.2 Sign, step 2).
   * 0 means it has not played. The sweep never loops on its own.
   */
  sweep?: number;
  /** Rendered behind the label, inside the button (the press-and-hold fill). */
  underlay?: ReactNode;
  /**
   * Scale to 0.97 while pressed. False for press-and-hold, where the fill
   * is the feedback and a shrinking edge must not slip out from under the pointer.
   */
  press?: boolean;
}

/**
 * Shimmer Button, local copy adapted from Magic UI for "Approve + sign".
 * Violet (approvals), with a single light sweep that the caller triggers.
 * Press-and-hold and the signed state are handled by the hold-to-sign button.
 */
export function ShimmerButton({ sweep = 0, underlay, press = true, className, children, type, ...props }: ShimmerButtonProps) {
  const { reduced } = useMotionSettings();

  return (
    <button
      type={type ?? "button"}
      className={cn(
        "relative inline-flex h-12 cursor-pointer items-center justify-center gap-2 overflow-hidden whitespace-nowrap rounded-chip border border-violet/70 bg-violet/20 px-6 font-sans text-base font-semibold text-text hover:bg-violet/30 disabled:cursor-not-allowed disabled:opacity-45",
        press ? "motion-press" : "transition-colors duration-150",
        className,
      )}
      {...props}
    >
      {underlay}
      {sweep > 0 && !reduced ? (
        <motion.span
          key={sweep}
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 left-0 w-1/2 -skew-x-12 bg-linear-to-r from-transparent via-text/45 to-transparent"
          initial={{ x: "-120%" }}
          animate={{ x: "320%" }}
          transition={{ duration: secs(DURATION.shimmer), ease: EASE.inOut }}
        />
      ) : null}
      <span className="relative inline-flex items-center gap-2">{children}</span>
    </button>
  );
}
