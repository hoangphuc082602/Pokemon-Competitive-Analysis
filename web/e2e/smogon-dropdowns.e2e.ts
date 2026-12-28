// Item and move lists by Smogon usage (#209) in the damage calc and the team builder, on fixture data: the exported files
// change every month, these do not.
import type { Locator, Page } from "@playwright/test";
import { expect, open, test } from "./fixtures";

const REG = "gen9championsvgc2026regm-a";
const PATH = "smogon_usage/fixture__2026-11.json";
const FILE = { regulation: REG, label: "Fixture Reg", month: "2026-11", cutoff: 1500, battles: 5000, min_raw_count: 100, rows: [
  { name: "Abomasnow", raw_count: 1200, usage: 0.5,
    items: [{ id: "sitrusberry", name: "sitrus-berry", share: 0.5 }, { id: "nothing", name: null, share: 0.3 }, { id: "abilityshield", name: "ability-shield", share: 0.15 },
      { id: "focussash", name: "focus-sash", share: 0.05 }],
    moves: [{ id: "protect", name: "protect", share: 0.95 }, { id: "woodhammer", name: "wood-hammer", share: 0.8 }, { id: "blizzard", name: "blizzard", share: 0.6 }] }] };

async function serve(page: Page, entries: unknown[], file: unknown = FILE) {
  await page.route("**/data/manifest.json", async (route) => {
    const manifest = await (await route.fetch()).json() as { datasets: Record<string, unknown> };
    manifest.datasets.smogon_usage = entries;
    await route.fulfill({ json: manifest });
  });
  await page.route(`**/data/${PATH}`, (route) => route.fulfill({ json: file }));
}
const ENTRY = { regulation: REG, label: "Fixture Reg", month: "2026-11", path: PATH, rows: 1, bytes: 1 };
const group = (page: Page, name: string) => page.getByRole("group", { name, exact: true });
const options = (box: Locator, label: string) => box.getByRole("combobox", { name: label, exact: true }).locator("option").allTextContents();
const sorted = (list: string[]) => [...list].sort((a, b) => a.localeCompare(b));
const SOURCE = "Smogon usage ≥1500 · 2026-11 · n=1,200 (all ratings)";

/** Ability Shield is in the game data but not allowed in Reg M-A: a used item the regulation filters out. */
async function expectUsage(box: Locator, move: string) {
  await expect(box.getByTestId("smogon-source")).toHaveText(SOURCE);
  const items = await options(box, "Item");
  expect(items.slice(0, 3)).toEqual(["— no item —", "Sitrus-Berry · 50.0%", "Focus-Sash · 5.0%"]);
  expect(items.slice(3).join()).not.toMatch(/%|Ability-Shield|Sitrus-Berry|Focus-Sash/);
  const moves = (await options(box, move)).filter((m) => m !== "—");
  expect(moves.slice(0, 2)).toEqual(["Wood-Hammer (Grass, 120, physical) · 80.0%", "Blizzard (Ice, 110, special) · 60.0%"]);
  expect(moves.slice(2).join()).not.toContain("%");
  expect(moves.slice(2)).toEqual(sorted(moves.slice(2)));
}
async function expectUsualOrder(box: Locator, move: string) {
  expect((await options(box, "Item")).join()).not.toContain("%");
  const moves = (await options(box, move)).filter((m) => m !== "—");
  expect(moves.length).toBeGreaterThan(5);
  expect(moves).toEqual(sorted(moves));
  expect(moves.join()).not.toContain("%");
}

test("damage calc: order and share with data, the usual order for a Pokémon without", async ({ page, watch }) => {
  await serve(page, [ENTRY]);
  await open(page, "calc.html", "Damage Calculator");
  await page.getByLabel("Regulation").selectOption(REG);
  const attacker = group(page, "Attacker");
  await expectUsage(attacker, "Move");
  await expect(group(page, "Defender").getByTestId("smogon-source")).toHaveCount(0);
  await attacker.getByRole("combobox", { name: "Pokémon" }).fill("garchomp");
  await attacker.getByRole("option", { name: "Garchomp", exact: true }).click();
  await expect(attacker.getByTestId("smogon-source")).toHaveCount(0);
  await expectUsualOrder(attacker, "Move");
  expect(watch.errors).toEqual([]);
});

test("team builder: order and share with data, the usual order in a regulation without", async ({ page, watch }) => {
  await serve(page, [ENTRY]);
  await open(page, "team.html", "Team Builder");
  const team = page.getByRole("region", { name: "Team", exact: true });
  await team.getByLabel("Regulation").selectOption(REG);
  await page.getByRole("button", { name: "Add Pokémon" }).click();
  const slot = group(page, "Pokémon 1");
  await slot.getByRole("combobox", { name: "Pokémon" }).fill("abomasnow");
  await slot.getByRole("option", { name: "Abomasnow", exact: true }).click();
  await expectUsage(slot, "Move 1");
  await team.getByLabel("Regulation").selectOption("gen9vgc2025regh");
  await expect(slot.getByTestId("smogon-source")).toHaveCount(0);
  await expectUsualOrder(slot, "Move 1");
  expect(watch.errors).toEqual([]);
});

test("a damaged file: the usual order with a note", async ({ page }) => {
  await serve(page, [ENTRY], { ...FILE, month: "2026-10" });
  await open(page, "calc.html", "Damage Calculator");
  await page.getByLabel("Regulation").selectOption(REG);
  await expect(group(page, "Attacker").getByTestId("smogon-source")).toHaveText("Smogon usage could not be loaded: usual order.");
  await expectUsualOrder(group(page, "Attacker"), "Move");
});
