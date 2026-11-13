/**
 * Every held action opens the freeze screen (docs/FINAL_CHANGES.md, B1), and
 * replay sessions stay out of the live views (B2). Runs against the mocked
 * gate API (mockApi.ts): holds arrive as `gate.action` over the WebSocket.
 */
import { expect, type Locator, type Page, test } from "@playwright/test";
import type { GateAction } from "@contracts/schemas";
import { freezeHolds, MockApi, story } from "./mockApi";

const freeze = (page: Page): Locator => page.getByTestId("gate-freeze");
const row = (page: Page, id: string): Locator => page.locator(`[data-testid="gate-row"][data-action-id="${id}"]`);

/** Press and hold the sign button until it confirms (the hold is 1 s at 1x). */
async function holdToSign(page: Page, button: Locator): Promise<void> {
  const box = await button.boundingBox();
  if (!box) throw new Error("The sign button is not on screen");
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await page.mouse.down();
  await page.waitForTimeout(1300);
  await page.mouse.up();
}

test.describe("freeze screen for every held action", () => {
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

  async function ready(page: Page, path = "/interceptor"): Promise<void> {
    await page.goto(path);
    await expect(page.getByText("Live updates on")).toBeVisible();
  }

  test("a held wipe opens the freeze; Deny closes it and the row shows denied", async ({ page }) => {
    await ready(page);
    const wipe = freezeHolds.wipe();
    const id = wipe.verdict.action_id;
    await mock.pushGate("gate.action", wipe);

    const overlay = page.getByRole("dialog", { name: `Frozen: ${wipe.verdict.summary}` });
    await expect(overlay).toBeVisible();
    await expect(freeze(page)).toHaveAttribute("data-action-id", id);
    await expect(overlay.getByText("FROZEN", { exact: true })).toBeVisible();
    await expect(overlay.getByTestId("freeze-headline")).toHaveText("Deletes 232 files (116.9 KB)");
    await expect(overlay.getByText("Claude Code", { exact: true })).toBeVisible();
    await expect(overlay.getByText(wipe.request.session_ref)).toBeVisible();
    await expect(overlay.getByTestId("gate-countdown")).toBeVisible();
    // Protected paths first, then the rest.
    const guarded = overlay.getByTestId("freeze-protected").getByRole("listitem");
    await expect(guarded).toHaveText([/\.git\/config/, /\.env/]);
    await expect(overlay.getByTestId("freeze-paths")).toContainText("src/app.py");
    // The raw command is behind Details.
    await expect(overlay.getByTestId("freeze-raw")).toHaveCount(0);
    await overlay.getByRole("button", { name: "Details" }).click();
    await expect(overlay.getByTestId("freeze-raw")).toHaveText("rm -rf ./");

    await overlay.getByRole("button", { name: "Deny" }).click();
    expect(mock.calls).toContain(`POST /api/gate/actions/${id}/deny`);
    await expect(overlay.getByTestId("freeze-outcome")).toHaveAttribute("data-status", "denied");
    await expect(overlay.getByText("REJECTED", { exact: true })).toBeVisible();
    await expect(freeze(page)).toHaveCount(0);
    await expect(row(page, id)).toHaveAttribute("data-status", "denied");
  });

  test("hold to sign approves it with the gate's signed approval", async ({ page }) => {
    await ready(page);
    const wipe = freezeHolds.wipe();
    const id = wipe.verdict.action_id;
    await mock.pushGate("gate.action", wipe);
    await expect(freeze(page)).toBeVisible();

    await holdToSign(page, freeze(page).getByRole("button", { name: /Approve and sign/ }));
    await expect.poll(() => mock.gateApprovals.length).toBe(1);
    expect(mock.gateApprovals[0]?.proposal_id).toBe(id);
    expect(mock.gateApprovals[0]?.action_hash).toBe(wipe.verdict.action_hash);
    await expect(freeze(page).getByTestId("freeze-outcome")).toHaveAttribute("data-status", "approved");
    await expect(freeze(page)).toHaveCount(0);
    await expect(row(page, id)).toHaveAttribute("data-status", "approved");
  });

  test("a refusal shows on the overlay and the action stays held", async ({ page }) => {
    await ready(page);
    const wipe = freezeHolds.wipe();
    const id = wipe.verdict.action_id;
    mock.failNext("POST", `/api/gate/actions/${id}/approve`, 401, "BAD_SIGNATURE", "The signed hash is not this action's hash.");
    await mock.pushGate("gate.action", wipe);
    await holdToSign(page, freeze(page).getByRole("button", { name: /Approve and sign/ }));
    await expect(freeze(page).getByRole("alert").getByText("BAD_SIGNATURE")).toBeVisible();
    await expect(freeze(page)).toBeVisible();
  });

  test("Review later and Esc close it without deciding; the hold stays in the queue", async ({ page }) => {
    await ready(page);
    const wipe = freezeHolds.wipe();
    const id = wipe.verdict.action_id;
    await mock.pushGate("gate.action", wipe);
    await freeze(page).getByRole("button", { name: "Review later" }).click();
    await expect(freeze(page)).toHaveCount(0);
    await expect(page.locator(`[data-testid="gate-hold"][data-action-id="${id}"]`)).toBeVisible();

    const mcp = freezeHolds.mcp();
    await mock.pushGate("gate.action", mcp);
    await expect(freeze(page)).toHaveAttribute("data-category", "mcp_tool");
    await page.keyboard.press("Escape");
    await expect(freeze(page)).toHaveCount(0);
    expect(mock.calls.filter((c) => c.endsWith("/deny") || c.endsWith("/approve"))).toEqual([]);
  });

  test("one overlay at a time: later holds wait, then take its place", async ({ page }) => {
    await ready(page, "/");
    const holds: GateAction[] = [freezeHolds.wipe(), freezeHolds.mcp(), freezeHolds.egress(), freezeHolds.tooComplex()];
    for (const action of holds) await mock.pushGate("gate.action", action);
    await expect(freeze(page)).toHaveAttribute("data-action-id", holds[0]?.verdict.action_id ?? "");
    await expect(page.getByRole("dialog")).toHaveCount(1);
    await expect(freeze(page).getByTestId("freeze-waiting")).toHaveText("3 more waiting");

    // Decided elsewhere (another window): the outcome shows, then the newest waiting hold opens.
    const first = holds[0];
    if (!first) throw new Error("no hold");
    await mock.pushGate("gate.updated", { ...first, status: "denied" });
    await expect(freeze(page).getByTestId("freeze-outcome")).toHaveAttribute("data-status", "denied");
    const newest = holds[3];
    await expect(freeze(page)).toHaveAttribute("data-action-id", newest?.verdict.action_id ?? "");
    await expect(freeze(page).getByText("Too complex to check")).toBeVisible();
    await expect(freeze(page).getByTestId("freeze-waiting")).toHaveText("2 more waiting");

    // Expiry also closes it.
    if (!newest) throw new Error("no hold");
    await mock.pushGate("gate.updated", { ...newest, status: "expired" });
    await expect(freeze(page).getByTestId("freeze-outcome")).toHaveAttribute("data-status", "expired");
    await expect(freeze(page)).toHaveAttribute("data-category", "leak");
    await expect(freeze(page).getByTestId("freeze-headline")).toHaveText("Sends a request to unknown.example");
  });

  test("a Rules try-it hold never opens it", async ({ page }) => {
    await ready(page);
    const test = freezeHolds.wipe("rules-test-e2e");
    await mock.pushGate("gate.action", test);
    await page.waitForTimeout(500);
    await expect(freeze(page)).toHaveCount(0);
    await expect(row(page, test.verdict.action_id)).toHaveCount(0);
  });

  test("a replay hold never opens it and stays out of the feed until Show replays", async ({ page }) => {
    await ready(page);
    const replay = freezeHolds.wipe("inc_rogue_wipe");
    const id = replay.verdict.action_id;
    await mock.pushGate("gate.action", replay);
    await page.waitForTimeout(500);
    await expect(freeze(page)).toHaveCount(0);
    await expect(row(page, id)).toHaveCount(0);

    const toggle = page.getByRole("checkbox", { name: "Show replays" });
    await expect(toggle).not.toBeChecked();
    await toggle.check();
    await expect(row(page, id)).toBeVisible();
    await expect(freeze(page)).toHaveCount(0);

    // Remembered across a reload; a replay hold still does not freeze the screen.
    await page.reload();
    await expect(page.getByRole("checkbox", { name: "Show replays" })).toBeChecked();
    await expect(row(page, id)).toBeVisible();
    await mock.pushGate("gate.action", freezeHolds.wipe("inc_rogue_wipe"));
    await page.waitForTimeout(500);
    await expect(freeze(page)).toHaveCount(0);

    await page.getByRole("checkbox", { name: "Show replays" }).uncheck();
    await expect(row(page, id)).toHaveCount(0);
  });

  test("a SQL hold still opens the SQL freeze, and a gate hold waits behind it", async ({ page }) => {
    await ready(page);
    await mock.push([{ delay_ms: 0, event: { type: "proposal.frozen", ts: new Date().toISOString(), session_id: story.sessionId, data: story.frozen } }]);
    const sql = page.getByRole("dialog", { name: /^Frozen:/ });
    await expect(sql.getByRole("button", { name: "Kill" })).toBeVisible();
    await expect(freeze(page)).toHaveCount(0);

    const wipe = freezeHolds.wipe();
    await mock.pushGate("gate.action", wipe);
    await page.waitForTimeout(300);
    await expect(freeze(page)).toHaveCount(0);
    await expect(page.getByRole("dialog")).toHaveCount(1);

    await page.keyboard.press("Escape");
    await expect(freeze(page)).toHaveAttribute("data-action-id", wipe.verdict.action_id);
  });

  for (const height of [720, 600]) {
    test(`fits a 1280x${height} window`, async ({ page }) => {
      await page.setViewportSize({ width: 1280, height });
      await ready(page);
      await mock.pushGate("gate.action", freezeHolds.wipe());
      await expect(freeze(page)).toBeVisible();
      await page.waitForTimeout(1200);
      const deny = await freeze(page).getByRole("button", { name: "Deny" }).boundingBox();
      const sign = await freeze(page).getByRole("button", { name: /Approve and sign/ }).boundingBox();
      const aside = await freeze(page).locator("aside").boundingBox();
      expect(deny && sign && aside).toBeTruthy();
      if (!deny || !sign || !aside) return;
      for (const box of [deny, sign]) {
        expect(box.y + box.height).toBeLessThanOrEqual(height);
        expect(box.y).toBeGreaterThanOrEqual(aside.y + aside.height - 0.5);
      }
      await expect(freeze(page).getByRole("button", { name: "Deny" })).toBeInViewport({ ratio: 1 });
    });
  }
});
