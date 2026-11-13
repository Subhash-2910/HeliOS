/**
 * Redacted text for the Knowledge screen.
 *
 * The API returns findings (token, line, masked preview) but not the redacted
 * text, and a quarantined file has no chunks to search. For a file dropped in
 * this tab the browser already holds the bytes, so the redacted view is built
 * here: each finding's value is located on its line from the masked preview
 * (first 4 + last 4 characters and the length), then every occurrence of that
 * value in the file is replaced by the finding's token.
 *
 * It fails closed. If any finding cannot be located exactly, there is no
 * redacted text at all, and the screen shows the findings list only. A raw
 * value is never returned from this module.
 */
import type { ScanFinding } from "@contracts/schemas";

/** Larger files are not previewed. */
const MAX_PREVIEW_BYTES = 256 * 1024;
const MASK = "*";

/** Characters the API leaves readable at each end of a masked preview (api/app/shield/scan.py `mask`). */
const MASK_KEEP = 4;

/** The same masking the API applies: AKIAIOSFODNN7EXAMPLE -> AKIA************MPLE. */
function mask(value: string): string {
  if (value.length <= MASK_KEEP * 2) return MASK.repeat(value.length);
  return value.slice(0, MASK_KEEP) + MASK.repeat(value.length - MASK_KEEP * 2) + value.slice(-MASK_KEEP);
}

/** The value on `line` that `masked` describes, or null if it is not on that line. */
function locate(line: string, masked: string): string | null {
  if (masked.length <= MASK_KEEP * 2) return null; // fully masked: nothing to anchor on
  const prefix = masked.slice(0, MASK_KEEP);

  let from = 0;
  for (;;) {
    const start = line.indexOf(prefix, from);
    if (start < 0) return null;
    const candidate = line.slice(start, start + masked.length);
    if (mask(candidate) === masked) return candidate;
    from = start + 1;
  }
}

/**
 * The file's text with every found value replaced by its token, or null when
 * that cannot be done safely (binary or large file, a finding that does not
 * line up with the file).
 */
export async function redactLocally(file: File, findings: ScanFinding[]): Promise<string | null> {
  if (file.size > MAX_PREVIEW_BYTES) return null;
  let text: string;
  try {
    text = await file.text();
  } catch {
    return null;
  }
  if (text.includes("\u0000") || text.includes("�")) return null; // not plain text

  const lines = text.split("\n");
  const replacements = new Map<string, string>();
  for (const finding of findings) {
    if (finding.line === null) return null;
    const line = lines[finding.line - 1];
    if (line === undefined) return null;
    const value = locate(line, finding.masked_preview);
    if (value === null) return null;
    replacements.set(value, finding.token);
  }

  // Longest first, so a value that contains another is replaced whole.
  const ordered = [...replacements.entries()].sort((a, b) => b[0].length - a[0].length);
  let redacted = text;
  for (const [value, token] of ordered) redacted = redacted.split(value).join(token);
  return redacted;
}

/** A Solar Shield token such as <SECRET_01> or <AADHAAR_02>. */
const TOKEN_PATTERN = /<[A-Z]+_\d{2,}>/g;

export interface TextPart {
  text: string;
  token: boolean;
}

/** Split redacted text into plain runs and tokens, in order. */
export function splitTokens(text: string): TextPart[] {
  const parts: TextPart[] = [];
  let last = 0;
  for (const match of text.matchAll(TOKEN_PATTERN)) {
    if (match.index > last) parts.push({ text: text.slice(last, match.index), token: false });
    parts.push({ text: match[0], token: true });
    last = match.index + match[0].length;
  }
  if (last < text.length) parts.push({ text: text.slice(last), token: false });
  return parts;
}
