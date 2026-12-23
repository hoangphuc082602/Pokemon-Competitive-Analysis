import { describe, expect, it } from "vitest";
import master from "./calc-master.fixture.json";
import { initialState, NO_CONDITIONS, NOTHING_PARKED, parseCalcData, pickRegulation, rulesLine, swapSides, SWAP_NOTE } from "./calc-state";

const data = parseCalcData(structuredClone(master));

describe("swap attacker and defender (#173)", () => {
  const start = pickRegulation(data, initialState(data, ""), "gen9vgc2025regi");
  const state = { ...start, note: "", sides: {
    attacker: { ...start.sides.attacker, formId: 987, ability: "protosynthesis", nature: "timid", item: "focus-sash", moves: [585],
      evs: { ...start.sides.attacker.evs, spatk: "252" } },
    defender: { ...start.sides.defender, formId: 727, ability: "intimidate", nature: "careful", item: "sitrus-berry",
      evs: { ...start.sides.defender.evs, hp: "252" } } } };
  const field = { ...NO_CONDITIONS, weather: "rain" as const, critical_hit: true, attacker_burned: true, attacker_tera: "fairy" as const, hits: null,
    attacker_stages: { atk: 1, spatk: 2, def: -1 }, defender_stages: { def: 1, spdef: -2, atk: -1 }, defender_screens: ["reflect" as const] };

  it("moves each Pokémon with its set and its own conditions; the field stays", () => {
    const once = swapSides(data, state, field, NOTHING_PARKED);
    const { attacker, defender } = once.state.sides;
    expect([attacker.formId, attacker.ability, attacker.nature, attacker.item, attacker.evs.hp]).toEqual([727, "intimidate", "careful", "sitrus-berry", "252"]);
    expect([defender.formId, defender.ability, defender.item, defender.evs.spatk, defender.moves]).toEqual([987, "protosynthesis", "focus-sash", "252", []]);
    expect(attacker.moves).toHaveLength(1);
    expect(attacker.moves[0]).not.toBeNull();                       // Incineroar's first damaging move
    expect(once.field.attacker_stages).toEqual({ atk: -1, spatk: 0, def: 1 });
    expect(once.field.defender_stages).toEqual({ def: -1, spdef: 0, atk: 1 });
    expect([once.field.attacker_burned, once.field.attacker_tera, once.field.defender_screens]).toEqual([false, null, []]);
    expect([once.field.weather, once.field.critical_hit]).toEqual(["rain", true]);
    expect(once.state.note).toBe(SWAP_NOTE);
  });

  it("returns to the starting state when swapped twice", () => {
    const once = swapSides(data, state, field, NOTHING_PARKED);
    const twice = swapSides(data, once.state, once.field, once.parked);
    expect(twice.state.sides).toEqual(state.sides);
    expect(twice.field).toEqual(field);
  });

  it("gives the new attacker its first damaging move when its last one is no longer learned", () => {
    const once = swapSides(data, state, field, { ...NOTHING_PARKED, asAttacker: { ...NOTHING_PARKED.asAttacker, move: 585 } });   // Incineroar: no Moonblast
    expect(once.state.sides.attacker.moves[0]).not.toBe(585);
  });
});

describe("rulesLine (#214)", () => {
  const { regulations: [regulation] } = parseCalcData(structuredClone(master)).master;
  it("names the format, the commit and the data month", () => {
    expect(rulesLine({ ...regulation, rules_source: "Pokémon Showdown format data, [Gen 9] VGC 2025 Reg I @ acdbd55ee5be" }))
      .toBe("Rules: Pokémon Showdown, [Gen 9] VGC 2025 Reg I @ acdbd55ee5be · items and abilities modelled: Smogon usage, Champions Reg M-A, 2026-05");
  });
  it("says when the regulation has no rule data", () => {
    expect(rulesLine({ ...regulation, rules_source: null }))
      .toBe("Not checked: no rule data for this regulation · items and abilities modelled: Smogon usage, Champions Reg M-A, 2026-05");
  });
});
