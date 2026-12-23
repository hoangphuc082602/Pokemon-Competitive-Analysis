// The ⓘ tips of the Meta Overview (#212), the damage calc (#214) and the team builder (#213): opened and closed by keyboard and pointer, inside the window on a phone, and
// each "Details" link opens method.html at its own section.
import { expect, open, test } from "./fixtures";

const HEADING = "Pokémon VGC Meta Overview";
const DETAIL = "?reg=gen9vgc2025regi&band=all&sp=727";
const TIPS: [title: string, anchor: string][] = [["Team usage", "usage"], ["Most frequent partners", "partners"],
  ["Team-level matchups", "matchups"], ["Monthly usage", "trend"], ["Tera", "tera"], ["Smogon usage", "smogon-usage"]];

test("keyboard: Enter and Space open, Escape closes with focus back, Tab reaches the link and then leaves", async ({ page }) => {
  await open(page, "", HEADING);
  const tip = page.getByRole("button", { name: "About Team usage" });
  const details = page.getByRole("link", { name: "Details: Team usage" });
  await expect(tip).toHaveAccessibleDescription(/^Usage is the share of teams/);
  await tip.focus();
  await page.keyboard.press("Enter");
  await expect(details).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(details).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(details).toBeHidden();
  await expect(tip).toBeFocused();
  await page.keyboard.press("Space");
  await expect(details).toBeVisible();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(details).toBeHidden();
});

test("pointer: a click opens, a second click or a click outside closes", async ({ page }) => {
  await open(page, "", HEADING);
  const tip = page.getByRole("button", { name: "About Team usage" });
  const details = page.getByRole("link", { name: "Details: Team usage" });
  await tip.click();
  await expect(details).toBeVisible();
  await tip.click();
  await expect(details).toBeHidden();
  await tip.click();
  await page.getByRole("heading", { level: 1 }).click();
  await expect(details).toBeHidden();
});

test("at 360 px every open tip stays inside the window", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await open(page, DETAIL, HEADING);
  for (const [title] of TIPS) {
    await page.getByRole("button", { name: `About ${title}`, exact: true }).click();
    const link = page.getByRole("link", { name: `Details: ${title}`, exact: true });
    await expect(link).toBeVisible();
    const box = (await link.locator("..").boundingBox())!;
    expect(box.x, title).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width, title).toBeLessThanOrEqual(360);
    expect(await page.evaluate(() => document.documentElement.scrollWidth), title).toBeLessThanOrEqual(360);
  }
});

test("damage calc: at 360 px both tips stay inside the window; Details opens the method page's section", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await open(page, "calc.html", "Damage Calculator");
  for (const title of ["KO chances", "Damage Calculator"]) {
    await page.getByRole("button", { name: `About ${title}`, exact: true }).click();
    const link = page.getByRole("link", { name: `Details: ${title}`, exact: true });
    await expect(link).toBeVisible();
    const box = (await link.locator("..").boundingBox())!;
    expect(box.x, title).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width, title).toBeLessThanOrEqual(360);
    expect(await page.evaluate(() => document.documentElement.scrollWidth), title).toBeLessThanOrEqual(360);
  }
  await page.waitForLoadState("networkidle");
  await page.getByRole("link", { name: "Details: Damage Calculator", exact: true }).click();
  await expect(page).toHaveURL(/\/method\.html#damage-calc$/);
  await expect(page.getByRole("heading", { level: 2, name: "Damage Calculator" })).toBeFocused();
});

test("team builder: at 360 px every tip stays inside the window; Details opens the method page's section", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await open(page, "team.html", "Team Builder");
  await page.getByRole("button", { name: "Add Pokémon" }).click();
  await page.getByRole("button", { name: "Analyse and suggest" }).click();
  await expect(page.getByTestId("team-analysis")).toBeVisible({ timeout: 90_000 });
  await page.getByRole("button", { name: "Check the team" }).click();
  for (const title of ["Speed tiers", "Roles", "Type weaknesses and resistances", "Synergy score", "Suggestion scores", "Duo counter ranking"]) {
    await page.getByRole("button", { name: `About ${title}`, exact: true }).click();
    const link = page.getByRole("link", { name: `Details: ${title}`, exact: true });
    await expect(link).toBeVisible();
    const box = (await link.locator("..").boundingBox())!;
    expect(box.x, title).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width, title).toBeLessThanOrEqual(360);
    expect(await page.evaluate(() => document.documentElement.scrollWidth), title).toBeLessThanOrEqual(360);
  }
  await page.waitForLoadState("networkidle");
  await page.getByRole("link", { name: "Details: Duo counter ranking", exact: true }).click();
  await expect(page).toHaveURL(/\/method\.html#team-duos$/);
  await expect(page.getByRole("heading", { level: 3, name: "Against the meta duos" })).toBeFocused();
});

test("each Details link opens the method page at its section, without the engine", async ({ page, watch }) => {
  for (const [title, anchor] of TIPS) {
    await open(page, DETAIL, HEADING);
    await page.waitForLoadState("networkidle");   // leaving earlier would cancel the data requests (a watch error)
    await page.getByRole("button", { name: `About ${title}`, exact: true }).click();
    await page.getByRole("link", { name: `Details: ${title}`, exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`/method\\.html#${anchor}$`));
    const heading = page.locator(`#${anchor}`).getByRole("heading", { name: title, exact: true });
    await expect(heading).toBeFocused();
    await expect(heading).toBeInViewport();
  }
  expect(watch.pyodideRequests).toEqual([]);
});
