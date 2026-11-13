/**
 * Ctrl+K: every screen in the palette opens and shows its content, never a blank desktop.
 * Runs against the mocked API (playwright.mocked.config.ts).
 */
import { expect, test } from "@playwright/test";
import { MockApi } from "./mockApi";

const SCREENS = ["Desktop", "Knowledge", "Agent", "Interceptor", "Agents", "Workflows", "Scoreboard", "Inspector",
  "Policy", "Audit"];

test("Ctrl+K opens every screen", async ({ page }) => {
  const crashes: string[] = [];
  page.on("pageerror", (e) => crashes.push(e.message));
  await new MockApi().install(page);
  await page.goto("/knowledge");
  await expect(page.locator("main")).not.toBeEmpty();

  for (const name of SCREENS) {
    await page.keyboard.press("Control+k");
    const input = page.getByPlaceholder("Go to a screen or run a command");
    await expect(input).toBeVisible();
    await input.fill(name);
    await page.keyboard.press("Enter");
    await expect(input).toBeHidden();
    await expect(page).toHaveURL(new RegExp(`/${name.toLowerCase()}$`));
    await expect(page.locator("main"), `${name} is blank`).not.toHaveText("", { timeout: 4000 });
    await expect(page.getByRole("alert").filter({ hasText: "This screen failed to load" })).toHaveCount(0);
  }
  expect(crashes).toEqual([]);
});

test("the palette closes with Escape and the desktop stays", async ({ page }) => {
  await new MockApi().install(page);
  await page.goto("/agent");
  await page.keyboard.press("Control+k");
  await expect(page.getByPlaceholder("Go to a screen or run a command")).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByPlaceholder("Go to a screen or run a command")).toBeHidden();
  await expect(page.locator("main")).not.toHaveText("");
});
