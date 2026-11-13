/**
 * Motion primitives for things that change state in place: a chip that
 * pops when it appears or gets a new value, and a status that cross-fades
 * (colour and icon) instead of snapping. Only opacity and scale move: a colour
 * change is the old layer fading out over the new one.
 */
import { AnimatePresence, type HTMLMotionProps, motion, type Transition, useIsPresent } from "framer-motion";
import { isValidElement, type ReactNode, type Ref } from "react";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { CHIP_POP_FROM, DURATION, EASE, secs, spring, SPRING } from "@/theme/motion";

/**
 * An element leaving under AnimatePresence stays in the DOM for its exit. It
 * must not be read out, focused or clicked meanwhile: the new one is the real one.
 */
function useExitProps(): { "aria-hidden"?: true; inert?: boolean } {
  const present = useIsPresent();
  return present ? {} : { "aria-hidden": true, inert: true };
}

/** A motion.span that hides itself from assistive tech and input while it exits. */
export function PresenceSpan({ ref, ...props }: HTMLMotionProps<"span"> & { ref?: Ref<HTMLSpanElement> }) {
  return <motion.span ref={ref} {...props} {...useExitProps()} />;
}

/** A motion.div that hides itself from assistive tech and input while it exits. */
export function PresenceDiv({ ref, ...props }: HTMLMotionProps<"div"> & { ref?: Ref<HTMLDivElement> }) {
  return <motion.div ref={ref} {...props} {...useExitProps()} />;
}

export type SwapVariant = "pop" | "fade";

export interface SwapMotion {
  initial: { opacity: number; scale?: number };
  animate: { opacity: number; scale?: number };
  exit: { opacity: number; scale?: number };
  transition: Transition;
}

/**
 * Enter and exit for a swapped layer. "pop": scale from 0.85 on the chip
 * spring while it fades in; "fade": opacity only. Reduced motion: a 100 ms fade.
 */
export function useSwapMotion(variant: SwapVariant = "pop", duration: number = DURATION.colourShift): SwapMotion {
  const { reduced } = useMotionSettings();
  if (reduced) {
    return {
      initial: { opacity: 0 },
      animate: { opacity: 1 },
      exit: { opacity: 0 },
      transition: { duration: secs(DURATION.reducedFade), ease: EASE.linear },
    };
  }
  const fade: Transition = { duration: secs(duration), ease: EASE.out };
  if (variant === "fade") {
    return { initial: { opacity: 0 }, animate: { opacity: 1 }, exit: { opacity: 0 }, transition: fade };
  }
  return {
    initial: { opacity: 0, scale: CHIP_POP_FROM },
    animate: { opacity: 1, scale: 1 },
    exit: { opacity: 0, scale: CHIP_POP_FROM },
    transition: { opacity: fade, scale: spring(SPRING.chipPop) },
  };
}

/** The visible text of a node, so a chip can tell when its value changed. */
export function textOf(node: ReactNode): string {
  if (node === null || node === undefined || typeof node === "boolean") return "";
  if (typeof node === "string" || typeof node === "number" || typeof node === "bigint") return String(node);
  if (Array.isArray(node)) return node.map((child: ReactNode) => textOf(child)).join("");
  if (isValidElement<{ children?: ReactNode }>(node)) return textOf(node.props.children);
  return "";
}

export interface SwapProps {
  /** A new key swaps the layer: the old one fades out on top while the new one comes in. */
  swapKey: string;
  /** Classes of the visible layer (the chip itself). */
  className?: string;
  /** Classes of the positioning wrapper (relative, inline-flex). */
  wrapperClassName?: string;
  /** Pop on mount too. False (the default) shows the first value as it is. */
  appear?: boolean;
  variant?: SwapVariant;
  /** Enter and exit fade, ms at 1x. */
  duration?: number;
  title?: string;
  role?: string;
  "aria-label"?: string;
  style?: HTMLMotionProps<"span">["style"];
  children: ReactNode;
}

/**
 * Cross-fades its content when `swapKey` changes. The leaving layer is popped
 * out of the flow (AnimatePresence "popLayout"), so the new one takes its
 * place at once: its text is in the DOM from the first frame, only faded.
 */
export function Swap({
  swapKey,
  className,
  wrapperClassName,
  appear = false,
  variant = "pop",
  duration,
  children,
  ...layer
}: SwapProps) {
  const swap = useSwapMotion(variant, duration);
  return (
    <span className={cn("relative inline-flex max-w-full shrink-0", wrapperClassName)}>
      <AnimatePresence mode="popLayout" initial={appear}>
        <PresenceSpan key={swapKey} className={className} {...swap} {...layer}>
          {children}
        </PresenceSpan>
      </AnimatePresence>
    </span>
  );
}
