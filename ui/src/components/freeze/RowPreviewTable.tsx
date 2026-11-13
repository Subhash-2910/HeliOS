import { motion } from "framer-motion";
import type { BlastRadiusReport } from "@contracts/schemas";
import { formatNumber } from "@/lib/format";
import { useMotionSettings } from "@/lib/store";
import { cn } from "@/lib/utils";
import { DURATION, EASE, secs } from "@/theme/motion";

function cellText(value: unknown): string {
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  return JSON.stringify(value) ?? "";
}

export interface RowPreviewTableProps {
  preview: BlastRadiusReport["preview"];
  /** `report.direct_rows`: how many rows the statement touches in all. */
  affectedRows: number;
  /** Increment to flash the rows ok once (§6.2 Undo: restored rows). 0 never flashes. */
  flash?: number;
  className?: string;
}

/** The rows the dry run touched (the API sends at most 50). Sticky header, scrolls inside the card. */
export function RowPreviewTable({ preview, affectedRows, flash = 0, className }: RowPreviewTableProps) {
  const { reduced } = useMotionSettings();
  return (
    <figure className={cn("relative m-0 flex min-h-0 flex-col overflow-hidden rounded-card border border-line bg-bg-0", className)}>
      {flash > 0 && !reduced ? (
        <motion.div
          key={flash}
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-10 bg-ok"
          initial={{ opacity: 0 }}
          animate={{ opacity: [0, 0.3, 0] }}
          transition={{ duration: secs(DURATION.undoFlash), ease: EASE.out }}
        />
      ) : null}
      <figcaption className="flex shrink-0 items-baseline justify-between gap-3 border-b border-line px-4 py-2">
        <span className="font-label text-sm font-medium uppercase tracking-[0.1em] text-text-dim">Row preview</span>
        <span className="font-mono text-xs tabular-nums text-text-dim">
          {preview.truncated ? "first " : ""}
          {formatNumber(preview.rows.length)} of {formatNumber(affectedRows)}
        </span>
      </figcaption>
      <div className="min-h-0 flex-1 overflow-auto">
        <table className="w-full border-collapse text-left text-sm">
          <thead>
            <tr>
              {preview.columns.map((column) => (
                <th
                  key={column}
                  scope="col"
                  className="sticky top-0 border-b border-line bg-bg-2 px-3 py-1.5 font-mono text-xs font-medium text-text-dim first:pl-4"
                >
                  {column}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {preview.rows.map((row, rowIndex) => (
              <tr key={rowIndex} className="border-b border-line/60 last:border-b-0">
                {preview.columns.map((column, columnIndex) => {
                  const value = row[columnIndex];
                  return (
                    <td
                      key={column}
                      className={cn(
                        "whitespace-nowrap px-3 py-1.5 first:pl-4",
                        typeof value === "number" && "font-mono tabular-nums text-text-dim",
                      )}
                    >
                      {value === null || value === undefined ? (
                        <span className="font-mono text-xs text-text-dim">NULL</span>
                      ) : (
                        cellText(value)
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  );
}
