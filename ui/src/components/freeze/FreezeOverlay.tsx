import { Biohazard } from "@phosphor-icons/react";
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
import { SigningSummary } from "@/components/freeze/SigningSummary";
import { SqlBlock } from "@/components/SqlBlock";
import { Stamp } from "@/components/Stamp";
import { Tag } from "@/components/Tag";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";
import { DURATION, ms } from "@/theme/motion";

/**
 * The freeze screen (§6.3), "Poster" layout. The left column is the verdict,
 * set like a poster: stamp, statement and the two counts in the alarm colour.
 * The right column is the evidence: dial with its breakdown, the SQL, the
 * rows. Actions sit in a bar pinned to the bottom.
 *
 * The same component shows the safer alternative: when `record` changes to
 * it, the numbers roll, the dial falls back and the alarm colour turns to ok.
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

  return (
    <FreezeFrame
      label={`${held ? "Frozen" : "Review"}: ${title}`}
      safe={!held}
      intro={playIntro}
      autoFocus={autoFocus}
      onDismiss={onDismiss}
    >
      {banner ? <div className="absolute inset-x-4 top-4 z-10">{banner}</div> : null}
      <div className="grid h-full grid-cols-[404px_1fr] grid-rows-[minmax(0,1fr)_auto]">
        <aside
          className={cn(
            "flex min-h-0 flex-col gap-4 border-r border-line bg-linear-to-b to-transparent p-6 transition-colors",
            held ? "from-danger/15" : "from-ok/10",
          )}
          style={{ transitionDuration: `${ms(DURATION.colourShift)}ms` }}
        >
          <div className="flex h-11 items-center gap-3">
            {held ? (
              <Stamp kind="FROZEN" size="lg" delay={FREEZE_AT.stamp} animate={playIntro} />
            ) : (
              <Tag tone="ok">{report.decision}</Tag>
            )}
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

        <div className="flex min-h-0 min-w-0 flex-col gap-4 p-6">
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
          {result ? (
            <div className="shrink-0">{result}</div>
          ) : held ? (
            <SaferAlternativeCard
              alternative={alternative}
              loading={alternativeLoading}
              layout="strip"
              className="shrink-0"
            />
          ) : (
            <ReasonsCard reasons={report.reasons} layout="strip" className="max-h-24 shrink-0" />
          )}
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
