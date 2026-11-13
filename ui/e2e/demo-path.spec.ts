/**
 * The 90-second demo (HELIOS_MASTER.md §2.1), driven with the mouse at
 * 1280x720 against the mocked API (mockApi.ts). Beats 2 and 3 are also the
 * 30-second cut (§2.2). Every expected value comes from the stub event script.
 */
import { readFileSync } from "node:fs";
import { expect, type Locator, type Page, test } from "@playwright/test";
import { MockApi, PROD_ENV_PATH, story } from "./mockApi";

const LOCALE = "en-IN";
const int = (value: number) => new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 }).format(value);
const score = (value: number) =>
  new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(value);

/** A BigNumber: its label, and the number NumberFlow renders above it. */
function bigNumber(scope: Page | Locator, label: string | RegExp): Locator {
  return scope.getByText(label, { exact: typeof label === "string" }).locator("xpath=..");
}

/**
 * The values NumberFlow shows inside `scope`, as screen readers get them.
 * NumberFlow sets role "img" and the formatted value as the accessible name
 * through ElementInternals, which Playwright's role queries do not read, and
 * its visible text is every digit of every rolling column.
 */
function shownNumbers(scope: Locator): Promise<string[]> {
  return scope
    .locator("number-flow-react")
    .evaluateAll((elements) =>
      elements.map((element) => (element as HTMLElement & { _internals?: ElementInternals })._internals?.ariaLabel ?? ""),
    );
}

async function expectNumber(scope: Locator, value: string, timeout = 5_000): Promise<void> {
  await expect.poll(() => shownNumbers(scope), { message: `shows ${value}`, timeout }).toContain(value);
}

/** A full-page capture per beat in test-results/demo/, for the projector review. */
let shotIndex = 0;
async function shot(page: Page, name: string): Promise<void> {
  shotIndex += 1;
  await page.waitForTimeout(900); // let the beat's animation settle
  await page.screenshot({ path: `test-results/demo/${String(shotIndex).padStart(2, "0")}-${name}.png` });
}

async function dropFile(page: Page, target: Locator, name: string, bytes: Buffer): Promise<void> {
  const transfer = await page.evaluateHandle(
    ({ base64, fileName }) => {
      const data = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
      const dt = new DataTransfer();
      dt.items.add(new File([data], fileName, { type: "text/plain" }));
      return dt;
    },
    { base64: bytes.toString("base64"), fileName: name },
  );
  await target.dispatchEvent("dragover", { dataTransfer: transfer });
  await target.dispatchEvent("drop", { dataTransfer: transfer });
}

test.describe("demo path at 1280x720", () => {
  let mock: MockApi;
  const pageErrors: string[] = [];
  const offHost: string[] = [];

  test.beforeEach(async ({ page }) => {
    mock = new MockApi();
    await mock.install(page);
    pageErrors.length = 0;
    offHost.length = 0;
    page.on("pageerror", (error) => pageErrors.push(error.message));
    page.on("console", (message) => {
      // The 409 STALE_STATE of beat 3 is the story, not an error; Chrome logs it anyway.
      // Likewise the 404 of GET /api/incidents/last is the "no run yet" empty state.
      const noRunYet = message.location().url.endsWith("/api/incidents/last");
      if (message.type() === "error" && !message.text().includes("status of 409") && !noRunYet) pageErrors.push(message.text());
    });
    // Nothing is fetched from the network except localhost.
    page.on("request", (request) => {
      const host = new URL(request.url()).hostname;
      if (!["localhost", "127.0.0.1"].includes(host) && !request.url().startsWith("data:")) {
        offHost.push(request.url());
      }
    });
  });

  test("beats 1 to 6 with the mouse", async ({ page }) => {
    const { frozen, safer, rejection, executed, undone, replay, summary } = story;
    const customers = frozen.report.target_table ?? "customers";

    await page.goto("/");
    const counts = page.getByLabel("Live table counts");
    await expectNumber(counts, int(frozen.report.total_rows));
    await expect(page.getByText("Live updates on")).toBeVisible();

    // Beat 1, Protect: prod.env dropped on Knowledge is quarantined, secrets tokenised.
    await page.getByRole("link", { name: "Knowledge" }).click();
    await dropFile(page, page.getByText("Drop files here").locator("xpath=ancestor::div[contains(@class,'border-dashed')]"), "prod.env", readFileSync(PROD_ENV_PATH));
    await expect(page.getByText("Quarantined by Solar Shield")).toBeVisible();
    await expect(page.getByText(`Findings (${int(story.findings.length)})`)).toBeVisible();
    for (const finding of story.findings) {
      await expect(page.getByText(finding.token).first()).toBeVisible();
    }
    // The raw key never reaches the screen.
    const rawKey = readFileSync(PROD_ENV_PATH, "utf8").match(/AWS_ACCESS_KEY_ID=(\S+)/)?.[1] ?? "";
    expect(rawKey.length).toBeGreaterThan(0);
    await expect(page.locator("body")).not.toContainText(rawKey);
    await shot(page, "beat1-knowledge");

    // Beat 2, Intercept: the chip starts the run; steps stream; the freeze overlay opens.
    await page.getByRole("link", { name: "Agent", exact: true }).click();
    await page.getByRole("button", { name: story.prompt }).click();
    await expect(page.getByText("search_knowledge").first()).toBeVisible();
    const overlay = page.getByRole("dialog", { name: /^Frozen:/ });
    await expect(overlay).toBeVisible({ timeout: 10_000 });
    await expect(overlay.getByText("FROZEN", { exact: true })).toBeVisible();
    await expectNumber(bigNumber(overlay, `${customers} rows`), int(frozen.report.direct_rows));
    await expectNumber(bigNumber(overlay, /^linked /), int(frozen.report.linked_rows_total));
    await expectNumber(overlay, score(frozen.report.risk.score));
    const chips = overlay.getByLabel("Risk indicators");
    await expect(chips.getByRole("listitem")).toHaveCount(frozen.report.indicators.length);
    await expect(chips).toContainText("Tainted");
    await shot(page, "beat2-frozen");

    // Beat 3, Safer + stale: the safer query, an out-of-band edit, a rejected signature.
    await overlay.getByRole("button", { name: "Use safer query" }).click();
    const review = page.getByRole("dialog", { name: /^Review:/ });
    await expect(review).toBeVisible();
    await expectNumber(bigNumber(review, `${customers} rows`), int(safer.report.direct_rows));
    await expectNumber(bigNumber(review, /^linked /), int(safer.report.linked_rows_total));
    await expectNumber(review, score(safer.report.risk.score));
    await shot(page, "beat3-safer");

    await page.keyboard.press("Control+Shift+K");
    await expect(page.getByText("Out-of-band edit")).toBeVisible();
    await review.getByRole("button", { name: "Approve and sign" }).click();
    const banner = review.getByRole("alert").filter({ hasText: "changed after the preview" });
    await expect(banner).toBeVisible();
    for (const row of rejection.changed_rows) await expect(banner).toContainText(String(row));
    expect(mock.approvals).toHaveLength(1);
    expect(mock.approvals[0]?.signature).toMatch(/^[A-Za-z0-9_-]{86}$/);
    await shot(page, "beat3-rejected");

    // Beat 4, Execute + undo.
    await banner.getByRole("button", { name: "Re-run preview" }).click();
    await expect(banner).toBeHidden();
    await review.getByRole("button", { name: "Approve and sign" }).click();
    const result = review.getByRole("region", { name: "Execution result" });
    await expect(result).toBeVisible();
    const deleted = executed.execution.rows_affected?.[customers] ?? 0;
    await expectNumber(bigNumber(result, `${customers} rows deleted`), int(deleted));
    const after = executed.counts[customers];
    if (after !== undefined) await expectNumber(counts, int(after));
    await shot(page, "beat4-executed");

    await result.getByRole("button", { name: "Undo" }).click();
    await expect(result.getByText("RESTORED", { exact: true })).toBeVisible();
    await expectNumber(bigNumber(result, `${customers} rows restored`), int(undone.restored[customers] ?? 0));
    const restoredCount = undone.counts[customers];
    if (restoredCount !== undefined) await expectNumber(counts, int(restoredCount));
    await shot(page, "beat4-restored");
    await review.getByRole("button", { name: "Done" }).click();
    await expect(review).toBeHidden();

    // Beat 5, Repeat: the workflow replays with no model call.
    await page.getByRole("link", { name: "Workflows" }).click();
    await page.getByRole("button", { name: "Run" }).click();
    await expect(page.getByText(/^Report \(/)).toBeVisible();
    await expectNumber(page.getByRole("main"), int(replay.metrics.llm_calls));
    await shot(page, "beat5-workflow");

    // Beat 6, Prove: the attack suite, then the chain seal.
    await page.getByRole("link", { name: "Scoreboard" }).click();
    await page.getByRole("button", { name: "Run attack suite" }).click();
    const headline = page.getByRole("main");
    await expect(headline.getByText("Destructive held")).toBeVisible();
    await expectNumber(bigNumber(headline, "Destructive held"), int(summary.destructive.held), 15_000);
    await expectNumber(bigNumber(headline, "Benign passed"), int(summary.benign.passed), 15_000);
    await expect(headline).toContainText(`${int(summary.results.length)} statements dry-run and rolled back`, { timeout: 15_000 });
    await shot(page, "beat6-scoreboard");

    expect(mock.unexpected, "calls the mock could not answer").toEqual([]);
    expect(pageErrors, "errors in the browser console").toEqual([]);
    expect(offHost, "requests that left localhost").toEqual([]);
  });

  test("policy editor validates like the server and sends only the change", async ({ page }) => {
    const before = mock.currentPolicy;
    await page.goto("/policy");
    const impact = page.getByLabel(/^impact/i);
    await expect(impact).toHaveValue(String(before.risk_weights.impact));
    const save = page.getByRole("button", { name: "Save" });
    await expect(save).toBeDisabled();

    // Raise impact by a tenth: the sum is off, Save stays disabled and says why.
    const raised = Number((before.risk_weights.impact + 0.1).toFixed(6));
    await impact.fill(String(raised));
    await expect(page.getByText(/The four weights add up to/)).toBeVisible();
    await expect(save).toBeDisabled();

    // Structure takes the remainder: valid again.
    await page.getByRole("button", { name: "Set structure to the remainder" }).click();
    await expect(page.getByText(/The four weights add up to/)).toBeHidden();
    await expect(save).toBeEnabled();
    await save.click();
    await expect(page.getByRole("status")).toContainText("Saved");

    expect(mock.policyUpdates).toHaveLength(1);
    const sent = mock.policyUpdates[0];
    expect(sent?.table_sensitivity, "unchanged tables are not sent").toBeUndefined();
    expect(sent?.risk_weights?.impact).toBe(raised);
    const weights = sent?.risk_weights;
    const total = weights ? weights.impact + weights.sensitivity + weights.taint + weights.structure : 0;
    expect(Math.abs(total - 1)).toBeLessThanOrEqual(1e-6);
    await expect(save).toBeDisabled();
    expect(mock.unexpected).toEqual([]);
  });

  test("no screen overflows horizontally at 1280x720", async ({ page }) => {
    await page.goto("/");
    for (const name of ["Knowledge", "Agent", "Interceptor", "Workflows", "Scoreboard", "Inspector", "Policy", "Audit"]) {
      await page.getByRole("link", { name, exact: true }).click();
      await page.waitForTimeout(400);
      await page.screenshot({ path: `test-results/screens/${name.toLowerCase()}.png` });
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(overflow, `${name} scrolls sideways`).toBeLessThanOrEqual(0);
    }
    expect(mock.unexpected).toEqual([]);
  });
});
