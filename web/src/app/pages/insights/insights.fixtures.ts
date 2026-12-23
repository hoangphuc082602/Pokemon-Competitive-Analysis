// Fixture data for the Insights tests (#138): a manifest and the five files the four findings read, keyed by URL.
// Shaped so every branch of the findings shows: more than eight band-shift rows (four falls + four rises), a masked
// and a multi-form species left out, Dondozo with nine partners (Tatsugiri among them), Pelipper + Archaludon, and
// Tera rows with and without a type split.
import type { FetchJson, Partner, TeamUsage, TeraRow, UsageRow } from "../../../data";
import { manifestFixture } from "../../../services/manifest.fixtures";

export const BASE = "/data/";
export { ARCHALUDON, DONDOZO, PELIPPER, TATSUGIRI } from "./findings";
import { ARCHALUDON, DONDOZO, PELIPPER, REG, TATSUGIRI } from "./findings";
export const REG_F = REG;

const entry = (path: string, rating_band: string) => ({ regulation: REG_F, rating_band, path, rows: 1, bytes: 1 });

export const MANIFEST = {
  ...manifestFixture([{ id: REG_F, label: "Reg F 2026", battles: 1, player_battles: 2, unrated_share: 0.1,
    bands: ["all", "below_1200", "1500_plus"] }]),
  datasets: {
    team_usage: [entry("tu_all.json", "all"), entry("tu_low.json", "below_1200"), entry("tu_high.json", "1500_plus")],
    species_forms: { path: "species_forms.json", rows: 0, bytes: 0 },
    partners: [entry("partners_all.json", "all")], matchups: [], trend: [],
    tera: [entry("tera_all.json", "all")], recommendation: [], smogon_usage: [],
  },
};

const row = (species_id: number, label: string, n: number, usage_share: number, over: Partial<UsageRow> = {}): UsageRow => ({
  species_id, species: label, poke_id: species_id, form: label.toLowerCase(), form_basis: "listed", label, n, usage_share,
  win_rate: 0.5, win_ci_low: 0.49, win_ci_high: 0.51, win_rate_delta: 0, lead_rate: 0.3, ...over });

const usage = (rating_band: string, player_battles: number, baseline_win_rate: number, rows: UsageRow[]): TeamUsage => ({
  regulation: REG_F, rating_band, player_battles, baseline_win_rate, min_n: 100, rows });

/** [species_id, label, share below 1200, share at 1500+]: ten comparable species. */
const SHIFT: [number, string, number, number][] = [
  [1, "Incineroar", 0.42, 0.30], [2, "Rillaboom", 0.30, 0.21], [3, "Amoonguss", 0.25, 0.19], [4, "Gholdengo", 0.20, 0.17],
  [5, "Kingambit", 0.15, 0.15], [6, "Farigiraf", 0.08, 0.09], [7, "Raging Bolt", 0.10, 0.14], [8, "Chien-Pao", 0.06, 0.12],
  [9, "Flutter Mane", 0.18, 0.27], [10, "Landorus", 0.12, 0.24],
];
const band = (pick: 2 | 3, n: number) => SHIFT.map(([id, label, ...shares]) => row(id, label, n + id * 10, shares[pick - 2]));

export const LOW = usage("below_1200", 812345, 0.4931, [
  ...band(2, 3000),
  row(20, "Urshifu", 9000, 0.3, { form_basis: "observed", label: "Urshifu (seen in battle)" }),
  row(21, "Rare", 1500, 0.2),
]);
export const HIGH = usage("1500_plus", 154321, 0.5112, [...band(3, 2500), row(21, "Rare", 2400, 0.3)]);

export const ALL = usage("all", 2547946, 0.5, [
  row(1, "Incineroar", 400000, 0.31, { win_rate_delta: 0.012 }),
  row(2, "Rillaboom", 200000, 0.15, { win_rate_delta: 0.004 }),
  row(3, "Amoonguss", 90000, 0.07, { win_rate_delta: -0.003 }),
  row(DONDOZO, "Dondozo", 40000, 0.031, { win_rate_delta: 0.021 }),
  row(7, "Raging Bolt", 12000, 0.009, { win_rate_delta: -0.008 }),
  row(8, "Chien-Pao", 5000, 0.0039, { win_rate_delta: 0.006 }),
  row(22, "Sableye", 2100, 0.0016, { win_rate_delta: -0.034 }),
  row(23, "Masked", 9000, 0.007, { form_basis: "observed", win_rate_delta: 0.05 }),
  row(24, "Tiny", 900, 0.0007, { win_rate_delta: 0.09 }),
]);

const partner = (species_id: number, species: string, n: number, lift: number, win_rate: number, ci: [number, number],
  win_rate_delta: number): Partner => ({ species_id, species, n, share: 0.1, lift, win_rate, win_ci_low: ci[0],
  win_ci_high: ci[1], win_rate_delta });

export const PARTNERS = {
  regulation: REG_F, rating_band: "all", min_n: 100,
  rows: [
    { species_id: DONDOZO, species: "Dondozo", partners: [
      partner(TATSUGIRI, "Tatsugiri", 36000, 27.4, 0.5312, [0.526, 0.536], 0.0312),
      partner(1, "Incineroar", 15000, 1.2, 0.51, [0.502, 0.518], 0.01),
      partner(2, "Rillaboom", 9000, 1.9, 0.49, [0.48, 0.5], -0.01),
      partner(3, "Amoonguss", 8000, 2.6, 0.495, [0.484, 0.506], -0.005),
      partner(4, "Gholdengo", 7000, 0.8, 0.47, [0.458, 0.482], -0.03),
      partner(5, "Kingambit", 6000, 1.1, 0.5, [0.487, 0.513], 0),
      partner(6, "Farigiraf", 5000, 3.3, 0.52, [0.506, 0.534], 0.02),
      partner(7, "Raging Bolt", 4000, 0.6, 0.48, [0.465, 0.495], -0.02),
      partner(8, "Chien-Pao", 300, 0.9, 0.5, [0.44, 0.56], 0),
    ] },
    { species_id: PELIPPER, species: "Pelipper", partners: [partner(ARCHALUDON, "Archaludon", 21000, 8.7, 0.488, [0.481, 0.495], -0.012)] },
  ],
};

const tera = (species_id: number, species: string, n: number, tera_events: number, types: [string, number][]): TeraRow => ({
  species_id, species, n, tera_events, tera_rate: tera_events / n, tera_rate_ci_low: 0, tera_rate_ci_high: 1,
  win_rate_tera: null, win_rate_no_tera: null, win_rate_tera_delta: null, win_rate_no_tera_delta: null,
  types: types.map(([tera_type, type_share]) => ({ tera_type, events: Math.round(type_share * tera_events), type_share })) });

export const TERA = {
  regulation: REG_F, rating_band: "all", min_n: 100, baseline_win_rate: 0.5,
  rows: [
    tera(1, "Incineroar", 300000, 40000, [["ghost", 0.44], ["grass", 0.3], ["water", 0.2], ["fire", 0.06]]),
    tera(9, "Flutter Mane", 150000, 52000, [["fairy", 0.81], ["grass", 0.1], ["water", 0.05]]),
    tera(2, "Rillaboom", 160000, 30000, [["fire", 0.62], ["grass", 0.31], ["water", 0.04]]),
    tera(DONDOZO, "Dondozo", 50000, 20000, [["grass", 0.35], ["fairy", 0.3], ["dragon", 0.2]]),
    tera(10, "Landorus", 90000, 18000, [["steel", 0.5], ["water", 0.25], ["flying", 0.08]]),
    tera(3, "Amoonguss", 70000, 9000, [["water", 0.9], ["fire", 0.05], ["dark", 0.04]]),
    tera(25, "Quiet", 5000, 50, []),
  ],
};

/** Every file the page reads, by URL. */
export const FILES: Record<string, unknown> = {
  [`${BASE}manifest.json`]: MANIFEST,
  [`${BASE}tu_all.json`]: ALL, [`${BASE}tu_low.json`]: LOW, [`${BASE}tu_high.json`]: HIGH,
  [`${BASE}partners_all.json`]: PARTNERS, [`${BASE}tera_all.json`]: TERA,
};

/** A fetcher over FILES (or the given files) that records each URL it was asked for; a missing URL is an HTTP 404. */
export function fixtureFetcher(files: Record<string, unknown> = FILES) {
  const calls: string[] = [];
  const fetchJson: FetchJson = async (url) => {
    calls.push(url);
    if (!(url in files)) throw new Error(`${url}: HTTP 404`);
    return structuredClone(files[url]);
  };
  return { calls, fetchJson };
}
