// Pokémon sprites (#215) in the damage calc, the team builder and the Speed analyzer. The image host is answered here (fixtures.ts), so CI does
// not depend on it; the test of a failing image does not use the watch fixture (the browser logs the failure).
import type { Page } from "@playwright/test";
import { SPRITE_HOST } from "../src/components/pokemon-editor/Sprite";
import { expect, open, SPRITE_RESPONSE, test } from "./fixtures";

const attacker = (page: Page) => page.getByRole("group", { name: "Attacker" });
const sprite = (page: Page, name: string) => attacker(page).getByRole("img", { name, exact: true });
const loaded = (img: ReturnType<typeof sprite>) => expect.poll(() => img.evaluate((e) => (e as HTMLImageElement).naturalWidth)).toBeGreaterThan(0);

test("a default form and its Mega each show their own sprite, in the picker and in the slot", async ({ page, watch }) => {
  await open(page, "calc.html", "Damage Calculator");
  await expect(sprite(page, "Abomasnow")).toHaveAttribute("src", /\/460\.png$/);
  await loaded(sprite(page, "Abomasnow"));
  const search = attacker(page).getByRole("combobox", { name: "Pokémon" });
  await search.fill("abomasnow mega");
  const row = attacker(page).getByRole("option", { name: /^Abomasnow-Mega/ });
  await expect(row.locator("img")).toHaveAttribute("src", /\/10060\.png$/);
  expect(await row.locator("img").boundingBox()).toMatchObject({ width: 32, height: 32 });
  await row.click();
  await expect(sprite(page, "Abomasnow-Mega")).toHaveAttribute("src", /\/10060\.png$/);
  await loaded(sprite(page, "Abomasnow-Mega"));
  expect(watch.errors).toEqual([]);
});

test("team builder: a chosen slot shows its sprite", async ({ page, watch }) => {
  await open(page, "team.html", "Team Builder");
  await page.getByRole("button", { name: "Add Pokémon" }).click();
  const img = page.getByRole("group", { name: "Pokémon 1" }).getByRole("img");
  await expect(img).toHaveAttribute("alt", /\w/);
  await expect(img).toHaveAttribute("src", /\/\d+\.png$/);
  await loaded(img);
  expect(await img.boundingBox()).toMatchObject({ width: 64, height: 64 });
  expect(watch.errors).toEqual([]);
});

test("the calc's defender and the Speed analyzer show theirs", async ({ page }) => {
  await open(page, "calc.html", "Damage Calculator");
  await loaded(page.getByRole("group", { name: "Defender" }).getByRole("img", { name: "Incineroar", exact: true }));
  await open(page, "speed.html", "Speed Analyzer");
  await loaded(page.getByRole("group", { name: "Your Pokémon" }).getByRole("img"));
});

test("the picker asks only for the sprites near the visible rows", async ({ page }) => {
  const asked = new Set<string>();
  page.on("request", (r) => { if (r.url().startsWith(SPRITE_HOST)) asked.add(r.url()); });
  await open(page, "calc.html", "Damage Calculator");
  await attacker(page).getByRole("combobox", { name: "Pokémon" }).click();
  const rows = attacker(page).getByRole("option");
  await loaded(rows.first().locator("img"));
  expect(await rows.count()).toBeGreaterThan(150);
  let seen = -1;   // counted once no further request comes
  await expect.poll(() => { const still = seen === asked.size; seen = asked.size; return still; }, { intervals: [500] }).toBe(true);
  expect(asked.size).toBeLessThan((await rows.count()) / 2);
});

for (const outcome of ["arrives", "fails"] as const) {
  test(`no layout shift when the image ${outcome}`, async ({ page }) => {
    let release = () => {};
    const held = new Promise<void>((r) => { release = r; });
    await page.route(`${SPRITE_HOST}**`, async (route) => {
      await held;
      await (outcome === "arrives" ? route.fulfill(SPRITE_RESPONSE) : route.fulfill({ status: 404, body: "" }));
    });
    await open(page, "calc.html", "Damage Calculator");
    await expect(page.getByRole("region", { name: "Result" })).toContainText("damage of", { timeout: 90_000 });   // the page above has settled
    await attacker(page).getByRole("combobox", { name: "Pokémon" }).click();
    const rows = attacker(page).getByRole("option");
    const boxes = () => Promise.all([sprite(page, "Abomasnow"), attacker(page), rows.nth(0), rows.nth(1)].map((l) => l.boundingBox()));
    const before = await boxes();
    expect(before[0]).toMatchObject({ width: 64, height: 64 });
    release();
    if (outcome === "arrives") {
      await loaded(sprite(page, "Abomasnow"));
      await loaded(rows.nth(1).locator("img"));
    } else {
      await expect(attacker(page).locator("span[role=img]")).toHaveAccessibleName("Abomasnow");
      await expect(rows.nth(1).locator("span[aria-hidden=true]")).toBeVisible();
    }
    expect(await boxes()).toEqual(before);
  });
}
