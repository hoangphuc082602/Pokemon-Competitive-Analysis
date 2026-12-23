// @vitest-environment jsdom
// "Against the meta duos" in React (#170): v1.0's duo-panel.test.ts moved here, and the v1.0 reading of a real duo file.
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { Manifest } from "../../../data";
import type { DuoCounter, DuoCounterFile, DuoIndex } from "../../../duo-counters";
import { MASTER } from "../../../recommend.fixtures";
import { manifestFixture } from "../../../services/manifest.fixtures";
import type { Team } from "../../../team";
// the duo file v1.0 was read on, frozen with that reading: a data rebuild (public/data) must not change this test
import duoFile from "./v1-duos.fixture.json";
import duoIndex from "../../../../public/data/duo_counters/index.json";
import raw from "../calc/calc-master.fixture.json";
import { DuoPanel, duoCoverage } from "./DuoPanel";
import { DUO } from "./teams.fixtures";
import { parseTeamMaster } from "./TeamPage";
import v1 from "./v1-team.json";

afterEach(cleanup);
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

describe("duo coverage", () => {
  it("lists each member's top-5 duos, most first, on the exact form; unseen species named apart", () => {
    const { rows, unseen } = duoCoverage(FILE, MASTER, team(727, 10191, 1000));
    // ties on top-5 duos: more duos with data first
    expect(rows.map((r) => [r.name, r.topCount, r.withData])).toEqual([["Incineroar", 1, 2], ["Urshifu-Rapid-Strike", 1, 1]]);
    expect(rows[1].top[0].text).toContain("Aa + Bb (#1");
    expect(rows[0].top[0].text).toContain("Aa + Bb (#2");            // Urshifu, another species, ranks ahead of it
    expect(rows[0].top.map((t) => t.text).join()).not.toContain("Aa + Cc");   // 6th on duo 2
    expect(unseen).toEqual(["Gholdengo"]);
  });
});

const entry = (regulation: string, rating_band: string) =>
  ({ regulation, rating_band, path: `duo_counters/${regulation}__${rating_band}.json`, duos: 2, bytes: 1 });
const INDEX: DuoIndex = { weights: {}, weights_version: "v1", verdict: "x",
  files: [entry("regNew", "all"), entry("regNew", "1500_plus"), entry("regOther", "below_1200")] };

function mount(index: () => DuoIndex = () => INDEX, members = team(727)) {
  const urls: string[] = [];
  const fetchJson = async (u: string) => {
    urls.push(u);
    if (u.endsWith("index.json")) return index();
    const f = INDEX.files.find((x) => x.path === u)!;
    return { ...FILE, regulation: f.regulation, rating_band: f.rating_band };
  };
  render(<DuoPanel manifest={{ snapshot_date: "d", population: "completed VGC battles; x", regulations: [] } as unknown as Manifest} master={MASTER} base="" fetchJson={fetchJson} team={members} />);
  return { urls };
}
const values = (label: string) => [...(screen.getByLabelText(label) as HTMLSelectElement).options].map((o) => o.value);

describe("duo panel", () => {
  it("fills the pickers from the index before the check, and loads a duo file only when asked", async () => {
    const { urls } = mount();
    await waitFor(() => expect(values("Regulation")).toEqual(["regNew", "regOther"]));
    expect(values("Rating band")).toEqual(["all", "1500_plus"]);
    expect(urls).toEqual(["duo_counters/index.json"]);
    fireEvent.click(screen.getByRole("button", { name: "Check the team" }));
    await waitFor(() => expect(screen.getByRole("region", { name: "Against the meta duos" }).textContent).toContain("Incineroar"));
    expect(urls).toEqual(["duo_counters/index.json", "duo_counters/regNew__all.json"]);
  });

  it("checks the regulation and band picked before the check", async () => {
    const { urls } = mount();
    await waitFor(() => expect(values("Regulation")).toHaveLength(2));
    fireEvent.change(screen.getByLabelText("Regulation"), { target: { value: "regOther" } });
    expect(values("Rating band")).toEqual(["below_1200"]);
    expect(urls).toEqual(["duo_counters/index.json"]);
    fireEvent.click(screen.getByRole("button", { name: "Check the team" }));
    await waitFor(() => expect(urls.slice(1)).toEqual(["duo_counters/regOther__below_1200.json"]));
  });

  it("says when the index cannot be loaded, and the button retries", async () => {
    let calls = 0;
    mount(() => { if (calls++ === 0) throw new Error("HTTP 503"); return INDEX; });
    expect((await screen.findByRole("alert")).textContent).toBe("Duo data unavailable: HTTP 503");
    fireEvent.click(screen.getByRole("button", { name: "Check the team" }));
    await waitFor(() => expect(values("Regulation")).toEqual(["regNew", "regOther"]));
  });

  it("asks for members when the team is empty", async () => {
    mount(() => INDEX, team());
    await waitFor(() => expect(values("Regulation")).toHaveLength(2));   // the button is disabled until the index is in
    fireEvent.click(screen.getByRole("button", { name: "Check the team" }));
    expect(await screen.findByText("Add Pokémon to the team to see how they fare against these duos.")).toBeTruthy();
  });

  it("shows the same duos, counters and n as v1.0 on a real duo file; one scope line, one caveat, the score in the ⓘ", async () => {
    const master = parseTeamMaster(structuredClone(raw));
    const manifest = { ...manifestFixture([{ id: DUO.regulation, label: "Champions Reg M-A 2026" }]), snapshot_date: "2026-10-14", population: "completed VGC battles; unit = player-battle" } as unknown as Manifest;
    const fetchJson = async (u: string): Promise<unknown> => structuredClone(u.endsWith("index.json") ? duoIndex
      : u === `duo_counters/${DUO.regulation}__${DUO.band}.json` ? duoFile : Promise.reject(new Error(`${u}: not in this test`)));
    render(<DuoPanel manifest={manifest} master={master} base="" fetchJson={fetchJson} team={DUO.team} />);
    await waitFor(() => expect(values("Rating band")).toContain(DUO.band));
    fireEvent.change(screen.getByLabelText("Rating band"), { target: { value: DUO.band } });
    fireEvent.click(screen.getByRole("button", { name: "Check the team" }));
    const table = await screen.findByRole("table");
    const text = (e: Element) => (e.textContent ?? "").replace(/\s+/g, " ").trim();
    expect([[...table.querySelectorAll("tr")].map((r) => [...r.children].map(text))]).toEqual(v1.duos.tables);
    expect([...screen.getByTestId("duos").querySelectorAll("p")].map(text)).toEqual([
      "Champions Reg M-A 2026, 1200–1399 · 8 most frequent opposing duos, n ≥ 100 player-battles each · completed VGC battles · Showdown replays, snapshot 2026-10-14",
      "Associations, not proof of a counter; on held-out weeks this ranking did worse than popularity.",
      v1.duos.notes[2],   // the members without data; notes[1], the scope note, is on method.html (MethodPage.test.tsx)
    ]);
    const tip = screen.getByRole("button", { name: "About Duo counter ranking" });
    expect(document.getElementById(tip.getAttribute("aria-describedby")!)!.textContent).toContain("+ 0 × type matchup; weights 35412bf4ee7f.");
    expect([...table.querySelectorAll("td span[title]")].map((s) => s.getAttribute("title"))).toEqual(v1.duos.tips);
  });
});
