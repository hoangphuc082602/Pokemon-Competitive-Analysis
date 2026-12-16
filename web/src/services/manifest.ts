// Data access for the React pages (M3): wraps the existing loaders of data.ts, unchanged (frozen contracts, ADR-023).
import { useEffect, useState } from "react";
import { DataError, parseManifest, type DataErrorCode, type FetchJson, type Manifest } from "../data";

/** Where the exported JSON lives on GitHub Pages and in dev (relative base, vite.config.ts). */
export const DATA_BASE = `${import.meta.env.BASE_URL}data/`;

/** fetch + JSON, HTTP errors as DataError("not-found"), as the v1.0 pages do. */
export const fetchJson: FetchJson = async (url) => {
  const res = await fetch(url);
  if (!res.ok) throw new DataError("not-found", `${url}: HTTP ${res.status}`);
  return res.json();
};

/** A fetcher that keeps each answer, for everything one page loads: the header's snapshot badge and the page then read
 *  manifest.json once (M4 decision 2a). A failed read is forgotten, so a later call tries again. */
export function sharedFetcher(fetcher: FetchJson = fetchJson): FetchJson {
  const answers = new Map<string, Promise<unknown>>();
  return (url) => {
    if (!answers.has(url)) answers.set(url, fetcher(url).catch((e: unknown) => { answers.delete(url); throw e; }));
    return answers.get(url)!;
  };
}

export type ManifestState =
  | { status: "loading" }
  | { status: "ready"; manifest: Manifest }
  | { status: "error"; message: string; code?: DataErrorCode };   // code: set when the failure is a DataError

/** Loads and checks manifest.json once per base; every failure becomes an error state, never a throw.
 *  The fetcher is read on the first render only, so an inline arrow does not refetch on every render. */
export function useManifest(fetcherArg: FetchJson = fetchJson, base: string = DATA_BASE): ManifestState {
  const [fetcher] = useState(() => fetcherArg);
  const [state, setState] = useState<ManifestState>({ status: "loading" });
  useEffect(() => {
    let live = true;
    fetcher(`${base}manifest.json`)
      .then((json) => { if (live) setState({ status: "ready", manifest: parseManifest(json) }); })
      .catch((e: unknown) => {
        if (live) setState({ status: "error", message: e instanceof Error ? e.message : String(e), code: e instanceof DataError ? e.code : undefined });
      });
    return () => { live = false; };
  }, [fetcher, base]);
  return state;
}
