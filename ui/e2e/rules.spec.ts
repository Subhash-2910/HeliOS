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

  test("three sub-tabs, keyboard accessible, kept in the URL", async ({ page }) => {
    await page.goto("/rules");
    const tabs = page.getByRole("tablist", { name: "Rules" });
    await expect(tabs.getByRole("tab", { name: "Built-in rules" })).toHaveAttribute("aria-selected", "true");
    await tabs.getByRole("tab", { name: "Built-in rules" }).focus();
    await page.keyboard.press("ArrowRight");
    await expect(page).toHaveURL(/\?tab=custom$/);
    await expect(tabs.getByRole("tab", { name: "Your rules" })).toBeFocused();
    await expect(page.getByText("Your rules are fixed patterns too.")).toBeVisible();
    await page.keyboard.press("ArrowRight");
    await expect(page).toHaveURL(/\?tab=documents$/);
    await expect(page.getByText("secrets never leave", { exact: false })).toBeVisible();
    await expect(page.getByText("Drop files here")).toBeVisible();
    await page.keyboard.press("Home");
    await expect(page.getByText("Every rule is a fixed rule, not AI.")).toBeVisible();
    // The old Knowledge route lands on the documents tab.
    await page.goto("/knowledge");
    await expect(page).toHaveURL(/\/rules\?tab=documents$/);
    await expect(page.getByRole("link", { name: "Knowledge" })).toHaveCount(0);
  });

  test("add a rule, toggle it and delete it", async ({ page }) => {
    await page.goto("/rules?tab=custom");
    await expect(page.getByText("No rules of your own yet")).toBeVisible();
    const form = page.getByTestId("add-rule-form");
    await form.getByLabel("Target").selectOption("path");
    await expect(form.getByLabel("Pattern")).toHaveAttribute("placeholder", "infra/prod/**");
    await form.getByLabel("Name").fill("Production infra is off limits");
    await form.getByLabel("Pattern").fill("infra/prod/**");
    await form.getByLabel("Decision").selectOption("block");
    await form.getByLabel("Reason").fill("Agents never change production infrastructure.");
    await form.getByRole("button", { name: "Add rule" }).click();
    const rule = page.getByTestId("custom-rule");
    await expect(rule).toHaveCount(1);
    await expect(rule.getByText("infra/prod/**")).toBeVisible();
    await expect(rule.getByText("Blocked", { exact: true })).toBeVisible();
    await expect(rule.getByText("from form")).toBeVisible();
    expect(mock.rules[0]?.target).toBe("path");

    await rule.getByRole("switch").click();
    await expect(rule).toHaveAttribute("data-enabled", "false");
    expect(mock.rules[0]?.enabled).toBe(false);

    await rule.getByRole("button", { name: "Delete Production infra is off limits" }).click();
    await rule.getByRole("button", { name: "Delete", exact: true }).click();
    await expect(page.getByTestId("custom-rule")).toHaveCount(0);
    expect(mock.rules).toEqual([]);
  });

  test("a server error on a field shows on that field", async ({ page }) => {
    await page.goto("/rules?tab=custom");
    const form = page.getByTestId("add-rule-form");
    await form.getByLabel("Name").fill("Bad");
    await form.getByLabel("Pattern").fill("*");
    await form.getByLabel("Reason").fill("why");
    await page.route("http://localhost:8000/api/gate/rules", (route) =>
      route.request().method() === "POST"
        ? route.fulfill({
            status: 422,
            contentType: "application/json",
            body: JSON.stringify({ error: { code: "VALIDATION", message: "pattern matches everything", details: { field: "pattern" } } }),
          })
        : route.fallback(),
    );
    await form.getByRole("button", { name: "Add rule" }).click();
    await expect(form.locator("#rule-pattern-error")).toContainText("pattern matches everything");
    await expect(form.getByLabel("Pattern")).toHaveAttribute("aria-invalid", "true");
  });

  test("upload a rules file, and see per-rule errors for a bad one", async ({ page }) => {
    await page.goto("/rules?tab=custom");
    await expect(page.getByRole("button", { name: "Upload rules file" })).toBeVisible();
    const good = {
      rules: [
        { name: "No cluster deletes", target: "command", pattern: "kubectl delete *", decision: "hold", reason: "Needs a person." },
        { name: "PRs need a person", target: "tool", pattern: "mcp__github__create_pull_request", decision: "hold", reason: "A person opens PRs." },
      ],
    };
    await page.getByTestId("rules-file-input").setInputFiles({
      name: "team-rules.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(good)),
    });
    await expect(page.getByTestId("rules-upload-result")).toContainText("Imported 2 rules");
    await expect(page.getByTestId("custom-rule")).toHaveCount(2);
    await expect(page.getByTestId("custom-rule").first().getByText("from file")).toBeVisible();
    expect(mock.ruleImports.at(-1)?.format).toBe("json");
    expect(mock.ruleImports.at(-1)?.replace).toBe(false);

    const bad = [{ name: "Missing pattern", target: "path", decision: "block", reason: "x" }];
    await page.getByLabel("Replace rules from earlier files").check();
    await page.getByTestId("rules-file-input").setInputFiles({
      name: "bad.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(bad)),
    });
    await expect(page.getByTestId("import-error")).toHaveText(["Rule #0 · pattern: is required"]);
    expect(mock.ruleImports.at(-1)?.replace).toBe(true);
    await expect(page.getByTestId("custom-rule")).toHaveCount(2);

    const download = page.waitForEvent("download");
    await page.getByRole("button", { name: "Download example file" }).click();
    expect((await download).suggestedFilename()).toBe("helios-rules.example.yaml");
  });

  test("settings save only the changed keys", async ({ page }) => {
    await page.goto("/rules?tab=custom");
    const settings = page.getByTestId("gate-settings");
    const domains = settings.locator('[data-setting="allowed_domains"]');
    await expect(domains.getByText("github.com", { exact: true })).toBeVisible();
    await domains.getByRole("textbox").fill("api.example.com");
    await domains.getByRole("button", { name: "Add to Allowed domains" }).click();
    await domains.getByRole("button", { name: "Remove pypi.org" }).click();
    await settings.locator("#setting-mass_delete_files").fill("25");
    await settings.getByRole("button", { name: "Save settings" }).click();
    await expect(settings.getByText("Saved.", { exact: false })).toBeVisible();
    expect(mock.gatePolicyPatches).toEqual([
      {
        allowed_domains: ["github.com", "registry.npmjs.org", "localhost", "127.0.0.1", "api.example.com"],
        mass_delete_files: 25,
      },
    ]);

    // A 422 lands on its field.
    await settings.locator("#setting-hold_ttl_seconds").fill("5");
    await settings.getByRole("button", { name: "Save settings" }).click();
    await expect(settings.locator("#setting-hold_ttl_seconds-error")).toContainText("30 to 3600");
    expect(mock.gatePolicyPatches.at(-1)).toEqual({ hold_ttl_seconds: 5 });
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
    for (const tab of ["custom", "documents"]) {
      await page.goto(`/rules?tab=${tab}`);
      await expect(page.getByRole("tab", { selected: true })).toBeVisible();
      const wide = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(wide).toBeLessThanOrEqual(0);
    }
  });
});
