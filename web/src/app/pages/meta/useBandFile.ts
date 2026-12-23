// Loading of one exported file of the Meta Overview, shared by the replay blocks and the Smogon usage section (#204).
import { useEffect, useState } from "react";
import type { FetchJson, Manifest } from "../../../data";
import type { Load } from "./SpeciesDetail";

export const message = (e: unknown) => e instanceof Error ? e.message : String(e);

/** Loads the file of a regulation and a rating band (Smogon usage: a month). */
export type BandLoader<T> = (m: Manifest, regulation: string, band: string, fetchJson: FetchJson, base: string) => Promise<T>;

/** A file of exactly this regulation × band; a late answer for a view no longer shown is dropped. */
export function useBandFile<T>(load: BandLoader<T>, manifest: Manifest, regulation: string, band: string, fetcher: FetchJson, base: string): Load<T> {
  const key = `${regulation}\u0000${band}`;
  const [file, setFile] = useState<{ key: string; load: Load<T> } | null>(null);
  useEffect(() => {
    let live = true;
    load(manifest, regulation, band, fetcher, base)
      .then((data) => { if (live) setFile({ key, load: { status: "ready", data } }); })
      .catch((e: unknown) => { if (live) setFile({ key, load: { status: "error", message: message(e) } }); });
    return () => { live = false; };
  }, [load, manifest, key, regulation, band, fetcher, base]);
  return file?.key === key ? file.load : { status: "loading" };
}
