import type { CalcForm, CalcMaster } from "../../calc";

const stats = { hp: 80, atk: 80, def: 80, spatk: 80, spdef: 80, spe: 80 };
const form = (poke_id: number, name: string, abilities: string[], moves: number[], abilities_from: number | null = null): CalcForm => ({
  poke_id, species: name, form: name, types: ["fire", "flying"], base_stats: stats, abilities, abilities_from, mega: false,
  learnsets: { champions: { moves, version_group: "champions", poke_id, field_moves: [], source: "pokeapi" } } });

/** Charizard (2 moves), Blaziken (shares Flare Blitz), Incineroar (no common move). */
export const MASTER: CalcMaster = {
  schema_version: 9, level: 50, learnset_sources: {}, skipped: [], type_chart: [],
  regulations: [{ id: "a", label: "Reg A", version_group: "champions", forms: [6], allowed_forms: [6], mega_forms: [],
    items: ["leftovers"], rules_source: "x" }],
  forms: [form(6, "charizard", ["blaze", "solar-power"], [53, 394]), form(257, "blaziken", ["blaze", "speed-boost"], [394]),
    form(727, "incineroar", ["intimidate"], [7], 257)],
  moves: [
    { id: 7, name: "fire-punch", type: "fire", power: 75, damage_class: "physical", fixed_damage: false },
    { id: 53, name: "flamethrower", type: "fire", power: 90, damage_class: "special", fixed_damage: false },
    { id: 394, name: "flare-blitz", type: "fire", power: 120, damage_class: "physical", fixed_damage: false },
  ],
  items: [{ name: "blazikenite", category: "mega-stones" }, { name: "leftovers", category: "held-items" }],
  natures: [{ name: "hardy", increased: null, decreased: null }, { name: "modest", increased: "spatk", decreased: "atk" }],
};
