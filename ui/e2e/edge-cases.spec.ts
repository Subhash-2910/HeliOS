/**
 * §5.9 edge cases, at 1280x720 against the mocked API: the WebSocket drops in
 * the middle of a run, and an API error reaches the screen with its code.
 */
import { expect, test } from "@playwright/test";
import { MockApi, story } from "./mockApi";

test.describe("edge cases at 1280x720", () => {
  let mock: MockApi;

  test.beforeEach(async ({ page }) => {
    mock = new MockApi();
    await mock.install(page);
  });

  test("a WebSocket drop mid-run is recovered by the refetch", async ({ page }) => {
    await page.goto("/agent");
    await expect(page.getByText("Live updates on")).toBeVisible();
    await page.getByRole("button", { name: story.prompt }).click();
    await expect(page.getByText("search_knowledge").first()).toBeVisible();

    // The connection drops and stays down until the frozen proposal has gone by unseen.
    mock.refusing = true;
    await mock.dropSocket();
    await expect(page.getByText(/Reconnecting|Connecting/)).toBeVisible();
    await expect.poll(() => mock.missed.some((event) => event.type === "proposal.frozen"), { timeout: 15_000 }).toBe(true);
    mock.refusing = false;

    // Back online: the open session is refetched over REST (§5.9).
    await expect(page.getByText("Live updates on")).toBeVisible({ timeout: 15_000 });
    await expect.poll(() => mock.calls.includes(`GET /api/sessions/${story.sessionId}`)).toBe(true);
    await expect.poll(() => mock.calls.includes(`GET /api/proposals/${story.frozen.proposal.id}`)).toBe(true);

    // The freeze it missed still opens, and the run is no longer "running".
    await expect(page.getByRole("dialog", { name: /^Frozen:/ })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("button", { name: story.prompt })).toBeEnabled();
  });

  test("an API error shows as a toast with its code", async ({ page }) => {
    mock.failNext("POST", `/api/workflows/${story.replay.workflow_id}/run`, 503, "DB_DOWN", "target database unavailable");
    await page.goto("/workflows");
    await page.getByRole("button", { name: "Run" }).click();
    const toast = page.locator("[data-sonner-toast]").filter({ hasText: "DB_DOWN" });
    await expect(toast).toBeVisible();
    await expect(toast).toContainText("target database unavailable");
  });
});
