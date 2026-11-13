/**
 * The freeze overlay on a short browser window. A laptop browser is often well under 720 px tall
 * once tabs and the address bar are counted; the left column must then still hold its risk chips
 * and never paint over the action bar (Kill, signing summary). Runs against the mocked API.
 */
import { expect, test } from "@playwright/test";
import { MockApi, story } from "./mockApi";

test.describe("freeze overlay on a short window", () => {
  for (const height of [720, 640, 600]) {
    test(`chips stay inside the left column at 1280x${height}`, async ({ page }) => {
      await page.setViewportSize({ width: 1280, height });
      const mock = new MockApi();
      mock.seedGate();
      await mock.install(page);
      await page.goto("/interceptor");
      await page.getByRole("button", { name: "Review and sign" }).first().click();
      const overlay = page.getByRole("dialog", { name: /^Frozen:/ });
      await expect(overlay.getByText("FROZEN", { exact: true })).toBeVisible();

      const chips = overlay.getByRole("list", { name: "Risk indicators" });
      await expect(chips.getByRole("listitem")).toHaveCount(story.frozen.report.indicators.length);
      await page.waitForTimeout(1500); // let the chips and numbers finish arriving

      // Below 640 px the column may scroll: scrolled to the end, the chips must sit inside it.
      const column = overlay.locator("aside").first();
      await column.evaluate((el) => el.scrollTo({ top: el.scrollHeight }));
      const aside = await column.boundingBox();
      const list = await chips.boundingBox();
      const kill = await overlay.getByRole("button", { name: "Kill" }).boundingBox();
      expect(aside && list && kill).toBeTruthy();
      if (!aside || !list || !kill) return;
      expect(list.y + list.height).toBeLessThanOrEqual(aside.y + aside.height + 0.5);
      expect(list.y + list.height).toBeLessThanOrEqual(kill.y);
      if (height >= 640) {
        // Tight spacing is enough here: the chips are visible without scrolling the column.
        await expect(chips).toBeInViewport({ ratio: 1 });
        const scrolls = await overlay.locator("aside").first().evaluate((el) => el.scrollHeight > el.clientHeight);
        expect(scrolls).toBe(false);
      }
    });
  }
});
