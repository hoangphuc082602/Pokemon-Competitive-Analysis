// End-to-end tests (#180, #128 M7): the built site (npm run build) served under the GitHub Pages base path, driven through
// its main journeys in Chromium. Engine journeys download the real Pyodide from jsDelivr (CI has the network); light pages
// must make no Pyodide request. Run: npm run build && npm run e2e.
import { defineConfig, devices } from "@playwright/test";

export const BASE_PATH = "/Pokemon-Competitive-Analysis/";
const PORT = 4173;

export default defineConfig({
  testDir: "e2e",
  testMatch: "*.e2e.ts",
  timeout: 120_000,              // an engine journey downloads Pyodide (~10 MB) on a cold cache
  expect: { timeout: 15_000 },
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: 0,                    // a flaky journey fails CI: it is fixed, not retried
  workers: process.env.CI ? 2 : undefined,
  reporter: process.env.CI ? [["list"], ["github"]] : [["list"]],
  // the performance baseline (#182) is its own project: `npm run perf` (one worker, so pages do not compete)
  // the live smoke test (#184) runs against a deployed site: `LIVE_URL=https://…/ npm run smoke:live` (no local server)
  projects: [{ name: "e2e", testIgnore: "perf.e2e.ts" }, { name: "perf", testMatch: "perf.e2e.ts" },
    { name: "live", testMatch: "*.live.ts", use: { baseURL: process.env.LIVE_URL ?? "https://hoangphuc082602.github.io/Pokemon-Competitive-Analysis/" } }],
  use: { baseURL: `http://127.0.0.1:${PORT}${BASE_PATH}`, ...devices["Desktop Chrome"], trace: "retain-on-failure" },
  webServer: process.env.LIVE_URL ? undefined : {
    command: `npx vite preview --host 127.0.0.1 --port ${PORT} --strictPort --base ${BASE_PATH}`,
    url: `http://127.0.0.1:${PORT}${BASE_PATH}`,
    reuseExistingServer: !process.env.CI,
  },
});
