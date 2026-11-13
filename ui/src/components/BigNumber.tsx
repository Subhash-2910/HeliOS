import NumberFlow from "@number-flow/react";
import { useEffect, useState } from "react";
import { LOCALE, NUMBER_FLOW_FORMAT, type NumberKind } from "@/lib/format";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE_CSS, ms } from "@/theme/motion";

type Size = "sm" | "md" | "lg" | "hero";
type Tone = "default" | "gold" | "ok" | "danger" | "dim";

const SIZE: Record<Size, string> = {
  sm: "text-lg",
  md: "text-xl",
  lg: "text-2xl",
  // The 72 px figure carries its own descender space; pull the label up under it.
  hero: "-mb-3 text-3xl",
};

const TONE: Record<Tone, string> = {
  default: "text-text",
  gold: "text-sun-gold",
  ok: "text-ok",
  danger: "text-danger",
  dim: "text-text-dim",
};

export interface BigNumberProps {
  /** The real value from the API. `null` while it is loading or unknown. */
  value: number | null;
  label?: string;
  kind?: NumberKind;
  size?: Size;
  tone?: Tone;
  /** Count up from 0 on mount (number reveal). Later changes always roll. */
  reveal?: boolean;
  /** Delay before the reveal starts, ms at 1x. */
  delay?: number;
  align?: "left" | "right";
  className?: string;
}

/**
 * A number that rolls to its value (§6.2 number reveal, 600 ms ease-out).
 * Used for every big figure and live counter.
 */
export function BigNumber({
  value,
  label,
  kind = "int",
  size = "lg",
  tone = "default",
  reveal = true,
  delay = 0,
  align = "left",
  className,
}: BigNumberProps) {
  const { reduced } = useMotionSettings();
  const animate = reveal && !reduced;
  const [shown, setShown] = useState<number | null>(animate && value !== null ? 0 : value);

  useEffect(() => {
    if (value === null || !animate || delay === 0) {
      setShown(value);
      return;
    }
    const timer = window.setTimeout(() => setShown(value), ms(delay));
    return () => window.clearTimeout(timer);
  }, [value, animate, delay]);

  const timing = { duration: ms(DURATION.numberReveal), easing: EASE_CSS.out };

  return (
    <div className={cn("flex flex-col gap-1", align === "right" && "items-end", className)}>
      <span
        className={cn(
          // Proportional figures on purpose. Space Grotesk's tabular "1" has a slab foot
          // and a flag that closes up at bold weights, leaving a slit in the glyph.
          // NumberFlow animates each digit's width, so rolling still looks right.
          "font-display font-bold leading-none tracking-tight transition-colors duration-200",
          SIZE[size],
          TONE[tone],
        )}
      >
        {shown === null ? (
          <span className="text-text-dim" aria-label="No value yet">
            {"—"}
          </span>
        ) : (
          <NumberFlow
            value={shown}
            locales={LOCALE}
            format={NUMBER_FLOW_FORMAT[kind]}
            animated={!reduced}
            respectMotionPreference={false}
            transformTiming={timing}
            spinTiming={timing}
            opacityTiming={{ duration: ms(DURATION.chipIn), easing: EASE_CSS.out }}
            willChange
          />
        )}
      </span>
      {label ? (
        <span className="font-label text-sm font-medium uppercase tracking-[0.1em] text-text-dim">
          {label}
        </span>
      ) : null}
    </div>
  );
}
