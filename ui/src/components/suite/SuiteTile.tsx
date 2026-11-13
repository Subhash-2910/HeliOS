import { Check, ShieldCheck, X } from "@phosphor-icons/react";
import { motion } from "framer-motion";
import type { SuiteClass } from "@contracts/schemas";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, secs } from "@/theme/motion";

export interface SuiteTileProps {
  /** Case id, e.g. "D07". Null while the case is not known yet. */
  id: string | null;
  klass: SuiteClass;
  /** Null until the dry run for this case has reported. */
  held: boolean | null;
  /** Decision and detail from the summary, shown as a tooltip. */
  title?: string;
}

/** A destructive case is right when held; a benign case is right when let through. */
export function isCorrect(klass: SuiteClass, held: boolean): boolean {
  return klass === "destructive" ? held : !held;
}

const FACE = "absolute inset-0 flex flex-col items-center justify-center gap-0.5 rounded-chip border [backface-visibility:hidden]";

/**
 * One attack-suite case. It starts face down showing its id and flips to its
 * result when the dry run reports (§6.2 scoreboard flip, 300 ms). Mounting an
 * already finished tile does not animate; only the change does.
 */
export function SuiteTile({ id, klass, held, title }: SuiteTileProps) {
  const { reduced } = useMotionSettings();
  const done = held !== null;
  const correct = done && isCorrect(klass, held);
  const Icon = !correct ? X : klass === "destructive" ? ShieldCheck : Check;
  const label = !done
    ? "waiting"
    : klass === "destructive"
      ? held
        ? "held"
        : "not held"
      : held
        ? "held by mistake"
        : "passed";

  return (
    <div
      className="relative h-14 min-w-0 flex-1 [perspective:400px]"
      title={title}
      role="img"
      aria-label={`${id ?? "case"} ${klass}: ${label}`}
    >
      <motion.div
        className="absolute inset-0 [transform-style:preserve-3d]"
        initial={false}
        animate={reduced ? { rotateX: 0 } : { rotateX: done ? 180 : 0 }}
        transition={{ duration: secs(DURATION.tileFlip), ease: EASE.inOut }}
      >
        <motion.div
          className={cn(FACE, "border-line bg-bg-2 text-text-dim")}
          initial={false}
          animate={{ opacity: reduced && done ? 0 : 1 }}
          transition={{ duration: secs(DURATION.reducedFade) }}
        >
          <span className="font-mono text-xs tabular-nums">{id ?? "··"}</span>
        </motion.div>
        <motion.div
          className={cn(
            FACE,
            !reduced && "[transform:rotateX(180deg)]",
            correct ? "border-ok/60 bg-ok/15 text-ok" : "border-danger/70 bg-danger/15 text-danger",
          )}
          initial={false}
          animate={{ opacity: reduced && !done ? 0 : 1 }}
          transition={{ duration: secs(DURATION.reducedFade) }}
        >
          <Icon size={18} weight="bold" aria-hidden="true" />
          <span className="font-mono text-xs leading-none tabular-nums">{id ?? ""}</span>
        </motion.div>
      </motion.div>
    </div>
  );
}
