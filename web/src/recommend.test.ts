import { describe, expect, it } from "vitest";
import type { Manifest } from "./data";
import {
  candidateLabel, formToAdd, parseRecommendationFile, recommendationBands, recommendationRegulations, scorerTeam, signed,
  visibleCandidates, weightsNote,
} from "./recommend";
import { cand, FILE, MASTER, stats } from "./recommend.fixtures";
import type { Team } from "./team";

const entry = (regulation: string, rating_band: string) =>
  ({ regulation, rating_band, path: `recommendation/${regulation}__${rating_band}.json`, rows: 1, bytes: 10 });
const MANIFEST = {
  regulations: [{ id: "regOld", label: "Reg Old" }, { id: "regNew", label: "Reg New" }],
  datasets: { recommendation: [entry("regOld", "all"), entry("regNew", "1500_plus"), entry("regNew", "all")] },
} as unknown as Manifest;
const member = (poke_id: number) => ({ poke_id, ability: "none", item: "", tera: "", nature: "hardy", evs: stats(0), ivs: stats(31), moves: [] });

describe("recommendation selection", () => {
  it("lists the regulations newest first and 'all' first among the bands", () => {
    expect(recommendationRegulations(MANIFEST, MASTER).map((r) => r.id)).toEqual(["regNew", "regOld"]);
    expect(recommendationBands(MANIFEST, "regNew")).toEqual(["all", "1500_plus"]);
  });

  it("refuses a file of another regulation or band", () => {
    expect(parseRecommendationFile(FILE, "regNew", "all")).toBe(FILE);
    expect(() => parseRecommendationFile(FILE, "regNew", "1500_plus")).toThrow(expect.objectContaining({ code: "mismatch" }));
    expect(() => parseRecommendationFile({ regulation: "regNew" }, "regNew", "all")).toThrow(expect.objectContaining({ code: "invalid" }));
  });
});

describe("scorer team", () => {
  it("sends [species_id, poke_id] by species name and lists species not seen in the file", () => {
    const team: Team = { name: "", members: [member(10191), member(1000)] };
    expect(scorerTeam(FILE, MASTER, team)).toEqual({ team: [[892, 10191]], unseen: ["Gholdengo"] });
  });
});

describe("candidates", () => {
  it("hides candidates below n = 100 appearances", () => {
    expect(visibleCandidates([cand(727, 727, 300), cand(1, 1, 99)], 100).map((c) => c.species_id)).toEqual([727]);
  });

  it("labels a candidate from its row of the file", () => {
    expect(candidateLabel(FILE, cand(892, null, 120))).toBe("Urshifu (form unknown)");
    expect(candidateLabel(FILE, cand(892, 10191, 150))).toBe("Urshifu-Rapid-Strike");
  });

  it("adds the candidate's own form, or the species' default form flagged as guessed when the form is unknown", () => {
    expect(formToAdd(MASTER, "regNew", FILE, cand(892, 10191, 150))).toEqual({ form: MASTER.forms[2], guessed: false });
    expect(formToAdd(MASTER, "regNew", FILE, cand(892, null, 120))).toEqual({ form: MASTER.forms[1], guessed: true });
    expect(formToAdd(MASTER, "regNew", FILE, cand(898, 10193, 200))).toBeUndefined();     // not in the game data
  });

  it("signs contributions", () => {
    expect([signed(0.1234), signed(-0.05), signed(0)]).toEqual(["+0.123", "−0.050", "+0.000"]);
  });
});

describe("weights note", () => {
  it("names the frozen weights version, else says the weights are placeholders", () => {
    expect(weightsNote({ ...FILE, weights_version: "0123456789ab" })).toMatch(/^weights tuned on the validation split, version 0123456789ab;/);
    expect(weightsNote({ ...FILE, weights_version: "placeholder" })).toMatch(/^placeholder weights, not tuned;/);
    expect(weightsNote(FILE)).toMatch(/role \/ type-gap component .* not applied/);
  });
});
