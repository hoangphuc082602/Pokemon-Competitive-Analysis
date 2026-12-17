// What a visitor does on the calc in the parity tests (#162). v1-calc.json holds what the v1.0 page (calc.html +
// calc-page.ts) sent to the engine and showed for each, with the real Python engine's answers.
import { calcLink, type TeamMember } from "../../../team";

export type Side = "attacker" | "defender";
/** Conditions by key; each page's test maps a key to its control. */
export type Condition = "spread" | "crit" | "burn" | "singles" | "reflect" | "light-screen" | "aurora-veil" | "weather" | "tera" | "hits" |
  "atk" | "spatk" | "def-attacker" | "def" | "spdef" | "atk-defender";
export type Step =
  | { side: Side; field: string; value: string }
  | { condition: Condition; value: string | true }
  | { regulation: string }
  | { saved: Side; value: string }
  | { hash: string };

const fill = (v: number) => ({ hp: v, atk: v, def: v, spatk: v, spdef: v, spe: v });
const member = (poke_id: number, moves: number[], more: Partial<TeamMember> = {}): TeamMember =>
  ({ poke_id, ability: "guts", item: "", tera: "", nature: "adamant", evs: { ...fill(0), atk: 252 }, ivs: fill(31), moves, ...more });

const REG_I = "gen9vgc2025regi", NO_RULES = "gen9vgc2023regd";
/** One saved team: Ursaluna (Headlong Rush), Dragonite with a move no fixture Pokémon has, Breloom with Low Kick (not computed). */
export const SAVED = [{ id: "t1", saved_at: "2026-12-01T00:00:00.000Z", name: "Rain", members: [
  member(901, [838]),
  member(149, [245, 999999], { ability: "multiscale", item: "charcoal" }),
  member(286, [67, 331], { ability: "technician", item: "life-orb", nature: "jolly" })] }];

const a = (field: string, value: string): Step => ({ side: "attacker", field, value });
const d = (field: string, value: string): Step => ({ side: "defender", field, value });
const c = (condition: Condition, value: string | true = true): Step => ({ condition, value });

export const SCENARIOS: Record<string, Step[]> = {
  "default view": [],
  "Regulation I": [{ regulation: REG_I }],
  "a regulation without rule data": [{ regulation: NO_RULES }],
  "a regulation that lacks the Pokémon and item": [{ regulation: REG_I }, a("Pokémon", "987"), a("Item", "life-orb"), { regulation: "gen9championsvgc2026regm-a" }],
  "EVs, IVs, nature, ability and items": [{ regulation: REG_I }, a("Pokémon", "987"), a("Nature", "modest"), a("EVs SpA", "252"), a("Item", "spell-tag"),
    d("Ability", "intimidate"), d("EVs HP", "252"), d("IVs SpD", "0"), a("Move", "247")],
  "Mega form": [a("Pokémon", "10034"), a("Move", "394"), a("EVs Atk", "252")],
  "immune": [{ regulation: REG_I }, a("Pokémon", "901"), a("Move", "838"), d("Pokémon", "149")],
  "spread move in sun, a critical hit, a stage ignored": [a("Pokémon", "6"), a("Move", "257"), c("spread"), c("weather", "sun"), c("crit"), c("spdef", "2"), c("spatk", "1")],
  "burned Guts Facade": [{ regulation: REG_I }, a("Pokémon", "901"), a("Ability", "guts"), a("Move", "263"), c("burn")],
  "burn halves": [a("Pokémon", "6"), a("Move", "394"), c("burn")],
  "Foul Play uses the defender's Atk": [{ regulation: REG_I }, a("Pokémon", "10194"), a("Move", "492"), c("atk-defender", "2"), c("def", "-1")],
  "multi-hit with a hits choice": [{ regulation: REG_I }, a("Pokémon", "286"), a("Ability", "technician"), a("Move", "331"), c("hits", "4")],
  "Focus Sash": [{ regulation: REG_I }, a("Pokémon", "901"), a("Move", "838"), a("Nature", "adamant"), a("EVs Atk", "252"), c("atk", "6"), d("Item", "focus-sash")],
  "Tera STAB, screens, doubles then singles": [a("Pokémon", "149"), a("Move", "245"), c("tera", "normal"), c("reflect"), c("singles")],
  "Aurora Veil and Light Screen": [a("Pokémon", "6"), a("Move", "53"), c("aurora-veil"), c("light-screen"), c("def-attacker", "1")],
  "snow, Multiscale": [a("Pokémon", "6"), a("Move", "337"), d("Pokémon", "149"), d("Ability", "multiscale"), c("weather", "snow")],
  "too many EVs": [a("EVs HP", "252"), a("EVs Atk", "252"), a("EVs Def", "252")],
  "an EV over the limit": [d("EVs HP", "300")],
  "an emptied EV": [a("EVs HP", "")],
  "a saved team member, not in the regulation": [{ saved: "attacker", value: "t1:0" }],
  "a saved team member on each side": [{ regulation: REG_I }, { saved: "attacker", value: "t1:0" }, { saved: "defender", value: "t1:1" }],
  "a saved member with a move without base power": [{ regulation: NO_RULES }, { saved: "attacker", value: "t1:2" }],
  "a Team builder link": [{ hash: calcLink("defender", member(149, [337], { ability: "multiscale", item: "assault-vest", nature: "modest" })) }],
  "a damaged link": [{ hash: "#attacker=1.abc" }],
  "another fragment": [{ hash: "#result" }],
};
