// Smogon usage in the set editor (#209, ADR-026): the shares of a form's items and moves on the Showdown ladder (>= 1500,
// latest month of the regulation). It only orders and labels the lists; the default move and what is legal do not depend on it.
import { useEffect, useState } from "react";
import type { CalcForm } from "../../calc";
import { latestSmogonUsage, loadSmogonUsage, parseManifest, type FetchJson, type SmogonShare, type SmogonUsage } from "../../data";

/** PokéAPI name -> weighted share of the Pokémon's appearances. */
export type Shares = ReadonlyMap<string, number>;
export interface SetUsage { items: Shares; moves: Shares; source: string }

/** Forms Smogon writes differently, as in python/data_quality/showdown_overrides.csv. */
const SMOGON_NAME: Record<string, string> = {
  "basculegion-female": "Basculegion-F", "indeedee-female": "Indeedee-F", "meowstic-female": "Meowstic-F",
  "maushold-family-of-three": "Maushold", "maushold-family-of-four": "Maushold-Four",
  "necrozma-dawn": "Necrozma-Dawn-Wings", "necrozma-dusk": "Necrozma-Dusk-Mane", "oinkologne-female": "Oinkologne-F",
  "ogerpon-cornerstone-mask": "Ogerpon-Cornerstone", "ogerpon-hearthflame-mask": "Ogerpon-Hearthflame",
  "ogerpon-wellspring-mask": "Ogerpon-Wellspring", "tauros-paldea-aqua-breed": "Tauros-Paldea-Aqua",
  "tauros-paldea-blaze-breed": "Tauros-Paldea-Blaze", "tauros-paldea-combat-breed": "Tauros-Paldea-Combat",
};
const FIRST_VARIETY_ID = 10_000;   // PokéAPI: a species' default form has a lower id, its other forms a higher one
const slug = (name: string) => name.normalize("NFD").toLowerCase().replace(/[^a-z0-9]/g, "");
const byName = (list: SmogonShare[]): Shares => new Map(list.flatMap((s) => (s.name === null ? [] : [[s.name, s.share]])));

/** The form's own row; Smogon's bare species name is the default form ("Landorus" = landorus-incarnate). Another form
 *  without a row gets null: no shares are taken from a sibling form (BR-05). */
export function usageOfForm(file: SmogonUsage, form: Pick<CalcForm, "poke_id" | "species" | "form">): SetUsage | null {
  const alias = SMOGON_NAME[form.form];
  const names = alias ? [alias] : form.poke_id < FIRST_VARIETY_ID ? [form.form, form.species] : [form.form];
  const row = names.map((n) => file.rows.find((r) => slug(r.name) === slug(n))).find((r) => r !== undefined);
  return row ? { items: byName(row.items), moves: byName(row.moves),
    source: `Smogon usage ≥${file.cutoff} · ${file.month} · n=${row.raw_count.toLocaleString("en-US")} (all ratings)` } : null;
}

export interface UsageFile { file: SmogonUsage | null; failed: boolean }
const NONE: UsageFile = { file: null, failed: false };

/** The latest Smogon usage file of a regulation: empty while it loads and for a regulation without one. The fetcher is
 *  read on the first render only; a late answer for another regulation is dropped. */
export function useSmogonUsage(fetcherArg: FetchJson, base: string, regulation: string): UsageFile {
  const [fetcher] = useState(() => fetcherArg);
  const [answer, setAnswer] = useState({ regulation: "", ...NONE });
  useEffect(() => {
    let live = true;
    const load = async () => {
      const manifest = parseManifest(await fetcher(`${base}manifest.json`));
      const entry = latestSmogonUsage(manifest).find((e) => e.regulation === regulation);
      return entry ? loadSmogonUsage(manifest, regulation, entry.month, fetcher, base) : null;
    };
    load().then((file) => { if (live) setAnswer({ regulation, file, failed: false }); },
      () => { if (live) setAnswer({ regulation, file: null, failed: true }); });
    return () => { live = false; };
  }, [fetcher, base, regulation]);
  return answer.regulation === regulation ? answer : NONE;
}
