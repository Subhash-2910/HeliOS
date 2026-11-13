/** Rules screen at 1280x720 (and half width) against the mocked API. */
import { expect, test } from "@playwright/test";
import { MockApi, story } from "./mockApi";

const AREAS = ["Shell", "Files", "Data leaks", "MCP tools", "Databases (SQL)"];

test.describe("rules screen", () => {
  let mock: MockApi;

  test.beforeEach(async ({ page }) => {
    mock = new MockApi();
    await mock.install(page);
  });

  test.afterEach(() => {
    expect(mock.unexpected).toEqual([]);
  });

  test("lists the rules per area with their verdicts", async ({ page }) => {
    await page.goto("/rules");
    await expect(page.getByText("Every rule is a fixed rule, not AI.")).toBeVisible();
    const areas = page.getByTestId("rule-area");
    await expect(areas).toHaveCount(AREAS.length);
    for (const [index, label] of AREAS.entries()) {
      const area = areas.nth(index);
      await expect(area.getByRole("heading", { name: label, exact: true })).toBeAttached();
      expect(await area.getByTestId("rule").count()).toBeGreaterThan(2);
    }
    const remote = page.locator('[data-rule="shell-remote-code"]');
    await expect(remote.getByText("Blocked", { exact: true })).toBeVisible();
    await expect(remote.getByText("Cannot be approved")).toBeVisible();
    const leak = page.locator('[data-rule="leak-chain"]');
    await expect(leak.getByText("Cannot be approved, no signature overrides it")).toBeAttached();
    await expect(page.getByRole("list", { name: "The leak chain" })).toBeVisible();

    // Raw details sit behind a toggle.
    const mass = page.locator('[data-rule="files-mass-delete"]');
    await expect(mass.getByText("MASS_DELETE")).toHaveCount(0);
    await mass.getByRole("button", { name: "Details" }).click();
    await expect(mass.getByText("MASS_DELETE")).toBeVisible();
    await expect(mass.getByText("api/app/gate/checkers/files.py")).toBeVisible();
  });

  test("an example chip calls the gate as a test agent and shows its verdict", async ({ page }) => {
    await page.goto("/rules");
    await page.getByTestId("try-example").filter({ hasText: "git push --force origin main" }).click();
    const result = page.getByTestId("try-result");
    await expect(result.getByText("Force-pushes over main on the remote, rewriting shared history")).toBeVisible();
    await expect(result.getByText("Blocked", { exact: true })).toBeVisible();
    await expect(result.getByText("Rewrites shared history")).toBeVisible();

    const sent = mock.gateRequests.at(-1);
    expect(sent?.agent).toEqual({ kind: "helios", name: "Rules tester" });
    expect(sent?.session_ref.startsWith("rules-test-")).toBe(true);
    expect(sent?.kind).toBe("shell");
    expect(sent?.args).toEqual({ command: "git push --force origin main" });
    expect(sent?.cwd).toBe("/project");

    // A typed SQL statement: held, and Review opens the freeze overlay through the proposal.
    await page.getByRole("radio", { name: "SQL" }).click();
    await page.locator("#rules-try-input").fill("DELETE FROM customers");
    await page.getByRole("button", { name: "Check", exact: true }).click();
    await expect(result.getByText("Needs you", { exact: true })).toBeVisible();
    expect(mock.gateRequests.at(-1)?.args).toEqual({ sql: "DELETE FROM customers" });
    expect(mock.gateRequests.at(-1)?.session_ref).toBe(sent?.session_ref);
    await result.getByRole("button", { name: "Review and sign" }).click();
    await expect.poll(() => mock.calls.includes(`GET /api/proposals/${story.frozen.proposal.id}`)).toBe(true);
    await expect(page.getByRole("dialog")).toBeVisible();
  });

  test("settings are shown read-only with a note", async ({ page }) => {
    await page.goto("/rules");
    const settings = page.getByTestId("gate-settings");
    await expect(page.getByText("The policy API does not expose these keys yet", { exact: false })).toBeVisible();
    await expect(settings.locator('[data-setting="protected_paths"]').getByText(".git", { exact: true })).toBeVisible();
    await expect(settings.locator('[data-setting="allowed_domains"]').getByText("github.com", { exact: true })).toBeVisible();
    await expect(settings.locator('[data-setting="mass_delete_files"]')).toContainText("Mass-delete limit");
    await expect(settings.getByRole("textbox")).toHaveCount(0);
    expect(mock.policyUpdates).toEqual([]);
  });

  test("test sessions stay out of the Agents list", async ({ page }) => {
    await page.goto("/rules");
    await page.getByTestId("try-example").filter({ hasText: "ls -la" }).click();
    await expect(page.getByTestId("try-result").getByText("Allowed", { exact: true })).toBeVisible();
    const ref = mock.gateRequests.at(-1)?.session_ref ?? "";
    const now = new Date().toISOString();
    await mock.pushGateEvent({
      type: "session.labels",
      ts: now,
      session_id: null,
      data: {
        agent: { kind: "helios", name: "Rules tester" },
        session_ref: ref,
        first_seen: now,
        last_seen: now,
        labels: { untrusted_in: [], sensitive_in: [] },
        counts: { allow: 1, hold: 0, block: 0 },
      },
    });
    await page.getByRole("link", { name: "Agents" }).click();
    await expect(page.getByText("Claude Code", { exact: true })).toBeVisible();
    await expect(page.getByText("Rules tester")).toHaveCount(0);
  });

  test("fits at half width with no horizontal scroll", async ({ page }) => {
    await page.setViewportSize({ width: 640, height: 720 });
    await page.goto("/rules");
    await expect(page.getByText("Every rule is a fixed rule, not AI.")).toBeVisible();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(0);
    await page.getByTestId("try-example").filter({ hasText: "rm -rf ." }).click();
    await expect(page.getByTestId("try-result").getByText("Needs you", { exact: true })).toBeVisible();
  });
});
