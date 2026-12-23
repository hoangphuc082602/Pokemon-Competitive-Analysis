// Main journeys of the redesigned app (#180) on the real exported data, light pages first, then the engine pages (real
// Pyodide from jsDelivr). Figures checked against the Python engine are named with how they were checked.
import { expect, open, test } from "./fixtures";

test.describe("light pages", () => {
  test("Meta Overview: filters in the URL, a species detail, Back", async ({ page, watch }) => {
    await open(page, "", "Pokémon VGC Meta Overview");
    await page.getByRole("combobox", { name: "Regulation", exact: true }).selectOption("gen9vgc2025regi");
    await page.getByRole("combobox", { name: "Rating band", exact: true }).selectOption("1500_plus");
    await expect(page).toHaveURL(/reg=gen9vgc2025regi&band=1500_plus/);
    const usage = page.getByRole("region", { name: "Team usage table" });
    await usage.getByRole("row").nth(1).getByRole("link").click();
    await expect(page).toHaveURL(/sp=\d+/);
    const detail = page.getByRole("region", { name: /^Species detail/ });
    await expect(detail.getByRole("region", { name: "Partners table" }).getByRole("row").nth(1)).toBeVisible();
    await expect.poll(() => watch.pending.size, "files still loading").toBe(0);   // Back leaves the page: its views add no history entry
    await page.goBack();
    await expect(page).not.toHaveURL(/sp=/);
    expect(watch.pyodideRequests).toEqual([]);
  });

  test("Insights: every section loads", async ({ page, watch }) => {
    await open(page, "insights.html", "Insights");
    await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
    await expect(page.getByRole("alert")).toHaveCount(0);
    expect(watch.pyodideRequests).toEqual([]);
  });

  test("Duo counters: another band, its counters", async ({ page, watch }) => {
    await open(page, "duos.html", "Duo counters");
    await page.getByRole("combobox", { name: "Rating band", exact: true }).selectOption("1500_plus");
    await expect(page).toHaveURL(/band=1500_plus/);
    const duos = page.getByRole("region", { name: "Duo counters" });
    await duos.locator("summary").first().click();   // each duo opens its counters
    await expect(page.getByRole("region", { name: /^Top counters of / }).first().getByRole("row").nth(1)).toBeVisible();
    expect(watch.pyodideRequests).toEqual([]);
  });

  test("Pokémon explorer: search a form, its mechanics and observed figures, a band in the URL", async ({ page, watch }) => {
    await open(page, "pokemon.html", "Pokémon Explorer");
    await page.getByRole("combobox", { name: "Regulation", exact: true }).selectOption("gen9vgc2025regi");
    const search = page.getByRole("combobox", { name: "Pokémon" });
    await search.fill("incinero");
    await search.press("ArrowDown");
    await search.press("Enter");
    await expect(page).toHaveURL(/form=727&reg=gen9vgc2025regi/);
    await expect(page.getByRole("heading", { level: 2, name: "Incineroar" })).toBeVisible();
    await expect(page.getByText("Game mechanics from PokéAPI, not observed battle data.")).toBeVisible();
    const observed = page.getByRole("region", { name: "Observed in battles" });
    await expect(observed.getByText(/player-battles \(teams\) brought Incineroar/)).toBeVisible();
    const bandFile = page.waitForEvent("requestfinished", (r) => r.url().endsWith("/team_usage/gen9vgc2025regi__1500_plus.json"));
    await observed.getByRole("combobox", { name: "Rating band", exact: true }).selectOption("1500_plus");
    await expect(page).toHaveURL(/band=1500_plus/);
    await bandFile;   // leaving earlier would cancel it (a watch error)
    await page.goto("pokemon.html?form=999999");
    await expect(page.getByRole("alert")).toContainText("No form “999999” in the game data");
    expect(watch.pyodideRequests).toEqual([]);
  });
});

test.describe("engine pages", () => {
  test("damage calc: the default attack gives the Python engine's figures, swap and back", async ({ page }) => {
    await open(page, "calc.html", "Damage Calculator");
    const result = page.getByRole("region", { name: "Result" });
    // Abomasnow (Snow Warning, Hardy, no EVs) Avalanche into Incineroar (Blaze, Hardy, no EVs), Champions Reg M-A:
    // calc_facade.calculate on the same request gives 17–21 of 170 HP (checked with the repo's Python, #180)
    await expect(result).toContainText("17–21 damage of Incineroar's 170 HP", { timeout: 90_000 });
    await expect(result).toContainText("10–12.4%");
    await page.getByRole("button", { name: "⇄ Swap attacker and defender" }).click();
    await expect(result).toContainText("of Abomasnow's");
    await page.getByRole("button", { name: "⇄ Swap attacker and defender" }).click();
    await expect(result).toContainText("17–21 damage of Incineroar's 170 HP");
  });

  test("team builder: build, save, share, analyse and suggest; the link reopens the team", async ({ page, watch }) => {
    await open(page, "team.html", "Team Builder");
    await page.getByRole("button", { name: "Add Pokémon" }).click();
    await page.getByRole("button", { name: "Add Pokémon" }).click();
    await page.getByLabel("Team name").fill("E2E pair");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(page.getByTestId("team-status")).toContainText(/saved/i);
    await page.getByRole("button", { name: "Share link" }).click();
    const link = await page.getByRole("textbox", { name: "Share link" }).inputValue();
    expect(link).toMatch(/\/Pokemon-Competitive-Analysis\/team\.html#team=2\./);
    expect(watch.pyodideRequests).toEqual([]);   // nothing asked of the engine yet
    await page.getByRole("button", { name: "Analyse and suggest" }).click();
    await expect(page.getByTestId("team-analysis")).toBeVisible({ timeout: 90_000 });
    await expect(page.getByTestId("synergy")).toHaveText(/^-?\d+$/);
    await expect(page.getByRole("list", { name: "Candidates" }).or(page.getByText(/^No candidate left with n/))).toBeVisible();
    await page.goto(link);
    await expect(page.getByTestId("team-status")).toContainText("Team opened from a share link");
    await expect(page.getByRole("group", { name: /^Pokémon \d$/ })).toHaveCount(2);
  });

  test("speed analyzer: engine only on request, then the comparison", async ({ page, watch }) => {
    await open(page, "speed.html", "Speed Analyzer");
    expect(watch.pyodideRequests).toEqual([]);
    await page.getByRole("button", { name: "Compare Speed" }).click();
    await expect(page.getByRole("heading", { level: 2, name: /Speed at level 50$/ })).toBeVisible({ timeout: 90_000 });
    await expect(page.getByRole("region", { name: "Speed against the regulation, by assumed spread" }).getByRole("row")).toHaveCount(5);
    expect(watch.pyodideRequests.length).toBeGreaterThan(0);
  });

  test("team comparison: two share links side by side, no winner", async ({ page }) => {
    const links: string[] = [];
    for (const n of [1, 2]) {
      await page.goto("team.html");   // a fresh, empty team: nothing is saved in this browser profile
      for (let i = 0; i < n; i++) await page.getByRole("button", { name: "Add Pokémon" }).click();
      await page.getByRole("button", { name: "Share link" }).click();
      links.push(await page.getByRole("textbox", { name: "Share link" }).inputValue());
    }
    await open(page, "compare.html", "Team Comparison");
    for (const [i, t] of (["Team A", "Team B"] as const).entries()) {
      const box = page.getByRole("group", { name: t });
      await box.getByLabel("Or a team link").fill(links[i]);
      await box.getByRole("button", { name: `Open link as ${t}` }).click();
    }
    await page.getByRole("button", { name: "Compare teams" }).click();
    const side = page.getByRole("region", { name: "Side by side" });
    await expect(side.getByRole("row").nth(1)).toHaveText("Pokémon12", { timeout: 90_000 });
    await expect(page.getByText(/does not say which team would win/)).toBeVisible();
  });
});
