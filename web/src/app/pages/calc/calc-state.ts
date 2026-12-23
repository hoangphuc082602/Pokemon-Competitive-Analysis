// State of the calc page (#162), no DOM: the two sides, the regulation, and how a saved team member or a Team builder
// link reaches a side. Same rules and messages as v1.0's calc-page.ts.
import { buildRequest, calcScope, calculableMaster, defaultSide, displayName, hitsLabel, listedForms, parseCalcMaster, spreadError, stagesLabel,
  uncalculableNote, weatherDefenseLabel, type CalcField, type CalcMaster, type CalcMove, type CalcRegulation, type CalcResult,
  type CalcScreen, type CalcTeraType, type SideInput } from "../../../calc";
import { applyScope, initialSet, loadSet, pickedMoves, pickForm, setSide, type EditorRules, type EditorScope,
  type PokemonSet } from "../../../components/pokemon-editor/editor-state";
import { pythonErrorMessage } from "../../../engine";
import { readCalcLink, resolveTeam, sideFromMember, TeamLinkError, type CalcSide, type TeamMember } from "../../../team";
import { readFormParam } from "../../links";

/** calc_master.json as loaded, and without the moves the engine cannot compute (#103): the page lists the latter. */
export interface CalcData { full: CalcMaster; master: CalcMaster }

export interface CalcState {
  regulation: CalcRegulation;
  sides: Record<CalcSide, PokemonSet>;
  /** What the last regulation change, saved member or link had to change; "" = nothing. */
  note: string;
}

export const SIDE_RULES: Record<CalcSide, EditorRules> = {
  attacker: { moveSlots: 1, preferred: "flutter-mane" },
  defender: { moveSlots: 0, preferred: "incineroar" },
};

export const NO_CONDITIONS: CalcField = { multiple_targets: false, critical_hit: false, weather: null, attacker_burned: false, attacker_tera: null,
  attacker_stages: { atk: 0, spatk: 0, def: 0 }, defender_stages: { def: 0, spdef: 0, atk: 0 }, defender_screens: [], doubles: true, hits: null };

export function parseCalcData(json: unknown): CalcData {
  const full = parseCalcMaster(json);
  return { full, master: calculableMaster(full) };
}

export const regulationScope = (reg: CalcRegulation): EditorScope =>
  ({ versionGroup: reg.version_group, formIds: calcScope(reg), itemNames: reg.items });

/** The newest regulation with its default Pokémon, then the link's member when the page was opened by one. */
export function initialState({ full, master }: CalcData, hash: string): CalcState {
  const regulation = master.regulations[0];
  const scope = regulationScope(regulation);
  const start: CalcState = { regulation, note: "", sides: {
    attacker: initialSet(master, scope, SIDE_RULES.attacker), defender: initialSet(master, scope, SIDE_RULES.defender) } };
  return openLink({ full, master }, start, hash);
}

export function pickRegulation({ master }: CalcData, state: CalcState, id: string): CalcState {
  const regulation = master.regulations.find((r) => r.id === id) ?? master.regulations[0];
  const scope = regulationScope(regulation);
  const attacker = applyScope(master, scope, SIDE_RULES.attacker, state.sides.attacker);
  const defender = applyScope(master, scope, SIDE_RULES.defender, state.sides.defender);
  const changes = [...attacker.changes, ...defender.changes];
  return { regulation, sides: { attacker: attacker.set, defender: defender.set },
    note: changes.length ? `Not in ${regulation.label}: ${changes.join("; ")}.` : "" };
}

const notListed = (reg: CalcRegulation) =>
  `This Pokémon is ${reg.allowed_forms ? "not allowed in" : "not seen in the team usage of"} ${reg.label}: pick another regulation.`;

/** The Smogon usage (regulation, month) that chose the modelled items and abilities; calc_master.json does not carry it.
 *  method.html repeats it (MethodPage.test.tsx compares them). */
export const MODELLED_FROM = { regulation: "Champions Reg M-A", month: "2026-05" };

/** One line under the regulation: where its rules come from, or that it has none, and the data month (#214). */
export function rulesLine({ rules_source }: CalcRegulation): string {
  const rules = rules_source ? `Rules: ${rules_source.replace(" format data", "")}` : "Not checked: no rule data for this regulation";
  return `${rules} · items and abilities modelled: Smogon usage, ${MODELLED_FROM.regulation}, ${MODELLED_FROM.month}`;
}

/** Puts a team member on a side, checked against the selected regulation; `intro` starts the note when it was loaded. */
export function loadMember({ full, master }: CalcData, state: CalcState, side: CalcSide, member: TeamMember, intro = ""): CalcState {
  const reg = state.regulation;
  const refused = { ...state, note: notListed(reg) };
  if (!listedForms(reg).includes(member.poke_id)) return refused;
  const skipped = uncalculableNote(full, member.moves);   // named here, not as "not in its damaging-move list"
  const calculable = new Set(master.moves.map((mv) => mv.id));
  const all = new Set(full.moves.map((mv) => mv.id));
  const kept = { ...member, moves: member.moves.filter((id) => calculable.has(id) || !all.has(id)) };
  const { team, notes } = resolveTeam(master, { name: "", members: [kept] }, reg.version_group);
  const m = team.members[0];
  const form = m && master.forms.find((f) => f.poke_id === m.poke_id);
  if (!form) return refused;
  if (skipped) notes.unshift(skipped);
  if (m.item && reg.items && !reg.items.includes(m.item)) notes.push(`${displayName(m.item)} is not allowed in ${reg.label}: removed.`);   // by loadSet
  const set = loadSet(master, regulationScope(reg), SIDE_RULES[side], state.sides[side], sideFromMember(form, m), m.moves, m.item);
  return { ...state, sides: { ...state.sides, [side]: set }, note: [intro, ...notes].filter(Boolean).join(" ") };
}

/** Opens a Team builder link (#attacker=… / #defender=…); another fragment changes nothing, a damaged link is named. */
export function openLink(data: CalcData, state: CalcState, hash: string): CalcState {
  try {
    const link = readCalcLink(hash);
    return link ? loadMember(data, state, link.side, link.member, `Team member loaded as ${link.side}.`) : state;
  } catch (e) {
    if (!(e instanceof TeamLinkError)) throw e;
    return { ...state, note: `The team link could not be opened: ${e.message}` };
  }
}

export const FORM_PARAMS: CalcSide[] = ["attacker", "defender"];

/** `calc.html?attacker=<poke_id>` / `?defender=<poke_id>` (#171, from the Meta Overview): that form with the default set
 *  on that side, in the first regulation that lists it when the one shown does not. */
export function openFormQuery(data: CalcData, state: CalcState, search: string): CalcState {
  let next = state;
  const say = (line: string) => [next.note, line].filter(Boolean).join(" ");
  for (const side of FORM_PARAMS) {
    const id = readFormParam(search, side);
    if (id === null) continue;
    const form = id === "invalid" ? undefined : data.master.forms.find((f) => f.poke_id === id);
    const listing = form && data.master.regulations.find((r) => calcScope(r).includes(form.poke_id));
    if (!form || !listing) {
      next = { ...next, note: say(`The link's ${side} (${form ? displayName(form.form) : id === "invalid" ? "not a Pokémon id" : `Pokémon #${id}`}) ` +
        "is not in the calculator's game data.") };
      continue;
    }
    if (!calcScope(next.regulation).includes(form.poke_id)) {   // what the other side loses there is named too
      const picked = pickRegulation(data, next, listing.id);
      next = { ...picked, note: say(`${listing.label} picked: it lists ${displayName(form.form)}.${picked.note ? ` ${picked.note}` : ""}`) };
    }
    const set = loadSet(data.master, regulationScope(next.regulation), SIDE_RULES[side], next.sides[side], defaultSide(form), []);
    next = { ...next, sides: { ...next.sides, [side]: set }, note: say(`${displayName(form.form)} opened as ${side} with the default set.`) };
  }
  return next;
}

/** A readable Team builder link: once opened it can leave the address bar (a damaged one stays). */
export function isMemberLink(hash: string): boolean {
  try {
    return readCalcLink(hash) !== null;
  } catch (e) {
    if (!(e instanceof TeamLinkError)) throw e;
    return false;
  }
}

export type Outcome = { result: CalcResult; attacker: SideInput; defender: SideInput; move: CalcMove } | { error: string };

/** One calculation of the page's input, or why there is none. */
export function calculate({ master }: CalcData, sides: CalcState["sides"], field: CalcField, engine: { calculate(request: unknown): CalcResult }): Outcome {
  const attacker = setSide(master, sides.attacker), defender = setSide(master, sides.defender);
  const bad = spreadError(attacker.evs, attacker.ivs) ?? spreadError(defender.evs, defender.ivs);
  if (bad) return { error: bad };
  const move = master.moves.find((m) => m.id === pickedMoves(sides.attacker)[0]);
  if (!move) return { error: "Pick a move." };
  try {
    const items = { attacker: sides.attacker.item, defender: sides.defender.item };
    return { result: engine.calculate(buildRequest(master, attacker, defender, move, field, items)), attacker, defender, move };
  } catch (e) {
    return { error: `The engine refused this input: ${pythonErrorMessage(e)}` };
  }
}

/** What made the number, in the engine's terms: the move, then every modifier that acted. */
export function resultFactors(r: CalcResult, attacker: SideInput, move: CalcMove): string[] {
  const names = (label: string, list: string[]) => (list.length ? [`${label}: ${list.map(displayName).join(", ")}`] : []);
  const times = (label: string, x: number) => (x === 1 ? [] : [`${label} ×${x}`]);
  const split = (label: string) => label.split(" · ").filter(Boolean);   // calc.ts labels start with " · "
  return [
    `${displayName(attacker.form.form)} ${displayName(move.name)} (${displayName(move.type)}, power ${r.power}, ${r.category})`,
    ...split(hitsLabel(r)), ...names("power", r.power_modifiers), ...names("final", r.final_modifiers),
    ...times("spread", r.spread_modifier), ...times("weather", r.weather_modifier), ...split(weatherDefenseLabel(r)),
    ...times("critical hit", r.crit_modifier), ...times("burn", r.burn_modifier), ...times("Guts Atk", r.guts_modifier),
    ...names("attack ×0.5", r.attack_modifiers), ...split(stagesLabel(r)), `type ×${r.type_modifier}`, `STAB ×${r.stab}`,
  ];
}

/** What a swap (#173) keeps for later: the side-only conditions the other Pokémon brought, so swapping twice returns to
 *  the starting state. `asAttacker` = the defender's attacker-only conditions, `asDefender` = the attacker's defender-only. */
export interface Parked {
  asAttacker: { move: number | null; hits: number | null; burned: boolean; tera: CalcTeraType | null; spatk: number };
  asDefender: { spdef: number; screens: CalcScreen[] };
}

export const NOTHING_PARKED: Parked = { asAttacker: { move: null, hits: null, burned: false, tera: null, spatk: 0 }, asDefender: { spdef: 0, screens: [] } };

export const SWAP_NOTE = "Attacker and defender swapped: each keeps its set, stat stages, burn, Tera type and screens; the move is the one it " +
  "last used as attacker, else its first damaging move. Weather and the other battle conditions stay.";

/** Swaps the attacker and the defender (#173): each Pokémon takes its set and its own conditions to the other side. The
 *  new attacker uses the move it had when it last attacked (when it still learns it), else its first damaging move. */
export function swapSides({ master }: CalcData, state: CalcState, field: CalcField, parked: Parked): { state: CalcState; field: CalcField; parked: Parked } {
  const { attacker: a, defender: d } = state.sides;
  const scope = regulationScope(state.regulation);
  const first = pickForm(master, scope, SIDE_RULES.attacker, { ...d, moves: [null] }, d.formId).moves[0] ?? null;
  const learned = (id: number | null) => id !== null && pickForm(master, scope, SIDE_RULES.attacker, { ...d, moves: [id] }, d.formId).moves[0] === id;
  const move = learned(parked.asAttacker.move) ? parked.asAttacker.move : first;
  return {
    state: { ...state, sides: { attacker: { ...d, moves: [move] }, defender: { ...a, moves: [] } }, note: SWAP_NOTE },
    field: { ...field, attacker_burned: parked.asAttacker.burned, attacker_tera: parked.asAttacker.tera, hits: parked.asAttacker.hits,
      attacker_stages: { atk: field.defender_stages.atk, spatk: parked.asAttacker.spatk, def: field.defender_stages.def },
      defender_stages: { def: field.attacker_stages.def, spdef: parked.asDefender.spdef, atk: field.attacker_stages.atk },
      defender_screens: parked.asDefender.screens },
    parked: { asAttacker: { move: a.moves[0] ?? null, hits: field.hits ?? null, burned: field.attacker_burned, tera: field.attacker_tera,
      spatk: field.attacker_stages.spatk }, asDefender: { spdef: field.defender_stages.spdef, screens: field.defender_screens } },
  };
}
