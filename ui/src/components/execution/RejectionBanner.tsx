import { ArrowClockwise, CircleNotch } from "@phosphor-icons/react";
import { motion } from "framer-motion";
import { useEffect, useRef } from "react";
import type { ApprovalRejectedData } from "@contracts/schemas";
import { Stamp } from "@/components/Stamp";
import { Button } from "@/components/ui/button";
import { formatNumber } from "@/lib/format";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, ms, secs, SHAKE_PX } from "@/theme/motion";

type Outcome = ApprovalRejectedData["outcome"];

const COPY: Record<Outcome, { title: string; body: string; canPreview: boolean }> = {
  stale_state: {
    title: "The data changed after the preview",
    body: "Nothing was executed. Run the preview again to sign what is in the table now.",
    canPreview: true,
  },
  expired: {
    title: "The approval window closed",
    body: "Nothing was executed. Run the preview again for a fresh window.",
    canPreview: true,
  },
  bad_signature: {
    title: "The signature was not accepted",
    body: "Nothing was executed. The approval was not signed by a key the API knows.",
    canPreview: false,
  },
  hard_policy: {
    title: "Blocked by policy",
    body: "Nothing was executed. This statement can never be approved.",
    canPreview: false,
  },
};

/** Changed rows named in full up to this many; the rest are counted. */
const MAX_NAMED_ROWS = 5;

export interface RejectionBannerProps {
  rejection: ApprovalRejectedData;
  /** The table the changed rows belong to (`report.target_table`). */
  table: string | null;
  /** True while POST /preview is running. */
  busy?: boolean;
  onRepreview: () => void;
  /** False renders it in place (no slide, shake or stamp animation). */
  animate?: boolean;
  /** False leaves keyboard focus where it is (the lab cards). */
  autoFocus?: boolean;
  className?: string;
}

/**
 * Approval rejected (§6.2 Rejection): slides down 200 ms, shakes once by 6 px,
 * the REJECTED stamp lands, then "Re-run preview" takes focus. Names the rows
 * that changed, from the rejection itself.
 */
export function RejectionBanner({ rejection, table, busy = false, onRepreview, animate = true, autoFocus = true, className }: RejectionBannerProps) {
  const { reduced } = useMotionSettings();
  const copy = COPY[rejection.outcome];
  const button = useRef<HTMLButtonElement>(null);
  const play = animate && !reduced;
  const settled = play ? DURATION.bannerSlide + DURATION.shake : 0;

  useEffect(() => {
    if (!copy.canPreview || !autoFocus) return;
    // Focus after the banner has landed, so the focus ring does not shake with it.
    const timer = window.setTimeout(() => button.current?.focus({ preventScroll: true }), ms(settled + DURATION.stamp));
    return () => window.clearTimeout(timer);
  }, [copy.canPreview, autoFocus, settled]);

  const named = rejection.changed_rows.slice(0, MAX_NAMED_ROWS);
  const more = rejection.changed_rows.length - named.length;

  return (
    <motion.div
      className={className}
      initial={animate ? { opacity: 0, y: play ? "-100%" : 0 } : false}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: secs(play ? DURATION.bannerSlide : DURATION.reducedFade), ease: EASE.out }}
    >
      <motion.div
        role="alert"
        className={cn(
          "flex items-center gap-4 rounded-card border border-danger/60 bg-bg-1 px-4 py-3",
          "bg-linear-to-r from-danger/20 to-danger/5",
        )}
        initial={false}
        animate={play ? { x: [0, -SHAKE_PX, SHAKE_PX, 0] } : { x: 0 }}
        transition={{ duration: secs(DURATION.shake), delay: secs(DURATION.bannerSlide), ease: EASE.inOut }}
      >
        <Stamp kind="REJECTED" delay={settled} animate={animate} className="shrink-0" />
        <div className="min-w-0 flex-1">
          <p className="m-0 text-base font-semibold text-text">{copy.title}</p>
          <p className="m-0 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-text-dim">
            {named.length > 0 ? (
              <span className="inline-flex flex-wrap items-center gap-1.5 text-text">
                {named.length === 1 ? "Row" : "Rows"}
                {named.map((row) => (
                  <span
                    key={String(row)}
                    className="rounded-[4px] border border-danger/50 bg-danger/10 px-1.5 font-mono text-sm tabular-nums text-danger"
                  >
                    {table ? `${table} ${row}` : row}
                  </span>
                ))}
                {more > 0 ? <span>and {formatNumber(more)} more</span> : null}
                changed.
              </span>
            ) : null}
            <span>{copy.body}</span>
          </p>
        </div>
        {copy.canPreview ? (
          <Button ref={button} variant="primary" size="lg" onClick={onRepreview} disabled={busy} className="shrink-0">
            {busy ? (
              <CircleNotch size={18} className="animate-spin" aria-hidden="true" />
            ) : (
              <ArrowClockwise size={18} weight="bold" aria-hidden="true" />
            )}
            Re-run preview
          </Button>
        ) : null}
      </motion.div>
    </motion.div>
  );
}
