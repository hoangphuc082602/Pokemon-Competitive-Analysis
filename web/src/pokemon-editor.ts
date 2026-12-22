// One Pokémon's set (form, ability, nature, EVs / IVs, moves) as form controls, for the team builder (team-panel.ts: four
// moves, item). The damage calc uses the React version (components/pokemon-editor, #161), which replaces this one in #128 M5 module 4.
// DOM only; the rules (spread limits, learnsets) are in calc.ts.
import {
  defaultSide, defaultVersionGroup, displayName, learnsetNote, moveLabel, movesFor, STATS, type CalcForm, type CalcMaster, type SideInput,
  type Stats,
} from "./calc";

export const STAT_LABEL: Record<string, string> = { hp: "HP", atk: "Atk", def: "Def", spatk: "SpA", spdef: "SpD", spe: "Spe" };

export function el<K extends keyof HTMLElementTagNameMap>(tag: K, props: Partial<HTMLElementTagNameMap[K]> = {},
  ...children: (Node | string)[]): HTMLElementTagNameMap[K] {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

export function options(select: HTMLSelectElement, items: [string, string][], selected?: string) {
  select.replaceChildren(...items.map(([value, label]) => el("option", { value, label, textContent: label })));
  if (selected !== undefined && items.some(([v]) => v === selected)) select.value = selected;
}

function natureLabel(n: CalcMaster["natures"][number]): string {
  const name = displayName(n.name);
  return n.increased && n.decreased && n.increased !== n.decreased
    ? `${name} (+${STAT_LABEL[n.increased]} −${STAT_LABEL[n.decreased]})` : `${name} (neutral)`;
}

function spreadInputs(legend: string, value: number, max: number):
  { box: HTMLFieldSetElement; read: () => Stats; write: (v: Stats) => void } {
  const inputs = STATS.map((s) => el("input", { type: "number", min: "0", max: String(max), step: "1", value: String(value),
    inputMode: "numeric", ariaLabel: `${legend} ${STAT_LABEL[s]}` }));
  const box = el("fieldset", { className: "spread" }, el("legend", { textContent: legend }),
    ...STATS.map((s, i) => el("label", {}, STAT_LABEL[s], inputs[i])));
  const read = () => Object.fromEntries(STATS.map((s, i) => [s, Number(inputs[i].value)])) as Stats;
  const write = (v: Stats) => STATS.forEach((s, i) => { inputs[i].value = String(v[s]); });
  return { box, read, write };
}

export interface PokemonEditor {
  read(): SideInput;
  /** Picked move ids, in slot order, without blanks or repeats. */
  moves(): number[];
  /** Held item name, "" = none (always "" without the item control). */
  item(): string;
  /** Tera type, "" = not chosen (always "" without the Tera control). */
  tera(): string;
  /** Shows this set; moves the form cannot use are left blank. Fires no change event. */
  load(side: SideInput, moves: number[], item?: string, tera?: string): void;
  /** Lists only the forms `formIds` and the items `itemNames` (null = all, #147) and the learnsets of `versionGroup`
   * (#37); keeps the picked form, ability, item and moves where they still apply. Returns what it had to change (nothing
   * changes silently); with keepOutside the picked form, item and moves stay, marked. Fires no change event. */
  setScope(versionGroup: string, formIds: number[] | null, itemNames?: string[] | null): string[];
}

export interface EditorOptions {
  /** Form slug shown first; the first form (by name) when absent from the data. */
  preferred?: string;
  /** 0 = no move (defender), 1 = one required move (attacker), more = optional slots with a blank (team). */
  moveSlots: number;
  /** Shows an item control (team builder, calculator: the damage engine models a few items, #66). */
  withItem?: boolean;
  /** Shows a Tera type control (team builder, #41): the type list given, plus "not chosen"; not used by the engine. */
  teraTypes?: readonly string[];
  /** Game whose learnsets are listed (PokéAPI version group); default: the newest regulation's. */
  versionGroup?: string;
  /** load / setScope keep a picked form, item or move outside the scope, as an option marked OUTSIDE (team builder: a team is never
   * changed by looking at another regulation); default: it is replaced / removed. */
  keepOutside?: boolean;
  /** Called on every edit made by the user. */
  onChange: () => void;
}

/** Suffix of an option kept although the regulation does not allow or list it. */
export const OUTSIDE = "not in this regulation";

export function createPokemonEditor(root: HTMLElement, master: CalcMaster, opts: EditorOptions): PokemonEditor {
  const forms = [...master.forms].sort((a, b) => displayName(a.form).localeCompare(displayName(b.form)));
  const byId = new Map(forms.map((f) => [String(f.poke_id), f]));
  const start = forms.find((f) => f.form === opts.preferred) ?? forms[0];
  let versionGroup = opts.versionGroup ?? defaultVersionGroup(master);
  const pokemon = el("select"), ability = el("select"), nature = el("select"), item = el("select"), tera = el("select");
  const moveSelects = Array.from({ length: opts.moveSlots }, () => el("select"));
  const note = el("p", { className: "note" });
  const moveNote = el("p", { className: "note" });
  options(pokemon, forms.map((f) => [String(f.poke_id), displayName(f.form)]), String(start.poke_id));
  options(nature, master.natures.map((n) => [n.name, natureLabel(n)]), "hardy");
  const evs = spreadInputs("EVs", 0, 252), ivs = spreadInputs("IVs", 31, 31);
  const types = el("span", { className: "muted" });
  const optional = opts.moveSlots > 1;
  if (opts.teraTypes) {
    options(tera, [["", "— not chosen —"], ...opts.teraTypes.map((t): [string, string] => [t, displayName(t)])], "");
  }
  const listItems = (names: string[] | null) => {
    item.replaceChildren(el("option", { value: "", textContent: "— no item —" }));
    const groups = new Map<string, HTMLOptGroupElement>();
    const allowed = names && new Set(names);
    for (const it of master.items) {
      if (allowed && !allowed.has(it.name)) continue;
      if (!groups.has(it.category)) groups.set(it.category, el("optgroup", { label: displayName(it.category) }));
      groups.get(it.category)!.append(el("option", { value: it.name, textContent: displayName(it.name) }));
    }
    item.append(...[...groups.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([, g]) => g));
  };
  if (opts.withItem) listItems(null);

  const form = (): CalcForm => byId.get(pokemon.value) ?? start;
  /** Picks a move; one the list lacks is added marked OUTSIDE with keepOutside, else left blank (the first when required). */
  const pickMove = (sel: HTMLSelectElement, id: string) => {
    if (![...sel.options].some((o) => o.value === id)) {
      const move = opts.keepOutside ? master.moves.find((m) => String(m.id) === id) : undefined;
      if (!move) {
        if (optional) sel.value = "";
        return;
      }
      sel.append(el("option", { value: id, textContent: `${moveLabel(move)} (${OUTSIDE})` }));
    }
    sel.value = id;
  };
  const refreshForm = () => {
    const f = form();
    options(ability, f.abilities.map((a) => [a, displayName(a)]), defaultSide(f).ability);
    types.textContent = f.types.map(displayName).join(" / ");
    const from = master.forms.find((x) => x.poke_id === f.abilities_from);
    note.textContent = f.abilities_from === null ? ""
      : `Abilities: ${from ? displayName(from.form) : f.species}'s (the game data has none for this form).`;
    if (opts.moveSlots === 0) return;
    const { moves } = movesFor(master, f, versionGroup);
    const items: [string, string][] = moves.map((m) => [String(m.id), moveLabel(m)]);
    for (const sel of moveSelects) options(sel, optional ? [["", "—"], ...items] : items, sel.value);
    moveNote.textContent = learnsetNote(master, f, versionGroup);
  };
  pokemon.addEventListener("change", refreshForm);
  refreshForm();

  const moveRow = opts.moveSlots === 0 ? [] : [
    el("div", { className: optional ? "member-moves" : "filters" },
      ...moveSelects.map((sel, i) => el("label", {}, optional ? `Move ${i + 1}` : "Move", sel))),
    moveNote,
  ];
  root.append(
    el("div", { className: "filters" },
      el("label", {}, "Pokémon", pokemon), el("label", {}, "Ability", ability), el("label", {}, "Nature", nature),
      ...(opts.withItem ? [el("label", {}, "Item", item)] : []),
      ...(opts.teraTypes ? [el("label", {}, "Tera type", tera)] : [])),
    el("p", { className: "context" }, "Type: ", types),
    note,
    ...moveRow,
    evs.box,
    el("details", {}, el("summary", { textContent: "IVs (31 by default)" }), ivs.box),
  );
  root.addEventListener("input", opts.onChange);
  root.addEventListener("change", opts.onChange);

  return {
    read: () => ({ form: form(), ability: ability.value, nature: nature.value, evs: evs.read(), ivs: ivs.read() }),
    moves: () => [...new Set(moveSelects.map((s) => Number(s.value)).filter((v) => v > 0))],
    item: () => (opts.withItem ? item.value : ""),
    tera: () => (opts.teraTypes ? tera.value : ""),
    load(s, moves, held = "", teraType = "") {
      pokemon.value = String(s.form.poke_id);
      refreshForm();
      ability.value = s.ability;
      nature.value = s.nature;
      evs.write(s.evs);
      ivs.write(s.ivs);
      if (opts.withItem) item.value = held;
      if (opts.teraTypes) tera.value = teraType;
      moveSelects.forEach((sel, i) => {
        pickMove(sel, moves[i] === undefined ? "" : String(moves[i]));
      });
    },
    setScope(group, formIds, itemNames = null) {
      versionGroup = group;
      const changes: string[] = [];
      const ids = formIds && new Set(formIds);
      const allowed = ids === null ? forms : forms.filter((f) => ids.has(f.poke_id));
      const shown = allowed.length > 0 ? allowed : forms;
      const before = pokemon.value, abilityBefore = ability.value, itemBefore = item.value;
      const movesBefore = moveSelects.map((s) => s.value);
      const inScope = shown.find((f) => String(f.poke_id) === before);
      const outside = !inScope && opts.keepOutside ? byId.get(before) : undefined;
      const keep = inScope ?? outside ?? shown.find((f) => f.form === opts.preferred) ?? shown[0];
      const listed = shown.map((f): [string, string] => [String(f.poke_id), displayName(f.form)]);
      if (outside) listed.unshift([before, `${displayName(outside.form)} (${OUTSIDE})`]);
      options(pokemon, listed, String(keep.poke_id));
      if (pokemon.value !== before) changes.push(`${displayName(byId.get(before)!.form)} replaced by ${displayName(keep.form)}`);
      refreshForm();
      if (pokemon.value === before && [...ability.options].some((o) => o.value === abilityBefore)) ability.value = abilityBefore;
      if (opts.keepOutside) moveSelects.forEach((sel, i) => pickMove(sel, movesBefore[i]));
      if (opts.withItem) {
        listItems(itemNames);
        if (itemBefore && opts.keepOutside && itemNames && !itemNames.includes(itemBefore)) {
          item.append(el("option", { value: itemBefore, textContent: `${displayName(itemBefore)} (${OUTSIDE})` }));
        }
        item.value = itemBefore;
        if (item.value !== itemBefore) {
          item.value = "";
          changes.push(`${displayName(itemBefore)} removed`);
        }
      }
      return changes;
    },
  };
}
