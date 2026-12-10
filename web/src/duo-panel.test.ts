// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import type { Manifest } from "./data";
import type { DuoCounter, DuoCounterFile, DuoIndex } from "./duo-counters";
import { coverageRows, mountDuoPanel } from "./duo-panel";
import { MASTER } from "./recommend.fixtures";
import type { Team } from "./team";

const c = (species_id: number, poke_id: number | null, pool = true): DuoCounter => ({
  species_id, poke_id, label: `#${species_id}`, pool, band: "all", n: 150, win_rate: 0.55, expected_win_rate: 0.5,
  win_rate_vs_expected: 0.05, score: 0.01, type_value: null });

// Urshifu-Rapid-Strike (10191) is a top-5 counter of duo 1 only; Incineroar has data against both duos, ranked 6th on duo 2
const FILE: DuoCounterFile = {
  regulation: "regNew", rating_band: "all", min_n: 100, top_k: 5, weights: { type: 0, shrink_n: 10000 },
  weights_version: "v1", species: { Incineroar: 727, Urshifu: 892 },
  duos: [
    { a: { species_id: 1, poke_id: 1, label: "Aa" }, b: { species_id: 2, poke_id: 2, label: "Bb" }, duo_battles: 900,
      counters: [c(892, 10191), c(727, 727)], type_only: [] },
    { a: { species_id: 1, poke_id: 1, label: "Aa" }, b: { species_id: 3, poke_id: 3, label: "Cc" }, duo_battles: 500,
      counters: [c(10, 10), c(11, 11), c(12, 12), c(13, 13), c(14, 14), c(727, 727), c(892, null)], type_only: [] },
  ],
};
const team = (...ids: number[]): Team => ({ name: "t", members: ids.map((poke_id) => ({ poke_id }) as Team["members"][number]) });
const cells = (rows: HTMLElement[]) => [...rows[0].querySelectorAll("tbody tr")].map((r) =>
  [...r.querySelectorAll("td")].map((td) => td.textContent));

describe("duo panel", () => {
  it("lists each member's top-5 duos, most first, on the exact form; unseen species named apart", () => {
    const rows = coverageRows(FILE, MASTER, team(727, 10191, 1000));
    const got = cells(rows);
    // ties on top-5 duos: more duos with data first
    expect(got.map((r) => [r[0], r[1], r[3]])).toEqual([["Incineroar", "1 of 2", "2 of 2"],
      ["Urshifu-Rapid-Strike", "1 of 2", "1 of 2"]]);
    expect(got[1][2]).toContain("Aa + Bb (#1");
    expect(got[0][2]).toContain("Aa + Bb (#2");            // Urshifu, another species, ranks ahead of it
    expect(got[0][2]).not.toContain("Aa + Cc");            // 6th on duo 2
    expect(rows.at(-1)!.textContent).toContain("Gholdengo");
    expect(rows[1].textContent).toContain("+ 0 × type matchup");   // the score's type term and its scope (#104)
    expect(rows[1].textContent).toContain("no held items");
  });

  it("loads the index and the file only when asked", async () => {
    const urls: string[] = [];
    const index: DuoIndex = { weights: {}, weights_version: "v1", verdict: "x",
      files: [{ regulation: "regNew", rating_band: "all", path: "duo_counters/regNew__all.json", duos: 2, bytes: 1 }] };
    const root = document.createElement("section");
    const update = mountDuoPanel(root, { manifest: { snapshot_date: "d", regulations: [] } as unknown as Manifest, master: MASTER,
      base: "", fetchJson: async (u) => { urls.push(u); return u.endsWith("index.json") ? index : FILE; } });
    update(team(727));
    expect(urls).toEqual([]);
    root.querySelector("button")!.click();
    await new Promise((r) => setTimeout(r, 0));
    await new Promise((r) => setTimeout(r, 0));
    expect(urls).toEqual(["duo_counters/index.json", "duo_counters/regNew__all.json"]);
    expect(root.querySelector("tbody")!.textContent).toContain("Incineroar");
  });
});
