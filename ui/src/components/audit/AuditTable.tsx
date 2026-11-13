import { Check, Copy, LinkBreak, SealCheck } from "@phosphor-icons/react";
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import type { AuditEntry } from "@contracts/schemas";
import { outcomeOf } from "@/components/audit/model";
import { PresenceSpan, useSwapMotion } from "@/components/motion/Swap";
import { type PlainColumn, PlainTable } from "@/components/PlainTable";
import { Tag } from "@/components/Tag";
import { formatNumber, formatTime, shortHash } from "@/lib/format";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, ms, secs } from "@/theme/motion";

/** PlainTable's header (h-9) and row (h-10) heights, px: the fallback when nothing is rendered to measure. */
const HEADER_PX = 36;
const ROW_PX = 40;

/** One Verify press and what GET /api/audit/verify answered. */
export interface VerifySweep {
  /** Counts presses; a new number replays the sweep. */
  run: number;
  ok: boolean;
  /** `first_bad_seq` when the chain is broken. */
  badSeq: number | null;
  /** Newest seq that existed when it was verified; newer rows carry no mark. */
  through: number;
}

type Mark = "ok" | "bad" | null;

/** The chain is checked oldest first, so entries after the first bad one are not vouched for. */
function markOf(seq: number, sweep: VerifySweep | null): Mark {
  if (sweep === null || seq > sweep.through) return null;
  if (sweep.badSeq === null) return sweep.ok ? "ok" : null;
  if (seq === sweep.badSeq) return "bad";
  return seq < sweep.badSeq ? "ok" : null;
}

/** The copy icon morphs into a check and back: a cross-fade with a small scale. */
export function CopyMorphIcon({ copied }: { copied: boolean }) {
  const morph = useSwapMotion("pop", DURATION.copyMorph);
  return (
    <AnimatePresence mode="popLayout" initial={false}>
      <PresenceSpan key={copied ? "copied" : "copy"} className="inline-flex" {...morph}>
        {copied ? (
          <Check size={14} weight="bold" className="text-ok" aria-hidden="true" />
        ) : (
          <Copy size={14} aria-hidden="true" />
        )}
      </PresenceSpan>
    </AnimatePresence>
  );
}

function CopyHash({ hash }: { hash: string }) {
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), ms(DURATION.copiedHold));
    return () => window.clearTimeout(timer);
  }, [copied]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(hash);
      setCopied(true);
    } catch {
      // Clipboard blocked: the full hash is still in the title.
    }
  }

  return (
    <button
      type="button"
      onClick={() => void copy()}
      aria-label={copied ? "Hash copied" : "Copy full hash"}
      title={hash}
      className="motion-press relative inline-flex size-6 shrink-0 cursor-pointer items-center justify-center rounded-chip border-0 bg-transparent text-text-dim hover:bg-bg-2 hover:text-text"
    >
      <CopyMorphIcon copied={copied} />
    </button>
  );
}

/** Where the sweep runs: the rows on screen when Verify was pressed. */
interface SweepWindow {
  run: number;
  /** Index of the first visible row and how many rows the sweep crosses. */
  first: number;
  span: number;
  /** Measured header and row heights, px. */
  headerPx: number;
  rowPx: number;
}

export interface AuditTableProps {
  /** Newest first. */
  entries: AuditEntry[];
  sweep?: VerifySweep | null;
}

/**
 * Audit entries with the verify sweep: a line runs down the visible rows and
 * each row's hash gets its mark as the line passes. A broken chain marks the
 * first bad entry in danger and leaves the entries after it unmarked.
 *
 * Its parent must be the scrolling element (the Pane body): the sweep reads
 * the parent's scroll position to find the visible rows.
 */
export function AuditTable({ entries, sweep = null }: AuditTableProps) {
  const { reduced } = useMotionSettings();
  const wrapper = useRef<HTMLDivElement>(null);
  const [swept, setSwept] = useState<SweepWindow | null>(null);
  /** True while the sweep of the current run is on screen. */
  const [live, setLive] = useState(false);
  const run = sweep?.run ?? 0;

  useLayoutEffect(() => {
    if (run === 0) return;
    const scroller = wrapper.current?.parentElement;
    const headerPx = wrapper.current?.querySelector("thead")?.offsetHeight || HEADER_PX;
    const rowPx = wrapper.current?.querySelector<HTMLElement>("tbody tr")?.offsetHeight || ROW_PX;
    const first = scroller ? Math.max(0, Math.floor(scroller.scrollTop / rowPx)) : 0;
    const fits = scroller ? Math.ceil((scroller.clientHeight - headerPx) / rowPx) : entries.length;
    setSwept({ run, first, span: Math.max(1, Math.min(fits, entries.length - first)), headerPx, rowPx });
    setLive(true);
    const timer = window.setTimeout(() => setLive(false), ms(DURATION.verifySweep + DURATION.verifyMark));
    return () => window.clearTimeout(timer);
    // Only a new Verify press replays the sweep; rows loaded later just show their mark.
  }, [run]);

  const window_ = swept !== null && swept.run === run ? swept : null;
  const animate = live && window_ !== null && !reduced;

  const columns = useMemo<PlainColumn<AuditEntry>[]>(() => {
    const indexBySeq = new Map(entries.map((entry, index) => [entry.seq, index]));
    const delayOf = (seq: number): number => {
      if (!animate || window_ === null) return 0;
      const index = indexBySeq.get(seq) ?? 0;
      const passed = Math.min(1, Math.max(0, (index - window_.first + 1) / window_.span));
      return secs(passed * DURATION.verifySweep);
    };
    return [
      {
        id: "seq",
        header: "Seq",
        width: "60px",
        align: "right",
        cell: (entry) => <span data-seq={entry.seq}>{formatNumber(entry.seq)}</span>,
      },
      {
        id: "time",
        header: "Time",
        width: "100px",
        cell: (entry) => <span className="font-mono text-xs text-text-dim">{formatTime(entry.ts)}</span>,
      },
      {
        // Two lines in one cell: the pane is too narrow at 1280 px for a column each.
        id: "event",
        header: "Event · actor",
        cell: (entry) => (
          <span title={entry.ref_id ? `${entry.event} · ${entry.actor} · ${entry.ref_id}` : `${entry.event} · ${entry.actor}`}>
            <span className="block truncate font-medium leading-5">{entry.event}</span>
            <span className="block truncate text-xs leading-4 text-text-dim">{entry.actor}</span>
          </span>
        ),
      },
      {
        id: "outcome",
        header: "Outcome",
        width: "140px",
        cell: (entry) => {
          const outcome = outcomeOf(entry);
          return <Tag tone={outcome.tone}>{outcome.label}</Tag>;
        },
      },
      {
        id: "hash",
        header: "Hash",
        width: "148px",
        cell: (entry) => {
          // Marks wait for the sweep window, so they mount with their delay.
          const mark = window_ === null ? null : markOf(entry.seq, sweep);
          return (
            <span className="flex items-center gap-1.5">
              <span className="inline-flex size-3.5 shrink-0 items-center justify-center">
                {mark !== null ? (
                  <motion.span
                    key={run}
                    className="inline-flex"
                    initial={live ? { opacity: 0 } : false}
                    animate={{ opacity: 1 }}
                    transition={{
                      duration: secs(reduced ? DURATION.reducedFade : DURATION.verifyMark),
                      delay: delayOf(entry.seq),
                      ease: EASE.out,
                    }}
                  >
                    {mark === "ok" ? (
                      <SealCheck size={14} weight="fill" className="text-ok" aria-label="Verified" />
                    ) : (
                      <LinkBreak size={14} weight="bold" className="text-danger" aria-label="First bad entry" />
                    )}
                  </motion.span>
                ) : null}
              </span>
              <span className="min-w-0 truncate font-mono text-xs" title={entry.entry_hash}>
                {shortHash(entry.entry_hash)}
              </span>
              <CopyHash hash={entry.entry_hash} />
            </span>
          );
        },
      },
    ];
  }, [entries, sweep, run, live, animate, window_, reduced]);

  return (
    <div ref={wrapper} className="relative">
      <PlainTable
        caption="Audit entries, newest first"
        columns={columns}
        rows={entries}
        rowKey={(entry) => String(entry.seq)}
        // Up to a page of rows: stagger and slide-in only, no per-row layout.
        motionRows="enter"
        rowClassName={(entry) => (markOf(entry.seq, sweep) === "bad" ? "bg-danger/10" : undefined)}
      />
      {animate && window_ !== null ? (
        <motion.div
          key={run}
          aria-hidden="true"
          className={cn("pointer-events-none absolute inset-x-0 z-20 h-0.5", sweep?.ok ? "bg-ok" : "bg-danger")}
          style={{ top: window_.headerPx + window_.first * window_.rowPx }}
          initial={{ y: 0, opacity: 0 }}
          animate={{ y: window_.span * window_.rowPx, opacity: [0, 0.9, 0.9, 0] }}
          transition={{
            y: { duration: secs(DURATION.verifySweep), ease: EASE.linear },
            opacity: { duration: secs(DURATION.verifySweep), ease: EASE.linear, times: [0, 0.1, 0.85, 1] },
          }}
        />
      ) : null}
    </div>
  );
}
