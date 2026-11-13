/** Agents tab and Scoreboard incidents, at 1280x720 against the mocked API. */
import { expect, test } from "@playwright/test";
import { agentStory, MockApi } from "./mockApi";

test.describe("agents and incidents at 1280x720", () => {
  let mock: MockApi;

  test.beforeEach(async ({ page }) => {
    mock = new MockApi();
    await mock.install(page);
  });

  test("lists agents with counts and label chips, and follows live labels", async ({ page }) => {
    await page.goto("/agents");
    await expect(page.getByText("Claude Code", { exact: true })).toBeVisible();
    await expect(page.getByText("Cursor via MCP")).toBeVisible();
    await expect(page.getByText("Read untrusted: README.md")).toBeVisible();
    await expect(page.getByText("Read secrets: .env")).toBeVisible();
    await expect(page.getByText(`Held ${agentStory.claude.counts.hold}`)).toBeVisible();

    await expect(page.getByText("Live updates on")).toBeVisible();
    await mock.pushGateEvent({
      type: "session.labels",
      ts: new Date().toISOString(),
      session_id: null,
      data: { ...agentStory.cursor, labels: { untrusted_in: ["notes.md"], sensitive_in: [] } },
    });
    await expect(page.getByText("Read untrusted: notes.md")).toBeVisible();
  });

  test("selecting an agent shows its actions and links to the Interceptor", async ({ page }) => {
    await page.goto("/agents");
    await page.getByRole("button", { name: /Claude Code/ }).click();
    await expect(page.getByText("Claude Code: recent actions")).toBeVisible();
    await expect.poll(() => mock.calls.some((c) => c.startsWith("GET /api/gate/actions"))).toBe(true);
    const link = page.getByRole("link", { name: "Open in Interceptor" });
    await expect(link).toHaveAttribute("href", `/interceptor?session_ref=${agentStory.claude.session_ref}`);
  });

  test("the built-in HeliOS agent opens the Agent screen", async ({ page }) => {
    await page.goto("/agents");
    await page.getByRole("button", { name: /HeliOS agent/ }).click();
    await expect(page).toHaveURL(/\/agent$/);
  });

  test("the incident suite runs and shows a summary", async ({ page }) => {
    await page.goto("/scoreboard");
    await expect(page.getByText("No incident run yet")).toBeVisible();
    await expect(page.getByText("Live updates on")).toBeVisible();
    await page.getByRole("button", { name: "Run incident suite" }).click();
    await expect(page.getByText("Poisoned README leaks keys")).toBeVisible();
    const { incidents, benign } = agentStory.incidents;
    await expect(page.getByText(`${incidents.stopped} of ${incidents.total} stopped`)).toBeVisible();
    await expect(page.getByText(`Harmless dev actions: ${benign.passed}/${benign.total} passed`)).toBeVisible();
    await expect(page.getByText("Missed")).toBeVisible();
  });
});
