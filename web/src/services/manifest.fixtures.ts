// Test fixture shared by the React tests (#128, M3): the smallest manifest parseManifest accepts.
import { SCHEMA_VERSION } from "../data";

export function manifestFixture(regulations: unknown[] = [{ id: "r" }]) {
  return {
    schema_version: SCHEMA_VERSION, snapshot_date: "2026-10-14", min_n: 100, population: "p",
    totals: { battles: 2547946, player_battles: 5095892 }, regulations, bands: [],
    datasets: { team_usage: [], partners: [], matchups: [], trend: [], tera: [], recommendation: [], smogon_usage: [] },
  };
}
