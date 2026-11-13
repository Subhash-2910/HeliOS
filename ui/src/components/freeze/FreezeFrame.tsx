import { ShieldCheck, X } from "@phosphor-icons/react";
import { motion } from "framer-motion";
import { type ReactNode, useEffect, useRef } from "react";
import { HoldToSignButton } from "@/components/freeze/HoldToSignButton";
import { FREEZE_AT, type SigningState } from "@/components/freeze/model";
import { BorderBeam } from "@/components/magic/BorderBeam";
import { Button } from "@/components/ui/button";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, secs, spring, SPRING } from "@/theme/motion";

export interface FreezeFrameProps {
  /** Accessible name of the dialog, e.g. "Frozen: DELETE on customers". */
  label: string;
  /** False while the Eye holds the action (red), true on the safer query (ok). */
  safe: boolean;
  /** False skips the entrance: no dim fade, no spring, no ring. */
  intro?: boolean;
  /** Focus the panel when it opens. */
  autoFocus?: boolean;
  /** Click on the dimmed screen. */
  onDismiss?: (() => void) | undefined;
  children: ReactNode;
}

/**
 * The part of the freeze choreography that does not depend on the layout
 * (§6.2): the screen dims to 40%, the panel springs from 0.96 to 1, a thin red
 * ring pulses twice, and the Border Beam runs until a decision.
 * Held -> safe (the safer query) cross-fades the red border and frozen glow
 * into the ok border: stacked layers, only their opacity moves.
 * Fills its nearest positioned ancestor.
 */
export function FreezeFrame({ label, safe, intro = true, autoFocus = false, onDismiss, children }: FreezeFrameProps) {
  const { reduced } = useMotionSettings();
  const panel = useRef<HTMLElement>(null);

  useEffect(() => {
    if (autoFocus) panel.current?.focus({ preventScroll: true });
  }, [autoFocus]);

  const fade = { duration: secs(reduced ? DURATION.reducedFade : DURATION.dim), ease: EASE.linear };
  const colour = { duration: secs(reduced ? DURATION.reducedFade : DURATION.colourShift), ease: EASE.out };

  return (
    <div className="absolute inset-0 z-40 flex items-center justify-center p-8">
      <motion.div
        aria-hidden="true"
        className="absolute inset-0 bg-bg-0"
        onClick={onDismiss}
        initial={intro ? { opacity: 0 } : false}
        animate={{ opacity: 0.6 }}
        transition={fade}
      />
      <motion.div
        className="relative h-full max-h-[720px] w-full max-w-[1320px]"
        initial={intro ? { opacity: 0, scale: reduced ? 1 : 0.96 } : false}
        animate={{ opacity: 1, scale: 1 }}
        transition={reduced ? fade : { ...spring(SPRING.freeze), opacity: fade }}
      >
        {/* The frozen glow sits outside the clipped panel; it fades out on the safer query. */}
        <motion.div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 rounded-overlay shadow-glow-frozen"
          initial={false}
          animate={{ opacity: safe ? 0 : 1 }}
          transition={colour}
        />
        <section
          ref={panel}
          tabIndex={-1}
          role="dialog"
          aria-modal="true"
          aria-label={label}
          // The 1 px border is drawn by the two layers below (p-px keeps the layout).
          className="relative h-full w-full overflow-hidden rounded-overlay bg-bg-1 p-px outline-none"
        >
          {children}
          {(["held", "safe"] as const).map((look) => (
            <motion.div
              key={look}
              aria-hidden="true"
              className={cn(
                "pointer-events-none absolute inset-0 rounded-[inherit] border",
                look === "safe" ? "border-ok/40" : "border-danger/50",
              )}
              initial={false}
              animate={{ opacity: (look === "safe") === safe ? 1 : 0 }}
              transition={colour}
            />
          ))}
          <motion.div
            key={safe ? "safe" : "held"}
            className="pointer-events-none absolute inset-px rounded-[inherit]"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: secs(DURATION.chipIn), delay: secs(safe || !intro ? 0 : FREEZE_AT.beam) }}
          >
            <BorderBeam
              from={safe ? "var(--ok)" : "var(--danger)"}
              to={safe ? "var(--sun-gold)" : "var(--sun-orange)"}
            />
          </motion.div>
        </section>
        {!safe && !reduced && intro ? (
          <motion.div
            aria-hidden="true"
            className="pointer-events-none absolute -inset-1.5 rounded-[26px] border-2 border-danger"
            initial={{ opacity: 0, scale: 0.995 }}
            animate={{ opacity: [0, 0.9, 0], scale: [0.995, 1, 1.012] }}
            transition={{
              duration: secs(DURATION.ringPulse),
              delay: secs(FREEZE_AT.ring),
              repeat: 1,
              ease: EASE.out,
            }}
          />
        ) : null}
      </motion.div>
    </div>
  );
}

export interface FreezeActionsProps {
  safe: boolean;
  /** Offer "Use safer query" (hidden once the safer query is on screen). */
  canUseSafer: boolean;
  onKill: () => void;
  onUseSafer: () => void;
  onApprove: () => void;
  /** Set once the action has executed: the decision is made, only "Done" is left. */
  onDone?: () => void;
  /** False when nothing awaits a signature (`pending` is null, e.g. blocked DDL): no Approve button. */
  canApprove?: boolean;
  signing?: SigningState;
  /** A new value (the action hash) empties the Approve button again. */
  signKey?: string;
  /** What will be signed, shown between Kill and the buttons on the right. */
  summary?: ReactNode;
  className?: string;
}

/** Kill, Use safer query, Approve + sign. Same three buttons in every layout. */
export function FreezeActions({
  safe,
  canUseSafer,
  onKill,
  onUseSafer,
  onApprove,
  onDone,
  canApprove = true,
  signing,
  signKey,
  summary,
  className,
}: FreezeActionsProps) {
  if (onDone) {
    return (
      <div className={cn("flex items-center justify-end gap-3", className)}>
        <Button variant="primary" size="lg" onClick={onDone}>
          Done
        </Button>
      </div>
    );
  }
  return (
    <div className={cn("flex items-center gap-3", className)}>
      <Button variant="danger" size="lg" onClick={onKill}>
        <X size={18} weight="bold" aria-hidden="true" />
        Kill
      </Button>
      {summary ? <div className="ml-4 min-w-0">{summary}</div> : null}
      <span className="ml-auto flex shrink-0 items-center gap-3">
        {!safe ? (
          <Button variant="primary" size="lg" onClick={onUseSafer} disabled={!canUseSafer}>
            <ShieldCheck size={18} weight="bold" aria-hidden="true" />
            Use safer query
          </Button>
        ) : null}
        {canApprove ? (
          <HoldToSignButton
            hold={!safe}
            onConfirm={onApprove}
            outcome={signing?.outcome ?? null}
            signature={signing?.signature ?? null}
            {...(signKey === undefined ? {} : { resetKey: signKey })}
          />
        ) : (
          <span className="font-label text-sm font-semibold uppercase tracking-[0.1em] text-text-dim">
            Nothing to sign
          </span>
        )}
      </span>
    </div>
  );
}
