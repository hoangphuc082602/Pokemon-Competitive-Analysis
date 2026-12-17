import { describe, expect, it } from "vitest";
import {
  applyScope, formChoices, initialSet, itemChoices, loadSet, moveChoices, pickForm, pickedMoves, setSide, type EditorRules, type PokemonSet,
} from "./editor-state";
import { MASTER } from "./editor.fixtures";

const ALL = { versionGroup: "champions", formIds: null, itemNames: null };
const ONLY_CHARIZARD = { versionGroup: "champions", formIds: [6], itemNames: ["leftovers"] };
const CALC: EditorRules = { moveSlots: 1 };                       // one required move, replaces what a regulation lacks
const TEAM: EditorRules = { moveSlots: 4, keepOutside: true };    // optional moves, keeps it
const labels = (list: { label: string }[]) => list.map((o) => o.label);
const blaziken = (rules: EditorRules): PokemonSet =>
  ({ ...pickForm(MASTER, ALL, rules, initialSet(MASTER, ALL, rules), 257), item: "blazikenite" });

describe("initialSet", () => {
  it("opens on the preferred Pokémon: first ability, Hardy, 0 EVs, 31 IVs, its first move", () => {
    const s = initialSet(MASTER, ALL, { moveSlots: 1, preferred: "charizard" });
    const side = setSide(MASTER, s);
    expect([side.form.form, side.ability, side.nature, side.evs.hp, side.ivs.spe]).toEqual(["charizard", "blaze", "hardy", 0, 31]);
    expect(pickedMoves(s)).toEqual([53]);
  });
  it("opens on the first listed Pokémon by name when the preferred one is not listed", () => {
    expect(initialSet(MASTER, ALL, { moveSlots: 0, preferred: "flutter-mane" }).formId).toBe(257);
    expect(initialSet(MASTER, ONLY_CHARIZARD, { moveSlots: 0, preferred: "incineroar" }).formId).toBe(6);
  });
});

describe("pickForm", () => {
  const start = { ...initialSet(MASTER, ALL, { moveSlots: 1, preferred: "charizard" }), nature: "modest", item: "leftovers", moves: [394] };
  it("keeps the nature, item and a move the new Pokémon learns; takes its first ability", () => {
    const s = pickForm(MASTER, ALL, CALC, { ...start, ability: "solar-power" }, 257);
    expect([s.nature, s.item, s.moves, s.ability]).toEqual(["modest", "leftovers", [394], "blaze"]);
  });
  it("replaces a move it does not learn: the first one when required, blank when optional", () => {
    expect(pickForm(MASTER, ALL, CALC, start, 727).moves).toEqual([7]);
    expect(pickForm(MASTER, ALL, TEAM, { ...start, moves: [394, 53, null, null] }, 257).moves).toEqual([394, null, null, null]);
  });
});

describe("applyScope: the Pokémon, items and moves of a regulation (#147)", () => {
  it("replaces what it does not allow and says so", () => {
    const { set, changes } = applyScope(MASTER, ONLY_CHARIZARD, CALC, blaziken(CALC));
    expect(changes).toEqual(["Blaziken replaced by Charizard", "Blazikenite removed"]);
    expect([set.formId, set.item]).toEqual([6, ""]);
  });
  it("keeps a picked Pokémon, item and move outside it, marked, with keepOutside", () => {
    const { set, changes } = applyScope(MASTER, ONLY_CHARIZARD, TEAM, { ...blaziken(TEAM), moves: [53, null, null, null] });
    expect(changes).toEqual([]);
    expect([set.formId, set.item, set.moves[0]]).toEqual([257, "blazikenite", 53]);
    expect(labels(formChoices(MASTER, ONLY_CHARIZARD, TEAM, set))).toEqual(["Blaziken (not in this regulation)", "Charizard"]);
    expect(itemChoices(MASTER, ONLY_CHARIZARD, TEAM, set).flatMap((g) => labels(g.options)))
      .toEqual(["Leftovers", "Blazikenite (not in this regulation)"]);
    expect(labels(moveChoices(MASTER, ONLY_CHARIZARD, TEAM, set, 0))).toEqual([
      "Flare-Blitz (Fire, 120, physical)", "Flamethrower (Fire, 90, special) (not in this regulation)"]);
  });
  it("keeps the ability and EVs of a Pokémon it allows, and lists everything without rules", () => {
    const before = { ...initialSet(MASTER, ALL, { moveSlots: 1, preferred: "charizard" }), ability: "solar-power", evs: { ...blaziken(CALC).evs, spe: "252" } };
    const { set, changes } = applyScope(MASTER, ONLY_CHARIZARD, CALC, before);
    expect([changes, set.ability, set.evs.spe]).toEqual([[], "solar-power", "252"]);
    expect(labels(formChoices(MASTER, ALL, CALC, set))).toEqual(["Blaziken", "Charizard", "Incineroar"]);
    expect(itemChoices(MASTER, ALL, CALC, set)).toEqual([
      { label: "Held-Items", options: [{ value: "leftovers", label: "Leftovers" }] },
      { label: "Mega-Stones", options: [{ value: "blazikenite", label: "Blazikenite" }] }]);
  });
});

describe("loadSet and reading a set", () => {
  const side = { form: MASTER.forms[1], ability: "speed-boost", nature: "modest", evs: { hp: 4, atk: 0, def: 0, spatk: 252, spdef: 0, spe: 252 },
    ivs: { hp: 31, atk: 0, def: 31, spatk: 31, spdef: 31, spe: 31 } };
  it("shows a saved set and reads back the same one", () => {
    const s = loadSet(MASTER, ALL, TEAM, initialSet(MASTER, ALL, TEAM), side, [394], "leftovers", "stellar");
    expect(setSide(MASTER, s)).toEqual(side);
    expect([pickedMoves(s), s.item, s.tera]).toEqual([[394], "leftovers", "stellar"]);
  });
  it("leaves a move the Pokémon cannot use blank without keepOutside", () => {
    const rules = { moveSlots: 4 };
    expect(loadSet(MASTER, ALL, rules, initialSet(MASTER, ALL, rules), side, [53, 394]).moves).toEqual([null, 394, null, null]);
  });
  it("reads an emptied EV box as 0 and names a repeated move once", () => {
    const s = initialSet(MASTER, ALL, TEAM);
    expect(setSide(MASTER, { ...s, evs: { ...s.evs, hp: "" } }).evs.hp).toBe(0);
    expect(pickedMoves({ ...s, moves: [394, null, 394, 53] })).toEqual([394, 53]);
  });
});
