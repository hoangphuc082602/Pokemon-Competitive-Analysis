// Smogon usage section of the Meta page (#204) on fixture data: the exported files change every month, these do not.
import { expect, open, test } from "./fixtures";
import type { Page } from "@playwright/test";

const HEADING = "Pokémon VGC Meta Overview";
const PATH = "smogon_usage/fixture__2026-11.json";
const ENTRY = { regulation: "fixture", label: "Fixture Reg", month: "2026-11", path: PATH, rows: 2, bytes: 1 };
const FILE = { regulation: "fixture", label: "Fixture Reg", month: "2026-11", cutoff: 1500, battles: 5000, min_raw_count: 100, rows: [
  { name: "Sneasler", raw_count: 1200, usage: 0.5, items: [{ id: "whiteherb", name: "white-herb", share: 0.75 }],
    moves: [{ id: "fakeout", name: "fake-out", share: 0.9 }, { id: "protect", name: "protect", share: 0.4 }] },
  { name: "Garchomp", raw_count: 100, usage: 0.25, items: [], moves: [] }] };

/** The real export with the fixture as its only Smogon usage (or none). */
async function serve(page: Page, entries: unknown[]) {
  await page.route("**/data/manifest.json", async (route) => {
    const manifest = await (await route.fetch()).json() as { datasets: Record<string, unknown> };
    manifest.datasets.smogon_usage = entries;
    await route.fulfill({ json: manifest });
  });
}
const section = (page: Page) => page.getByRole("region", { name: "Smogon usage", exact: true });

test("Smogon usage: items and moves with their share, named with source, month and n", async ({ page, watch }) => {
  await serve(page, [ENTRY]);
  await page.route(`**/data/${PATH}`, (route) => route.fulfill({ json: FILE }));
  await open(page, "", HEADING);
  await expect(section(page).getByTestId("smogon-source")).toContainText("Smogon usage ≥1500 · 2026-11 · n=5,000 battles (all ratings)");
  const rows = section(page).getByRole("region", { name: "Smogon usage table" }).getByRole("row");
  await expect(rows).toHaveCount(3);
  await expect(rows.nth(1).getByRole("cell")).toHaveText(["1", "Sneasler", "50.0%", "1,200", "White-Herb 75.0%", "Fake-Out 90.0%, Protect 40.0%"]);
  await expect(rows.nth(2).getByRole("cell")).toHaveText(["2", "Garchomp", "25.0%", "100", "—", "—"]);
  expect(watch.pyodideRequests).toEqual([]);
});

test("Smogon usage: empty without an exported month", async ({ page, watch }) => {
  await serve(page, []);
  await open(page, "", HEADING);
  await expect(section(page).getByRole("status")).toHaveText("No Smogon usage has been exported yet.");
  expect(watch.pyodideRequests).toEqual([]);
});

test("Smogon usage: a damaged file is an error of this section only", async ({ page, watch }) => {
  await serve(page, [ENTRY]);
  await page.route(`**/data/${PATH}`, (route) => route.fulfill({ json: { ...FILE, month: "2026-10" } }));
  await open(page, "", HEADING);
  await expect(section(page).getByRole("alert")).toContainText("Could not load Smogon usage");
  await expect(page.getByRole("region", { name: "Team usage table" })).toBeVisible();
  expect(watch.pyodideRequests).toEqual([]);
});
