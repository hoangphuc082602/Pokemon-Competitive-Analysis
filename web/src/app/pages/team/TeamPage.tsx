// Team builder page in React (#168, #128 M5 module 4): loads the game data, then the builder. Analysis and suggestions
// (#169) and the meta duos (#170) join it; until #170 mounts it, team.html keeps the v1.0 page.
import { useEffect, useState } from "react";
import { parseCalcMaster, withoutMegaForms, type CalcMaster } from "../../../calc";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import type { FetchJson } from "../../../data";
import { TeamBuilder, useTeamBuilder, type BuilderEnv } from "./TeamBuilder";

export interface TeamPageProps extends BuilderEnv {
  fetchJson: FetchJson;
  base: string;
}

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
      {data.status === "ready" && <Builder master={data.value} env={props} />}
    </main>
  );
}

function Builder({ master, env }: { master: CalcMaster; env: BuilderEnv }) {
  const api = useTeamBuilder(master, env);
  return <TeamBuilder master={master} api={api} env={env} />;
}
