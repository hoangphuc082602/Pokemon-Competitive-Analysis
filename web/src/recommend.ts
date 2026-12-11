// Team recommendations (#56): the recommendation dataset written by python/analytics/export_web.py, the request sent
// to the hybrid scorer (python/recommendation/recommend_facade.py, run through Pyodide) and its response. Pure: no DOM,
// no Pyodide; tested with Vitest. Every score comes from the Python scorer: nothing is recomputed here.
import type { CalcForm, CalcMaster } from "./calc";
import { DataError, isObject, type FileEntry, type Manifest } from "./data";
import type { Team } from "./team";

export const SUGGESTIONS = 10;   // k of recommend()
export type Component = "usage" | "lift" | "matchup";
export const COMPONENTS: Component[] = ["usage", "lift", "matchup"];

/** recommendation/<regulation>__<band>.json: columnar component tables of one regulation x band. */
export interface RecommendationFile {
  regulation: string;
  rating_band: string;
  version_group: string;
  player_battles: number;
  min_n: number;
  top_meta: number;
  weights: Record<Component, number>;
  weights_version?: string;          // frozen weights (#55): 12 hex digits, or "placeholder"; absent before #55
  species: Record<string, number>;   // species name -> species_id of every species in the file
  usage: { species_id: number[]; poke_id: (number | null)[]; label: string[]; appearances: number[] };
  meta: { species_id: number[]; appearances: number[] };
  lift: { species_a_id: number[]; species_b_id: number[]; teams_both: number[]; lift: number[] };
  matchup: { species_a_id: number[]; species_b_id: number[]; battles: number[]; win_rate_vs_expected: number[] };
  sets?: Record<string, SetInfo>;    // #58: common set per candidate species_id (schema v8); absent before
}

/** One Tera type / ability / move of a common set: n player-battles, share of the set's denominator. */
export interface SetItem { name: string; n: number; share: number }

/** Common set of a species (#58), species level, observed usage, not a recommendation: Tera types as a share of its
 *  Tera events, abilities and moves as a share of its sent-out appearances. */
export interface SetInfo {
  sent_out: number | null;
  tera_events: number | null;
  tera_types: SetItem[];
  abilities: SetItem[];
  moves: SetItem[];
}

export const TOP_MOVES = 8;
/** #139: held items are parsed (battle_item, #67) but the export's sets carry none; EV / IV spreads never show in replays. */
export const SET_NOT_AVAILABLE = "Held items revealed in replays are not part of this exported common set; " +
  "EV / IV spreads cannot be seen in replays.";

/** The common set of a species in the file, items with n >= min_n only (BR-10) and at most TOP_MOVES moves;
 *  undefined when nothing is left. */
export function setInfo(file: RecommendationFile, speciesId: number): SetInfo | undefined {
  const s = file.sets?.[String(speciesId)];
  if (!s) return undefined;
  const keep = (items: SetItem[]) => items.filter((i) => i.n >= file.min_n);
  const out = { ...s, tera_types: keep(s.tera_types), abilities: keep(s.abilities), moves: keep(s.moves).slice(0, TOP_MOVES) };
  return out.tera_types.length || out.abilities.length || out.moves.length ? out : undefined;
}

export interface RecommendRequest {
  regulation: string;
  rating_band: string;
  team: [number, number | null][];   // [species_id, poke_id]
  k: number | null;
}

/** python.recommendation.scorer.Candidate as JSON. */
export interface Candidate {
  species_id: number;
  poke_id: number | null;
  score: number;
  contributions: Record<Component, number>;   // weighted; they add up to the score
  usage: { share: number; appearances: number; n: number };
  lift: { value: number; pairs: { species_id: number; lift: number; n: number }[] };
  matchup: {
    value: number | null;
    coverage: number;
    low_coverage: boolean;
    pairs: { species_id: number; vs_expected: number; n: number; weight: number }[];
    missing: number[];
  };
}

/** recommend_facade.suggest_swaps_json (#57): threshold omitted = the scorer's SWAP_THRESHOLD. */
export interface SwapRequest {
  regulation: string;
  rating_band: string;
  team: [number, number | null][];
  threshold?: number;
}

/** python.recommendation.scorer.Swap as JSON: member_out scored with the other members, candidate_in the best other
 *  candidate for that slot, gain = the score difference (> threshold). */
export interface Swap { member_out: Candidate; candidate_in: Candidate; gain: number }

export interface SwapResult {
  threshold: number;
  swaps: Swap[];                          // largest gain first
  unscored: [number, number | null][];    // members with no score in the cell (n < min_n or unknown): never swapped out
}

/** How the file's weights were chosen, for the panel: frozen after the grid search (#55) or placeholders. The role /
 *  type-gap component of the evaluated hybrid has no data on the page, so it is not applied here. */
export function weightsNote(f: RecommendationFile): string {
  const v = f.weights_version;
  const how = v && v !== "placeholder" ? `weights tuned on the validation split, version ${v}` : "placeholder weights, not tuned";
  return `${how}; the role / type-gap component of the evaluated hybrid is not applied here`;
}

const KEYS = ["regulation", "rating_band", "version_group", "player_battles", "min_n", "top_meta", "weights", "species",
  "usage", "meta", "lift", "matchup"];

export function parseRecommendationFile(json: unknown, regulation: string, band: string): RecommendationFile {
  if (!isObject(json) || KEYS.some((k) => !(k in json)) || !isObject(json.usage) || !Array.isArray(json.usage.species_id)) {
    throw new DataError("invalid", "not a recommendation file");
  }
  if (json.regulation !== regulation || json.rating_band !== band) {
    throw new DataError("mismatch", `the recommendation file holds ${String(json.regulation)} / ${String(json.rating_band)}`);
  }
  return json as unknown as RecommendationFile;
}

/** The recommendation file of a regulation x band, or undefined (never another band's). */
export const recommendationEntry = (m: Manifest, regulation: string, band: string): FileEntry | undefined =>
  m.datasets.recommendation.find((f) => f.regulation === regulation && f.rating_band === band);

/** Regulations with a recommendation file, newest first (calc_master order, else the manifest's). */
export function recommendationRegulations(m: Manifest, master: CalcMaster): { id: string; label: string }[] {
  const has = new Set(m.datasets.recommendation.map((f) => f.regulation));
  const newest = master.regulations.filter((r) => has.has(r.id)).map((r) => ({ id: r.id, label: r.label }));
  const rest = [...has].filter((id) => !newest.some((r) => r.id === id))
    .map((id) => ({ id, label: m.regulations.find((r) => r.id === id)?.label ?? id }));
  return [...newest, ...rest];
}

/** Bands of a regulation with a recommendation file, in manifest order; 'all' first when present. */
export function recommendationBands(m: Manifest, regulation: string): string[] {
  const bands = m.datasets.recommendation.filter((f) => f.regulation === regulation).map((f) => f.rating_band);
  return [...bands.filter((b) => b === "all"), ...bands.filter((b) => b !== "all")];
}

/** The team as the scorer reads it: [species_id, poke_id] of each member whose species is in the file; the others
 * (species never seen in this regulation x band) are listed by name and leave the scores unchanged. */
export function scorerTeam(file: RecommendationFile, master: CalcMaster, team: Team):
  { team: [number, number | null][]; unseen: string[] } {
  const forms = new Map(master.forms.map((f) => [f.poke_id, f]));
  const out: [number, number | null][] = [], unseen: string[] = [];
  for (const m of team.members) {
    const form = forms.get(m.poke_id);
    const sid = form ? file.species[form.species] : undefined;
    if (sid === undefined) unseen.push(form?.species ?? String(m.poke_id));
    else out.push([sid, m.poke_id]);
  }
  return { team: out, unseen };
}

/** Candidates the page may show: n >= min_n appearances (BR-10; the scorer already applies it). */
export const visibleCandidates = (cands: Candidate[], minN: number): Candidate[] =>
  cands.filter((c) => c.usage.appearances >= minN);

/** Display label of a candidate (its row of the file). */
export function candidateLabel(file: RecommendationFile, c: Candidate): string {
  const u = file.usage;
  const i = u.species_id.findIndex((s, j) => s === c.species_id && u.poke_id[j] === c.poke_id);
  return i >= 0 ? u.label[i] : speciesName(file, c.species_id);
}

const names = new WeakMap<RecommendationFile, Map<number, string>>();

/** Species name of an id of the file (reverse of file.species, built once per file). */
export function speciesName(file: RecommendationFile, speciesId: number): string {
  let byId = names.get(file);
  if (!byId) names.set(file, byId = new Map(Object.entries(file.species).map(([n, id]) => [id, n])));
  return byId.get(speciesId) ?? `#${speciesId}`;
}

/** The game-data form one click adds: the candidate's own form; for a form-unknown candidate its species' default
 * form (poke_id = species_id), else its first form listed in the regulation. undefined when none is in the game data.
 * `guessed` = the form was not observed (the visitor should check it). */
export function formToAdd(master: CalcMaster, regulation: string, file: RecommendationFile, c: Candidate):
  { form: CalcForm; guessed: boolean } | undefined {
  const forms = new Map(master.forms.map((f) => [f.poke_id, f]));
  if (c.poke_id !== null) {
    const own = forms.get(c.poke_id);
    return own ? { form: own, guessed: false } : undefined;
  }
  const name = speciesName(file, c.species_id);
  const def = forms.get(c.species_id);
  if (def && def.species === name) return { form: def, guessed: true };
  const listed = master.regulations.find((r) => r.id === regulation)?.forms ?? [];
  const first = listed.map((p) => forms.get(p)).find((f) => f?.species === name);
  return first ? { form: first, guessed: true } : undefined;
}

/** "+0.123" / "−0.045" (signed, three decimals). */
export function signed(x: number): string {
  return `${x < 0 ? "−" : "+"}${Math.abs(x).toFixed(3)}`;
}
