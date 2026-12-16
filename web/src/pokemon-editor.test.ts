// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import type { CalcForm, CalcMaster } from "./calc";
import { createPokemonEditor, OUTSIDE } from "./pokemon-editor";

const stats = { hp: 80, atk: 80, def: 80, spatk: 80, spdef: 80, spe: 80 };
const form = (poke_id: number, name: string): CalcForm => ({ poke_id, species: name, form: name, types: ["fire"], base_stats: stats,
  abilities: ["blaze"], abilities_from: null, mega: false, learnsets: {} });
const MASTER: CalcMaster = {
  schema_version: 8, level: 50, skipped: [], type_chart: [], moves: [],
  regulations: [{ id: "a", label: "Reg A", version_group: "champions", forms: [6], allowed_forms: [6], mega_forms: [], items: ["leftovers"], rules_source: "x" }],
  items: [{ name: "blazikenite", category: "mega-stones" }, { name: "leftovers", category: "held-items" }],
  forms: [form(6, "charizard"), form(257, "blaziken")],
  natures: [{ name: "hardy", increased: null, decreased: null }],
};

function editor(keepOutside: boolean) {
  const root = document.createElement("div");
  const ed = createPokemonEditor(root, MASTER, { moveSlots: 0, withItem: true, keepOutside, onChange: () => {} });
  ed.load({ form: MASTER.forms[1], ability: "blaze", nature: "hardy", evs: stats, ivs: stats }, [], "blazikenite");
  const listed = (i: number) => [...root.querySelectorAll("select")[i].options].map((o) => o.textContent);
  return { ed, pokemon: () => listed(0), items: () => listed(3) };
}

describe("setScope: the Pokémon and items of a regulation (#147)", () => {
  it("lists only what it allows; replaces the rest and says so", () => {
    const e = editor(false);
    expect(e.ed.setScope("champions", [6], ["leftovers"])).toEqual(["Blaziken replaced by Charizard", "Blazikenite removed"]);
    expect([e.pokemon(), e.items()]).toEqual([["Charizard"], ["— no item —", "Leftovers"]]);
    expect([e.ed.read().form.form, e.ed.item()]).toEqual(["charizard", ""]);
  });
  it("keeps a picked Pokémon and item outside it, marked, with keepOutside", () => {
    const e = editor(true);
    expect(e.ed.setScope("champions", [6], ["leftovers"])).toEqual([]);
    expect([e.ed.read().form.form, e.ed.item()]).toEqual(["blaziken", "blazikenite"]);
    expect(e.pokemon()).toEqual([`Blaziken (${OUTSIDE})`, "Charizard"]);
    expect(e.items()).toContain(`Blazikenite (${OUTSIDE})`);
  });
  it("lists everything again for a regulation without rules", () => {
    const e = editor(false);
    e.ed.setScope("champions", [6], ["leftovers"]);
    e.ed.setScope("champions", null, null);
    expect([e.pokemon(), e.items()]).toEqual([["Blaziken", "Charizard"], ["— no item —", "Leftovers", "Blazikenite"]]);
  });
});
