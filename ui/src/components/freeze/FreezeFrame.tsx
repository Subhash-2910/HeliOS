import { ShieldCheck, X } from "@phosphor-icons/react";
import { motion } from "framer-motion";
import { type ReactNode, useEffect, useRef } from "react";
import { HoldToSignButton } from "@/components/freeze/HoldToSignButton";
import { FREEZE_AT, type SigningState } from "@/components/freeze/model";
import { Button } from "@/components/ui/button";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, ms, secs, spring, SPRING } from "@/theme/motion";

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
 * ring pulses twice (no Border Beam).
 * Fills its nearest positioned ancestor.
 */
export function FreezeFrame({ label, safe, intro = true, autoFocus = false, onDismiss, children }: FreezeFrameProps) {
  const { reduced } = useMotionSettings();
  const panel = useRef<HTMLElement>(null);

  useEffect(() => {
    if (autoFocus) panel.current?.focus({ preventScroll: true });
  }, [autoFocus]);

  const fade = { duration: secs(reduced ? DURATION.reducedFade : DURATION.dim), ease: EASE.linear };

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
        <section
          ref={panel}
          tabIndex={-1}
          role="dialog"
          aria-modal="true"
          aria-label={label}
          className={cn(
            "relative h-full w-full overflow-hidden rounded-overlay border bg-bg-1 outline-none transition-[border-color,box-shadow]",
            safe ? "border-ok/40" : "border-danger/50 shadow-glow-frozen",
          )}
          style={{ transitionDuration: `${ms(DURATION.colourShift)}ms` }}
        >
          {children}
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
