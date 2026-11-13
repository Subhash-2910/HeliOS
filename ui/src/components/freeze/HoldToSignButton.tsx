import { CircleNotch, Signature } from "@phosphor-icons/react";
import { animate, type AnimationPlaybackControls, motion, useMotionValue } from "framer-motion";
import { type KeyboardEvent, useEffect, useRef, useState } from "react";
import { ShimmerButton } from "@/components/magic/ShimmerButton";
import { Swap } from "@/components/motion/Swap";
import { middleTruncate } from "@/lib/format";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, ms, REJECT_AT, secs } from "@/theme/motion";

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
  /** Null (the default) keeps the lab behaviour: the button just confirms. */
  outcome?: SignOutcome | null;
  /** A new value (the action hash) starts the button from empty again. */
  resetKey?: string;
  disabled?: boolean;
  className?: string;
}

/**
 * Approve + sign (§6.2 Sign). Press-and-hold fills the button in violet,
 * releasing early drains it, completing plays one shimmer sweep and the
 * button resolves into the signed state (the label cross-fades in 200 ms).
 * A rejection drains the fill from violet to danger once the banner's stamp
 * has landed (§6.2 Rejection, step 4). The hold is a safety interaction, so
 * it is not shortened by reduced motion.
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
  const { reduced } = useMotionSettings();
  const fill = useMotionValue(0);
  const [phase, setPhase] = useState<Phase>("idle");
  const [sweep, setSweep] = useState(0);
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
    setSweep((n) => n + 1);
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
  // Which label is showing; a new one cross-fades in. The hold hint updates in place.
  const labelKey = !done ? "ready" : (outcome ?? "confirmed");
  // §6.2 Rejection: the colour drains after the slide, the shake and the stamp.
  const drainDelay = rejected && !reduced ? REJECT_AT.colour : 0;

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
    <ShimmerButton
      sweep={sweep}
      disabled={disabled}
      aria-label={hold && !done ? `Approve and sign: hold for ${DURATION.signHold / 1000} s` : "Approve and sign"}
      press={!hold}
      className={cn(
        "min-w-56 touch-none select-none",
        hold && "transition-colors",
        rejected && "border-danger/70 bg-danger/15 hover:bg-danger/15",
        className,
      )}
      style={{
        ...(hold ? { transitionDuration: `${ms(DURATION.colourShift)}ms` } : {}),
        transitionDelay: `${ms(drainDelay)}ms`,
      }}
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
      underlay={
        <>
          {/* Violet fill and danger fill cross-fade on a rejection: colour by opacity only. */}
          {(["violet", "danger"] as const).map((tone) => (
            <motion.span
              key={tone}
              aria-hidden="true"
              className={cn(
                "pointer-events-none absolute inset-0 origin-left",
                tone === "violet" ? "bg-violet/70" : "bg-danger/60",
              )}
              style={{ scaleX: fill }}
              initial={false}
              animate={{ opacity: (tone === "danger") === rejected ? 1 : 0 }}
              transition={{
                duration: secs(reduced ? DURATION.reducedFade : DURATION.colourShift),
                delay: secs(drainDelay),
                ease: EASE.out,
              }}
            />
          ))}
        </>
      }
    >
      <span className="inline-flex items-center gap-2" aria-live="polite">
        <Swap swapKey={labelKey} variant="fade" duration={DURATION.signResolve} className="inline-flex items-center gap-2">
          {label()}
        </Swap>
      </span>
    </ShimmerButton>
  );
}
