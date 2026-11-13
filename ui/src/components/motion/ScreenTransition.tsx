import { AnimatePresence } from "framer-motion";
import type { ReactNode } from "react";
import { PresenceDiv } from "@/components/motion/Swap";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, SCREEN_SLIDE_PX, secs } from "@/theme/motion";

export interface ScreenTransitionProps {
  /** The route path: a new value swaps the screen. */
  screenKey: string;
  children: ReactNode;
  className?: string;
}

/**
 * Screen switch: the old screen fades out in 80 ms, then the new one
 * fades in and slides up 8 px over the base duration. Screens remount only
 * when the key changes. Reduced motion: two short fades, no slide.
 */
export function ScreenTransition({ screenKey, children, className }: ScreenTransitionProps) {
  const { reduced } = useMotionSettings();
  return (
    <AnimatePresence mode="wait" initial={false}>
      <PresenceDiv
        key={screenKey}
        className={cn("h-full min-h-0 min-w-0", className)}
        initial={reduced ? { opacity: 0 } : { opacity: 0, y: SCREEN_SLIDE_PX }}
        animate={{
          opacity: 1,
          y: 0,
          transition: { duration: secs(reduced ? DURATION.reducedFade : DURATION.base), ease: EASE.out },
        }}
        exit={{ opacity: 0, transition: { duration: secs(DURATION.screenOut), ease: EASE.linear } }}
      >
        {children}
      </PresenceDiv>
    </AnimatePresence>
  );
}
