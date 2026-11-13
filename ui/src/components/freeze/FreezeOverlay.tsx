import { Biohazard } from "@phosphor-icons/react";
import { AnimatePresence, motion } from "framer-motion";
import { BigNumber } from "@/components/BigNumber";
import { FreezeActions, FreezeFrame } from "@/components/freeze/FreezeFrame";
import { LinkedImpactCaption } from "@/components/freeze/LinkedImpactCaption";
import {
  chipDetail,
  FREEZE_AT,
  type FreezeOverlayProps,
  isHeld,
  primaryLinked,
  statementTitle,
  useIntro,
} from "@/components/freeze/model";
import { RiskBreakdownBars } from "@/components/freeze/RiskBreakdownBars";
import { RiskDial } from "@/components/freeze/RiskDial";
import { RowPreviewTable } from "@/components/freeze/RowPreviewTable";
import { ReasonsCard, SaferAlternativeCard } from "@/components/freeze/SaferAlternativeCard";
import { IndicatorChips } from "@/components/IndicatorChips";
import { ModeChip } from "@/components/ModeChip";
import { layoutTransition } from "@/components/motion/list";
import { PresenceDiv, useSwapMotion } from "@/components/motion/Swap";
import { SigningSummary } from "@/components/freeze/SigningSummary";
import { SqlBlock } from "@/components/SqlBlock";
import { Stamp } from "@/components/Stamp";
import { Tag } from "@/components/Tag";
import { formatNumber } from "@/lib/format";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, LIST_SLIDE_PX, secs } from "@/theme/motion";

/**
 * The freeze screen (§6.3), "Poster" layout. The left column is the verdict,
 * set like a poster: stamp, statement and the two counts in the alarm colour.
 * The right column is the evidence: dial with its breakdown, the SQL, the
 * rows. Actions sit in a bar pinned to the bottom.
 *
 * The same component shows the safer alternative: when `record` changes to
 * it, the numbers roll, the dial falls back and the alarm colour turns to ok
 * (cross-fades), and the strip under the rows swaps with a fade while it
 * slides to its new place. The rejection banner fades out when it is cleared.
 */
export function FreezeOverlay({
  record,
  alternative,
  alternativeLoading = false,
  mode,
  taintRef,
  onKill,
  onUseSafer,
  onApprove,
  onDismiss,
  intro: playIntro = true,
  autoFocus = false,
  banner,
  result,
  restoredFlash = 0,
  signing,
}: FreezeOverlayProps) {
  const { proposal, report, pending } = record;
  const held = isHeld(record);
  const first = useIntro(proposal.id);
  const at = (time: number) => (first && playIntro ? time : 0);
  const linked = primaryLinked(report.linked);
  const title = statementTitle(record);
  const { reduced } = useMotionSettings();
  const swap = useSwapMotion("pop");
  const strip = useSwapMotion("fade");
  const colour = { duration: secs(reduced ? DURATION.reducedFade : DURATION.colourShift), ease: EASE.out };
  const slotKey = result ? "result" : held ? "safer" : "reasons";

  return (
    <FreezeFrame
      label={`${held ? "Frozen" : "Review"}: ${title}`}
      safe={!held}
      intro={playIntro}
      autoFocus={autoFocus}
      onDismiss={onDismiss}
    >
      <AnimatePresence initial={false}>
        {banner ? (
          <PresenceDiv
            key="banner"
            className="absolute inset-x-4 top-4 z-10"
            exit={{ opacity: 0, transition: { duration: secs(reduced ? DURATION.reducedFade : DURATION.exit) } }}
          >
            {banner}
          </PresenceDiv>
        ) : null}
      </AnimatePresence>
      <div className="grid h-full grid-cols-[404px_1fr] grid-rows-[minmax(0,1fr)_auto]">
        {/* On a short window (a laptop browser is often under 700 px tall) the column tightens so the
            chips still fit, and past that it scrolls rather than painting over the action bar. */}
        <aside className="relative isolate flex min-h-0 flex-col gap-4 overflow-y-auto overflow-x-hidden border-r border-line p-6 [@media(max-height:699px)]:gap-1.5 [@media(max-height:699px)]:py-3">
          {/* Danger wash and ok wash, cross-faded behind the column. */}
          {(["held", "safe"] as const).map((look) => (
            <motion.div
              key={look}
              aria-hidden="true"
              className={cn(
                "pointer-events-none absolute inset-0 -z-10 bg-linear-to-b to-transparent",
                look === "held" ? "from-danger/15" : "from-ok/10",
              )}
              initial={false}
              animate={{ opacity: (look === "held") === held ? 1 : 0 }}
              transition={colour}
            />
          ))}
          <div className="relative flex h-11 items-center gap-3">
            {/* FROZEN -> the decision chip on the safer query: the stamp fades out as the chip pops in. */}
            <AnimatePresence mode="popLayout" initial={false}>
              {held ? (
                <PresenceDiv key="stamp" className="flex" exit={swap.exit} transition={swap.transition}>
                  <Stamp kind="FROZEN" size="lg" delay={FREEZE_AT.stamp} animate={playIntro} />
                </PresenceDiv>
              ) : (
                <PresenceDiv key="decision" className="flex" {...swap}>
                  <Tag tone="ok">{report.decision}</Tag>
                </PresenceDiv>
              )}
            </AnimatePresence>
            <span className="ml-auto flex items-center gap-2">
              <ModeChip mode={mode} compact className="bg-bg-2" />
              {proposal.tainted ? (
                <Tag tone="pink">
                  <Biohazard size={14} weight="bold" aria-hidden="true" />
                  Tainted
                </Tag>
              ) : null}
            </span>
          </div>
          <h2 className="m-0 font-display text-xl font-medium">{title}</h2>

          <div className="flex flex-col gap-1.5">
            <BigNumber
              value={report.direct_rows}
              label={`${report.target_table ?? "direct"} rows`}
              size="hero"
              tone={held ? "danger" : "ok"}
              delay={at(FREEZE_AT.numbers)}
              reveal={playIntro}
            />
            <span className="font-mono text-sm tabular-nums text-text-dim">
              of {formatNumber(report.total_rows)} in the table
            </span>
          </div>

          <div className="flex flex-col gap-1.5">
            <BigNumber
              value={report.linked_rows_total}
              label={`linked ${linked?.table ?? "rows"}`}
              size="hero"
              tone={held ? "danger" : "ok"}
              delay={at(FREEZE_AT.numbers)}
              reveal={playIntro}
            />
            <LinkedImpactCaption linked={report.linked} />
          </div>

          <div className="mt-auto">
            {report.indicators.length > 0 ? (
              <IndicatorChips
                indicators={report.indicators}
                detail={chipDetail(record, taintRef)}
                delay={at(FREEZE_AT.chips)}
              />
            ) : (
              <span className="text-sm text-text-dim">No risk indicators on this statement.</span>
            )}
          </div>
        </aside>

        <div className="relative flex min-h-0 min-w-0 flex-col gap-4 p-6">
          <div className="grid shrink-0 grid-cols-[auto_1fr] items-center gap-8">
            <RiskDial
              score={report.risk.score}
              size={164}
              sweep={270}
              stroke={12}
              numberSize="md"
              safe={!held}
              delay={at(FREEZE_AT.dial)}
            />
            <RiskBreakdownBars risk={report.risk} delay={at(FREEZE_AT.dial)} className="gap-y-3" />
          </div>
          <SqlBlock sql={proposal.sql} maxHeight={92} className="shrink-0" />
          <RowPreviewTable
            preview={report.preview}
            affectedRows={report.direct_rows}
            flash={restoredFlash}
            className="flex-1"
          />
          {/* Safer card -> reasons -> execution result: fades in while it slides to its new place. */}
          <AnimatePresence mode="popLayout" initial={false}>
            <PresenceDiv
              key={slotKey}
              className={cn("shrink-0", slotKey === "reasons" && "max-h-24 min-h-0")}
              layout={reduced ? false : "position"}
              initial={reduced ? strip.initial : { opacity: 0, y: LIST_SLIDE_PX }}
              animate={{ opacity: 1, y: 0 }}
              exit={strip.exit}
              transition={{ ...strip.transition, layout: layoutTransition() }}
            >
              {result ? (
                result
              ) : held ? (
                <SaferAlternativeCard alternative={alternative} loading={alternativeLoading} layout="strip" />
              ) : (
                <ReasonsCard reasons={report.reasons} layout="strip" className="max-h-24" />
              )}
            </PresenceDiv>
          </AnimatePresence>
        </div>

        <FreezeActions
          className="col-span-2 border-t border-line bg-bg-2 px-6 py-3"
          safe={!held}
          {...(result && onDismiss ? { onDone: onDismiss } : {})}
          // Without a signing state the button only shows its interaction.
          canApprove={signing === undefined || pending !== null}
          {...(signing === undefined ? {} : { signing })}
          {...(pending
            ? {
                signKey: pending.action_hash,
                summary: <SigningSummary pending={pending} rows={report.direct_rows} table={report.target_table} />,
              }
            : {})}
          canUseSafer={alternative !== null}
          onKill={onKill}
          onUseSafer={onUseSafer}
          onApprove={onApprove}
        />
      </div>
    </FreezeFrame>
  );
}
