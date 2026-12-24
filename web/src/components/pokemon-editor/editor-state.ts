// Rules of the Pokémon set editor (#161), no DOM: what a form or regulation change keeps, and what each control lists.
// Same behaviour as pokemon-editor.ts, which the Team builder uses until it moves to React (#128, M5 module 4).
import {
  defaultSide, displayName, moveLabel, movesFor, STATS, type CalcForm, type CalcMaster, type CalcMove, type SideInput, type Stat, type Stats,
} from "../../calc";
import type { Shares } from "./smogon-usage";

/** Suffix of a choice kept although the regulation does not allow or list it. */
export const OUTSIDE = "not in this regulation";

export const STAT_LABEL: Record<Stat, string> = { hp: "HP", atk: "Atk", def: "Def", spatk: "SpA", spdef: "SpD", spe: "Spe" };

/** What the editor holds. EVs / IVs stay as typed, so a box can be emptied; `setSide` reads them as numbers. */
export interface PokemonSet {
  formId: number;
  ability: string;
  nature: string;
  evs: Record<Stat, string>;
  ivs: Record<Stat, string>;
  /** One entry per move slot, null = blank. */
  moves: (number | null)[];
  item: string;   // "" = none
  tera: string;   // "" = not chosen
}

/** What a regulation lists: its game's learnsets, its forms and items (null = all, not checked). */
export interface EditorScope {
  versionGroup: string;
  formIds: number[] | null;
  itemNames: string[] | null;
}

export interface EditorRules {
  /** 0 = no move (defender), 1 = one required move (attacker), more = optional slots with a blank (team). */
  moveSlots: number;
  /** Form slug shown first; the first listed form when absent. */
  preferred?: string;
  /** Keep a picked form, item or move outside the scope, marked OUTSIDE (a team is never changed by looking at another
   *  regulation); default: it is replaced / removed. */
  keepOutside?: boolean;
}

export interface Choice { value: string; label: string }
export interface ChoiceGroup { label: string; options: Choice[] }

const byLabel = (a: { label: string }, b: { label: string }) => a.label.localeCompare(b.label);
const typed = (v: Stats) => Object.fromEntries(STATS.map((s) => [s, String(v[s])])) as Record<Stat, string>;
const numbers = (v: Record<Stat, string>) => Object.fromEntries(STATS.map((s) => [s, Number(v[s])])) as Stats;

/** The form of a set. Sets come from this module's functions, so the form is always in the data. */
export function formOf(master: CalcMaster, formId: number): CalcForm {
  const form = master.forms.find((f) => f.poke_id === formId);
  if (!form) throw new Error(`form ${formId} is not in the game data`);
  return form;
}

/** The forms listed, by name; every form when the data has none of the regulation's. */
function scopedForms(master: CalcMaster, scope: EditorScope): CalcForm[] {
  const ids = scope.formIds && new Set(scope.formIds);
  const allowed = ids ? master.forms.filter((f) => ids.has(f.poke_id)) : master.forms;
  return [...(allowed.length > 0 ? allowed : master.forms)].sort((a, b) => displayName(a.form).localeCompare(displayName(b.form)));
}

const defaultForm = (forms: CalcForm[], rules: EditorRules) => forms.find((f) => f.form === rules.preferred) ?? forms[0];

const learned = (master: CalcMaster, scope: EditorScope, formId: number): CalcMove[] =>
  movesFor(master, formOf(master, formId), scope.versionGroup).moves;

/** A move the list lacks: kept with `keepOutside`, else the first move of a required slot, blank in an optional one. */
function fitMove(master: CalcMaster, list: CalcMove[], rules: EditorRules, id: number | null, keepOutside: boolean): number | null {
  if (id !== null && list.some((m) => m.id === id)) return id;
  if (id !== null && keepOutside && master.moves.some((m) => m.id === id)) return id;
  return rules.moveSlots === 1 ? list[0]?.id ?? null : null;
}

const moveName = (master: CalcMaster, id: number) => displayName(master.moves.find((m) => m.id === id)?.name ?? `move #${id}`);

const itemListed = (master: CalcMaster, scope: EditorScope, name: string) =>
  master.items.some((i) => i.name === name) && (scope.itemNames === null || scope.itemNames.includes(name));

const keepsItem = (master: CalcMaster, scope: EditorScope, rules: EditorRules, name: string) =>
  name === "" || itemListed(master, scope, name) || (!!rules.keepOutside && scope.itemNames !== null && !scope.itemNames.includes(name));

export function initialSet(master: CalcMaster, scope: EditorScope, rules: EditorRules): PokemonSet {
  const side = defaultSide(defaultForm(scopedForms(master, scope), rules));
  const list = learned(master, scope, side.form.poke_id);
  return { formId: side.form.poke_id, ability: side.ability, nature: side.nature, evs: typed(side.evs), ivs: typed(side.ivs),
    moves: Array.from({ length: rules.moveSlots }, () => fitMove(master, list, rules, null, false)), item: "", tera: "" };
}

/** The visitor picks another Pokémon: its first ability and the moves it learns; the rest of the set stays. */
export function pickForm(master: CalcMaster, scope: EditorScope, rules: EditorRules, set: PokemonSet, formId: number): PokemonSet {
  const list = learned(master, scope, formId);
  return { ...set, formId, ability: defaultSide(formOf(master, formId)).ability,
    moves: set.moves.map((id) => fitMove(master, list, rules, id, false)) };
}

/** Another regulation: keeps what still applies; `changes` names a Pokémon, its move or an item it had to change. */
export function applyScope(master: CalcMaster, scope: EditorScope, rules: EditorRules, set: PokemonSet): { set: PokemonSet; changes: string[] } {
  const changes: string[] = [];
  const forms = scopedForms(master, scope);
  const stays = rules.keepOutside || forms.some((f) => f.poke_id === set.formId);
  const formId = stays ? set.formId : defaultForm(forms, rules).poke_id;
  if (!stays) changes.push(`${displayName(formOf(master, set.formId).form)} replaced by ${displayName(formOf(master, formId).form)}`);
  const list = learned(master, scope, formId);
  const next = { ...set, formId, ability: stays ? set.ability : defaultSide(formOf(master, formId)).ability,
    moves: set.moves.map((id) => fitMove(master, list, rules, id, !!rules.keepOutside)) };
  if (stays) set.moves.forEach((id, i) => {   // another Pokémon brings its own moves: only its name is reported
    if (id === null || next.moves[i] === id) return;
    const now = next.moves[i];
    changes.push(now === null ? `${moveName(master, id)} removed` : `${moveName(master, id)} replaced by ${moveName(master, now)}`);
  });
  if (!keepsItem(master, scope, rules, set.item)) {
    changes.push(`${displayName(set.item)} removed`);
    next.item = "";
  }
  return { set: next, changes };
}

/** Shows a saved set. The caller checks that the regulation lists its form, unless `keepOutside`. */
export function loadSet(master: CalcMaster, scope: EditorScope, rules: EditorRules, set: PokemonSet, side: SideInput, moves: number[],
  item = "", tera = ""): PokemonSet {
  const formId = side.form.poke_id;
  const list = learned(master, scope, formId);
  // a required slot without a usable move keeps the move shown before when the new form learns it
  const before = pickForm(master, scope, rules, set, formId).moves;
  const fit = (id: number | null) => fitMove(master, list, rules, id, !!rules.keepOutside);
  return { formId, ability: side.ability, nature: side.nature, evs: typed(side.evs), ivs: typed(side.ivs),
    moves: before.map((kept, i) => {
      const id = moves[i] ?? null;
      return rules.moveSlots === 1 && (id === null || fit(id) !== id) ? kept : fit(id);
    }),
    item: keepsItem(master, scope, rules, item) ? item : "", tera };
}

export const setSide = (master: CalcMaster, set: PokemonSet): SideInput =>
  ({ form: formOf(master, set.formId), ability: set.ability, nature: set.nature, evs: numbers(set.evs), ivs: numbers(set.ivs) });

/** Picked move ids in slot order, without blanks or repeats. */
export const pickedMoves = (set: PokemonSet): number[] => [...new Set(set.moves.filter((id) => id !== null))];

export function formChoices(master: CalcMaster, scope: EditorScope, rules: EditorRules, set: Pick<PokemonSet, "formId">): Choice[] {
  const forms = scopedForms(master, scope);
  const list = forms.map((f) => ({ value: String(f.poke_id), label: displayName(f.form) }));
  if (rules.keepOutside && !forms.some((f) => f.poke_id === set.formId)) {
    list.unshift({ value: String(set.formId), label: `${displayName(formOf(master, set.formId).form)} (${OUTSIDE})` });
  }
  return list;
}

const NO_SHARES: Shares = new Map();
const shareText = (share: number) => (share < 0.0005 ? "<0.1%" : `${(100 * share).toFixed(1)}%`);
/** The choices with a share first, highest first and labelled with it, then the others in their own order (#209). */
function byShare<T extends { name: string }>(entries: T[], shares: Shares, choice: (e: T) => Choice): { used: Choice[]; rest: T[] } {
  const share = (e: T) => shares.get(e.name) ?? 0;
  const used = entries.filter((e) => share(e) > 0).sort((a, b) => share(b) - share(a))
    .map((e) => ({ ...choice(e), label: `${choice(e).label} · ${shareText(share(e))}` }));
  return { used, rest: entries.filter((e) => share(e) <= 0) };
}

/** The items listed: those with a Smogon share, then the others grouped by category; an item kept from outside the regulation comes last, in a group of its own. */
export function itemChoices(master: CalcMaster, scope: EditorScope, rules: EditorRules, set: Pick<PokemonSet, "item">, shares = NO_SHARES): ChoiceGroup[] {
  const allowed = scope.itemNames && new Set(scope.itemNames);
  const groups = new Map<string, Choice[]>();
  const choice = (it: { name: string }) => ({ value: it.name, label: displayName(it.name) });
  const { used, rest } = byShare(master.items.filter((it) => !allowed || allowed.has(it.name)), shares, choice);
  for (const it of rest) {
    const label = displayName(it.category);
    groups.set(label, [...(groups.get(label) ?? []), choice(it)]);
  }
  const list = [...groups].map(([label, options]) => ({ label, options })).sort(byLabel);
  if (used.length > 0) list.unshift({ label: "Smogon usage", options: used });
  if (set.item && !itemListed(master, scope, set.item) && keepsItem(master, scope, rules, set.item)) {
    list.push({ label: "Outside the regulation", options: [{ value: set.item, label: `${displayName(set.item)} (${OUTSIDE})` }] });
  }
  return list;
}

/** The moves of one slot: those with a Smogon share, then the others by name. */
export function moveChoices(master: CalcMaster, scope: EditorScope, rules: EditorRules, set: Pick<PokemonSet, "formId" | "moves">, slot: number,
  shares = NO_SHARES): Choice[] {
  const moves = learned(master, scope, set.formId);
  const choice = (m: CalcMove) => ({ value: String(m.id), label: moveLabel(m) });
  const { used, rest } = byShare(moves, shares, choice);
  const list = [...used, ...rest.map(choice)];
  const picked = set.moves[slot];
  const outside = rules.keepOutside && !moves.some((m) => m.id === picked) ? master.moves.find((m) => m.id === picked) : undefined;
  if (outside) list.push({ value: String(outside.id), label: `${moveLabel(outside)} (${OUTSIDE})` });
  return list;
}
