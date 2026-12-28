// Pokémon explorer (#175): the page's view in the URL and one form's mechanics profile from calc_master.json (PokéAPI
// game data). No DOM, no engine. URL contract: pokemon.html?form=<poke_id>&reg=<regulation id>[&band=<band>] (`reg`
// picks the game whose learnset is listed, and with `band` the observed figures of #176).
import { displayName, GAME_LABEL, learnsetNote, listedForms, movesFor, STATS, type CalcForm, type CalcMaster, type CalcMove,
  type CalcRegulation, type Stat } from "../../../calc";
import { readFormParam } from "../../links";

export interface ExplorerView {
  /** null = no form asked for; "unknown" = the link names a form the data does not hold (`asked` is what it named). */
  form: CalcForm | null | "unknown";
  asked: string;
  regulation: CalcRegulation;
  /** Rating band of the observed figures (#176); "all" by default. */
  band: string;
}

export function readView(search: string, master: CalcMaster): ExplorerView {
  const p = new URLSearchParams(search);
  const id = readFormParam(search, "form");
  const form = id === null ? null : id === "invalid" ? "unknown" : master.forms.find((f) => f.poke_id === id) ?? "unknown";
  const regulation = master.regulations.find((r) => r.id === p.get("reg")) ?? master.regulations.find((r) => r.forms.length > 0)
    ?? master.regulations[0];   // the newest one seen in replays: a new regulation has rules first, no observed figures (#232)
  return { form, asked: p.get("form") ?? "", regulation, band: p.get("band") || "all" };
}

export function writeView(formId: number | null, regulation: string, band = "all"): string {
  const p = new URLSearchParams();
  if (formId !== null) p.set("form", String(formId));
  p.set("reg", regulation);
  if (band !== "all") p.set("band", band);
  return `?${p.toString()}`;
}

export const STAT_NAMES: Record<Stat, string> = { hp: "HP", atk: "Attack", def: "Defense", spatk: "Sp. Atk", spdef: "Sp. Def", spe: "Speed" };

/** Every form of the data, by name; a Mega form is named as such and never merged with its base form. */
export function formChoices(master: CalcMaster): { value: string; label: string }[] {
  return [...master.forms].sort((a, b) => displayName(a.form).localeCompare(displayName(b.form)))
    .map((f) => ({ value: String(f.poke_id), label: `${displayName(f.form)}${f.mega ? " (Mega, battle only)" : ""}` }));
}

export interface Profile {
  name: string;
  types: string[];
  stats: { stat: Stat; label: string; value: number }[];
  total: number;
  abilities: string[];
  /** "Abilities from …" when the form has none of its own in the data. */
  abilitiesNote: string;
  game: string;
  moves: CalcMove[];
  /** Where the move list comes from when it is not the form's own learnset of that game ("" otherwise). */
  movesNote: string;
  /** The picked regulation lists this form (allowed, or seen in its team usage). */
  listed: boolean;
}

export function profile(master: CalcMaster, form: CalcForm, reg: CalcRegulation): Profile {
  const from = form.abilities_from === null ? null : master.forms.find((f) => f.poke_id === form.abilities_from);
  const stats = STATS.map((stat) => ({ stat, label: STAT_NAMES[stat], value: form.base_stats[stat] }));
  return {
    name: displayName(form.form), types: form.types, stats, total: stats.reduce((t, s) => t + s.value, 0),
    abilities: form.abilities.map(displayName),
    abilitiesNote: form.abilities_from === null ? "" : `Abilities from ${from ? displayName(from.form) : form.species}: this form has none in the data.`,
    game: GAME_LABEL[reg.version_group] ?? displayName(reg.version_group),
    moves: movesFor(master, form, reg.version_group).moves,
    movesNote: learnsetNote(master, form, reg.version_group),
    listed: [...listedForms(reg), ...reg.mega_forms].includes(form.poke_id),
  };
}
