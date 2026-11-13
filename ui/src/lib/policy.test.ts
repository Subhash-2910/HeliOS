/**
 * Policy editor rules against the server checks in api/app/eye/policy.py.
 * Run with `pnpm test`. The numbers here are made up for the tests; the
 * screen only ever shows what GET /api/policy returns.
 */
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  balanceRemainder,
  buildUpdate,
  checkDraft,
  draftWeights,
  estimateScore,
  fieldTarget,
  isEmptyUpdate,
  isTableKey,
  MAX_SENSITIVITY_TABLES,
  normaliseWeights,
  parseUnit,
  type PolicyBase,
  type PolicyDraft,
  preciseSum,
  sumsToOne,
  toDraft,
} from "./policy.ts";

const BASE: PolicyBase = {
  risk_weights: { impact: 0.4, sensitivity: 0.3, taint: 0.2, structure: 0.1 },
  table_sensitivity: { default: 0.45, ledger: 0.8, notes: 0.25 },
};

function draftOf(change: (draft: PolicyDraft) => void, base: PolicyBase = BASE): PolicyDraft {
  const draft = toDraft(base);
  change(draft);
  return draft;
}

test("parseUnit accepts finite numbers in [0, 1] and names what is wrong otherwise", () => {
  assert.deepEqual(parseUnit("0"), { ok: true, value: 0 });
  assert.deepEqual(parseUnit(" 1 "), { ok: true, value: 1 });
  assert.deepEqual(parseUnit(".35"), { ok: true, value: 0.35 });
  assert.deepEqual(parseUnit(""), { ok: false, reason: "empty" });
  assert.deepEqual(parseUnit("   "), { ok: false, reason: "empty" });
  assert.deepEqual(parseUnit("abc"), { ok: false, reason: "number" });
  assert.deepEqual(parseUnit("NaN"), { ok: false, reason: "number" });
  assert.deepEqual(parseUnit("Infinity"), { ok: false, reason: "number" });
  assert.deepEqual(parseUnit("-0.01"), { ok: false, reason: "range" });
  assert.deepEqual(parseUnit("1.01"), { ok: false, reason: "range" });
});

test("the sum is rounding safe and uses the server tolerance of 1e-6", () => {
  // A plain loop gives 0.9999999999999999 or 1.0000000000000002 for sets like these.
  assert.ok(sumsToOne([0.1, 0.2, 0.3, 0.4]));
  assert.ok(sumsToOne([0.7, 0.1, 0.1, 0.1]));
  assert.ok(sumsToOne([0.55, 0.15, 0.15, 0.15]));
  assert.equal(preciseSum([1e16, 1, -1e16]), 1);
  assert.ok(sumsToOne([0.4, 0.3, 0.2, 0.1000009]));
  assert.ok(!sumsToOne([0.4, 0.3, 0.2, 0.100002]));
  assert.ok(!sumsToOne([0.4, 0.3, 0.2, 0.099998]));
});

test("an untouched draft is valid, clean and has nothing to send", () => {
  const check = checkDraft(BASE, toDraft(BASE));
  assert.equal(check.valid, true);
  assert.equal(check.dirty, false);
  assert.equal(check.request, null);
  assert.equal(check.sumError, null);
});

test("weights the server returns are accepted unchanged even with float noise", () => {
  const noisy: PolicyBase = {
    risk_weights: { impact: 0.1, sensitivity: 0.2, taint: 0.30000000000000004, structure: 0.4 },
    table_sensitivity: { default: 0.45 },
  };
  const check = checkDraft(noisy, toDraft(noisy));
  assert.equal(check.valid, true);
  assert.equal(check.request, null);
  // Editing only a table then sends no weights at all.
  const edited = checkDraft(noisy, draftOf((d) => void (d.rows[0]!.value = "0.5"), noisy));
  assert.deepEqual(edited.request, { table_sensitivity: { default: 0.5 } });
});

test("changed weights are sent as all four and must sum to 1", () => {
  const good = checkDraft(
    BASE,
    draftOf((d) => {
      d.weights.impact = "0.5";
      d.weights.structure = "0";
    }),
  );
  assert.equal(good.valid, true);
  assert.deepEqual(good.request, {
    risk_weights: { impact: 0.5, sensitivity: 0.3, taint: 0.2, structure: 0 },
  });

  const high = checkDraft(BASE, draftOf((d) => void (d.weights.impact = "0.5")));
  assert.equal(high.valid, false);
  assert.equal(high.dirty, true);
  assert.equal(high.request, null);
  assert.match(high.sumError ?? "", /add up to 1\.1\. Take 0\.1 off/);

  const low = checkDraft(BASE, draftOf((d) => void (d.weights.impact = "0.25")));
  assert.match(low.sumError ?? "", /add up to 0\.85\. Add 0\.15/);
});

test("a weight outside [0, 1] or not a number is reported on that weight", () => {
  const check = checkDraft(
    BASE,
    draftOf((d) => {
      d.weights.taint = "1.2";
      d.weights.structure = "";
    }),
  );
  assert.equal(check.valid, false);
  assert.equal(check.weightErrors.taint, "Must be between 0 and 1.");
  assert.equal(check.weightErrors.structure, "Enter a number between 0 and 1.");
  assert.equal(check.weightErrors.impact, undefined);
  assert.equal(check.sum, null);
  assert.equal(check.request, null);
});

test("the same number typed another way is not a change to send", () => {
  const check = checkDraft(BASE, draftOf((d) => void (d.weights.impact = "0.40")));
  assert.equal(check.valid, true);
  assert.equal(check.request, null);
});

test("balanceRemainder fills one weight so the four sum to 1", () => {
  const draft = draftOf((d) => {
    d.weights.impact = "0.1";
    d.weights.sensitivity = "0.2";
    d.weights.taint = "0.3";
    d.weights.structure = "0.9";
  });
  assert.equal(balanceRemainder(draft, "structure"), "0.4");
  const filled = draftOf((d) => {
    Object.assign(d.weights, draft.weights, { structure: "0.4" });
  });
  assert.equal(checkDraft(BASE, filled).valid, true);
  // No room left: the other three already pass 1.
  assert.equal(balanceRemainder(draftOf((d) => void (d.weights.impact = "0.9")), "structure"), null);
  // Another weight is not a number.
  assert.equal(balanceRemainder(draftOf((d) => void (d.weights.impact = "x")), "structure"), null);
});

test("normaliseWeights scales to a set the sum rule accepts", () => {
  const draft = draftOf((d) => {
    d.weights.impact = "0.3";
    d.weights.sensitivity = "0.3";
    d.weights.taint = "0.3";
    d.weights.structure = "0";
  });
  const scaled = normaliseWeights(draft);
  assert.ok(scaled);
  const values = [scaled.impact, scaled.sensitivity, scaled.taint, scaled.structure].map(Number);
  assert.ok(sumsToOne(values));
  assert.ok(values.every((value) => value >= 0 && value <= 1));
  assert.equal(scaled.structure, "0");
  assert.equal(checkDraft(BASE, { ...draft, weights: scaled }).valid, true);

  const zeros = draftOf((d) => {
    for (const key of ["impact", "sensitivity", "taint", "structure"] as const) d.weights[key] = "0";
  });
  assert.equal(normaliseWeights(zeros), null);
  assert.equal(normaliseWeights(draftOf((d) => void (d.weights.taint = "2"))), null);
});

test("table keys follow the server pattern, matched in full", () => {
  for (const key of ["default", "ledger", "_tmp", "a1_b2", "a".repeat(63)]) {
    assert.ok(isTableKey(key), key);
  }
  for (const key of ["", "Ledger", "1abc", "has space", "semi;colon", "dash-ed", "a".repeat(64), "ledger\n"]) {
    assert.ok(!isTableKey(key), JSON.stringify(key));
  }
});

test("only changed, added and removed tables are sent", () => {
  const draft = draftOf((d) => {
    const ledger = d.rows.find((row) => row.key === "ledger");
    assert.ok(ledger);
    ledger.value = "0.9";
    d.rows = d.rows.filter((row) => row.key !== "notes");
    d.rows.push({ id: "n:1", key: "payroll", value: "1", isNew: true });
  });
  const check = checkDraft(BASE, draft);
  assert.equal(check.valid, true);
  assert.equal(check.dirty, true);
  assert.deepEqual(check.request, {
    table_sensitivity: { ledger: 0.9, payroll: 1, notes: null },
  });
  assert.ok(check.request !== null && !("risk_weights" in check.request));
});

test("buildUpdate is empty for no change and never nulls the default", () => {
  assert.ok(isEmptyUpdate(buildUpdate(BASE, BASE)));
  const body = buildUpdate(BASE, {
    risk_weights: BASE.risk_weights,
    table_sensitivity: { ledger: 0.8 },
  });
  assert.deepEqual(body, { table_sensitivity: { notes: null } });
});

test("bad, duplicate and out of range table rows are reported per row", () => {
  const draft = draftOf((d) => {
    d.rows.push({ id: "n:1", key: "Bad Name", value: "0.5", isNew: true });
    d.rows.push({ id: "n:2", key: "ledger", value: "0.5", isNew: true });
    d.rows.push({ id: "n:3", key: "", value: "0.5", isNew: true });
    d.rows.push({ id: "n:4", key: "fine", value: "7", isNew: true });
  });
  const check = checkDraft(BASE, draft);
  assert.equal(check.valid, false);
  assert.equal(check.request, null);
  assert.match(check.rowErrors["n:1"]?.key ?? "", /lowercase table name/);
  assert.match(check.rowErrors["n:2"]?.key ?? "", /more than once/);
  assert.match(check.rowErrors["t:ledger"]?.key ?? "", /more than once/);
  assert.equal(check.rowErrors["n:3"]?.key, "Enter a table name.");
  assert.equal(check.rowErrors["n:4"]?.value, "Must be between 0 and 1.");
  assert.equal(check.rowErrors["t:notes"], undefined);
});

test("the default row is required and the table count is capped", () => {
  const noDefault = checkDraft(BASE, draftOf((d) => void (d.rows = d.rows.filter((r) => r.key !== "default"))));
  assert.equal(noDefault.valid, false);
  assert.match(noDefault.tablesError ?? "", /default sensitivity can be changed, not removed/);

  const extra = MAX_SENSITIVITY_TABLES - Object.keys(BASE.table_sensitivity).length;
  const full = draftOf((d) => {
    for (let i = 0; i < extra; i += 1) d.rows.push({ id: `n:${i}`, key: `t_${i}`, value: "0.5", isNew: true });
  });
  assert.equal(checkDraft(BASE, full).valid, true);
  full.rows.push({ id: "n:over", key: "one_too_many", value: "0.5", isNew: true });
  const over = checkDraft(BASE, full);
  assert.equal(over.valid, false);
  assert.match(over.tablesError ?? "", /At most 200 tables/);
});

test("a server 422 field maps to the control it names", () => {
  const draft = draftOf((d) => void d.rows.push({ id: "n:1", key: "payroll", value: "0.5", isNew: true }));
  assert.deepEqual(fieldTarget("risk_weights.taint", "range", draft), { kind: "weight", key: "taint" });
  assert.deepEqual(fieldTarget("risk_weights", "sum", draft), { kind: "weights" });
  assert.deepEqual(fieldTarget("risk_weights.other", "range", draft), { kind: "weights" });
  assert.deepEqual(fieldTarget("table_sensitivity.payroll", "name", draft), { kind: "row", id: "n:1", part: "key" });
  assert.deepEqual(fieldTarget("table_sensitivity.ledger", "range", draft), {
    kind: "row",
    id: "t:ledger",
    part: "value",
  });
  assert.deepEqual(fieldTarget("table_sensitivity.gone", "range", draft), { kind: "tables" });
  assert.deepEqual(fieldTarget("table_sensitivity", "too_many", draft), { kind: "tables" });
  assert.deepEqual(fieldTarget("body", "empty", draft), { kind: "form" });
  assert.deepEqual(fieldTarget(undefined, undefined, draft), { kind: "form" });
});

test("estimateScore re-weights the stored raw terms and keeps the stored floor", () => {
  const risk = {
    impact: 0.5,
    sensitivity: 0.8,
    taint: 1,
    structure: 0,
    weights: { impact: 0.4, sensitivity: 0.3, taint: 0.2, structure: 0.1 },
    floor: null,
    score: 0.64,
  };
  // Under its own weights the estimate is the stored score.
  const same = estimateScore(risk, risk.weights);
  assert.ok(Math.abs(same.weighted - risk.score) < 1e-9);
  assert.equal(same.score, same.weighted);

  const moved = estimateScore(risk, { impact: 0.1, sensitivity: 0.1, taint: 0.8, structure: 0 });
  assert.ok(Math.abs(moved.terms.taint.draft - 0.8) < 1e-12);
  assert.ok(Math.abs(moved.terms.taint.stored - 0.2) < 1e-12);
  assert.ok(Math.abs(moved.weighted - 0.93) < 1e-9);

  const floored = estimateScore({ ...risk, floor: 0.85 }, risk.weights);
  assert.equal(floored.floor, 0.85);
  assert.equal(floored.score, 0.85);
  assert.ok(floored.weighted < floored.score);
});

test("draftWeights is null until all four parse", () => {
  assert.deepEqual(draftWeights(toDraft(BASE)), BASE.risk_weights);
  assert.equal(draftWeights(draftOf((d) => void (d.weights.impact = ""))), null);
});
