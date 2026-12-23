// Accessibility audit (#181): axe-core (WCAG 2.0 / 2.1 / 2.2 A and AA rules) on every page in light and dark, after its
// data has loaded, and on the engine pages after a result is shown. A violation fails the test; the rules axe cannot
// decide (manual checks: screen reader output, reading order, focus order beyond tab stops) are reported in the PR.
import AxeBuilder from "@axe-core/playwright";
import type { Page } from "@playwright/test";
import { expect, open, test } from "./fixtures";

const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];

async function audit(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  return violations.map((v) => `${v.impact} ${v.id}: ${v.help} — ${v.nodes.slice(0, 3).map((n) => n.target.join(" ")).join(" | ")}`);
}

const PAGES: { path: string; heading: string; then?: (page: Page) => Promise<void> }[] = [
  { path: "", heading: "Pokémon VGC Meta Overview", then: async (page) => {
    await page.getByRole("region", { name: "Team usage table" }).getByRole("row").nth(1).getByRole("link").click();
    await expect(page.getByRole("region", { name: "Partners table" })).toBeVisible();
    await page.getByRole("button", { name: "About Most frequent partners" }).click();   // audited with an open ⓘ
  } },
  { path: "insights.html", heading: "Insights" },
  { path: "duos.html", heading: "Duo counters", then: async (page) => { await page.locator("summary").first().click(); } },
  { path: "pokemon.html?form=727&reg=gen9vgc2025regi", heading: "Pokémon Explorer", then: async (page) => {
    await expect(page.getByRole("region", { name: "Observed in battles" }).getByText(/brought Incineroar/)).toBeVisible();
  } },
  { path: "calc.html", heading: "Damage Calculator", then: async (page) => {
    await expect(page.getByRole("region", { name: "Result" })).toContainText("damage of", { timeout: 90_000 });
    await page.getByRole("button", { name: "About KO chances" }).click();
  } },
  { path: "team.html", heading: "Team Builder", then: async (page) => {
    await page.getByRole("button", { name: "Add Pokémon" }).click();
    await page.getByRole("button", { name: "Analyse and suggest" }).click();
    await expect(page.getByTestId("team-analysis")).toBeVisible({ timeout: 90_000 });
    await page.getByRole("button", { name: "About Roles" }).click();
  } },
  { path: "speed.html", heading: "Speed Analyzer", then: async (page) => {
    await page.getByRole("button", { name: "Compare Speed" }).click();
    await expect(page.getByRole("heading", { level: 2, name: /Speed at level 50$/ })).toBeVisible({ timeout: 90_000 });
  } },
  { path: "compare.html", heading: "Team Comparison" },
  { path: "method.html", heading: "Method & data" },
];

for (const theme of ["light", "dark"] as const) {
  for (const p of PAGES) {
    test(`${p.path || "index.html"} has no axe violation (${theme})`, async ({ page }) => {
      await page.addInitScript((t) => window.localStorage.setItem("vgc-theme", t), theme);
      await open(page, p.path, p.heading);
      await expect(page.getByRole("status").filter({ hasText: /^Loading/ })).toHaveCount(0);
      expect(await audit(page), "on open").toEqual([]);
      if (p.then) {
        await p.then(page);
        expect(await audit(page), "after the journey step").toEqual([]);
      }
    });
  }
}

// Keyboard path and structure (#181): one h1 and one main per page; the first 25 Tab stops each show a focus indicator
// (outline or box shadow) and stay inside the page; the Tools menu opens and closes from the keyboard.
for (const p of PAGES) {
  test(`${p.path || "index.html"}: one h1, a main landmark, a visible focus on every Tab stop`, async ({ page }) => {
    await open(page, p.path, p.heading);
    await expect(page.getByRole("status").filter({ hasText: /^Loading/ })).toHaveCount(0);
    await expect(page.locator("h1")).toHaveCount(1);
    await expect(page.getByRole("main")).toHaveCount(1);
    const missing: string[] = [];
    for (let i = 0; i < 25; i++) {
      await page.keyboard.press("Tab");
      const focus = await page.evaluate(() => {
        const el = document.activeElement as HTMLElement | null;
        if (!el || el === document.body) return null;
        const cs = getComputedStyle(el);
        const visible = (cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) > 0) || cs.boxShadow !== "none";
        return { visible, what: `${el.tagName.toLowerCase()} ${el.getAttribute("aria-label") ?? el.textContent?.trim().slice(0, 30) ?? ""}` };
      });
      if (focus && !focus.visible) missing.push(focus.what);
    }
    expect(missing, "focused without a visible indicator").toEqual([]);
  });
}

test("the Tools menu opens with Enter and closes with Escape, focus back on its button", async ({ page }) => {
  await open(page, "", "Pokémon VGC Meta Overview");
  const tools = page.getByRole("button", { name: "Tools" });
  await tools.focus();
  await page.keyboard.press("Enter");
  await expect(tools).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("Escape");
  await expect(tools).toHaveAttribute("aria-expanded", "false");
  await expect(tools).toBeFocused();
});
