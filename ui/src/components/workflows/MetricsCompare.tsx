import NumberFlow, { type Format } from "@number-flow/react";
import { motion } from "framer-motion";
import { useEffect, useState } from "react";
import type { WorkflowDefinition, WorkflowMetrics } from "@contracts/schemas";
import { formatDuration, formatINR, formatNumber, LOCALE, NUMBER_FLOW_FORMAT } from "@/lib/format";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, EASE_CSS, ms, secs } from "@/theme/motion";

/** Named in the Python contract; the TypeScript contract inlines it on the definition. */
export type WorkflowFirstRun = WorkflowDefinition["first_run"];

export interface MetricsCompareProps {
  /** Recorded when the agent first produced this report with a model. */
  firstRun: WorkflowFirstRun;
  /** Measured for the replay that just ran. */
  metrics: WorkflowMetrics;
  className?: string;
}

/** A first run that was never recorded has nothing in it (seed placeholder). */
export function isRecorded(firstRun: WorkflowFirstRun): boolean {
  return firstRun.llm_calls > 0 || firstRun.duration_ms > 0;
}

interface Metric {
  id: string;
  label: string;
  first: string;
  from: number;
  to: number;
  format: Format;
  suffix?: string;
}

function metricsOf(firstRun: WorkflowFirstRun, metrics: WorkflowMetrics, recorded: boolean): Metric[] {
  return [
    {
      id: "llm",
      label: "LLM calls",
      first: formatNumber(firstRun.llm_calls),
      from: recorded ? firstRun.llm_calls : 0,
      to: metrics.llm_calls,
      format: NUMBER_FLOW_FORMAT.int,
    },
    {
      id: "cost",
      label: "Cost",
      first: formatINR(firstRun.cost_inr),
      from: recorded ? firstRun.cost_inr : 0,
      to: metrics.cost_inr,
      format: NUMBER_FLOW_FORMAT.inr,
    },
    {
      id: "time",
      label: "Time",
      first: formatDuration(firstRun.duration_ms),
      // Milliseconds, so a replay of a few ms never rounds to "0 s".
      from: recorded ? firstRun.duration_ms : 0,
      to: metrics.duration_ms,
      format: NUMBER_FLOW_FORMAT.int,
      suffix: " ms",
    },
  ];
}

/** One "This run" value: starts at the first-run value and rolls to the measured one. */
function Rolling({ metric, index }: { metric: Metric; index: number }) {
  const { reduced } = useMotionSettings();
  const [value, setValue] = useState(reduced ? metric.to : metric.from);

  useEffect(() => {
    if (reduced) {
      setValue(metric.to);
      return;
    }
    const timer = window.setTimeout(() => setValue(metric.to), ms(DURATION.numberDelay + index * DURATION.metricStagger));
    return () => window.clearTimeout(timer);
  }, [metric.to, index, reduced]);

  const timing = { duration: ms(DURATION.numberReveal), easing: EASE_CSS.out };
  return (
    <NumberFlow
      value={value}
      locales={LOCALE}
      format={metric.format}
      suffix={metric.suffix}
      animated={!reduced}
      respectMotionPreference={false}
      transformTiming={timing}
      spinTiming={timing}
      opacityTiming={{ duration: ms(DURATION.chipIn), easing: EASE_CSS.out }}
      willChange
    />
  );
}

/**
 * Sun Chariot hero moment (§6.2): the recorded first run, dimmed, against the
 * replay that just ran. The replay's values roll down from the first run's,
 * 120 ms apart, then the row takes one gold glow pulse. Every value comes from
 * the API. To replay it, remount with a new `key`.
 */
export function MetricsCompare({ firstRun, metrics, className }: MetricsCompareProps) {
  const { reduced } = useMotionSettings();
  const recorded = isRecorded(firstRun);
  const items = metricsOf(firstRun, metrics, recorded);
  const settled = DURATION.numberDelay + (items.length - 1) * DURATION.metricStagger + DURATION.numberReveal;

  return (
    <div className={cn("grid grid-cols-[112px_repeat(3,minmax(0,1fr))] gap-x-4", className)}>
      <span />
      {items.map((m) => (
        <span key={m.id} className="pb-2 font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">
          {m.label}
        </span>
      ))}

      <span className="self-center font-label text-sm font-semibold uppercase tracking-[0.08em] text-text-dim">
        First run
      </span>
      {recorded ? (
        items.map((m) => (
          <span key={m.id} className="py-2 font-display text-lg font-medium tabular-nums text-text-dim">
            {m.first}
          </span>
        ))
      ) : (
        <span className="col-span-3 py-2 text-sm text-text-dim">
          Not recorded yet. It appears here once a LIVE run of this report has been recorded.
        </span>
      )}

      <div className="relative col-span-4 mt-1 grid grid-cols-subgrid items-center rounded-chip border border-sun-gold/40 bg-sun-gold/5 py-3">
        {/* The one effect this moment is allowed: a single brand-glow pulse that settles low. */}
        <motion.span
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 rounded-chip shadow-glow-brand"
          initial={{ opacity: 0 }}
          animate={{ opacity: reduced ? 0.35 : [0, 1, 0.35] }}
          transition={{
            duration: secs(reduced ? DURATION.reducedFade : DURATION.metricGlow),
            delay: secs(reduced ? 0 : settled),
            ease: EASE.out,
          }}
        />
        <span className="pl-3 font-label text-sm font-semibold uppercase tracking-[0.08em] text-sun-gold">
          This run
        </span>
        {items.map((m, index) => (
          <span key={m.id} className="font-display text-xl font-bold leading-none tracking-tight text-text">
            <Rolling metric={m} index={index} />
          </span>
        ))}
      </div>

      {recorded ? (
        <p className="col-span-4 m-0 pt-2 text-xs text-text-dim">
          First run by <span className="font-mono">{firstRun.model}</span>. The replay is a compiled script: it
          makes no model call and still passes the Eye of Helios.
        </p>
      ) : null}
    </div>
  );
}
