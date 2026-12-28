// Pure logic of the Damage Calculator page (#16, ADR-014): master data parsing, the request sent to the Python
// façade (python/calculations/calc_facade.py) and result labels. No DOM, no Pyodide: tested with Vitest.

export const CALC_SCHEMA_VERSION = 9;   // calc_master.json, python/analytics/calc_master.py (9: learnsets[].source, learnset_sources, #231; 8: regulations[].allowed_forms, items, rules_source, #147; 7: only allowed Megas, #131; 6: learnsets[].field_moves, #119; 5: Mega forms, #97; 4: moves without a base power, #103; 3: learnsets per game, #37; 2: items, #17)
export const STATS = ["hp", "atk", "def", "spatk", "spdef", "spe"] as const;
export type Stat = (typeof STATS)[number];
export type Stats = Record<Stat, number>;
export const MAX_EV = 252, MAX_EV_TOTAL = 508, MAX_IV = 31;

export interface CalcForm {
  poke_id: number;
  species: string;
  form: string;
  types: string[];
  base_stats: Stats;
  abilities: string[];
  abilities_from: number | null;   // abilities taken from this default form (PokéAPI has none for the form itself)
  /** A Mega form (#97): battle-only, so listed by the calculator (CalcRegulation.mega_forms), never by the team builder. */
  mega: boolean;
  learnsets: Record<string, Learnset>;   // by PokéAPI version group (the game of a regulation)
}

/** Damaging moves a form learns in one game, and where they come from: `version_group` / `poke_id` name the game and
 * form whose learnset this is (another form or game when the data has none for this one), `source` the data it was read
 * from (#231: Pokémon Showdown only where PokéAPI has none in that game); all null = none. */
export interface Learnset {
  moves: number[];
  version_group: string | null;
  poke_id: number | null;
  field_moves: string[];   // #119: the weather / terrain status moves of this learnset (slugs); not used by the pages
  source: "pokeapi" | "showdown" | null;
}

/** A regulation of the export, newest first in CalcMaster.regulations (the first is the page default). */
export interface CalcRegulation {
  id: string;
  label: string;
  version_group: string;   // the game whose learnsets the regulation uses
  forms: number[];         // poke_ids of the forms seen in its team usage (those it bans left out)
  /** poke_ids of every exported form it allows, seen or not, no Mega (#147); null: no rule data, not checked. */
  allowed_forms: number[] | null;
  /** poke_ids of the Mega forms of the species it lists, in a game with Mega Evolution (#97; team preview names the
   * base form, so no Mega is in the team usage); [] otherwise. #131: only the Megas the regulation allows when
   * rules_source is set. */
  mega_forms: number[];
  /** Names of the items it allows, Mega Stones included (#147), all in CalcMaster.items; null: not checked. */
  items: string[] | null;
  /** Where its rules (allowed_forms, items, mega_forms) come from (#131, #147); null: no rule data, nothing is checked. */
  rules_source: string | null;
}

export interface CalcMove {
  id: number;
  name: string;
  type: string;
  /** null: no fixed base power (weight-, HP- or level-based: Low Kick, Super Fang, Seismic Toss..., #103); the damage
   * engine refuses these, the team builder lists them. */
  power: number | null;
  damage_class: "physical" | "special";
  /** Damage the type chart does not scale beyond an immunity (Seismic Toss, Night Shade, Counter...). */
  fixed_damage: boolean;
}

/** A holdable battle item (team builder and calculator; the damage engine models a few: see calc_facade, #66). */
export interface CalcItem {
  name: string;
  category: string;
}

export interface Nature {
  name: string;
  increased: Stat | null;
  decreased: Stat | null;
}

export interface CalcMaster {
  schema_version: number;
  level: number;
  regulations: CalcRegulation[];
  forms: CalcForm[];
  skipped: string[];
  /** Per game with learnsets from Pokémon Showdown (#231): its mod and commit. */
  learnset_sources: Record<string, string>;
  moves: CalcMove[];
  natures: Nature[];
  type_chart: [string, string, number][];
  items: CalcItem[];
}

export interface SideInput {
  form: CalcForm;
  ability: string;
  nature: string;
  evs: Stats;
  ivs: Stats;
}

export interface CalcResult {
  attacker_stats: Stats;
  defender_stats: Stats;
  min_damage: number;
  max_damage: number;
  rolls: number[];
  min_percent: number;
  max_percent: number;
  ohko_chance: number;
  two_hko_chance: number;
  /** % of the rolls the defender's Focus Sash stops from OHKOing it (full HP assumed; ohko_chance is then 0), 0 without
   * one (#94). */
  focus_sash_chance: number;
  spread_modifier: number;
  crit_modifier: number;
  weather_modifier: number;
  /** Snow / sand (#96): ×1.5 on the defender's Def (snow, an Ice type, physical move) or SpD (sand, a Rock type,
   * special move); 1 otherwise. */
  weather_defense_modifier: number;
  burn_modifier: number;
  /** Guts on a burned attacker's physical move: Atk ×1.5 (1 otherwise). */
  guts_modifier: number;
  /** The defender's abilities that halved the attack stat (Thick Fat, Heatproof, Purifying Salt, #126): not part of
   * type_modifier. */
  attack_modifiers: string[];
  /** Stat stages applied to the attack / defence stat the move uses (0 where a critical hit or Unaware ignores them,
   * #65, #91). The attack stage is the stage of `attack_stat_used`. */
  attack_stage: number;
  defense_stage: number;
  /** Non-zero stages the engine did not apply, and why (#91). */
  ignored_stages: { side: "attacker" | "defender"; stat: StageStat; stage: number; ignored_by: "critical-hit" | "unaware" }[];
  /** Whose stat the attack uses (#91): the attacker's Atk / SpA, the defender's Atk for Foul Play, the attacker's Def for
   * Body Press. */
  attack_stat_used: { side: "attacker" | "defender"; stat: StageStat };
  /** The power the engine used (after Facade and the base-power modifiers; the first hit's for a multi-hit move). */
  power: number;
  /** Multi-hit moves (#94): hits used, the move's [fewest, most], each hit's 16 rolls and power. `rolls` is the sum of
   * roll i of every hit; the KO chances count every combination of the hits' own rolls. */
  hits: number;
  hit_range: [number, number];
  hit_rolls: number[][];
  hit_powers: number[];
  /** Items / abilities that changed the power, in the game's order (e.g. "technician", "silk-scarf", #66). */
  power_modifiers: string[];
  /** Items / abilities that changed the final damage (e.g. "multiscale", "roseli-berry", #66). */
  final_modifiers: string[];
  type_modifier: number;
  stab: number;
  category: string;
}

export class CalcDataError extends Error {}

export function parseCalcMaster(json: unknown): CalcMaster {
  const m = json as Partial<CalcMaster> | null;
  if (!m || typeof m !== "object") throw new CalcDataError("calc_master.json is not an object");
  if (m.schema_version !== CALC_SCHEMA_VERSION) {
    throw new CalcDataError(`calc_master.json schema ${m.schema_version}, expected ${CALC_SCHEMA_VERSION}`);
  }
  for (const key of ["regulations", "forms", "moves", "natures", "type_chart", "items"] as const) {
    if (!Array.isArray(m[key])) throw new CalcDataError(`calc_master.json has no ${key} list`);
  }
  if (m.regulations!.length === 0) throw new CalcDataError("calc_master.json has no regulation");
  return m as CalcMaster;
}

/** The forms a Pokémon picker lists for a regulation (#147): every one it allows; without rule data, those seen in its
 * team usage. */
export function listedForms(reg: CalcRegulation): number[] {
  return reg.allowed_forms ?? reg.forms;
}

/** The forms the damage calculator lists for a regulation: its forms, then its Mega forms (#97). */
export function calcScope(reg: CalcRegulation): number[] {
  return [...listedForms(reg), ...reg.mega_forms];
}

/** Where a regulation's Pokémon, item and Mega lists come from (#131, #147), or that they are not checked: the start of the
 * line under the regulation picker (#213, #214). */
export function rulesSource({ rules_source }: CalcRegulation): string {
  return rules_source ? `Rules: ${rules_source.replace(" format data", "")}` : "Not checked: no rule data for this regulation";
}

/** The master data without the Mega forms (#97), also out of every regulation's lists: a team holds the base form
 * and its Mega Stone (team builder). */
export function withoutMegaForms(master: CalcMaster): CalcMaster {
  const megas = new Set(master.forms.filter((f) => f.mega).map((f) => f.poke_id));
  return {
    ...master,
    forms: master.forms.filter((f) => !f.mega),
    regulations: master.regulations.map((r) => ({ ...r, forms: r.forms.filter((p) => !megas.has(p)),
      allowed_forms: r.allowed_forms?.filter((p) => !megas.has(p)) ?? null, mega_forms: [] })),
  };
}

/** PokéAPI slug -> display name, hyphens kept: "calyrex-shadow" -> "Calyrex-Shadow", "flare-blitz" -> "Flare-Blitz". */
export function displayName(slug: string): string {
  return slug.split("-").map((p) => p.charAt(0).toUpperCase() + p.slice(1)).join("-");
}

const byName = (a: CalcMove, b: CalcMove) => a.name.localeCompare(b.name);

export const GAME_LABEL: Record<string, string> = { "scarlet-violet": "Scarlet / Violet", champions: "Champions" };
const gameLabel = (group: string) => GAME_LABEL[group] ?? displayName(group);

/** The game of the default regulation (the newest one): the learnsets the team builder uses. */
export function defaultVersionGroup(master: CalcMaster): string {
  return master.regulations[0].version_group;
}

/** Damaging moves the form learns in `versionGroup`; without a learnset (or with no damaging move in it) every
 * exported move, flagged. */
export function movesFor(master: CalcMaster, form: CalcForm, versionGroup: string): { moves: CalcMove[]; fromLearnset: boolean } {
  const own = form.learnsets[versionGroup]?.moves ?? [];
  if (own.length === 0) return { moves: [...master.moves].sort(byName), fromLearnset: false };
  const ids = new Set(own);
  return { moves: master.moves.filter((mv) => ids.has(mv.id)).sort(byName), fromLearnset: true };
}

/** "Low-Kick (Fighting, variable power, physical)": a move as the move pickers list it. */
export function moveLabel(m: CalcMove): string {
  return `${displayName(m.name)} (${displayName(m.type)}, ${m.power ?? "variable power"}, ${m.damage_class})`;
}

/** The master data without the moves that have no base power (#103), from `moves` and every learnset: the damage
 * calculator's move list (the engine refuses them). */
export function calculableMaster(master: CalcMaster): CalcMaster {
  const keep = new Set(master.moves.filter((m) => m.power !== null).map((m) => m.id));
  return {
    ...master,
    moves: master.moves.filter((m) => keep.has(m.id)),
    forms: master.forms.map((f) => ({
      ...f,
      learnsets: Object.fromEntries(Object.entries(f.learnsets).map(([g, ls]) => [g, { ...ls, moves: ls.moves.filter((id) => keep.has(id)) }])),
    })),
  };
}

/** The note for a team member brought to the calculator with moves that have no base power (`master`: the full
 * data, before calculableMaster); "" when it has none. */
export function uncalculableNote(master: CalcMaster, moveIds: number[]): string {
  const ids = new Set(moveIds);
  const names = master.moves.filter((m) => m.power === null && ids.has(m.id)).map((m) => displayName(m.name));
  return names.length ? `${names.join(", ")}: no fixed base power, not computed by the calculator: left out.` : "";
}

/** Where the moves listed for `form` in `versionGroup` come from, when not from its own learnset in that game (BR-05:
 * a borrowed or fallback learnset is never shown silently); "" when they do. */
export function learnsetNote(master: CalcMaster, form: CalcForm, versionGroup: string): string {
  const ls = form.learnsets[versionGroup];
  if (!ls || ls.version_group === null) return "No learnset in the game data for this form: every exported move is listed.";
  if (!movesFor(master, form, versionGroup).fromLearnset) {
    return "This form's learnset has no damaging move: every exported move is listed.";
  }
  if (ls.source !== "showdown" && ls.version_group === versionGroup && ls.poke_id === form.poke_id) return "";
  const from = master.forms.find((f) => f.poke_id === ls.poke_id);
  const whose = ls.poke_id === form.poke_id ? "Its" : `${from ? displayName(from.form) : form.species}'s`;   // the default form may not be exported
  if (ls.source === "showdown") {
    return `Moves: ${whose} ${gameLabel(ls.version_group)} learnset from Pokémon Showdown (PokéAPI has none for this form).`;
  }
  const lacking = ls.version_group === versionGroup ? "the game data" : `the ${gameLabel(versionGroup)} data`;
  return `Moves: ${whose} ${gameLabel(ls.version_group)} learnset (${lacking} has none for this form).`;
}

const fill = (v: number): Stats => ({ hp: v, atk: v, def: v, spatk: v, spdef: v, spe: v });

export function defaultSide(form: CalcForm): SideInput {
  return { form, ability: form.abilities[0] ?? "", nature: "hardy", evs: fill(0), ivs: fill(MAX_IV) };
}

/** One EV / IV box: a whole number from 0 to `max`. */
export const validSpreadValue = (v: number, max: number) => Number.isInteger(v) && v >= 0 && v <= max;

/** Same limits as the façade (which refuses them too); null when the spread is legal. */
export function spreadError(evs: Stats, ivs: Stats): string | null {
  if (STATS.some((s) => !validSpreadValue(evs[s], MAX_EV))) return `Each EV must be 0–${MAX_EV}.`;
  const total = STATS.reduce((t, s) => t + evs[s], 0);
  if (total > MAX_EV_TOTAL) return `EVs total ${total}; the limit is ${MAX_EV_TOTAL}.`;
  if (STATS.some((s) => !validSpreadValue(ivs[s], MAX_IV))) return `Each IV must be 0–${MAX_IV}.`;
  return null;
}

/** One side of a façade request (calc_facade: types, ability, base stats, nature, EVs / IVs). */
export function facadeSide(master: CalcMaster, s: SideInput) {
  const n = master.natures.find((x) => x.name === s.nature);
  return { types: s.form.types, ability: s.ability, base_stats: s.form.base_stats,
    nature: { increased: n?.increased ?? null, decreased: n?.decreased ?? null }, evs: s.evs, ivs: s.ivs };
}

/** Battle conditions the page asks for: `multiple_targets`, a spread move hitting more than one target (×0.75, #60);
 * `critical_hit`, the hit is critical (×1.5, #61; sent with the move); `weather`, sun or rain (#62), snow or sand (#96);
 * `attacker_burned`, the attacker is burned (#63; sent with the attacker); `attacker_tera`, the attacker's Tera type
 * (#64; STAB only, sent with the attacker; null: not Terastallized); `attacker_stages` / `defender_stages`, stat stages
 * -6..+6 on the attacker's Atk / SpA / Def and the defender's Def / SpD / Atk (#65; the move's category picks which one
 * is used; Body Press uses the attacker's Def, Foul Play the defender's Atk, #91);
 * `defender_screens`, Reflect / Light Screen / Aurora Veil on the defender's side (#86); `doubles`, more than one Pokémon
 * per side (screens ×0.67, ×0.5 in singles). */
export interface CalcField {
  multiple_targets: boolean;
  critical_hit: boolean;
  weather: CalcWeather;
  attacker_burned: boolean;
  attacker_tera: CalcTeraType | null;
  attacker_stages: { atk: number; spatk: number; def: number };
  defender_stages: { def: number; spdef: number; atk: number };
  defender_screens: CalcScreen[];
  doubles: boolean;
  /** Hits of a multi-hit move (#94; sent with the move); null / missing: the engine's default for the move. */
  hits?: number | null;
}

/** Screens the façade models (#86): Reflect on physical moves, Light Screen on special ones, Aurora Veil on both. */
export const CALC_SCREENS = ["reflect", "light-screen", "aurora-veil"] as const;
export type CalcScreen = (typeof CALC_SCREENS)[number];

/** Stat stages the page offers: -6..+6. */
export const CALC_STAGES = [-6, -5, -4, -3, -2, -1, 0, 1, 2, 3, 4, 5, 6] as const;

/** The stats a stage acts on in the damage engine. */
export type StageStat = "atk" | "def" | "spatk" | "spdef";
const STAGE_STAT_LABEL: Record<StageStat, string> = { atk: "Atk", def: "Def", spatk: "SpA", spdef: "SpD" };

/** A stage as shown: "+2", "0", "-1". */
export const stageLabel = (n: number) => (n > 0 ? `+${n}` : String(n));

/** The result's stage line (#65, #91): the stat the attack uses when it is not the attacker's own Atk / SpA (Foul Play,
 * Body Press), the stages applied, then each stage a critical hit or Unaware ignored, with the reason. */
export function stagesLabel(r: Pick<CalcResult, "attack_stage" | "defense_stage" | "ignored_stages" | "attack_stat_used" | "category">): string {
  const physical = r.category === "physical";
  const used = r.attack_stat_used;
  const parts: string[] = [];
  if (used.side !== "attacker" || used.stat !== (physical ? "atk" : "spatk")) {
    parts.push(`uses the ${used.side}'s ${STAGE_STAT_LABEL[used.stat]}`);
  }
  if (r.attack_stage !== 0) parts.push(`${used.side} ${STAGE_STAT_LABEL[used.stat]} ${stageLabel(r.attack_stage)}`);
  if (r.defense_stage !== 0) parts.push(`defender ${physical ? "Def" : "SpD"} ${stageLabel(r.defense_stage)}`);
  for (const s of r.ignored_stages) {
    parts.push(`${s.side} ${STAGE_STAT_LABEL[s.stat]} ${stageLabel(s.stage)} ignored (${s.ignored_by === "unaware" ? "Unaware" : "critical hit"})`);
  }
  return parts.map((p) => ` · ${p}`).join("");
}

/** Tera types the damage façade accepts: the 18 types (Stellar is not modelled in damage). */
export const CALC_TERA_TYPES = ["bug", "dark", "dragon", "electric", "fairy", "fighting", "fire", "flying", "ghost",
  "grass", "ground", "ice", "normal", "poison", "psychic", "rock", "steel", "water"] as const;
export type CalcTeraType = (typeof CALC_TERA_TYPES)[number];

/** Weather the façade models: sun / rain change Fire and Water moves (×1.5 / ×0.5); snow / sand boost an Ice-type
 * defender's Def / a Rock-type defender's SpD (×1.5, #96); null is none. */
export type CalcWeather = "sun" | "rain" | "snow" | "sand" | null;

/** The weather's defence boost of a result (#96, snow / sand): " · weather: defender Def ×1.5" (the stat the move's
 * category uses), "" when it did not act. */
export function weatherDefenseLabel(r: Pick<CalcResult, "weather_defense_modifier" | "category">): string {
  if (r.weather_defense_modifier === 1) return "";
  return ` · weather: defender ${r.category === "physical" ? "Def" : "SpD"} ×${r.weather_defense_modifier}`;
}

/** The JSON request of calc_facade.calculate. `items`: each side's held item ("" = none; the engine acts on the
 * items it models only, #66). */
export function buildRequest(master: CalcMaster, attacker: SideInput, defender: SideInput, move: CalcMove,
  field: CalcField = { multiple_targets: false, critical_hit: false, weather: null, attacker_burned: false, attacker_tera: null,
    attacker_stages: { atk: 0, spatk: 0, def: 0 }, defender_stages: { def: 0, spdef: 0, atk: 0 }, defender_screens: [], doubles: true },
  items: { attacker: string; defender: string } = { attacker: "", defender: "" }) {
  return { attacker: { ...facadeSide(master, attacker), burned: field.attacker_burned,
    tera_type: field.attacker_tera, boosts: { ...field.attacker_stages }, item: items.attacker },
    defender: { ...facadeSide(master, defender), boosts: { ...field.defender_stages }, item: items.defender },
    move: { name: move.name, type: move.type, power: move.power, damage_class: move.damage_class,
      critical_hit: field.critical_hit, ...(field.hits ? { hits: field.hits } : {}) },
    type_chart: master.type_chart,
    field: { multiple_targets: field.multiple_targets, weather: field.weather,
      defender_screens: [...field.defender_screens], doubles: field.doubles } };
}

/** The hits of a multi-hit move (#94): "3 hits (2–5)", each power when they differ (Triple Axel); "" for one hit. */
export function hitsLabel(r: Pick<CalcResult, "hits" | "hit_range" | "hit_powers">): string {
  const [low, high] = r.hit_range;
  if (high === 1) return "";
  const range = low === high ? "" : ` (${low}–${high})`;
  const powers = new Set(r.hit_powers).size > 1 ? `, power ${r.hit_powers.join(" / ")}` : "";
  return `${r.hits} hit${r.hits === 1 ? "" : "s"}${range}${powers}`;
}

/** KO estimate from the engine's chances (one use of the move, every hit of a multi-hit move; "2HKO" = one use doing at
 * least half the HP, as the engine counts it). */
export function koLabel(r: CalcResult): string {
  if (r.max_damage === 0) return "No damage";
  if (r.focus_sash_chance > 0) {   // #94: the sash stops the OHKO; the 2HKO estimate still holds
    const share = r.focus_sash_chance >= 100 ? "every roll" : `${r.focus_sash_chance}% of rolls`;
    return `Focus Sash holds at 1 HP (${share} would OHKO without it) · ${twoHkoLabel(r)}`;
  }
  if (r.ohko_chance >= 100) return "Guaranteed OHKO";
  if (r.ohko_chance > 0) return `${r.ohko_chance}% chance to OHKO`;
  return twoHkoLabel(r);
}

function twoHkoLabel(r: CalcResult): string {
  if (r.two_hko_chance >= 100) return "Every roll does at least half the HP (2HKO estimate)";
  if (r.two_hko_chance > 0) return `${r.two_hko_chance}% of rolls do at least half the HP (2HKO estimate)`;
  return "No roll does half the HP";
}
