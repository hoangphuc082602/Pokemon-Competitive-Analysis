// Shared fixtures of the recommendation tests (#56).
import type { CalcMaster } from "./calc";
import type { Candidate, RecommendationFile } from "./recommend";

export const stats = (v: number) => ({ hp: v, atk: v, def: v, spatk: v, spdef: v, spe: v });
const form = (poke_id: number, species: string, name: string) => ({
  poke_id, species, form: name, types: ["normal"], base_stats: stats(100), abilities: ["none"], abilities_from: null, mega: false, learnsets: {},
});
export const MASTER: CalcMaster = {
  schema_version: 9, level: 50, learnset_sources: {}, skipped: [], moves: [], items: [], type_chart: [],
  natures: [{ name: "hardy", increased: null, decreased: null }],
  regulations: [{ id: "regNew", label: "Reg New", version_group: "champions", forms: [727, 10191, 892], mega_forms: [], allowed_forms: null, items: null, rules_source: null },
                { id: "regOld", label: "Reg Old", version_group: "scarlet-violet", forms: [727], mega_forms: [], allowed_forms: null, items: null, rules_source: null }],
  forms: [form(727, "Incineroar", "incineroar"), form(892, "Urshifu", "urshifu-single-strike"),
          form(10191, "Urshifu", "urshifu-rapid-strike"), form(1000, "Gholdengo", "gholdengo")],
};
export const FILE: RecommendationFile = {
  regulation: "regNew", rating_band: "all", version_group: "champions", player_battles: 1000, min_n: 100, top_meta: 20,
  weights: { usage: 1, lift: 0.1, matchup: 1 },
  species: { Incineroar: 727, Urshifu: 892, Calyrex: 898 },
  usage: { species_id: [727, 892, 892], poke_id: [727, 10191, null], label: ["Incineroar", "Urshifu-Rapid-Strike", "Urshifu (form unknown)"],
           appearances: [300, 150, 120] },
  meta: { species_id: [727, 892, 898], appearances: [300, 270, 200] },
  lift: { species_a_id: [727], species_b_id: [892], teams_both: [150], lift: [1.85] },
  matchup: { species_a_id: [727], species_b_id: [892], battles: [200], win_rate_vs_expected: [0.05] },
  sets: { "727": { sent_out: 400, tera_events: 150,
    tera_types: [{ name: "Ghost", n: 120, share: 0.8 }, { name: "Grass", n: 99, share: 0.198 }],
    abilities: [{ name: "Intimidate", n: 380, share: 0.95 }],
    moves: Array.from({ length: 9 }, (_, i) => ({ name: `Move ${i}`, n: 390 - 10 * i, share: (390 - 10 * i) / 400 })) } },
};
export const cand = (species_id: number, poke_id: number | null, appearances: number, over: Partial<Candidate> = {}): Candidate => ({
  species_id, poke_id, score: appearances / 1000, contributions: { usage: appearances / 1000, lift: 0, matchup: 0 },
  usage: { share: appearances / 1000, appearances, n: 1000 }, lift: { value: 0, pairs: [] },
  matchup: { value: null, coverage: 0, low_coverage: true, pairs: [], missing: [] }, ...over,
});
