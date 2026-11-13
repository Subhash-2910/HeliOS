import { motion } from "framer-motion";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export interface PaneProps {
  title: string;
  /** Small mono note beside the title, e.g. a count. */
  meta?: ReactNode;
  /** Buttons or chips on the right of the header. */
  actions?: ReactNode;
  children: ReactNode;
  bodyClassName?: string;
}

/** One panel of the fixed two-pane layout. The body scrolls; the pane never grows. */
export function Pane({ title, meta, actions, children, bodyClassName }: PaneProps) {
  return (
    <section className="flex min-h-0 min-w-0 flex-col overflow-hidden rounded-card border border-line bg-bg-1/80 backdrop-blur-sm">
      <header className="flex h-11 shrink-0 items-center gap-3 border-b border-line px-4">
        <h2 className="m-0 truncate font-label text-sm font-semibold uppercase tracking-[0.1em] text-text-dim">
          {title}
        </h2>
        {meta !== undefined ? (
          <span className="truncate font-mono text-xs tabular-nums text-text-dim">{meta}</span>
        ) : null}
        {actions ? <div className="ml-auto flex shrink-0 items-center gap-2">{actions}</div> : null}
      </header>
      {/* layoutScroll: rows that slide to a new place measure against this scroller. */}
      <motion.div layoutScroll className={cn("min-h-0 flex-1 overflow-y-auto overflow-x-hidden", bodyClassName)}>
        {children}
      </motion.div>
    </section>
  );
}

export interface TwoPaneProps {
  /** Screen name, for screen readers (the dock already shows it). */
  title: string;
  left: ReactNode;
  right: ReactNode;
}

/** §6.3 fixed two-pane layout: 5/12 list on the left, 7/12 detail on the right. */
export function TwoPane({ title, left, right }: TwoPaneProps) {
  return (
    <div className="grid h-full min-h-0 grid-cols-[5fr_7fr] grid-rows-[minmax(0,1fr)] gap-3">
      <h1 className="sr-only">{title}</h1>
      {left}
      {right}
    </div>
  );
}

/** A small heading inside a pane body. */
export function PaneSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="border-b border-line last:border-b-0">
      <h3 className="m-0 px-4 pb-1 pt-3 font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">
        {title}
      </h3>
      {children}
    </div>
  );
}

/** Label and value rows. */
export function Facts({ items }: { items: { label: string; value: ReactNode }[] }) {
  return (
    <dl className="m-0 grid grid-cols-[minmax(96px,auto)_minmax(0,1fr)] gap-x-4 gap-y-1.5 px-4 py-3 text-sm">
      {items.map((item) => (
        <div key={item.label} className="contents">
          <dt className="text-text-dim">{item.label}</dt>
          <dd className="m-0 min-w-0 truncate text-text">{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}
