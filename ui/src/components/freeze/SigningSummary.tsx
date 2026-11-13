import { Fingerprint } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import type { PendingApproval } from "@contracts/schemas";
import { formatNumber, middleTruncate } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Under this many seconds the countdown turns ember. */
const WARN_SECONDS = 60;

/** Whole seconds until `expiresAt`, by this machine's clock (the server's clock decides). */
function secondsLeft(expiresAt: string): number | null {
  const end = new Date(expiresAt).getTime();
  if (Number.isNaN(end)) return null;
  return Math.max(0, Math.ceil((end - Date.now()) / 1000));
}

function clock(seconds: number): string {
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export interface SigningSummaryProps {
  pending: PendingApproval;
  /** `report.direct_rows` and `report.target_table`: what the signature covers. */
  rows: number;
  table: string | null;
  className?: string;
}

/**
 * What "Approve + sign" will sign, beside the button: the action hash (short),
 * how many rows it covers, and how long the approval window stays open.
 */
export function SigningSummary({ pending, rows, table, className }: SigningSummaryProps) {
  const [left, setLeft] = useState(() => secondsLeft(pending.expires_at));

  useEffect(() => {
    setLeft(secondsLeft(pending.expires_at));
    const timer = window.setInterval(() => setLeft(secondsLeft(pending.expires_at)), 1000);
    return () => window.clearInterval(timer);
  }, [pending.expires_at]);

  return (
    <dl className={cn("m-0 flex min-w-0 items-center gap-5", className)} aria-label="What will be signed">
      <Fingerprint size={22} className="shrink-0 text-violet" aria-hidden="true" />
      <div className="min-w-0">
        <dt className="font-label text-xs font-semibold uppercase leading-none tracking-[0.1em] text-text-dim">
          Action hash
        </dt>
        <dd className="m-0 font-mono text-sm text-text" title={pending.action_hash}>
          {middleTruncate(pending.action_hash, 8, 6)}
        </dd>
      </div>
      <div>
        <dt className="font-label text-xs font-semibold uppercase leading-none tracking-[0.1em] text-text-dim">
          Covers
        </dt>
        <dd className="m-0 whitespace-nowrap font-mono text-sm tabular-nums text-text">
          {formatNumber(rows)} {table ?? "direct"} rows
        </dd>
      </div>
      {left !== null ? (
        <div>
          <dt className="font-label text-xs font-semibold uppercase leading-none tracking-[0.1em] text-text-dim">
            Window
          </dt>
          <dd
            className={cn(
              "m-0 whitespace-nowrap font-mono text-sm tabular-nums",
              left === 0 ? "text-danger" : left < WARN_SECONDS ? "text-sun-orange" : "text-text",
            )}
          >
            {left === 0 ? "closed" : `${clock(left)} left`}
          </dd>
        </div>
      ) : null}
    </dl>
  );
}
