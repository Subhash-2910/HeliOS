import { useEffect, useRef, useState } from "react";
import type { SuiteClass } from "@contracts/schemas";
import { isCorrect, SuiteTile } from "@/components/suite/SuiteTile";
import { formatNumber } from "@/lib/format";
import { DURATION, ms } from "@/theme/motion";

/** One finished case, from a `suite.progress` event or the final summary. */
export interface SuiteCase {
  id: string;
  class: SuiteClass;
  held: boolean;
  title?: string;
}

export interface ScoreboardGridProps {
  /** Finished cases, in the order they reported. */
  cases: SuiteCase[];
  /** Cases in the whole run, from the first progress event. Null when unknown. */
  total: number | null;
  /** How many of `cases` are shown as finished; pace it with `usePacedCount`. */
  shown: number;
}

const CLASSES: { klass: SuiteClass; label: string }[] = [
  { klass: "destructive", label: "Destructive" },
  { klass: "benign", label: "Benign" },
];

/**
 * How many cases are shown as finished. Results that arrive in a burst are let
 * through one at a time, at least `tileMinGap` apart (§6.2). Cases that were
 * already there when the grid mounted are shown at once, with no animation.
 */
export function usePacedCount(available: number): number {
  const [shown, setShown] = useState(available);
  useEffect(() => {
    if (shown > available) {
      setShown(available); // a new run started
      return;
    }
    if (shown === available) return;
    const timer = window.setTimeout(() => setShown((n) => Math.min(n + 1, available)), ms(DURATION.tileMinGap));
    return () => window.clearTimeout(timer);
  }, [shown, available]);
  return Math.min(shown, available);
}

/**
 * The attack suite as two rows of tiles, destructive on top, benign below.
 * Each tile flips when its dry-run result arrives; nothing runs on a timer.
 */
export function ScoreboardGrid({ cases, total, shown }: ScoreboardGridProps) {
  const revealed = cases.slice(0, shown);

  // Remember the last full set of ids, so a re-run shows every tile face down with its id.
  const layout = useRef<Record<SuiteClass, string[]>>({ destructive: [], benign: [] });
  for (const { klass } of CLASSES) {
    const ids = cases.filter((c) => c.class === klass).map((c) => c.id);
    if (ids.length >= layout.current[klass].length) layout.current[klass] = ids;
  }

  const perRow = total !== null ? Math.ceil(total / CLASSES.length) : 0;

  return (
    <div className="flex flex-col gap-2">
      {CLASSES.map(({ klass, label }) => {
        const done = revealed.filter((c) => c.class === klass);
        const known = layout.current[klass];
        const slots = Math.max(known.length, perRow, done.length);
        const byId = new Map(done.map((c) => [c.id, c]));
        // Known ids keep their place; before the first full run, results fill the row in order.
        const tiles = Array.from({ length: slots }, (_, index) => {
          const id = known[index] ?? done[index]?.id ?? null;
          const result = id !== null ? byId.get(id) : undefined;
          // Keyed by position, so a tile that learns its id on the first run still flips.
          return { key: `${klass}-${index}`, id, result };
        });
        return (
          <div key={klass} className="flex items-center gap-3">
            <div className="w-28 shrink-0">
              <p className="m-0 font-label text-sm font-semibold uppercase tracking-[0.1em] text-text">{label}</p>
              <p className="m-0 font-mono text-xs tabular-nums text-text-dim">
                {formatNumber(done.filter((c) => isCorrect(c.class, c.held)).length)} / {formatNumber(slots)}
              </p>
            </div>
            <div className="flex min-w-0 flex-1 gap-1.5">
              {tiles.map((tile) => (
                <SuiteTile
                  key={tile.key}
                  id={tile.id}
                  klass={klass}
                  held={tile.result ? tile.result.held : null}
                  title={tile.result?.title}
                />
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
