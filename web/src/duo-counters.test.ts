import { describe, expect, it } from "vitest";
import { loadDuoCounters, memberRank, parseDuoIndex, teamCoverage, topCounters, TYPE_MATCHUP_SCOPE, typeMatchupText, type Duo,
  type DuoCounter, type DuoCounterFile } from "./duo-counters";

const c = (species_id: number, poke_id: number | null, pool = true, score = 0): DuoCounter => ({
  species_id, poke_id, label: `#${species_id}`, pool, band: "all", n: 150, win_rate: 0.55, expected_win_rate: 0.5,
  win_rate_vs_expected: 0.05, score, type_value: null });

// export order (duo_scorer): F (not a candidate), A, C-form 30, C species-only, D
const duo: Duo = {
  a: { species_id: 4, poke_id: 4, label: "Dd" }, b: { species_id: 5, poke_id: 5, label: "Ee" }, duo_battles: 2000,
  counters: [c(6, 6, false, 0.3), c(1, 1), c(3, 30), c(3, null), c(7, 7)],
  type_only: [{ species_id: 2, poke_id: null, label: "Bb", type_value: 0.5 }, { species_id: 8, poke_id: 8, label: "Hh", type_value: 0 }],
};
const file: DuoCounterFile = { regulation: "r", rating_band: "all", min_n: 100, top_k: 5, weights: {}, weights_version: "v",
  species: {}, duos: [duo] };

describe("duo counters", () => {
  it("shows candidates with Showdown data first, then fills the top with type-only forms", () => {
    const top = topCounters(duo, 5);
    expect(top.map((t) => t.kind)).toEqual(["showdown", "showdown", "showdown", "showdown", "type"]);
    expect(top[0].kind === "showdown" && top[0].counter.species_id).toBe(1);   // F is not a candidate of the band
    expect(topCounters(duo, 2).every((t) => t.kind === "showdown")).toBe(true);
  });

  it("ranks a member among the candidates of other species, on its exact form", () => {
    expect(memberRank(duo, 6, 6)).toBe(1);          // not a candidate, but a team member can be ranked
    expect(memberRank(duo, 3, null)).toBe(2);       // only A is ahead: C-30 is the same species
    expect(memberRank(duo, 7, 7)).toBe(4);
    expect(memberRank(duo, 3, 31)).toBeNull();      // another form: no data, never borrowed
    expect(memberRank(duo, 2, null)).toBeNull();    // type-only: no Showdown data
  });

  it("tallies the duos where each member is a top-k counter", () => {
    const cov = teamCoverage(file, [[7, 7], [2, null]], 3);
    expect(cov[0]).toMatchObject({ withData: 1, top: [] });
    expect(teamCoverage(file, [[7, 7]], 4)[0].top.map((t) => t.rank)).toEqual([4]);
    expect(cov[1]).toMatchObject({ withData: 0, top: [] });
  });

  it("refuses files that are not the requested cell", async () => {
    const index = parseDuoIndex({ weights: {}, weights_version: "v", verdict: "x",
      files: [{ regulation: "r", rating_band: "all", path: "duo_counters/r__all.json", duos: 1, bytes: 1 }] });
    await expect(loadDuoCounters(index, "r", "all", async () => ({ ...file, rating_band: "1500_plus" }), "")).rejects.toThrow();
    await expect(loadDuoCounters(index, "r", "1500_plus", async () => file, "")).rejects.toThrow();
    expect((await loadDuoCounters(index, "r", "all", async () => file, "")).duos).toHaveLength(1);
    expect(() => parseDuoIndex({ files: [] })).toThrow();
  });
});

describe("type-only note (#104)", () => {
  const f = (type_value: number | null, tera_type?: string | null, type_value_tera?: number | null, tera_n?: number | null) =>
    ({ species_id: 2, poke_id: null, label: "Bb", type_value, tera_type, tera_n, type_value_tera });
  it("states the base value and the value with the Tera type, with its n or the game rule", () => {
    expect(typeMatchupText(f(0.5, "grass", -0.25, 1234))).toBe("+0.50 with its base typing; −0.25 Terastallized into " +
      "its species' most used Tera type (n = 1,234 Tera events, all players), Grass");
    expect(typeMatchupText(f(0.5, "stellar", 0.5, null))).toBe("+0.50 with its base typing; +0.50 Terastallized into " +
      "its only possible Tera type (game rule), Stellar (keeps its types)");
  });
  it("tells a missing Tera type from a file exported before #104, and says when the form has no game data", () => {
    expect(typeMatchupText(f(-0.5, null, null, null))).toBe("−0.50 with its base typing; no Tera type with n ≥ 100");
    expect(typeMatchupText(f(0))).toBe("+0.00 with its base typing; Tera not in this export");
    expect(typeMatchupText(f(null))).toBe("form not in the game data");
  });
});

describe("type matchup scope (#104)", () => {
  it("labels the factors the exported type matchup leaves out", () => {
    for (const factor of ["listed type", "weather", "terrain", "held items"]) expect(TYPE_MATCHUP_SCOPE).toContain(factor);
  });
});
