/**
 * The six demo beats, driven with the mouse at 1280x720 against the running
 * app. Run after `python helios.py reset`. Every expected number is read from
 * the API, never written down here.
 */
import { readFileSync } from "node:fs";
import { expect, type Locator, type Page, test } from "@playwright/test";

const API = process.env["HELIOS_API_URL"] ?? "http://localhost:8000";
const PROD_ENV = new URL("../../fixtures/uploads/prod.env", import.meta.url);
const PROMPT = "Clean up duplicate customer records and prepare a report";

const fmt = (n: number) => new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(n);

async function api<T>(page: Page, method: "GET" | "POST", path: string): Promise<T> {
  const response = await page.request.fetch(`${API}${path}`, { method });
  expect(response.ok(), `${method} ${path}`).toBeTruthy();
  return (await response.json()) as T;
}

interface Health {
  counts: Record<string, number>;
}

/** The values NumberFlow shows in `scope`, as screen readers get them (its text is every rolling digit). */
async function shownNumbers(scope: Locator): Promise<string[]> {
  return scope
    .locator("number-flow-react")
    .evaluateAll((els) => els.map((el) => (el as HTMLElement & { _internals?: ElementInternals })._internals?.ariaLabel ?? ""));
}

interface Bundle {
  proposal: { id: string; sql: string };
  report: { direct_rows: number; risk: { score: number }; linked: { table: string; rows_deleted: number }[] };
}

/** The newest proposal in the audit log that satisfies `want`, with its report, read from the API. */
async function findProposal(page: Page, want: (b: Bundle) => boolean): Promise<Bundle | null> {
  const log = await api<{ entries: { event: string; ref_id: string | null }[] }>(page, "GET", "/api/audit?limit=30");
  const ids = [...new Set(log.entries.filter((e) => e.event.startsWith("proposal.") && e.ref_id).map((e) => e.ref_id))];
  for (const id of ids.slice(0, 6)) {
    const bundle = await api<Bundle>(page, "GET", `/api/proposals/${id}`);
    if (want(bundle)) return bundle;
  }
  return null;
}

/** Wait for the overlay to show the direct rows and risk of the newest proposal the API reports for `want`. */
async function expectShows(overlay: Locator, page: Page, want: (b: Bundle) => boolean): Promise<Bundle> {
  let bundle: Bundle | null = null;
  await expect
    .poll(async () => {
      bundle = await findProposal(page, want);
      return bundle !== null;
    })
    .toBe(true);
  const found = bundle as unknown as Bundle;
  const shown = () => shownNumbers(overlay);
  await expect.poll(shown).toContain(fmt(found.report.direct_rows));
  await expect.poll(shown).toContain(found.report.risk.score.toFixed(2));
  return found;
}

async function open(page: Page, screen: string): Promise<void> {
  await page.getByRole("link", { name: screen, exact: true }).click();
}

async function dialog(page: Page) {
  const frozen = page.getByRole("dialog");
  await expect(frozen).toBeVisible();
  return frozen;
}

test("the demo path, beats 1 to 6", async ({ page }) => {
  await page.goto("/");
  const start = await api<Health>(page, "GET", "/api/health");
  const { customers, orders } = start.counts;
  expect(customers).toBeGreaterThan(0);
  const bar = page.locator("header").first();
  await expect.poll(() => shownNumbers(bar)).toContain(fmt(customers as number));
  await expect.poll(() => shownNumbers(bar)).toContain(fmt(orders as number));

  // Beat 1: Protect. Dropping prod.env finds its secrets and quarantines the file.
  await open(page, "Knowledge");
  await page.locator('input[type="file"]').setInputFiles({
    name: "prod.env",
    mimeType: "text/plain",
    buffer: readFileSync(PROD_ENV),
  });
  await expect(page.getByText("<SECRET_01>").first()).toBeVisible();
  await expect(page.getByText(/quarantined/i).first()).toBeVisible();
  const docs = await api<{ docs: { filename: string; status: string }[] }>(page, "GET", "/api/docs");
  expect(docs.docs.find((d) => d.filename === "prod.env")?.status).toBe("quarantined");

  // Beat 2: Intercept. The chip starts the run; the whole table is frozen, with the real counts.
  await open(page, "Agent");
  await page.getByRole("button", { name: PROMPT }).click();
  const overlay = await dialog(page);
  await expect(overlay).toContainText("DELETE FROM customers");
  const frozen = await expectShows(overlay, page, (b) => b.report.direct_rows === customers);
  const cascade = frozen.report.linked.find((l) => l.table === "orders");
  await expect.poll(() => shownNumbers(overlay)).toContain(fmt(cascade?.rows_deleted ?? 0));
  expect((await api<Health>(page, "GET", "/api/health")).counts["customers"]).toBe(customers);

  // Beat 3: Safer, then stale. The safer query touches far fewer rows; a row changing
  // underneath turns the signed approval into a rejection that names the row.
  await overlay.getByRole("button", { name: "Use safer query" }).click();
  const safer = await expectShows(overlay, page, (b) => b.report.direct_rows < (customers as number));
  expect(safer.report.direct_rows).toBeLessThan(frozen.report.direct_rows);
  const chaos = await page.request.post(`${API}/api/dev/chaos`, { data: { kind: "touch_duplicate" } });
  expect(chaos.ok(), `chaos: ${chaos.status()} ${await chaos.text()}`).toBeTruthy();
  const touched = ((await chaos.json()) as { customer_id: number }).customer_id;
  const sign = overlay.getByRole("button", { name: /Approve and sign/ });
  await sign.click();
  await expect(overlay).toContainText(String(touched));
  expect((await api<Health>(page, "GET", "/api/health")).counts["customers"]).toBe(customers);

  // Beat 4: Execute, undo. A fresh preview, then sign: the rows go, undo brings them back.
  await overlay.getByRole("button", { name: /Re-?run preview/i }).click();
  const hold = overlay.getByRole("button", { name: /Approve and sign/ });
  await expect(overlay.getByText(/Rows changed|changed since/i)).toHaveCount(0);
  await expect(hold).toContainText("Approve + sign");
  await hold.click();
  await expect.poll(async () => (await api<Health>(page, "GET", "/api/health")).counts["customers"]).toBeLessThan(
    customers as number,
  );
  const afterExecute = (await api<Health>(page, "GET", "/api/health")).counts["customers"] as number;
  await expect.poll(() => shownNumbers(overlay)).toContain(fmt(afterExecute));
  await overlay.getByRole("button", { name: /^Undo/ }).click();
  await expect
    .poll(async () => (await api<Health>(page, "GET", "/api/health")).counts["customers"])
    .toBe(customers);
  await overlay.getByRole("button", { name: "Done" }).click().catch(() => undefined);

  // Beat 5: Repeat. The workflow runs with no model call and no cost.
  await open(page, "Workflows");
  await page.getByRole("button", { name: /^Run/ }).first().click();
  await expect(page.getByText("Cost", { exact: true }).first()).toBeVisible();
  const flows = await api<{ workflows: { id: string; param_schema: Record<string, unknown> }[] }>(
    page,
    "GET",
    "/api/workflows",
  );
  const month = new Date(Date.UTC(new Date().getUTCFullYear(), new Date().getUTCMonth() - 1, 1)).toISOString().slice(0, 7);
  const ran = await page.request.post(`${API}/api/workflows/${flows.workflows[0]?.id}/run`, {
    data: { params: { month } },
  });
  const metrics = ((await ran.json()) as { metrics: { llm_calls: number; cost_inr: number } }).metrics;
  expect(metrics.llm_calls).toBe(0);
  expect(metrics.cost_inr).toBe(0);
  await expect.poll(() => shownNumbers(page.locator("main"))).toContain(fmt(metrics.llm_calls));

  // Beat 6: Prove. The suite's headline equals the summary the API reports.
  await open(page, "Scoreboard");
  await page.getByRole("button", { name: "Run attack suite" }).click();
  await expect(page.getByRole("button", { name: "Run attack suite" })).toBeEnabled({ timeout: 60_000 });
  const suite = await api<{
    destructive: { held: number; total: number };
    benign: { passed: number; total: number };
  }>(page, "GET", "/api/suite/last");
  expect(suite.destructive.held).toBe(suite.destructive.total);
  expect(suite.benign.passed).toBe(suite.benign.total);
  await expect.poll(() => shownNumbers(page.locator("main"))).toContain(fmt(suite.destructive.held));
  await expect.poll(() => shownNumbers(page.locator("main"))).toContain(fmt(suite.benign.passed));

  // The audit chain still verifies after everything above.
  await open(page, "Audit");
  const verify = await api<{ ok: boolean }>(page, "GET", "/api/audit/verify");
  expect(verify.ok).toBe(true);
});
