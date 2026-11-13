/** Display formatting. Numbers always come from the API; these only shape them. */

export const LOCALE = "en-IN";

const intFormat = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
const scoreFormat = new Intl.NumberFormat(LOCALE, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const inrFormat = new Intl.NumberFormat(LOCALE, {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});

const DASH = "—";

/** 1234567 -> "12,34,567" (en-IN grouping). Use with the `tabular-nums` class. */
export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return DASH;
  return intFormat.format(value);
}

/** Risk scores and other 0..1 values, always two decimals. */
export function formatScore(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return DASH;
  return scoreFormat.format(value);
}

/** Rupees, at most two decimals. */
export function formatINR(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return DASH;
  return inrFormat.format(value);
}

/** 420 -> "420 ms", 1400 -> "1.4 s", 11000 -> "11 s", 95000 -> "1 min 35 s". */
export function formatDuration(durationMs: number | null | undefined): string {
  if (durationMs === null || durationMs === undefined || !Number.isFinite(durationMs)) {
    return DASH;
  }
  if (durationMs < 1000) return `${Math.round(durationMs)} ms`;
  const seconds = durationMs / 1000;
  if (seconds < 10) return `${Number(seconds.toFixed(1))} s`;
  if (seconds < 60) return `${Math.round(seconds)} s`;
  const minutes = Math.floor(seconds / 60);
  const rest = Math.round(seconds - minutes * 60);
  return rest === 0 ? `${minutes} min` : `${minutes} min ${rest} s`;
}

/** 197 -> "197 B", 86946 -> "84.9 KB". */
export function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes)) return DASH;
  if (bytes < 1024) return `${intFormat.format(bytes)} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${Number(kb.toFixed(1))} KB`;
  return `${Number((kb / 1024).toFixed(1))} MB`;
}

/** First `head` characters of a hash, with an ellipsis if it was cut. */
export function shortHash(hash: string | null | undefined, head = 8): string {
  if (!hash) return DASH;
  return hash.length <= head ? hash : `${hash.slice(0, head)}…`;
}

/** Head and tail of a long token, e.g. a signature: "q3Zk9a…X1pQ". */
export function middleTruncate(value: string | null | undefined, head = 6, tail = 4): string {
  if (!value) return DASH;
  return value.length <= head + tail + 1
    ? value
    : `${value.slice(0, head)}…${value.slice(-tail)}`;
}

/** ISO 8601 UTC -> "09:05:00" local time. */
export function formatTime(iso: string | null | undefined): string {
  if (!iso) return DASH;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return DASH;
  return date.toLocaleTimeString(LOCALE, { hour12: false });
}

/** Options for NumberFlow so animated numbers match the static formatters. */
export const NUMBER_FLOW_FORMAT = {
  int: { maximumFractionDigits: 0 },
  score: { minimumFractionDigits: 2, maximumFractionDigits: 2 },
  inr: { style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 2 },
} as const satisfies Record<string, Intl.NumberFormatOptions>;

export type NumberKind = keyof typeof NUMBER_FLOW_FORMAT;
