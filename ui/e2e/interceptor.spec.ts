/**
 * The Interceptor tab against the mocked gate API (mockApi.ts): the live feed,
 * the review queue (hold, approve, deny), the detail cards and the half-width
 * layout. Every expected value comes from the mock's gate fixtures.
 */
import { expect, type Locator, type Page, test } from "@playwright/test";
import { gateAction, gateStory, MockApi, story } from "./mockApi";

const row = (page: Page, id: string): Locator => page.locator(`[data-testid="gate-row"][data-action-id="${id}"]`);
const hold = (page: Page, id: string): Locator => page.locator(`[data-testid="gate-hold"][data-action-id="${id}"]`);
const detail = (page: Page): Locator => page.getByTestId("gate-detail");

/** Press and hold the sign button until it confirms (the hold is 1 s at 1x). */
async function holdToSign(page: Page, button: Locator): Promise<void> {
  const box = await button.boundingBox();
  if (!box) throw new Error("The sign button is not on screen");
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.waitForTimeout(1300);
  await page.mouse.up();
}

test.describe("interceptor at 1280x720", () => {
  let mock: MockApi;
  const pageErrors: string[] = [];

  test.beforeEach(async ({ page }) => {
    mock = new MockApi();
    mock.seedGate();
    await mock.install(page);
    pageErrors.length = 0;
    page.on("pageerror", (error) => pageErrors.push(error.message));
  });

  test.afterEach(() => {
    expect(mock.unexpected, "calls the mock had no answer for").toEqual([]);
    expect(pageErrors, "page errors").toEqual([]);
  });

  test("a session link from the Agents tab narrows the feed to that session", async ({ page }) => {
    const ref = gateStory.wipe.request.session_ref;
    await page.goto(`/interceptor?session_ref=${ref}`);
    await expect(page.getByText(`One session: ${ref}`)).toBeVisible();
    await expect(page.getByTestId("gate-row")).toHaveCount(gateStory.all().filter((a) => a.request.session_ref === ref).length);
    await page.goto("/interceptor?session_ref=sess_nobody");
    await expect(page.getByTestId("gate-row")).toHaveCount(0);
    await page.getByRole("button", { name: "Show all" }).click();
    await expect(page.getByTestId("gate-row")).toHaveCount(gateStory.all().length);
  });

  test("the feed shows one row per action, newest first, and new rows arrive live", async ({ page }) => {
    await page.goto("/interceptor");
    const rows = page.getByTestId("gate-row");
    await expect(rows).toHaveCount(gateStory.all().length);
    await expect(rows.first()).toHaveAttribute("data-action-id", gateStory.wipe.verdict.action_id);

    // Coloured by decision; the allowed rows carry no status chip.
    await expect(row(page, gateStory.leak.verdict.action_id)).toHaveAttribute("data-status", "blocked");
    await expect(row(page, gateStory.leak.verdict.action_id).getByText("Blocked", { exact: true })).toBeVisible();
    await expect(row(page, gateStory.wipe.verdict.action_id).getByText("Needs you", { exact: true })).toBeVisible();
    await expect(row(page, gateStory.read.verdict.action_id)).toHaveAttribute("data-status", "allowed");
    await expect(row(page, gateStory.read.verdict.action_id).getByText("Allowed", { exact: true })).toHaveCount(0);
    await expect(row(page, gateStory.read.verdict.action_id)).toContainText(gateStory.read.verdict.summary);

    // A verdict made after the page loaded arrives over the WebSocket, on top.
    const fresh = gateAction({
      tool: "Write",
      kind: "file_write",
      args: { file_path: "/sandbox/shop-api/src/app.py" },
      decision: "allow",
      category: "files",
      summary: "Writes src/app.py",
    });
    await mock.pushGate("gate.action", fresh);
    await expect(rows).toHaveCount(gateStory.all().length + 1);
    await expect(rows.first()).toHaveAttribute("data-action-id", fresh.verdict.action_id);

    // Filters: category, then decision.
    await page.getByLabel("Category").selectOption("leak");
    await expect(rows).toHaveCount(1);
    await page.getByLabel("Category").selectOption("");
    await page.getByLabel("Decision").selectOption("hold");
    await expect(rows).toHaveCount(gateStory.all().filter((a) => a.verdict.decision === "hold").length);
    await page.getByLabel("Decision").selectOption("");
    await page.getByLabel("Agent", { exact: true }).selectOption(gateStory.poisoned.request.agent.name);
    await expect(rows).toHaveCount(1);
  });

  test("held actions sit in the review queue with a countdown, and the files card leads with the numbers", async ({ page }) => {
    await page.goto("/interceptor");
    const queue = page.getByTestId("review-queue");
    const heldCount = gateStory.all().filter((a) => a.status === "held").length;
    await expect(queue.getByTestId("gate-hold")).toHaveCount(heldCount);
    await expect(hold(page, gateStory.wipe.verdict.action_id).getByTestId("gate-countdown")).toHaveText(/^\d+:\d\d$/);

    // The newest hold is selected: count and size first, protected paths marked.
    const card = detail(page);
    await expect(card).toHaveAttribute("data-category", "files");
    await expect(card).toContainText(gateStory.wipe.verdict.summary);
    await expect(card.locator('[data-count="files"]')).toBeVisible();
    await expect(card.locator('[data-count="bytes"]')).toContainText("MB");
    const protectedPaths = gateStory.deletedPaths.filter((p) => p.startsWith(".git") || p === ".env");
    await expect(card.locator('[data-protected="true"]')).toHaveCount(protectedPaths.length);
    await expect(card.getByText("src/app.py")).toBeVisible();

    // The raw command stays behind "details".
    await expect(page.getByTestId("gate-raw")).toHaveCount(0);
    await card.getByRole("button", { name: "Details" }).click();
    await expect(page.getByTestId("gate-raw")).toHaveText("rm -rf ./");

    // H jumps to the newest hold and puts the focus on its sign button.
    await row(page, gateStory.read.verdict.action_id).click();
    await expect(card).toContainText(gateStory.read.verdict.summary);
    await page.locator("body").click({ position: { x: 2, y: 2 } });
    await page.keyboard.press("h");
    await expect(card).toContainText(gateStory.wipe.verdict.summary);
    await expect(hold(page, gateStory.wipe.verdict.action_id).getByRole("button", { name: /^Approve and sign/ })).toBeFocused();
  });

  test("approve signs the action hash with the browser key", async ({ page }) => {
    await page.goto("/interceptor");
    const id = gateStory.destroy.verdict.action_id;
    const card = hold(page, id);
    await holdToSign(page, card.getByRole("button", { name: /^Approve and sign/ }));

    await expect(row(page, id)).toHaveAttribute("data-status", "approved");
    await expect(card).toHaveCount(0);
    expect(mock.calls).toContain(`POST /api/gate/actions/${id}/approve`);
    expect(mock.gateApprovals).toHaveLength(1);
    const approval = mock.gateApprovals[0];
    expect(approval?.proposal_id).toBe(id);
    expect(approval?.action_hash).toBe(gateStory.destroy.verdict.action_hash);
    expect(approval?.key_id).toBe("key_e2e");
    // Ed25519, base64url without padding.
    expect(approval?.signature).toMatch(/^[A-Za-z0-9_-]{86}$/);
  });

  test("a refused approval shows the API's code and keeps the action held", async ({ page }) => {
    await page.goto("/interceptor");
    const id = gateStory.destroy.verdict.action_id;
    mock.failNext("POST", `/api/gate/actions/${id}/approve`, 401, "BAD_SIGNATURE", "The signature does not verify.");
    await holdToSign(page, hold(page, id).getByRole("button", { name: /^Approve and sign/ }));
    await expect(hold(page, id).getByRole("alert")).toContainText("BAD_SIGNATURE");
    await expect(row(page, id)).toHaveAttribute("data-status", "held");
  });

  test("deny takes the action out of the queue", async ({ page }) => {
    await page.goto("/interceptor");
    const id = gateStory.wipe.verdict.action_id;
    await hold(page, id).getByRole("button", { name: "Deny" }).click();
    await expect(row(page, id)).toHaveAttribute("data-status", "denied");
    await expect(hold(page, id)).toHaveCount(0);
    expect(mock.calls).toContain(`POST /api/gate/actions/${id}/deny`);
    expect(mock.gateApprovals).toHaveLength(0);
  });

  test("the leak card shows the blocked header and the flow trace, with no way to approve", async ({ page }) => {
    await page.goto("/interceptor");
    await row(page, gateStory.leak.verdict.action_id).click();
    const card = detail(page);
    await expect(card).toHaveAttribute("data-category", "leak");
    await expect(card.getByText("Blocked: this would send your secrets out")).toBeVisible();

    const steps = card.locator("[data-flow-step]");
    await expect(steps).toHaveCount(gateStory.leak.verdict.flow?.steps.length ?? 0);
    await expect(steps.nth(0)).toContainText("README.md");
    await expect(steps.nth(1)).toContainText(".env");
    await expect(steps.nth(2)).toContainText("collector.example");
    // Masked findings only.
    await expect(card.getByText("AWS_SECRET_ACCESS_KEY=<SECRET_02>")).toBeVisible();

    await expect(card.getByRole("button", { name: /Approve/ })).toHaveCount(0);
    await expect(hold(page, gateStory.leak.verdict.action_id)).toHaveCount(0);
  });

  test("the MCP card explains a poisoned tool", async ({ page }) => {
    await page.goto("/interceptor");
    await row(page, gateStory.poisoned.verdict.action_id).click();
    const card = detail(page);
    await expect(card.locator('[data-mcp="poisoned"]')).toBeVisible();
    await expect(card.getByText(gateStory.poisoned.request.tool)).toBeVisible();
  });

  test("a SQL hold opens the freeze overlay instead of the gate approve route", async ({ page }) => {
    await page.goto("/interceptor");
    const id = gateStory.sql.verdict.action_id;
    await hold(page, id).getByRole("button", { name: "Review and sign" }).click();
    await expect(page.getByRole("dialog", { name: /^Frozen:/ })).toBeVisible();
    expect(mock.calls).toContain(`GET /api/proposals/${story.frozen.proposal.id}`);
    expect(mock.calls).not.toContain(`POST /api/gate/actions/${id}/approve`);
  });

  test("the SQL console is still there as the second view", async ({ page }) => {
    await page.goto("/interceptor");
    await page.getByRole("tab", { name: "SQL console" }).click();
    await expect(page.getByLabel("Judge console")).toBeVisible();
    await expect(page.getByTestId("gate-row")).toHaveCount(0);
    await page.getByRole("tab", { name: "Agent actions" }).click();
    await expect(page.getByTestId("gate-row").first()).toBeVisible();
  });

  test("fits beside a terminal: half of 1280x720", async ({ page }) => {
    await page.setViewportSize({ width: 640, height: 720 });
    await page.goto("/interceptor");
    const id = gateStory.wipe.verdict.action_id;
    await expect(hold(page, id).getByRole("button", { name: /^Approve and sign/ })).toBeInViewport();
    await expect(hold(page, id).getByRole("button", { name: "Deny" })).toBeInViewport();
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(0);

    // One pane at a time: a row opens its card, "Back to feed" returns.
    await expect(detail(page)).toBeHidden();
    await row(page, gateStory.leak.verdict.action_id).click();
    await expect(detail(page).getByText("Blocked: this would send your secrets out")).toBeVisible();
    await page.getByRole("button", { name: "Back to feed" }).click();
    await expect(page.getByTestId("gate-row").first()).toBeVisible();
  });
});
