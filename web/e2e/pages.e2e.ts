// Every page opens directly under the GitHub Pages base path with no console error; light pages make no Pyodide request,
// and engine pages make none until the visitor asks, except the calc, which loads it as it opens (ADR-014 / ADR-025).
import { expect, open, test } from "./fixtures";

const PAGES: { path: string; heading: string; engineOnOpen: boolean; footer: boolean }[] = [
  { path: "", heading: "Pokémon VGC Meta Overview", engineOnOpen: false, footer: true },
  { path: "insights.html", heading: "Insights", engineOnOpen: false, footer: true },
  { path: "duos.html", heading: "Duo counters", engineOnOpen: false, footer: false },
  { path: "pokemon.html", heading: "Pokémon Explorer", engineOnOpen: false, footer: true },
  { path: "team.html", heading: "Team Builder", engineOnOpen: false, footer: true },
  { path: "speed.html", heading: "Speed Analyzer", engineOnOpen: false, footer: true },
  { path: "compare.html", heading: "Team Comparison", engineOnOpen: false, footer: true },
  { path: "method.html", heading: "Method & data", engineOnOpen: false, footer: true },
  { path: "calc.html", heading: "Damage Calculator", engineOnOpen: true, footer: true },
];

for (const p of PAGES) {
  test(`${p.path || "index.html"} opens under the base path, with its header and footer`, async ({ page, watch }) => {
    await open(page, p.path, p.heading);
    await expect(page.getByRole("navigation", { name: "Pages", exact: true })).toBeVisible();
    if (p.footer) await expect(page.getByRole("contentinfo")).toContainText("PokéAPI");
    await expect(page.getByRole("status").filter({ hasText: /^Loading/ })).toHaveCount(0);   // data loaded
    if (!p.engineOnOpen) expect(watch.pyodideRequests).toEqual([]);
  });
}

test("the Tools menu links every page, relative to the base path", async ({ page }) => {
  await open(page, "", "Pokémon VGC Meta Overview");
  await page.getByRole("button", { name: "Tools" }).click();
  const hrefs = await page.getByRole("navigation", { name: "Pages", exact: true }).getByRole("link")
    .evaluateAll((as) => as.map((a) => (a as HTMLAnchorElement).href));
  for (const name of ["calc", "team", "duos", "pokemon", "speed", "compare", "insights", "method"]) {
    expect(hrefs.some((h) => h.endsWith(`/Pokemon-Competitive-Analysis/${name}.html`)), name).toBe(true);
  }
});
