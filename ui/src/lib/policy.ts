/**
 * Policy editor rules, kept pure so they can be tested without a browser.
 * They mirror the server checks in api/app/eye/policy.py `update()`:
 * each weight and sensitivity is a finite number in [0, 1], the four weights
 * sum to 1.0 within 1e-6, a table key is "default" or a lowercase table name,
 * "default" cannot be removed, and there are at most 200 tables.
 * No policy value lives here: every number comes from GET /api/policy.
 */
import type { PolicyResponse, RiskBreakdown, RiskWeights, UpdatePolicyRequest } from "@contracts/schemas";

export const WEIGHT_KEYS = ["impact", "sensitivity", "taint", "structure"] as const;
export type WeightKey = (typeof WEIGHT_KEYS)[number];

/** Same tolerance as the server (WEIGHT_SUM_TOLERANCE). */
export const WEIGHT_SUM_TOLERANCE = 1e-6;
/** Same cap as the server (MAX_SENSITIVITY_TABLES). */
export const MAX_SENSITIVITY_TABLES = 200;
export const DEFAULT_TABLE_KEY = "default";
/** The server's `[a-z_][a-z0-9_]{0,62}`, matched against the whole key. */
const TABLE_KEY = /^[a-z_][a-z0-9_]{0,62}$/;

/** The part of the policy this screen edits. */
export type PolicyBase = Pick<PolicyResponse, "risk_weights" | "table_sensitivity">;

export interface TableRow {
  /** Stable while the row is edited (the key of a new row changes as it is typed). */
  id: string;
  key: string;
  /** The input text, not yet a number. */
  value: string;
  /** Added in this draft: its key is editable. */
  isNew: boolean;
}

export interface PolicyDraft {
  weights: Record<WeightKey, string>;
  rows: TableRow[];
}

export type UnitResult =
  | { ok: true; value: number }
  | { ok: false; reason: "empty" | "number" | "range" };

/** Input text -> a finite number in [0, 1], like the server's `_unit`. */
export function parseUnit(text: string): UnitResult {
  const trimmed = text.trim();
  if (trimmed.length === 0) return { ok: false, reason: "empty" };
  const value = Number(trimmed);
  if (!Number.isFinite(value)) return { ok: false, reason: "number" };
  if (value < 0 || value > 1) return { ok: false, reason: "range" };
  return { ok: true, value };
}

const UNIT_MESSAGE: Record<"empty" | "number" | "range", string> = {
  empty: "Enter a number between 0 and 1.",
  number: "This is not a number. Enter a value between 0 and 1.",
  range: "Must be between 0 and 1.",
};

/**
 * Compensated (Neumaier) sum, so 0.1 + 0.2 + 0.3 + 0.4 style inputs do not
 * drift the way a plain loop does. The server uses math.fsum.
 */
export function preciseSum(values: readonly number[]): number {
  let sum = 0;
  let compensation = 0;
  for (const value of values) {
    const next = sum + value;
    compensation += Math.abs(sum) >= Math.abs(value) ? sum - next + value : value - next + sum;
    sum = next;
  }
  return sum + compensation;
}

export function sumsToOne(values: readonly number[]): boolean {
  return Math.abs(preciseSum(values) - 1) <= WEIGHT_SUM_TOLERANCE;
}

export function isTableKey(key: string): boolean {
  return key === DEFAULT_TABLE_KEY || TABLE_KEY.test(key);
}

/** Up to `places` decimals, without trailing zeros or exponent noise. */
function trimNumber(value: number, places: number): string {
  return String(Number(value.toFixed(places)));
}

/** "default" first, then the tables by name. */
function orderedKeys(tables: Record<string, number>): string[] {
  return Object.keys(tables).sort((a, b) => {
    if (a === DEFAULT_TABLE_KEY) return -1;
    if (b === DEFAULT_TABLE_KEY) return 1;
    return a < b ? -1 : a > b ? 1 : 0;
  });
}

/** A clean draft of what the server sent. Numbers round-trip exactly through String(). */
export function toDraft(base: PolicyBase): PolicyDraft {
  return {
    weights: {
      impact: String(base.risk_weights.impact),
      sensitivity: String(base.risk_weights.sensitivity),
      taint: String(base.risk_weights.taint),
      structure: String(base.risk_weights.structure),
    },
    rows: orderedKeys(base.table_sensitivity).map((key) => ({
      id: `t:${key}`,
      key,
      value: String(base.table_sensitivity[key]),
      isNew: false,
    })),
  };
}

function parsedWeights(draft: PolicyDraft): RiskWeights | null {
  const out: Partial<Record<WeightKey, number>> = {};
  for (const key of WEIGHT_KEYS) {
    const parsed = parseUnit(draft.weights[key]);
    if (!parsed.ok) return null;
    out[key] = parsed.value;
  }
  const { impact, sensitivity, taint, structure } = out;
  if (impact === undefined || sensitivity === undefined || taint === undefined || structure === undefined) {
    return null;
  }
  return { impact, sensitivity, taint, structure };
}

/**
 * The value that makes the four weights sum to 1 when written into `key`,
 * or null when the other three are not valid or leave no room.
 */
export function balanceRemainder(draft: PolicyDraft, key: WeightKey): string | null {
  const others: number[] = [];
  for (const other of WEIGHT_KEYS) {
    if (other === key) continue;
    const parsed = parseUnit(draft.weights[other]);
    if (!parsed.ok) return null;
    others.push(parsed.value);
  }
  const rest = Number((1 - preciseSum(others)).toFixed(10));
  if (rest < 0 || rest > 1) return null;
  return String(rest);
}

/**
 * The four weights scaled so they sum to 1, to four decimals, with the
 * rounding left-over put on the largest. Null when a weight is not valid or
 * they are all zero.
 */
export function normaliseWeights(draft: PolicyDraft): Record<WeightKey, string> | null {
  const weights = parsedWeights(draft);
  if (!weights) return null;
  const total = preciseSum(WEIGHT_KEYS.map((key) => weights[key]));
  if (total <= 0) return null;
  const scaled = { ...weights };
  let largest: WeightKey = WEIGHT_KEYS[0];
  for (const key of WEIGHT_KEYS) {
    scaled[key] = Number((weights[key] / total).toFixed(4));
    if (scaled[key] > scaled[largest]) largest = key;
  }
  const others = WEIGHT_KEYS.filter((key) => key !== largest).map((key) => scaled[key]);
  scaled[largest] = Math.min(1, Math.max(0, Number((1 - preciseSum(others)).toFixed(10))));
  return {
    impact: String(scaled.impact),
    sensitivity: String(scaled.sensitivity),
    taint: String(scaled.taint),
    structure: String(scaled.structure),
  };
}

/**
 * The smallest PUT body that turns `before` into `after`: `risk_weights` only
 * if a weight changed (all four, the server replaces them together), and in
 * `table_sensitivity` only changed or added keys, with null for removed ones.
 * "default" is never sent as null. An empty object means nothing changed.
 */
export function buildUpdate(before: PolicyBase, after: PolicyBase): UpdatePolicyRequest {
  const body: UpdatePolicyRequest = {};
  if (WEIGHT_KEYS.some((key) => before.risk_weights[key] !== after.risk_weights[key])) {
    body.risk_weights = {
      impact: after.risk_weights.impact,
      sensitivity: after.risk_weights.sensitivity,
      taint: after.risk_weights.taint,
      structure: after.risk_weights.structure,
    };
  }
  const tables: Record<string, number | null> = {};
  for (const [key, value] of Object.entries(after.table_sensitivity)) {
    if (!Object.hasOwn(before.table_sensitivity, key) || before.table_sensitivity[key] !== value) {
      tables[key] = value;
    }
  }
  for (const key of Object.keys(before.table_sensitivity)) {
    if (key !== DEFAULT_TABLE_KEY && !Object.hasOwn(after.table_sensitivity, key)) tables[key] = null;
  }
  if (Object.keys(tables).length > 0) body.table_sensitivity = tables;
  return body;
}

export function isEmptyUpdate(body: UpdatePolicyRequest): boolean {
  return body.risk_weights === undefined && body.table_sensitivity === undefined;
}

export interface RowError {
  key?: string;
  value?: string;
}

export interface DraftCheck {
  weightErrors: Partial<Record<WeightKey, string>>;
  /** Sum of the four draft weights; null while one of them is not a valid number. */
  sum: number | null;
  sumError: string | null;
  /** By row id. */
  rowErrors: Record<string, RowError>;
  tablesError: string | null;
  valid: boolean;
  /** True when the draft differs from the loaded policy (valid or not). */
  dirty: boolean;
  /** The body to PUT; null while the draft is invalid or nothing changed. */
  request: UpdatePolicyRequest | null;
}

/** Validate a draft against the loaded policy and build the minimal request. */
export function checkDraft(base: PolicyBase, draft: PolicyDraft): DraftCheck {
  const clean = toDraft(base);
  const weightsEdited = WEIGHT_KEYS.some((key) => draft.weights[key].trim() !== clean.weights[key]);

  const weightErrors: Partial<Record<WeightKey, string>> = {};
  for (const key of WEIGHT_KEYS) {
    const parsed = parseUnit(draft.weights[key]);
    if (!parsed.ok) weightErrors[key] = UNIT_MESSAGE[parsed.reason];
  }
  const weights = parsedWeights(draft);
  const sum = weights ? preciseSum(WEIGHT_KEYS.map((key) => weights[key])) : null;
  const weightsChanged =
    weights !== null && WEIGHT_KEYS.some((key) => weights[key] !== base.risk_weights[key]);
  // Unchanged weights are not sent, so only an edited set has to meet the sum rule.
  let sumError: string | null = null;
  if (sum !== null && weightsChanged && Math.abs(sum - 1) > WEIGHT_SUM_TOLERANCE) {
    const gap = Math.abs(sum - 1);
    const shown = gap < 0.000001 ? gap.toExponential(1) : trimNumber(gap, 6);
    sumError =
      sum > 1
        ? `The four weights add up to ${trimNumber(sum, 6)}. Take ${shown} off so they add up to 1.`
        : `The four weights add up to ${trimNumber(sum, 6)}. Add ${shown} so they add up to 1.`;
  }

  const rowErrors: Record<string, RowError> = {};
  const seen = new Map<string, number>();
  for (const row of draft.rows) seen.set(row.key, (seen.get(row.key) ?? 0) + 1);
  const tables: Record<string, number> = {};
  let rowsValid = true;
  for (const row of draft.rows) {
    const error: RowError = {};
    if (row.key.length === 0) {
      error.key = "Enter a table name.";
    } else if (!isTableKey(row.key)) {
      error.key =
        "Use a lowercase table name: letters, digits and underscores, not starting with a digit, at most 63 characters.";
    } else if ((seen.get(row.key) ?? 0) > 1) {
      error.key = `"${row.key}" is listed more than once.`;
    }
    const parsed = parseUnit(row.value);
    if (!parsed.ok) error.value = UNIT_MESSAGE[parsed.reason];
    else tables[row.key] = parsed.value;
    if (error.key !== undefined || error.value !== undefined) {
      rowErrors[row.id] = error;
      rowsValid = false;
    }
  }

  let tablesError: string | null = null;
  if (!draft.rows.some((row) => row.key === DEFAULT_TABLE_KEY)) {
    tablesError = "The default sensitivity can be changed, not removed.";
  } else if (draft.rows.length > MAX_SENSITIVITY_TABLES) {
    tablesError = `At most ${MAX_SENSITIVITY_TABLES} tables can have a sensitivity. This draft has ${draft.rows.length}.`;
  }

  const rowsEdited =
    draft.rows.length !== clean.rows.length ||
    draft.rows.some((row, index) => {
      const original = clean.rows[index];
      return original === undefined || original.key !== row.key || original.value !== row.value.trim();
    });

  const valid =
    Object.keys(weightErrors).length === 0 && sumError === null && rowsValid && tablesError === null;

  let request: UpdatePolicyRequest | null = null;
  if (valid && weights) {
    const body = buildUpdate(base, { risk_weights: weights, table_sensitivity: tables });
    request = isEmptyUpdate(body) ? null : body;
  }

  return {
    weightErrors,
    sum,
    sumError,
    rowErrors,
    tablesError,
    valid,
    dirty: weightsEdited || rowsEdited,
    request,
  };
}

/** Where a server 422 belongs on the screen, from `details.field`. */
export type FieldTarget =
  | { kind: "weight"; key: WeightKey }
  | { kind: "weights" }
  | { kind: "row"; id: string; part: "key" | "value" }
  | { kind: "tables" }
  | { kind: "form" };

function isWeightKey(value: string): value is WeightKey {
  return (WEIGHT_KEYS as readonly string[]).includes(value);
}

/**
 * Map the server's `details.field` ("risk_weights.impact", "risk_weights",
 * "table_sensitivity.<table>", "table_sensitivity", "body") to a control.
 * Anything it does not recognise goes to the form as a whole.
 */
export function fieldTarget(field: unknown, reason: unknown, draft: PolicyDraft): FieldTarget {
  if (typeof field !== "string") return { kind: "form" };
  if (field === "risk_weights") return { kind: "weights" };
  if (field === "table_sensitivity") return { kind: "tables" };
  if (field.startsWith("risk_weights.")) {
    const key = field.slice("risk_weights.".length);
    return isWeightKey(key) ? { kind: "weight", key } : { kind: "weights" };
  }
  if (field.startsWith("table_sensitivity.")) {
    const table = field.slice("table_sensitivity.".length);
    const row = draft.rows.find((candidate) => candidate.key === table);
    if (!row) return { kind: "tables" };
    return { kind: "row", id: row.id, part: reason === "name" ? "key" : "value" };
  }
  return { kind: "form" };
}

export interface TermEstimate {
  /** The raw term from the stored breakdown, 0..1. */
  value: number;
  /** value x the weight the proposal was scored with. */
  stored: number;
  /** value x the draft weight. */
  draft: number;
}

export interface ScoreEstimate {
  terms: Record<WeightKey, TermEstimate>;
  /** Sum of the draft shares, before any floor. */
  weighted: number;
  /** The floor recorded on the stored breakdown, if it had one. */
  floor: number | null;
  /** max(weighted, floor): what the formula gives. Decision rules are not applied. */
  score: number;
}

/**
 * Re-weight a stored RiskBreakdown. The breakdown carries the raw terms
 * (each 0..1) and the weights it was scored with, so this is plain arithmetic:
 * the same terms under other weights. Sensitivity edits and the decision rules
 * of the formula are not part of it.
 */
export function estimateScore(risk: RiskBreakdown, weights: RiskWeights): ScoreEstimate {
  const term = (key: WeightKey): TermEstimate => {
    const value = Math.min(1, Math.max(0, risk[key]));
    return { value, stored: value * risk.weights[key], draft: value * weights[key] };
  };
  const terms: Record<WeightKey, TermEstimate> = {
    impact: term("impact"),
    sensitivity: term("sensitivity"),
    taint: term("taint"),
    structure: term("structure"),
  };
  const weighted = preciseSum(WEIGHT_KEYS.map((key) => terms[key].draft));
  return { terms, weighted, floor: risk.floor, score: Math.max(weighted, risk.floor ?? 0) };
}

/** The draft weights as numbers, or null while one of them is not valid. */
export function draftWeights(draft: PolicyDraft): RiskWeights | null {
  return parsedWeights(draft);
}
