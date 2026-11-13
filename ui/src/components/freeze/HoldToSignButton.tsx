import { CircleNotch, Signature } from "@phosphor-icons/react";
import { animate, type AnimationPlaybackControls, motion, useMotionValue } from "framer-motion";
import { type KeyboardEvent, useEffect, useRef, useState } from "react";
import { middleTruncate } from "@/lib/format";
import { cn } from "@/lib/utils";
import { DURATION, ms, secs } from "@/theme/motion";

type Phase = "idle" | "holding" | "done";

/**
 * What happened after the button confirmed:
 * - `signing`: the signature is being made and sent;
 * - `signed`: accepted (shows the truncated signature);
 * - `rejected`: the API refused it (the fill drains from violet to danger);
 * - `failed`: nothing was sent or it could not be judged; the button resets.
 */
export type SignOutcome = "signing" | "signed" | "rejected" | "failed";

export interface HoldToSignButtonProps {
  /**
   * True on a held (frozen) original: the button must be pressed and held for
   * the full `DURATION.signHold`. False on the safer query: one click.
   */
  hold: boolean;
  /** Fires once, when the hold completes or on the single click. */
  onConfirm: () => void;
  /** The signature to show in the signed state. */
  signature?: string | null;
  /** Null (the default): the button just confirms. */
  outcome?: SignOutcome | null;
  /** A new value (the action hash) starts the button from empty again. */
  resetKey?: string;
  disabled?: boolean;
  className?: string;
}

/**
 * Approve + sign (§6.2 Sign). Press-and-hold fills the button in violet,
 * releasing early drains it, completing resolves the
 * button into the signed state. The hold is a safety interaction,
 * so it is not shortened by reduced motion.
 */
export function HoldToSignButton({
  hold,
  onConfirm,
  signature = null,
  outcome = null,
  resetKey,
  disabled = false,
  className,
}: HoldToSignButtonProps) {
  const fill = useMotionValue(0);
  const [phase, setPhase] = useState<Phase>("idle");
  const phaseRef = useRef<Phase>("idle");
  const controls = useRef<AnimationPlaybackControls | null>(null);

  function move(next: Phase) {
    phaseRef.current = next;
    setPhase(next);
  }

  // A different proposal (original -> safer) or a fresh preview starts from an empty button.
  useEffect(() => {
    controls.current?.stop();
    fill.set(0);
    phaseRef.current = "idle";
    setPhase("idle");
    return () => controls.current?.stop();
  }, [hold, resetKey, fill]);

  // A failure that is not a rejection: drain and let the user try again.
  useEffect(() => {
    if (outcome !== "failed" || phaseRef.current !== "done") return;
    controls.current?.stop();
    phaseRef.current = "idle";
    setPhase("idle");
    controls.current = animate(fill, 0, { duration: secs(DURATION.signDrain), ease: "linear" });
  }, [outcome, fill]);

  function complete() {
    if (phaseRef.current === "done") return;
    move("done");
    onConfirm();
  }

  function press() {
    if (disabled || !hold || phaseRef.current !== "idle") return;
    controls.current?.stop();
    move("holding");
    controls.current = animate(fill, 1, {
      duration: (1 - fill.get()) * secs(DURATION.signHold),
      ease: "linear",
      onComplete: complete,
    });
  }

  function release() {
    if (phaseRef.current !== "holding") return;
    controls.current?.stop();
    move("idle");
    controls.current = animate(fill, 0, { duration: secs(DURATION.signDrain), ease: "linear" });
  }

  function click() {
    if (disabled || hold || phaseRef.current !== "idle") return;
    controls.current = animate(fill, 1, { duration: secs(DURATION.signResolve), ease: "linear" });
    complete();
  }

  function isHoldKey(event: KeyboardEvent): boolean {
    return event.key === " " || event.key === "Enter";
  }

  const done = phase === "done";
  const rejected = done && outcome === "rejected";

  function label() {
    if (!done) {
      return (
        <>
          <Signature size={18} weight="bold" aria-hidden="true" />
          Approve + sign
          {hold ? (
            <span className="font-label text-sm font-semibold uppercase tracking-[0.1em] text-text/70">
              {phase === "holding" ? "keep holding" : `hold ${DURATION.signHold / 1000} s`}
            </span>
          ) : null}
        </>
      );
    }
    if (outcome === "signing") {
      return (
        <>
          <CircleNotch size={18} className="animate-spin" aria-hidden="true" />
          Signing
        </>
      );
    }
    if (outcome === "rejected") {
      return (
        <>
          <Signature size={18} weight="bold" aria-hidden="true" />
          Not accepted
        </>
      );
    }
    return (
      <>
        <Signature size={18} weight="bold" aria-hidden="true" />
        {signature ? (
          <>
            <span className="font-label text-sm font-semibold uppercase tracking-[0.1em] text-text/70">Signed</span>
            <span className="font-mono text-sm">{middleTruncate(signature)}</span>
          </>
        ) : (
          "Confirmed"
        )}
      </>
    );
  }

  return (
    <button
      type="button"
      disabled={disabled}
      aria-label={hold && !done ? `Approve and sign: hold for ${DURATION.signHold / 1000} s` : "Approve and sign"}
      className={cn(
        "relative inline-flex h-12 min-w-56 cursor-pointer touch-none select-none items-center justify-center gap-2 overflow-hidden whitespace-nowrap rounded-chip border border-violet/70 bg-violet/20 px-6 font-sans text-base font-semibold text-text transition-colors hover:bg-violet/30 disabled:cursor-not-allowed disabled:opacity-45",
        rejected && "border-danger/70 bg-danger/15 hover:bg-danger/15",
        className,
      )}
      style={{ transitionDuration: `${ms(DURATION.colourShift)}ms` }}
      onPointerDown={press}
      onPointerUp={release}
      onPointerLeave={release}
      onPointerCancel={release}
      onKeyDown={(event) => {
        if (isHoldKey(event) && !event.repeat) press();
      }}
      onKeyUp={(event) => {
        if (isHoldKey(event)) release();
      }}
      onBlur={release}
      onClick={click}
    >
      <motion.span
        aria-hidden="true"
        className={cn(
          "pointer-events-none absolute inset-0 origin-left transition-colors",
          rejected ? "bg-danger/60" : "bg-violet/70",
        )}
        style={{ scaleX: fill, transitionDuration: `${ms(DURATION.colourShift)}ms` }}
      />
      <span className="relative inline-flex items-center gap-2" aria-live="polite">
        {label()}
      </span>
    </button>
  );
}
