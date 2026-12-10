// Duo counters (#69): the pre-computed dataset of python.analytics.export_duo_counters. The ranking is done by the
// export (python.recommendation.duo_scorer, frozen weights); the page only selects, displays and tallies.
import { isObject, DataError, title, type FetchJson } from "./data";

export interface DuoForm { species_id: number; poke_id: number | null; label: string }
export interface DuoCounter extends DuoForm {
  pool: boolean;              // a candidate of the band (usage n >= 100); the others are kept for team members only
  band: string;               // the band the Showdown row comes from (chosen band, 1400_plus, all)
  n: number;
  win_rate: number;
  expected_win_rate: number;  // log5 expectation of the candidate and the duo
  win_rate_vs_expected: number;
  score: number;
  type_value: number | null;
}
export interface TypeOnly extends DuoForm {
  type_value: number | null;          // duo type matchup with the base typing (the ranking value)
  tera_type?: string | null;          // #104: its species' most used Tera type (all players, n >= 100), or the one the game
                                      // fixes (Ogerpon's masks, Terapagos); absent in files exported before #104
  tera_n?: number | null;             // Tera events behind tera_type; null when the game fixes it
  type_value_tera?: number | null;    // the type matchup with the candidate Terastallized into it (shown, never ranked)
}
export interface Duo { a: DuoForm; b: DuoForm; duo_battles: number; counters: DuoCounter[]; type_only: TypeOnly[] }
export interface DuoCounterFile {
  regulation: string;
  rating_band: string;
  min_n: number;
  top_k: number;
  weights: Record<string, number>;
  weights_version: string;
  species: Record<string, number>;   // species name -> species_id of the forms in the file
  duos: Duo[];
}
export interface DuoIndex {
  weights: Record<string, number>;
  weights_version: string;
  verdict: string;
  files: { regulation: string; rating_band: string; path: string; duos: number; bytes: number }[];
}

export const DUO_DIR = "duo_counters/";

export function parseDuoIndex(json: unknown): DuoIndex {
  if (!isObject(json) || !Array.isArray(json.files) || typeof json.verdict !== "string") {
    throw new DataError("invalid", "duo_counters/index.json is not a duo counter index");
  }
  return json as unknown as DuoIndex;
}

export async function loadDuoIndex(fetchJson: FetchJson, base: string): Promise<DuoIndex> {
  return parseDuoIndex(await fetchJson(`${base}${DUO_DIR}index.json`));
}

export async function loadDuoCounters(index: DuoIndex, regulation: string, band: string, fetchJson: FetchJson,
                                      base: string): Promise<DuoCounterFile> {
  const entry = index.files.find((f) => f.regulation === regulation && f.rating_band === band);
  if (!entry) throw new DataError("not-found", `no duo counters for ${regulation} / ${band}`);
  const data = await fetchJson(base + entry.path);
  if (!isObject(data) || !Array.isArray(data.duos) || data.regulation !== regulation || data.rating_band !== band) {
    throw new DataError("invalid", `${entry.path} is not the duo counter file of ${regulation} / ${band}`);
  }
  return data as unknown as DuoCounterFile;
}

const signed2 = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(2)}`;

/** What the exported type matchup leaves out (#104, #124): modelled only as opt-in inputs of the Python duo_type_matchup. */
export const TYPE_MATCHUP_SCOPE = "The type matchup reads types, abilities (incl. -ate / Normalize) and damaging moves; " +
  "variable-type moves keep their listed type (Tera Blast, Weather Ball…), with no weather, no terrain and no held items.";

/** The type matchup of a type-only form: the base value it is ranked by, then the value with its Tera type (#104). */
export function typeMatchupText(form: TypeOnly): string {
  if (form.type_value === null) return "form not in the game data";
  const base = `${signed2(form.type_value)} with its base typing`;
  if (form.tera_type === undefined) return `${base}; Tera not in this export`;
  if (!form.tera_type || form.type_value_tera === null || form.type_value_tera === undefined) {
    return `${base}; no Tera type with n ≥ 100`;
  }
  const source = form.tera_n === null || form.tera_n === undefined ? "its only possible Tera type (game rule)"
    : `its species' most used Tera type (n = ${form.tera_n.toLocaleString("en-US")} Tera events, all players)`;
  return `${base}; ${signed2(form.type_value_tera)} Terastallized into ${source}, ${title(form.tera_type)}` +
    (form.tera_type === "stellar" ? " (keeps its types)" : "");
}

export type TopEntry = { kind: "showdown"; counter: DuoCounter } | { kind: "type"; form: TypeOnly };

/** The top k of a duo: candidates with Showdown data first (export order), then the type-only fill (flagged). */
export function topCounters(duo: Duo, k: number): TopEntry[] {
  const top: TopEntry[] = duo.counters.filter((c) => c.pool).slice(0, k).map((counter) => ({ kind: "showdown", counter }));
  for (const form of duo.type_only) {
    if (top.length >= k) break;
    top.push({ kind: "type", form });
  }
  return top;
}

/** Rank of a team member against a duo among the band's candidates (other species only: one Pokémon per species),
 * in the export order of duo_scorer.rank_counters; null when the member has no Showdown data against the duo. */
export function memberRank(duo: Duo, speciesId: number, pokeId: number | null): number | null {
  const i = duo.counters.findIndex((c) => c.species_id === speciesId && c.poke_id === pokeId);
  if (i < 0) return null;
  let ahead = 0;
  for (let j = 0; j < i; j++) if (duo.counters[j].pool && duo.counters[j].species_id !== speciesId) ahead++;
  return ahead + 1;
}

export interface MemberCoverage {
  species_id: number;
  poke_id: number | null;
  top: { duo: number; rank: number; counter: DuoCounter }[];   // duos (index in file.duos) where the member ranks <= k
  withData: number;                                             // duos where the member has Showdown data
}

/** Per team member: the duos of the file where it would be a top-k counter. A member is matched on its exact form
 * (forms are never merged); a member never seen against a duo has no data there, which is not a bad matchup. */
export function teamCoverage(file: DuoCounterFile, team: [number, number | null][], k = file.top_k): MemberCoverage[] {
  return team.map(([sid, pid]) => {
    const out: MemberCoverage = { species_id: sid, poke_id: pid, top: [], withData: 0 };
    file.duos.forEach((duo, d) => {
      const rank = memberRank(duo, sid, pid);
      if (rank === null) return;
      out.withData++;
      if (rank <= k) out.top.push({ duo: d, rank, counter: duo.counters.find((c) => c.species_id === sid && c.poke_id === pid)! });
    });
    return out;
  });
}

export const duoLabel = (duo: Duo) => `${duo.a.label} + ${duo.b.label}`;

/** The saved team as the duo file reads it: [species_id, poke_id] of each member whose species is in the file, with
 * its display name; the others (species not in this regulation x band's duo data) are named apart. */
export function duoTeam(file: DuoCounterFile, forms: Map<number, { species: string; form: string }>,
                        members: { poke_id: number }[]): { team: [number, number | null][]; names: string[]; unseen: string[] } {
  const team: [number, number | null][] = [], names: string[] = [], unseen: string[] = [];
  for (const m of members) {
    const form = forms.get(m.poke_id);
    const sid = form ? file.species[form.species] : undefined;
    const name = form?.form ?? `#${m.poke_id}`;
    if (sid === undefined) unseen.push(name);
    else { team.push([sid, m.poke_id]); names.push(name); }
  }
  return { team, names, unseen };
}
