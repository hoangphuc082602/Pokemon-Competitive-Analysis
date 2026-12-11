// Fixture data for the DuosPage tests (#136): a manifest, a duo index and its duo counter files, keyed by URL.
import type { FetchJson } from "../../../data";
import type { DuoCounter, DuoCounterFile, DuoIndex } from "../../../duo-counters";
import { manifestFixture } from "../../../services/manifest.fixtures";

export const BASE = "/data/";
export const REG_F = "gen9vgc2026regf";   // the Insights regulation: the default when it has duo files

const counter = (species_id: number, label: string, over: Partial<DuoCounter> = {}): DuoCounter => ({
  species_id, poke_id: species_id, label, pool: true, band: "all", n: 1234, win_rate: 0.5625, expected_win_rate: 0.5,
  win_rate_vs_expected: 0.0625, score: 1, type_value: null, ...over });

const file = (regulation: string, rating_band: string, duos: DuoCounterFile["duos"]): DuoCounterFile => ({
  regulation, rating_band, min_n: 100, top_k: 3, weights: { shrink_n: 50, type: 0.1 }, weights_version: "w1",
  species: {}, duos });

export const FILES: Record<string, DuoCounterFile> = {
  [`${REG_F}__all`]: file(REG_F, "all", [
    { a: { species_id: 1, poke_id: 1, label: "Incineroar" }, b: { species_id: 2, poke_id: 2, label: "Rillaboom" },
      duo_battles: 12345,
      counters: [counter(10, "Not A Candidate", { pool: false }), counter(11, "Urshifu"),
        counter(12, "Amoonguss", { band: "1400_plus", win_rate: 0.4, expected_win_rate: 0.45, win_rate_vs_expected: -0.05, n: 150 })],
      type_only: [{ species_id: 13, poke_id: 13, label: "Glimmora", type_value: 0.5, tera_type: "grass", tera_n: 2000,
        type_value_tera: -0.25 }] },
    { a: { species_id: 3, poke_id: 3, label: "Flutter Mane" }, b: { species_id: 4, poke_id: 4, label: "Chi-Yu" },
      duo_battles: 900, counters: [], type_only: [{ species_id: 14, poke_id: 14, label: "Kingambit", type_value: null }] },
  ]),
  [`${REG_F}__1500_plus`]: file(REG_F, "1500_plus", [
    { a: { species_id: 5, poke_id: 5, label: "Calyrex-Shadow" }, b: { species_id: 6, poke_id: 6, label: "Farigiraf" },
      duo_battles: 400, counters: [counter(15, "Ursaluna", { band: "all" })], type_only: [] },
  ]),
  "r1__all": file("r1", "all", [
    { a: { species_id: 7, poke_id: 7, label: "Tornadus" }, b: { species_id: 8, poke_id: 8, label: "Landorus" },
      duo_battles: 777, counters: [counter(16, "Raging Bolt")], type_only: [] },
  ]),
  "r1__1200_1399": file("r1", "1200_1399", [
    { a: { species_id: 7, poke_id: 7, label: "Tornadus" }, b: { species_id: 9, poke_id: 9, label: "Ogerpon" },
      duo_battles: 300, counters: [counter(17, "Pelipper")], type_only: [] },
  ]),
};

export const INDEX: DuoIndex = {
  weights: { shrink_n: 50, type: 0.1 }, weights_version: "w1",
  verdict: "On held-out weeks this ranking did worse than popularity; it is shown as information.",
  files: Object.values(FILES).map((f) => ({ regulation: f.regulation, rating_band: f.rating_band,
    path: `duo_counters/${f.regulation}__${f.rating_band}.json`, duos: f.duos.length, bytes: 1 })),
};

export const MANIFEST = manifestFixture([{ id: "r1", label: "Reg One" }, { id: REG_F, label: "Reg F 2026" }]);

/** A fetcher over the fixtures; `fail` lists URLs that reject, `hold` URLs that never resolve. */
export function fixtureFetcher(opts: { index?: DuoIndex; fail?: string[]; hold?: string[] } = {}) {
  const calls: string[] = [];
  const fetchJson: FetchJson = async (url) => {
    calls.push(url);
    if (opts.hold?.includes(url)) return new Promise(() => {});
    if (opts.fail?.includes(url)) throw new Error(`${url}: HTTP 404`);
    if (url === `${BASE}manifest.json`) return MANIFEST;
    if (url === `${BASE}duo_counters/index.json`) return opts.index ?? INDEX;
    const m = url.match(/duo_counters\/(.+)\.json$/);
    if (m && FILES[m[1]]) return FILES[m[1]];
    throw new Error(`${url}: HTTP 404`);
  };
  return { fetchJson, calls };
}
