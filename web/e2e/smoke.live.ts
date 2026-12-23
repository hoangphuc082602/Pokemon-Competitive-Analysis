// Smoke test of a deployed site (#184): run after each GitHub Pages deployment (pages.yml) and by hand with
// `LIVE_URL=<site>/ npm run smoke:live`. Every page opens with its data and no console error, every same-site link it
// shows answers 200, light pages make no Pyodide request, and one engine calculation runs on the calc page.
import { expect, test, PYODIDE } from "./fixtures";

const PAGES: [string, string][] = [["", "Pokémon VGC Meta Overview"], ["insights.html", "Insights"], ["duos.html", "Duo counters"],
  ["pokemon.html?form=727", "Pokémon Explorer"], ["team.html", "Team Builder"], ["speed.html", "Speed Analyzer"],
  ["compare.html", "Team Comparison"], ["method.html", "Method & data"], ["calc.html", "Damage Calculator"]];

for (const [path, heading] of PAGES) {
  test(`live: ${path || "index.html"} opens with its data, links answer`, async ({ page, watch, request }) => {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("status").filter({ hasText: /^Loading/ })).toHaveCount(0, { timeout: 30_000 });
    await expect(page.getByRole("alert").filter({ hasText: /\S/ })).toHaveCount(0);   // empty live regions are fine
    const origin = new URL(page.url()).origin;
    const links = await page.locator("a[href]").evaluateAll((as) => [...new Set(as.map((a) => (a as HTMLAnchorElement).href.split("#")[0]))]);
    for (const href of links.filter((h) => h.startsWith(origin))) {
      expect((await request.get(href)).status(), href).toBe(200);
    }
    if (path !== "calc.html") expect(watch.pyodideRequests).toEqual([]);
  });
}

test("live: one engine calculation on the calc page", async ({ page, watch }) => {
  await page.goto("calc.html");
  await expect(page.getByRole("region", { name: "Result" })).toContainText(/\d+–\d+ damage of /, { timeout: 90_000 });
  expect(watch.pyodideRequests.some((u) => u.includes(PYODIDE))).toBe(true);
});
