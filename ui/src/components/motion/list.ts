/**
 * List motion: rows stagger in 40 ms apart when the list first shows (the
 * first LIST_STAGGER_CAP rows wait, the rest come with the last of them); a
 * row that arrives later (WebSocket) slides in at once, and with `layout` the
 * rows already there slide to their new place instead of jumping.
 */
import type { MotionProps, Transition } from "framer-motion";
import { useEffect, useRef } from "react";
import { useMotionSettings } from "@/lib/store";
import { DURATION, EASE, LIST_SLIDE_PX, LIST_STAGGER_CAP, secs } from "@/theme/motion";

export type ListItemMotion = Pick<MotionProps, "initial" | "animate" | "transition" | "layout">;

export interface ListMotionOptions {
  /** Rows slide to their new place when rows are added above them (small lists only). */
  layout?: boolean;
  /** False renders the rows in place: no enter at all. */
  enter?: boolean;
}

/** Layout moves (rows shifting, panels sliding to a new place). */
export function layoutTransition(): Transition {
  return { duration: secs(DURATION.layout), ease: EASE.out };
}

/**
 * Motion props for row `index` of a list. Call it in the list component, once
 * per render; whether this is the list's first render decides the stagger.
 */
export function useListMotion({ layout = false, enter = true }: ListMotionOptions = {}): (index: number) => ListItemMotion {
  const { reduced } = useMotionSettings();
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
  }, []);
  const first = !mounted.current;
  const shift: ListItemMotion = layout && !reduced ? { layout: "position" } : {};

  return (index) => {
    if (!enter) return { initial: false, transition: { layout: layoutTransition() }, ...shift };
    if (reduced) {
      return {
        initial: { opacity: 0 },
        animate: { opacity: 1 },
        transition: { duration: secs(DURATION.reducedFade), ease: EASE.linear },
      };
    }
    const delay = first ? Math.min(index, LIST_STAGGER_CAP) * DURATION.listStagger : 0;
    return {
      initial: { opacity: 0, y: LIST_SLIDE_PX },
      animate: { opacity: 1, y: 0 },
      transition: { duration: secs(DURATION.listIn), delay: secs(delay), ease: EASE.out, layout: layoutTransition() },
      ...shift,
    };
  };
}
