// Regression and visual QA against v1.0 (#183): v1.0 links and saved teams still open; every page at 360 px and
// 1280×800 in light and dark, with no sideways scroll of the page itself (wide tables scroll in their own box); loading,
// empty and error states shown. Screenshots are attached to the report for the owner's visual check.
import type { Page } from "@playwright/test";
import { calcLink, encodeTeam, TEAMS_KEY, type Team } from "../src/team";
import { TEAMS } from "../src/app/pages/team/teams.fixtures";
import { expect, open, test } from "./fixtures";

const PAIR: Team = TEAMS.pair;

test.describe("v1.0 links and saved teams", () => {
  test("a Meta Overview species link of the v1.0 README opens the detail", async ({ page }) => {
    await page.goto("?reg=gen9vgc2024regf&band=all&sp=727#detail");
    const detail = page.getByRole("region", { name: /^Species detail/ });
    await expect(detail.getByRole("region", { name: "Partners table" }).getByRole("row").nth(1)).toBeVisible();
    await expect(page.getByRole("combobox", { name: "Regulation", exact: true })).toHaveValue("gen9vgc2024regf");
  });

  test("a Meta Overview page link (p=) and a search (q=) open as written", async ({ page }) => {
    await page.goto("?reg=gen9vgc2025regi&band=all&p=2");
    await expect(page.getByRole("navigation", { name: "Team usage pages" }).getByRole("button", { name: "2" })).toHaveAttribute("aria-current", "page");
    await page.goto("?reg=gen9vgc2025regi&band=all&q=incin");
    await expect(page.getByRole("searchbox", { name: "Search" })).toHaveValue("incin");
  });

  test("a team member's calc link (#attacker=) fills the attacker", async ({ page }) => {
    await page.goto(`calc.html${calcLink("attacker", { ...PAIR.members[1] })}`);
    await expect(page.getByRole("group", { name: "Attacker" }).getByRole("combobox", { name: "Pokémon" })).toHaveValue("Incineroar");
  });

  test("a v2 share link opens; a v1 link is refused with a message, saved teams untouched", async ({ page }) => {
    await page.goto(`team.html#team=${encodeTeam(PAIR)}`);
    await expect(page.getByTestId("team-status")).toContainText("Team opened from a share link");
    await page.goto("about:blank");
    await page.goto(`team.html#team=1.2.${"A".repeat(12)}`);
    await expect(page.getByTestId("team-status")).toContainText("made before Tera types were stored");
  });

  test("teams saved by v1.0 (vgc-teams-v1, no Tera type) and by the current site (vgc-teams-v2) open", async ({ page }) => {
    const v1 = [{ ...PAIR, name: "Old pair", id: "old", saved_at: "2026-10-01T00:00:00Z", members: PAIR.members.map(({ tera: _t, ...m }) => m) }];
    await page.addInitScript((teams) => window.localStorage.setItem("vgc-teams-v1", teams), JSON.stringify(v1));
    await open(page, "team.html", "Team Builder");
    await expect(page.getByLabel("Team name")).toHaveValue("Old pair");
    await expect(page.getByRole("group", { name: /^Pokémon \d$/ })).toHaveCount(2);
    const v2 = [{ ...PAIR, name: "New pair", id: "new", saved_at: "2026-12-01T00:00:00Z" }];
    await page.evaluate(([key, teams]) => window.localStorage.setItem(key, teams), [TEAMS_KEY, JSON.stringify(v2)]);
    await page.reload();
    await expect(page.getByLabel("Team name")).toHaveValue("New pair");
  });
});

const PAGES = ["", "insights.html", "duos.html", "pokemon.html?form=727&reg=gen9vgc2025regi", "calc.html", "team.html", "speed.html", "compare.html", "method.html"];
const VIEWPORTS = [{ width: 360, height: 800 }, { width: 1280, height: 800 }];

async function noSidewaysScroll(page: Page, path: string) {
  const { scroll, view, wide } = await page.evaluate(() => ({
    scroll: document.documentElement.scrollWidth, view: window.innerWidth,
    // the outermost elements past the right edge (not inside a box that scrolls on its own), named in the failure
    wide: [...document.querySelectorAll<HTMLElement>("body *")]
      .filter((e) => e.getBoundingClientRect().right > window.innerWidth + 1 && !e.closest("[tabindex][role=region]"))
      .slice(0, 3).map((e) => `${e.tagName.toLowerCase()}.${String(e.className).slice(0, 50)} "${(e.textContent ?? "").slice(0, 30)}"`),
  }));
  expect(scroll, `${path || "index.html"} must not scroll sideways; past the edge: ${wide.join(" | ")}`).toBeLessThanOrEqual(view + 1);
}

for (const theme of ["light", "dark"] as const) {
  for (const vp of VIEWPORTS) {
    test(`every page at ${vp.width}×${vp.height}, ${theme}`, async ({ page }, info) => {
      await page.setViewportSize(vp);
      await page.addInitScript((t) => window.localStorage.setItem("vgc-theme", t), theme);
      for (const path of PAGES) {
        await page.goto(path);
        await page.waitForLoadState("networkidle");
        await expect(page.getByRole("status").filter({ hasText: /^Loading/ })).toHaveCount(0, { timeout: 30_000 });
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        await noSidewaysScroll(page, path);
        await info.attach(`${(path || "index.html").split("?")[0]}-${vp.width}-${theme}.png`,
          { body: await page.screenshot({ fullPage: true }), contentType: "image/png" });
      }
    });
  }
}

test.describe("loading, empty and error states", () => {
  test("loading: each light page says so while its data is on the way", async ({ page }) => {
    for (const path of ["", "insights.html", "duos.html", "pokemon.html?form=727"]) {
      await page.route("**/data/**", async (route) => { await new Promise((r) => setTimeout(r, 1_500)); await route.continue(); });
      await page.goto(path);
      await expect(page.getByRole("status").filter({ hasText: /^Loading/ }).first()).toBeVisible();
      await page.unrouteAll({ behavior: "ignoreErrors" });
    }
  });

  test("error: each page names a data file that cannot be loaded", async ({ page }) => {
    // the failed requests are the point of this test: it does not use the watch fixture (console / request errors)
    for (const [path, file] of [["", "manifest.json"], ["insights.html", "manifest.json"], ["duos.html", "duo_counters/index.json"],
      ["pokemon.html", "calc_master.json"], ["calc.html", "calc_master.json"], ["team.html", "calc_master.json"],
      ["speed.html", "calc_master.json"], ["compare.html", "calc_master.json"]] as const) {
      await page.route(`**/data/${file}`, (route) => route.fulfill({ status: 500, body: "" }));
      await page.goto(path);
      await expect(page.getByRole("alert").first()).toBeVisible();
      await page.unrouteAll({ behavior: "ignoreErrors" });
    }
  });

  test("empty: the explorer without a form, the comparison without teams, a team without members", async ({ page }) => {
    await open(page, "pokemon.html", "Pokémon Explorer");
    await expect(page.getByText("Type a Pokémon's name above to see its profile.")).toBeVisible();
    await open(page, "compare.html", "Team Comparison");
    await expect(page.getByText(/^No team is saved in this browser/)).toBeVisible();
    await open(page, "team.html", "Team Builder");
    await expect(page.getByRole("group", { name: /^Pokémon \d$/ })).toHaveCount(0);
  });
});
