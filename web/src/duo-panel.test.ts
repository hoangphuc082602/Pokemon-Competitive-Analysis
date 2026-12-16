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

  const entry = (regulation: string, rating_band: string) =>
    ({ regulation, rating_band, path: `duo_counters/${regulation}__${rating_band}.json`, duos: 2, bytes: 1 });
  const INDEX: DuoIndex = { weights: {}, weights_version: "v1", verdict: "x",
    files: [entry("regNew", "all"), entry("regNew", "1500_plus"), entry("regOther", "below_1200")] };
  const settle = () => new Promise((r) => setTimeout(r, 0));
  /** The panel on an empty page, with every URL it asks for; `index` is called at each index request. */
  const mount = (index: () => DuoIndex = () => INDEX) => {
    const urls: string[] = [];
    const root = document.createElement("section");
    const update = mountDuoPanel(root, { manifest: { snapshot_date: "d", regulations: [] } as unknown as Manifest, master: MASTER,
      base: "", fetchJson: async (u) => {
        urls.push(u);
        if (u.endsWith("index.json")) return index();
        const f = INDEX.files.find((x) => x.path === u)!;
        return { ...FILE, regulation: f.regulation, rating_band: f.rating_band };
      } });
    const [reg, band] = [...root.querySelectorAll("select")];
    const pick = (select: HTMLSelectElement, value: string) => { select.value = value; select.dispatchEvent(new Event("change")); };
    return { root, update, urls, reg, band, pick, button: root.querySelector("button")! };
  };
  const values = (select: HTMLSelectElement) => [...select.options].map((o) => o.value);

  it("fills the pickers from the index before the check, and loads a duo file only when asked", async () => {
    const { root, update, urls, reg, band, button } = mount();
    update(team(727));
    await settle();
    expect([values(reg), values(band)]).toEqual([["regNew", "regOther"], ["all", "1500_plus"]]);
    expect(urls).toEqual(["duo_counters/index.json"]);
    button.click();
    await settle();
    expect(urls).toEqual(["duo_counters/index.json", "duo_counters/regNew__all.json"]);
    expect(root.querySelector("tbody")!.textContent).toContain("Incineroar");
  });

  it("checks the regulation and band picked before the check", async () => {
    const { urls, reg, band, pick, button } = mount();
    await settle();
    pick(reg, "regOther");
    await settle();
    expect(values(band)).toEqual(["below_1200"]);
    expect(urls).toEqual(["duo_counters/index.json"]);
    button.click();
    await settle();
    expect(urls.slice(1)).toEqual(["duo_counters/regOther__below_1200.json"]);
  });

  it("says when the index cannot be loaded, and the button retries", async () => {
    let calls = 0;
    const { root, reg, button } = mount(() => { if (calls++ === 0) throw new Error("HTTP 503"); return INDEX; });
    await settle();
    expect(root.querySelector("[role=status]")!.textContent).toContain("HTTP 503");
    expect(button.disabled).toBe(false);
    button.click();
    await settle();
    expect(values(reg)).toEqual(["regNew", "regOther"]);
    expect(root.querySelector("[role=status]")!.textContent).toContain("most frequent opposing duos");
  });
});
