// Fixture data for the MetaOverviewPage tests (#151, #152): a manifest, species_forms.json, team usage files and the four
// species detail files, keyed by URL.
import type { FetchJson, FormMaster, Opponent, PairFile, Partner, SmogonMon, SmogonUsage, TeamUsage, TeraFile, TrendFile, TrendPoint,
  UsageRow } from "../../../data";
import { manifestFixture } from "../../../services/manifest.fixtures";

export const BASE = "/data/";
export const usageUrl = (reg: string, band: string) => `${BASE}team_usage/${reg}__${band}.json`;

const row = (species_id: number, label: string, over: Partial<UsageRow> = {}): UsageRow => ({
  species_id, species: label, poke_id: species_id, form: label.toLowerCase(), form_basis: "listed", label,
  n: 1234, usage_share: 0.1234, win_rate: 0.5, win_ci_low: 0.48, win_ci_high: 0.52, win_rate_delta: 0, lead_rate: 0.25, ...over });

const form = (poke_id: number, type_1: string | null, type_2: string | null = null, over: Partial<FormMaster> = {}): FormMaster => ({
  species: `s${poke_id}`, form: `s${poke_id}`, poke_id, type_1, type_2, hp: 100, atk: 130, def: 100, spatk: 63, spdef: 60, spe: 97, ...over });

/** Every kind of row: the CI above / below / around / touching the 50.1% baseline, each form_basis, missing master data. */
const SPECIAL: UsageRow[] = [
  row(1, "Urshifu (seen in battle)", { species: "Urshifu", form_basis: "observed", n: 54321, usage_share: 0.4,
    win_rate: 0.53, win_ci_low: 0.52, win_ci_high: 0.54, win_rate_delta: 0.029 }),
  row(1, "Urshifu", { poke_id: null, form: null, form_basis: "unobserved", win_rate: 0.45, win_ci_low: 0.44, win_ci_high: 0.46, win_rate_delta: -0.051 }),
  row(2, "Arceus", { poke_id: null, form: null, form_basis: "species_only" }),
  row(3, "Iron Hands", { win_rate: 0.511, win_ci_low: 0.501, win_ci_high: 0.521, win_rate_delta: 0.01 }),   // touches the baseline
  row(4, "Not In Master", { poke_id: 999 }),
  row(5, "Half Known"),
];
const MORE = Array.from({ length: 34 }, (_, i) => row(100 + i, `Filler ${i + 1}`, { n: 1000 - i }));

const usage = (regulation: string, rating_band: string, rows: UsageRow[], over: Partial<TeamUsage> = {}): TeamUsage => ({
  regulation, rating_band, player_battles: 135802, baseline_win_rate: 0.501, min_n: 100, rows, ...over });

export const FILES: Record<string, TeamUsage> = {
  [usageUrl("r1", "all")]: usage("r1", "all", [...SPECIAL, ...MORE]),   // 40 forms = 3 pages
  [usageUrl("r1", "1200_1399")]: usage("r1", "1200_1399", [row(7, "Low Band Mon"), ...MORE], { player_battles: 20000 }),
  [usageUrl("r1", "1500_plus")]: usage("r1", "1500_plus", []),
  [usageUrl("r2", "all")]: usage("r2", "all", [row(8, "Reg Two Mon"), ...MORE.slice(0, 15)]),
  [usageUrl("r2", "1200_1399")]: usage("r2", "1200_1399", [row(9, "Reg Two Low Mon")]),
};

type Dataset = "partners" | "matchups" | "trend" | "tera";
export const detailUrl = (dataset: Dataset, reg: string, band: string) => `${BASE}${dataset}/${reg}__${band}.json`;

const partner = (species_id: number, species: string, over: Partial<Partner> = {}): Partner => ({ species_id, species, n: 1500,
  share: 0.25, lift: 1.5, win_rate: 0.511, win_ci_low: 0.49, win_ci_high: 0.532, win_rate_delta: 0.01, ...over });
const opponent = (species_id: number, species: string, z: number, over: Partial<Opponent> = {}): Opponent => ({ species_id, species,
  n: 2500, win_rate: 0.5, win_ci_low: 0.48, win_ci_high: 0.52, win_rate_delta: 0, expected_win_rate: 0.49,
  win_rate_vs_expected: z / 100, z_vs_expected: z, ...over });
const point = (month: string, usage_share: number, over: Partial<TrendPoint> = {}): TrendPoint => ({ month, usage_share, n: 400,
  win_rate: 0.5, win_ci_low: 0.48, win_ci_high: 0.52, win_rate_delta: 0.005, ...over });
const month = (m: string, player_battles: number, tail = false) => ({ month: m, player_battles, tail, baseline_win_rate: 0.495 });

const PARTNERS: PairFile = { regulation: "r1", rating_band: "all", min_n: 100, rows: [
  { species_id: 1, species: "Urshifu", partners: [
    partner(3, "Iron Hands", { n: 12345, lift: 2.345, win_rate: 0.55, win_ci_low: 0.54, win_ci_high: 0.56, win_rate_delta: 0.049 }),
    partner(2, "Arceus"),   // the CI holds the 50.1% baseline: not marked
    partner(50, "Amoonguss", { lift: 0.8, win_rate: 0.45, win_ci_low: 0.44, win_ci_high: 0.46, win_rate_delta: -0.051 })] },
  { species_id: 3, species: "Iron Hands", partners: [partner(1, "Urshifu")] },
  { species_id: 2, species: "Arceus", partners: [] }] };
const MATCHUPS: PairFile = { regulation: "r1", rating_band: "all", min_n: 100, rows: [
  { species_id: 1, species: "Urshifu", opponents: [   // in z order in the file, shown by win rate
    opponent(50, "Amoonguss", -4, { win_rate: 0.45 }), opponent(51, "Rillaboom", -3.9, { win_rate: 0.46 }),
    opponent(3, "Iron Hands", 3.9, { win_rate: 0.53 }), opponent(2, "Arceus", 4, { win_rate: 0.56 })] }] };
const TREND: TrendFile = { regulation: "r1", rating_band: "all", min_n: 100,
  months: [month("2025-03", 8000), month("2025-01", 20000), month("2025-02", 10000), month("2025-04", 900), month("2025-05", 9000),
    month("2025-06", 300, true)],   // unsorted; April is thin (< 5% of January), June is the tail
  rows: [
    { species_id: 1, species: "Urshifu", points: [point("2025-02", 0.33, { win_ci_low: 0.497, win_rate: 0.51, win_rate_delta: 0.015 }),
      point("2025-01", 0.41), point("2025-04", 0.2), point("2025-05", 0.25, { win_ci_high: 0.48, win_ci_low: 0.46, win_rate: 0.47, win_rate_delta: -0.025 }),
      point("2025-06", 0.5)] },   // no March: a gap
    { species_id: 3, species: "Iron Hands", points: [point("2025-06", 0.04)] },   // only in the tail
    { species_id: 4, species: "Not In Master", points: [point("2025-02", 0.1), point("2025-03", 0.12)] }] };
const TERA: TeraFile = { regulation: "r1", rating_band: "all", min_n: 100, baseline_win_rate: 0.501, rows: [
  { species_id: 1, species: "Urshifu", n: 40000, tera_events: 12000, tera_rate: 0.3, tera_rate_ci_low: 0.295, tera_rate_ci_high: 0.305,
    win_rate_tera: 0.58, win_rate_no_tera: 0.47, win_rate_tera_delta: 0.079, win_rate_no_tera_delta: -0.031,
    types: [{ tera_type: "Water", events: 9000, type_share: 0.75 }, { tera_type: "Stellar", events: 3000, type_share: 0.25 }] },
  { species_id: 3, species: "Iron Hands", n: 150, tera_events: 20, tera_rate: 0.1333, tera_rate_ci_low: 0.09, tera_rate_ci_high: 0.2,
    win_rate_tera: null, win_rate_no_tera: 0.5, win_rate_tera_delta: null, win_rate_no_tera_delta: null, types: [] }] };

/** r1 / all has the four files, r2 / all only partners, the other views none. */
const DETAIL: Record<string, PairFile | TrendFile | TeraFile> = {
  [detailUrl("partners", "r1", "all")]: PARTNERS, [detailUrl("matchups", "r1", "all")]: MATCHUPS,
  [detailUrl("trend", "r1", "all")]: TREND, [detailUrl("tera", "r1", "all")]: TERA,
  [detailUrl("partners", "r2", "all")]: { ...PARTNERS, regulation: "r2", rows: [
    { species_id: 8, species: "Reg Two Mon", partners: [partner(100, "Filler 1")] }] },
};
const entries = (dataset: string, files: Record<string, { regulation: string; rating_band: string; rows: unknown[] }>) =>
  Object.entries(files).filter(([url]) => url.startsWith(`${BASE}${dataset}/`)).map(([url, f]) => ({
    regulation: f.regulation, rating_band: f.rating_band, path: url.slice(BASE.length), rows: f.rows.length, bytes: 1 }));

const FORMS: FormMaster[] = [form(1, "fighting", "water"), form(3, "fighting", "electric"), form(5, "fire", null, { spe: null }),
  ...MORE.map((r) => form(r.poke_id!, "grass"))];

const manifest = manifestFixture([
  { id: "r1", label: "Reg One", battles: 1, player_battles: 2, unrated_share: 0.234, bands: ["all", "1200_1399", "1500_plus"] },
  { id: "r2", label: "Reg Two", battles: 1, player_battles: 2, unrated_share: null, bands: ["all", "1200_1399"] },
]);
export const MANIFEST = { ...manifest, datasets: { ...manifest.datasets,
  species_forms: { path: "species_forms.json", rows: FORMS.length, bytes: 1 },
  team_usage: entries("team_usage", FILES), partners: entries("partners", DETAIL), matchups: entries("matchups", DETAIL),
  trend: entries("trend", DETAIL), tera: entries("tera", DETAIL) } };

/** Smogon usage (#204): "s1" has two months (20 Pokémon in the latest), "s2" one; neither is a replay regulation. */
export const smogonUrl = (reg: string, month: string) => `${BASE}smogon_usage/${reg}__${month}.json`;
const mon = (name: string, over: Partial<SmogonMon> = {}): SmogonMon => ({ name, raw_count: 700, usage: 0.01, items: [], moves: [], ...over });
const smogon = (regulation: string, label: string, month: string, rows: SmogonMon[]): SmogonUsage => ({
  regulation, label, month, cutoff: 1500, battles: 1063949, min_raw_count: 100, rows });
const SMOGON: Record<string, SmogonUsage> = {
  [smogonUrl("s1", "2026-10")]: smogon("s1", "Smogon One", "2026-10", [mon("Old Month Mon")]),
  [smogonUrl("s1", "2026-11")]: smogon("s1", "Smogon One", "2026-11", [
    mon("Sneasler", { raw_count: 693541, usage: 0.34544,
      items: [{ id: "whiteherb", name: "white-herb", share: 0.4249 }, { id: "nothing", name: null, share: 0.2 },
        { id: "leek", name: null, share: 0.1 }, { id: "fourthitem", name: "fourth-item", share: 0.05 }],
      moves: [{ id: "closecombat", name: "close-combat", share: 0.9959 }, { id: "uturn", name: "u-turn", share: 0.5 },
        { id: "protect", name: "protect", share: 0.4 }, { id: "fakeout", name: "fake-out", share: 0.3 },
        { id: "fifthmove", name: "fifth-move", share: 0.2 }] }),
    ...Array.from({ length: 19 }, (_, i) => mon(`Smogon Filler ${i + 2}`))]),
  [smogonUrl("s2", "2026-09")]: smogon("s2", "Smogon Two", "2026-09", [mon("Other Reg Mon")]),
};
export const SMOGON_MANIFEST = { ...MANIFEST, datasets: { ...MANIFEST.datasets, smogon_usage: Object.entries(SMOGON).map(([url, f]) => ({
  regulation: f.regulation, label: f.label, month: f.month, path: url.slice(BASE.length), rows: f.rows.length, bytes: 1 })) } };

/** A fetcher over the fixtures; `fail` lists URLs that reject, `hold` URLs that answer only after `release(url)`. */
export function fixtureFetcher(opts: { manifest?: unknown; fail?: string[]; hold?: string[] } = {}) {
  const calls: string[] = [];
  const waiting = new Map<string, () => void>();
  const fetchJson: FetchJson = async (url) => {
    calls.push(url);
    if (opts.hold?.includes(url)) await new Promise<void>((resolve) => waiting.set(url, resolve));
    if (opts.fail?.includes(url)) throw new Error(`${url}: HTTP 500`);
    if (url === `${BASE}manifest.json`) return opts.manifest ?? MANIFEST;
    if (url === `${BASE}species_forms.json`) return FORMS;
    const file = FILES[url] ?? DETAIL[url] ?? SMOGON[url];
    if (file) return file;
    throw new Error(`${url}: HTTP 404`);
  };
  return { fetchJson, calls, release: (url: string) => waiting.get(url)?.() };
}
