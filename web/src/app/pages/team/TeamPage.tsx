// Team builder page in React (#168, #128 M5 module 4): loads the game data, then the builder; one Python engine load
// serves the team analysis and the suggestions (#169, UX-06); "Against the meta duos" reads its own files, no engine
// (#170). Mounted on team.html by main.tsx (#170).
import { useEffect, useState } from "react";
import { parseCalcMaster, withoutMegaForms, type CalcMaster } from "../../../calc";
import { Button } from "../../../components/ui/Button";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import { BAND_LABEL, regulationLabel, type FetchJson, type Manifest } from "../../../data";
import { metaDetailUrl, speciesIdOf } from "../../links";
import { useManifest } from "../../../services/manifest";
import { DuoPanel } from "./DuoPanel";
import { Suggestions } from "./Suggestions";
import { TeamAnalysis } from "./TeamAnalysis";
import { TeamBuilder, useTeamBuilder, type BuilderEnv, type MetaLinker } from "./TeamBuilder";
import { useDebounced, useTeamEngine, type EngineLoad, type TeamEngine } from "./useTeamEngine";

export interface TeamPageProps extends BuilderEnv {
  fetchJson: FetchJson;
  base: string;
  /** The Python engine (Pyodide), called only when the visitor asks. */
  loadEngine: () => Promise<TeamEngine>;
}

const DEBOUNCE_MS = 250;

type Load<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; value: T };
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** calc_master.json without the Mega forms: a team holds the base form (#97). */
export const parseTeamMaster = (json: unknown): CalcMaster => withoutMegaForms(parseCalcMaster(json));

export function TeamPage(props: TeamPageProps) {
  const [{ fetchJson, base }] = useState(props);
  const [data, setData] = useState<Load<CalcMaster>>({ status: "loading" });
  useEffect(() => {
    let live = true;
    fetchJson(`${base}calc_master.json`).then(parseTeamMaster)
      .then((value) => { if (live) setData({ status: "ready", value }); })
      .catch((e: unknown) => { if (live) setData({ status: "error", message: message(e) }); });
    return () => { live = false; };
  }, [fetchJson, base]);
  return (
    <main className="mx-auto max-w-content px-4 pb-6 pt-8">
      <h1 className="mb-3 mt-0 text-title-sm font-bold md:text-title">Team Builder</h1>
      <p className="my-1.5 max-w-[70ch]">
        Up to six Pokémon with their sets, saved in this browser (no account, no server) and shared as a link that holds the
        whole team. Open any member in the <a className="text-primary" href={props.calcUrl}>damage calculator</a>. Item clause:
        no two Pokémon may hold the same item.
      </p>
      {data.status === "loading" && <StatusBlock kind="loading">Loading the game data…</StatusBlock>}
      {data.status === "error" && <StatusBlock kind="error">Could not load the game data ({data.message}). Reload the page to retry.</StatusBlock>}
      {data.status === "ready" && <Builder master={data.value} {...props} />}
    </main>
  );
}

function Builder({ master, ...props }: TeamPageProps & { master: CalcMaster }) {
  const api = useTeamBuilder(master, props);
  const { load, start } = useTeamEngine(props.loadEngine);
  const manifest = useManifest(props.fetchJson, props.base);
  const team = useDebounced(api.team, DEBOUNCE_MS);
  const engine = load.status === "ready" ? load.engine : null;
  const metaLink = manifest.status === "ready" ? metaLinker(master, manifest.manifest) : undefined;
  return (
    <>
      <TeamBuilder master={master} api={api} env={props} metaLink={metaLink} />
      <section aria-labelledby="engine-title" className="my-6">
        <h2 id="engine-title" className="mb-2 mt-0 text-section font-bold">Analysis and suggestions</h2>
        <EngineControl load={load} start={start} />
      </section>
      <section aria-labelledby="analysis-title" className="my-6">
        <h2 id="analysis-title" className="mb-2 mt-0 text-section font-bold">Team analysis</h2>
        {engine ? <TeamAnalysis master={master} team={team} engine={engine} />
          : <p className="my-1.5 text-label text-muted">Speed tiers, roles, type weaknesses and a synergy tally, once the engine is loaded.</p>}
      </section>
      <section aria-labelledby="suggest-title" className="my-6">
        <h2 id="suggest-title" className="mb-2 mt-0 text-section font-bold">Suggestions for the next slot</h2>
        {manifest.status === "loading" && <StatusBlock kind="loading">Loading the data manifest…</StatusBlock>}
        {manifest.status === "error" && <StatusBlock kind="error">
          {`Suggestions unavailable: the data manifest could not be loaded (${manifest.message}).`}</StatusBlock>}
        {manifest.status === "ready" && <Suggestions master={master} manifest={manifest.manifest} fetchJson={props.fetchJson} base={props.base}
          engine={engine} team={team} onAdd={api.addForm} />}
      </section>
      {manifest.status === "ready" && <section aria-labelledby="duos-title" className="my-6">
        <h2 id="duos-title" className="mb-2 mt-0 text-section font-bold">Against the meta duos</h2>
        <DuoPanel manifest={manifest.manifest} master={master} fetchJson={props.fetchJson} base={props.base} team={team} />
      </section>}
    </>
  );
}

/** A member's species in the Meta Overview: the team's regulation when the data has it (else the newest), band "all". */
export function metaLinker(master: CalcMaster, manifest: Manifest): MetaLinker {
  return (pokeId, regulation) => {
    const reg = manifest.regulations.find((r) => r.id === regulation) ?? manifest.regulations[0];
    const species = speciesIdOf(master.forms, pokeId);
    if (!reg || species === null) return null;
    const bands = reg.bands ?? [];
    const band = bands.includes("all") ? "all" : bands[0] ?? "all";
    return { href: metaDetailUrl(reg.id, band, species), scope: `${regulationLabel(manifest, reg.id)}, ${BAND_LABEL[band] ?? band}` };
  };
}

/** One button for the analysis and the suggestions: idle, loading, ready, error + retry. */
function EngineControl({ load, start }: { load: EngineLoad; start: () => void }) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      {(load.status === "idle" || load.status === "error") &&
        <Button variant="primary" onClick={start}>{load.status === "error" ? "Try again" : "Analyse and suggest"}</Button>}
      <p role="status" aria-live="polite" className="m-0 text-label text-muted">
        {load.status === "idle" && "Runs the project's Python engine in the browser (Pyodide, about 5.6 MB on the first use, then cached); " +
          "the team analysis and the suggestions share it."}
        {load.status === "loading" && "Loading the Python engine…"}
        {load.status === "ready" && `Python engine ready (loaded in ${load.engine.seconds.toFixed(1)} s). ` +
          "The analysis and the suggestions follow every change to the team."}
        {load.status === "error" && `The Python engine could not be loaded (${load.message}). Press the button to retry.`}
      </p>
    </div>
  );
}
