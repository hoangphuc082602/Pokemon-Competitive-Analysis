// Performance baseline (#182): per page, on the built site, Chromium. Cold = a new browser context (empty cache), warm =
// the same page reloaded. Measured: DOMContentLoaded and load (navigation timing), the time its last data file (calc: last
// Pyodide file) arrived, after the network went idle with no "Loading…" left, JS and data bytes transferred, the JS heap after load, and for the engine pages the engine
// start-up and one calculation. Run with `npm run perf` (not part of `npm run e2e`): it prints one JSON line per page
// and checks the targets of PERF_TARGETS (set from this baseline, #182; delegated approval, owner to confirm).
import type { Page } from "@playwright/test";
import { expect, test } from "./fixtures";

/** Targets (ms / MB) on a desktop CI runner, cold cache, no throttling; the engine includes the Pyodide download. */
export const PERF_TARGETS = { dataShownMs: 3_000, dataShownSlowMs: 8_000, heapMb: 60, engineReadyMs: 30_000, calcMs: 1_500 };

interface Measure { page: string; cache: string; dcl: number; load: number; dataShown: number; jsKb: number; dataKb: number; heapMb: number }

async function measure(page: Page, path: string, cache: "cold" | "warm"): Promise<Measure> {
  if (cache === "warm") await page.reload(); else await page.goto(path);
  await page.waitForLoadState("networkidle");
  await expect(page.getByRole("status").filter({ hasText: /^Loading/ })).toHaveCount(0, { timeout: 30_000 });
  const m = await page.evaluate(() => {
    const nav = performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming;
    const res = performance.getEntriesByType("resource") as PerformanceResourceTiming[];
    const kb = (f: (r: PerformanceResourceTiming) => boolean) => Math.round(res.filter(f).reduce((t, r) => t + r.transferSize, 0) / 1024);
    const heap = (performance as unknown as { memory?: { usedJSHeapSize: number } }).memory?.usedJSHeapSize ?? 0;
    // data in: the last data file (or, for the calc, the last engine file) received, from the navigation start
    const last = Math.max(nav.loadEventEnd, ...res.filter((r) => r.name.includes("/data/") || r.name.includes("pyodide")).map((r) => r.responseEnd));
    return { dataShown: Math.round(last), dcl: Math.round(nav.domContentLoadedEventEnd), load: Math.round(nav.loadEventEnd), jsKb: kb((r) => r.name.endsWith(".js")),
      dataKb: kb((r) => r.name.includes("/data/")), heapMb: Math.round(heap / 1048576) };
  });
  return { page: path || "index.html", cache, ...m };
}

const PAGES = ["", "insights.html", "duos.html", "pokemon.html?form=727&reg=gen9vgc2025regi", "team.html", "speed.html", "compare.html", "calc.html"];

for (const path of PAGES) {
  test(`baseline: ${path || "index.html"}`, async ({ page }) => {
    const cold = await measure(page, path, "cold");
    const warm = await measure(page, path, "warm");
    for (const m of [cold, warm]) console.log(`PERF ${JSON.stringify(m)}`);
    expect(cold.dataShown, "data shown, cold").toBeLessThan(PERF_TARGETS.dataShownMs + (path === "calc.html" ? PERF_TARGETS.engineReadyMs : 0));
    expect(warm.heapMb, "JS heap after load").toBeLessThan(PERF_TARGETS.heapMb + (path === "calc.html" ? 200 : 0));
  });
}

test("baseline: large table (Meta Overview, every row on one search)", async ({ page }) => {
  await page.goto("");
  await expect(page.getByRole("region", { name: "Team usage table" })).toBeVisible();
  const t0 = Date.now();
  await page.getByRole("searchbox", { name: "Search" }).fill("a");
  await expect(page.getByRole("region", { name: "Team usage table" }).getByRole("row").nth(1)).toBeVisible();
  console.log(`PERF ${JSON.stringify({ page: "index.html search", filterMs: Date.now() - t0 })}`);
});

test("baseline: engine start-up and one calculation (calc, team, speed)", async ({ page }) => {
  let t0 = Date.now();
  await page.goto("calc.html");
  const result = page.getByRole("region", { name: "Result" });
  await expect(result).toContainText("damage of", { timeout: 90_000 });
  const calcReady = Date.now() - t0;
  t0 = Date.now();
  await page.getByRole("button", { name: "⇄ Swap attacker and defender" }).click();
  await expect(result).toContainText("of Abomasnow's");
  const calcMs = Date.now() - t0;
  await page.goto("speed.html");                       // same browser context: Pyodide from the HTTP cache
  t0 = Date.now();
  await page.getByRole("button", { name: "Compare Speed" }).click();
  await expect(page.getByRole("heading", { level: 2, name: /Speed at level 50$/ })).toBeVisible({ timeout: 90_000 });
  const speedWarm = Date.now() - t0;
  const heapMb = await page.evaluate(() => Math.round(((performance as unknown as { memory?: { usedJSHeapSize: number } }).memory?.usedJSHeapSize ?? 0) / 1048576));
  console.log(`PERF ${JSON.stringify({ page: "engine", calcReadyColdMs: calcReady, calcMs, speedReadyWarmCacheMs: speedWarm, heapMbAfterEngine: heapMb })}`);
  expect(calcReady).toBeLessThan(PERF_TARGETS.engineReadyMs);
  expect(calcMs).toBeLessThan(PERF_TARGETS.calcMs);
});

test("baseline: light pages on a throttled network (Fast 3G: 1.6 Mbit/s down, 750 kbit/s up, 150 ms RTT; 4x CPU slowdown)", async ({ page }) => {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 150, downloadThroughput: 200_000, uploadThroughput: 94_000 });
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
  for (const path of ["", "insights.html", "pokemon.html?form=727&reg=gen9vgc2025regi"]) {
    const m = await measure(page, path, "cold");
    console.log(`PERF ${JSON.stringify({ ...m, cache: "cold, Fast 3G, CPU x4" })}`);
    expect(m.dataShown, `${path || "index.html"} on Fast 3G`).toBeLessThan(PERF_TARGETS.dataShownSlowMs);
  }
});
