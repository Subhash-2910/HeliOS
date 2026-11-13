import { ArrowBendDownRight } from "@phosphor-icons/react";
import type { LinkedImpact } from "@contracts/schemas";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

function effect(link: LinkedImpact): { text: string; tone: string } {
  if (link.rows_deleted > 0) return { text: `${formatNumber(link.rows_deleted)} deleted`, tone: "text-danger" };
  if (link.rows_nulled > 0) return { text: `${formatNumber(link.rows_nulled)} set to null`, tone: "text-sun-orange" };
  return { text: "untouched", tone: "text-text-dim" };
}

export interface LinkedImpactCaptionProps {
  /** `report.linked`: one entry per foreign key the statement reaches. */
  linked: LinkedImpact[];
  className?: string;
}

/** The foreign-key walk as a cascade: one line per linked table, with its rule and its rows. */
export function LinkedImpactCaption({ linked, className }: LinkedImpactCaptionProps) {
  if (linked.length === 0) return null;
  return (
    <ul className={cn("m-0 flex list-none flex-col gap-1 p-0", className)} aria-label="Linked records">
      {linked.map((link) => {
        const { text, tone } = effect(link);
        return (
          <li key={`${link.table}:${link.via}`} className="flex items-center gap-2 text-sm leading-5" title={link.via}>
            <ArrowBendDownRight size={14} weight="bold" className="shrink-0 text-text-dim" aria-hidden="true" />
            <span className="font-mono text-text">{link.table}</span>
            <span className="font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim">
              on delete {link.on_delete}
            </span>
            <span className={cn("font-mono tabular-nums transition-colors duration-200", tone)}>{text}</span>
          </li>
        );
      })}
    </ul>
  );
}
