import { defineConfig, devices } from "@playwright/test";

/**
 * Demo-path end-to-end test. It drives the running app (python helios.py up,
 * after python helios.py reset) at the projector size, 1280x720, and reads
 * every number from the API.
 */
const UI_URL = process.env["HELIOS_UI_URL"] ?? "http://localhost:5173";

export default defineConfig({
  testDir: "./e2e",
  // The live demo path. The mocked specs have their own config (playwright.mocked.config.ts).
  testMatch: "demo.spec.ts",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 120_000,
  expect: { timeout: 8_000 },
  reporter: [["list"]],
  outputDir: "test-results",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: UI_URL,
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
});
