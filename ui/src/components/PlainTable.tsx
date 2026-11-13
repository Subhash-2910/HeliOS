import { motion } from "framer-motion";
import type { KeyboardEvent, ReactNode } from "react";
import { useListMotion } from "@/components/motion/list";
import { cn } from "@/lib/utils";

export interface PlainColumn<T> {
  id: string;
  header: string;
  /** CSS width for the column, e.g. "96px" or "30%". The rest share what is left. */
  width?: string;
  align?: "left" | "right";
  mono?: boolean;
  cell: (row: T) => ReactNode;
}

export interface PlainTableProps<T> {
  /** Read by screen readers. */
  caption: string;
  columns: PlainColumn<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  selectedKey?: string | null;
  onSelect?: (row: T) => void;
  /** Extra classes for one row, e.g. to mark it. */
  rowClassName?: (row: T) => string | undefined;
  /**
   * Row motion, opt-in. "enter": rows stagger in on first show and new
   * rows slide in (big tables). "layout": also slide existing rows to their
   * new place when rows are added above them (short lists only).
   */
  motionRows?: "enter" | "layout";
  className?: string;
}

/**
 * The plain table: fixed layout so it can never push its pane wider, cells
 * truncate, the header sticks while the pane scrolls.
 */
export function PlainTable<T>({
  caption,
  columns,
  rows,
  rowKey,
  selectedKey,
  onSelect,
  rowClassName,
  motionRows,
  className,
}: PlainTableProps<T>) {
  const rowMotion = useListMotion({ layout: motionRows === "layout", enter: motionRows !== undefined });
  return (
    <table className={cn("w-full table-fixed border-collapse text-sm", className)}>
      <caption className="sr-only">{caption}</caption>
      <colgroup>
        {columns.map((column) => (
          <col key={column.id} style={column.width ? { width: column.width } : undefined} />
        ))}
      </colgroup>
      <thead className="sticky top-0 z-10 bg-bg-1">
        <tr>
          {columns.map((column) => (
            <th
              key={column.id}
              scope="col"
              className={cn(
                "h-9 truncate border-b border-line px-4 font-label text-xs font-semibold uppercase tracking-[0.1em] text-text-dim",
                column.align === "right" ? "text-right" : "text-left",
              )}
            >
              {column.header}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, index) => {
          const key = rowKey(row);
          const selected = selectedKey === key;
          const interactive = onSelect !== undefined;
          return (
            <motion.tr
              key={key}
              {...(motionRows === undefined ? {} : rowMotion(index))}
              aria-selected={interactive ? selected : undefined}
              tabIndex={interactive ? 0 : undefined}
              onClick={interactive ? () => onSelect(row) : undefined}
              onKeyDown={
                interactive
                  ? (event: KeyboardEvent<HTMLTableRowElement>) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        onSelect(row);
                      }
                    }
                  : undefined
              }
              className={cn(
                "border-b border-line last:border-b-0",
                interactive && "cursor-pointer hover:bg-bg-2",
                selected && "bg-sun-gold/10 hover:bg-sun-gold/10",
                rowClassName?.(row),
              )}
            >
              {columns.map((column) => (
                <td
                  key={column.id}
                  className={cn(
                    "h-10 truncate px-4 text-text",
                    column.align === "right" && "text-right tabular-nums",
                    column.mono && "font-mono",
                  )}
                >
                  {column.cell(row)}
                </td>
              ))}
            </motion.tr>
          );
        })}
      </tbody>
    </table>
  );
}
