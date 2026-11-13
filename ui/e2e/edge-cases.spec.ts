/**
 * §5.9 edge cases, at 1280x720 against the mocked API: the WebSocket drops
 * while the feed is open, and an API error reaches the screen with its code.
 */
import { expect, test } from "@playwright/test";
import { gateAction, gateStory, MockApi } from "./mockApi";

test.describe("edge cases at 1280x720", () => {
  let mock: MockApi;

  test.beforeEach(async ({ page }) => {
    mock = new MockApi();
    await mock.install(page);
  });

  test("a WebSocket drop is recovered by the refetch", async ({ page }) => {
    mock.seedGate();
    await page.goto("/interceptor");
    await expect(page.getByText("Live updates on")).toBeVisible();
    await expect(page.getByTestId("gate-row")).toHaveCount(gateStory.all().length);

    // The connection drops and stays down while a new action goes by unseen.
    mock.refusing = true;
    await mock.dropSocket();
    await expect(page.getByText("Reconnecting")).toBeVisible();
    const missed = gateAction({
      tool: "Write",
      kind: "file_write",
      args: { file_path: "/sandbox/a.py" },
      decision: "allow",
      category: "files",
      summary: "Writes a.py",
    });
    mock.gateActions = [missed, ...mock.gateActions];
    mock.refusing = false;

    // Back online: the feed is refetched over REST and shows the row it missed.
    await expect(page.getByText("Live updates on")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByTestId("gate-row")).toHaveCount(gateStory.all().length + 1);
  });

  test("an API error shows as a toast with its code", async ({ page }) => {
    mock.failNext("POST", "/api/suite/run", 503, "DB_DOWN", "target database unavailable");
    await page.goto("/scoreboard");
    await page.getByRole("button", { name: "Run attack suite" }).click();
    const toast = page.locator("[data-sonner-toast]").filter({ hasText: "DB_DOWN" });
    await expect(toast).toBeVisible();
    await expect(toast).toContainText("target database unavailable");
  });
});
