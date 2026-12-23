// Links between the pages (#171, UX-09). URL contracts, next to the share link (team.ts, `#team=`) and the calc member
// link (`calc.html#attacker=` / `#defender=`, team.ts calcLink):
//   team.html?add=<poke_id>                     adds that form (PokéAPI poke_id, as in calc_master.json and the usage rows)
//                                               to the team shown, once: the parameter leaves the address bar
//   calc.html?attacker=<poke_id>, ?defender=…   opens that form with the default set on that side, once
//   ./?reg=<regulation>&band=<band>&sp=<species_id>#detail   the Meta Overview's species detail (data.ts writeFilters)
//   method.html#<anchor>                        a section of the method page (#212), one of METHOD_ANCHORS
// No engine: the Meta Overview imports it, so it must not import calc.ts or team.ts.
import { writeFilters } from "../data";

export const ADD_PARAM = "add";

/** The address bar's query string, and how to drop parameters from it once they are read (a reload must not repeat them). */
export interface QuerySource { read(): string; clear(names: string[]): void }

export const browserQuery = (): QuerySource => ({
  read: () => window.location.search,
  clear: (names) => window.history.replaceState(null, "", window.location.pathname + withoutParams(window.location.search, names) + window.location.hash),
});
export type FormSide = "attacker" | "defender";

export const teamAddUrl = (pokeId: number) => `./team.html?${ADD_PARAM}=${pokeId}`;
export const calcFormUrl = (side: FormSide, pokeId: number) => `./calc.html?${side}=${pokeId}`;
export const metaDetailUrl = (regulation: string, band: string, speciesId: number) =>
  `./${writeFilters({ regulation, band, query: "", species: speciesId, page: 1 })}#detail`;

/** The blocks of the Meta Overview with an ⓘ, each a section of method.html. */
export const META_ANCHORS = ["usage", "partners", "matchups", "trend", "tera", "smogon-usage"] as const;
export type MetaAnchor = (typeof META_ANCHORS)[number];
/** Every section of method.html a link can open: the Meta Overview's, the damage calc's, the team builder's and the data sources. */
export const METHOD_ANCHORS = [...META_ANCHORS, "damage-calc", "team-analysis", "suggestions", "team-duos", "data-sources"] as const;
export type MethodAnchor = (typeof METHOD_ANCHORS)[number];
export const methodUrl = (anchor: MethodAnchor) => `./method.html#${anchor}`;

/** The form id a query parameter holds: null when absent, "invalid" when it is not a positive whole number. */
export function readFormParam(search: string, name: string): number | null | "invalid" {
  const raw = new URLSearchParams(search).get(name);
  if (raw === null) return null;
  const id = Number(raw);
  return /^\d+$/.test(raw) && Number.isSafeInteger(id) && id > 0 ? id : "invalid";
}

/** The search string without these parameters ("" when nothing is left). */
export function withoutParams(search: string, names: string[]): string {
  const p = new URLSearchParams(search);
  for (const n of names) p.delete(n);
  const rest = p.toString();
  return rest ? `?${rest}` : "";
}

/** PokéAPI species id of a form: its own id below 10000 (a species' default form), else the default form of the same
 *  species in `forms`; null when that form is not listed. */
export function speciesIdOf(forms: { poke_id: number; species: string }[], pokeId: number): number | null {
  if (pokeId < 10000) return pokeId;
  const species = forms.find((f) => f.poke_id === pokeId)?.species;
  return forms.find((f) => f.species === species && f.poke_id < 10000)?.poke_id ?? null;
}
