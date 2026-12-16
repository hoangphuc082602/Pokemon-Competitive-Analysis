// Fixture data for the MetaOverviewPage tests (#151): a manifest, species_forms.json and team usage files, keyed by URL.
import type { FetchJson, FormMaster, TeamUsage, UsageRow } from "../../../data";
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

const FORMS: FormMaster[] = [form(1, "fighting", "water"), form(3, "fighting", "electric"), form(5, "fire", null, { spe: null }),
  ...MORE.map((r) => form(r.poke_id!, "grass"))];

const manifest = manifestFixture([
  { id: "r1", label: "Reg One", battles: 1, player_battles: 2, unrated_share: 0.234, bands: ["all", "1200_1399", "1500_plus"] },
  { id: "r2", label: "Reg Two", battles: 1, player_battles: 2, unrated_share: null, bands: ["all", "1200_1399"] },
]);
export const MANIFEST = { ...manifest, datasets: { ...manifest.datasets,
  species_forms: { path: "species_forms.json", rows: FORMS.length, bytes: 1 },
  team_usage: Object.entries(FILES).map(([url, f]) => ({ regulation: f.regulation, rating_band: f.rating_band,
    path: url.slice(BASE.length), rows: f.rows.length, bytes: 1 })) } };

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
    if (FILES[url]) return FILES[url];
    throw new Error(`${url}: HTTP 404`);
  };
  return { fetchJson, calls, release: (url: string) => waiting.get(url)?.() };
}
