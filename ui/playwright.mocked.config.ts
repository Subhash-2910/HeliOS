import { defineConfig, devices } from "@playwright/test";

/**
 * Demo-path and edge-case end-to-end tests against a mocked API (pnpm test:e2e:mocked).
 *
 * They run the built UI (`vite build` + `vite preview`, the same files
 * `python helios.py up --stage` serves) at the projector size, 1280x720, against a
 * mocked REST API and WebSocket (e2e/mockApi.ts). The mock replays the repo's
 * stub event script, so the test never touches the shared Postgres and needs
 * no API running.
 *
 * Port 4179 keeps clear of the shared dev server on 5173.
 */
const PORT = 4179;

export default defineConfig({
  testDir: "./e2e",
  testMatch: ["demo-path.spec.ts", "edge-cases.spec.ts", "interceptor.spec.ts", "agents.spec.ts", "freeze-short-window.spec.ts", "rules.spec.ts", "command-palette.spec.ts", "freeze-every-hold.spec.ts"],
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  timeout: 90_000,
  expect: { timeout: 5_000 },
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  outputDir: "test-results",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: `http://localhost:${PORT}`,
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: {
    command: `pnpm exec vite build && pnpm exec vite preview --port ${PORT} --strictPort`,
    url: `http://localhost:${PORT}`,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
