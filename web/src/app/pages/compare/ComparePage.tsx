// Team comparison page (#178, #128 M6): two teams (saved in this browser or from a share link) side by side: speed tiers,
// roles, type weaknesses and the synergy score, each computed by the Python engine exactly as the team builder's
// analysis (same component, same request). Engine downloaded only when asked (ADR-025). Saved teams are only read.
import { useEffect, useMemo, useState } from "react";
import { parseCalcMaster, withoutMegaForms, type CalcMaster } from "../../../calc";
import { Button } from "../../../components/ui/Button";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import { SelectField } from "../../../components/ui/SelectField";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import type { FetchJson } from "../../../data";
import { pythonErrorMessage, type Engine } from "../../../engine";
import { buildTeamSummaryRequest } from "../../../team-analysis";
import type { SavedTeam, TeamStore } from "../../../team";
import { TeamAnalysis } from "../team/TeamAnalysis";
import { contrast, fromLink, fromSaved, NO_TEAM, notReady, type Slot } from "./compare";

/** What the page uses of the engine; tests pass a recorded one. */
export type CompareEngine = Pick<Engine, "teamSummary" | "loadRecommendation" | "recommend" | "suggestSwaps" | "seconds" | "bytes">;

export interface ComparePageProps {
  fetchJson: FetchJson;
  base: string;
  /** Read only: the page lists the saved teams and never writes. */
  store: Pick<TeamStore, "list">;
  loadEngine: () => Promise<CompareEngine>;
}

type Load<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; value: T };
type EngineLoad = { status: "idle" } | Load<CompareEngine>;
const message = (e: unknown) => e instanceof Error ? e.message : String(e);
const note = "my-1.5 text-label text-muted";

export function ComparePage({ fetchJson: fetchArg, base, store, loadEngine }: ComparePageProps) {
  const [fetchJson] = useState(() => fetchArg);
  const [data, setData] = useState<Load<CalcMaster>>({ status: "loading" });
  useEffect(() => {
    let live = true;
    fetchJson(`${base}calc_master.json`).then((json) => { if (live) setData({ status: "ready", value: withoutMegaForms(parseCalcMaster(json)) }); })
      .catch((e: unknown) => { if (live) setData({ status: "error", message: message(e) }); });
    return () => { live = false; };
  }, [fetchJson, base]);
  return (
    <main className="mx-auto max-w-content px-4 pb-6 pt-8">
      <h1 className="mb-3 mt-0 text-title-sm font-bold md:text-title">Team Comparison</h1>
      <p className="my-1.5 max-w-[70ch]">
        Two teams side by side: speed tiers, roles, type weaknesses and the synergy score, computed by the project's Python engine
        as in the <a className="text-primary" href="./team.html">Team builder</a>. Calculated properties of each team only: no predicted
        winner and no win probability.
      </p>
      {data.status === "loading" && <StatusBlock kind="loading">Loading the game data…</StatusBlock>}
      {data.status === "error" && <StatusBlock kind="error">Could not load the game data ({data.message}). Reload the page to retry.</StatusBlock>}
      {data.status === "ready" && <Comparison master={data.value} store={store} loadEngine={loadEngine} />}
    </main>
  );
}

function useEngineOnRequest(loadArg: () => Promise<CompareEngine>): { load: EngineLoad; start: () => void } {
  const [loadEngine] = useState(() => loadArg);
  const [load, setLoad] = useState<EngineLoad>({ status: "idle" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (attempt === 0) return;
    let live = true;
    loadEngine().then((value) => { if (live) setLoad({ status: "ready", value }); })
      .catch((e: unknown) => { if (live) setLoad({ status: "error", message: message(e) }); });
    return () => { live = false; };
  }, [loadEngine, attempt]);
  const start = () => {
    if (load.status === "loading" || load.status === "ready") return;
    setLoad({ status: "loading" });
    setAttempt((n) => n + 1);
  };
  return { load, start };
}

function Comparison({ master, store, loadEngine }: { master: CalcMaster } & Pick<ComparePageProps, "store" | "loadEngine">) {
  const [saved] = useState<SavedTeam[]>(() => store.list());
  const [slots, setSlots] = useState<[Slot, Slot]>([NO_TEAM, NO_TEAM]);
  const { load, start } = useEngineOnRequest(loadEngine);
  const setSlot = (i: 0 | 1, slot: Slot) => setSlots((s) => (i === 0 ? [slot, s[1]] : [s[0], slot]));
  const blocked = notReady(slots[0], slots[1]);
  return (
    <>
      <div className="my-4 grid gap-4 md:grid-cols-2">
        <TeamPicker title="Team A" master={master} saved={saved} slot={slots[0]} onSlot={(s) => setSlot(0, s)} />
        <TeamPicker title="Team B" master={master} saved={saved} slot={slots[1]} onSlot={(s) => setSlot(1, s)} />
      </div>
      {saved.length === 0 && <p className={note}>No team is saved in this browser: paste share links, or save teams in the Team builder.</p>}
      {load.status === "idle" && <div className="my-4"><Button variant="primary" onClick={start}>Compare teams</Button>
        <p className={note}>Downloads the Python engine once (about 10 MB, then cached by your browser).</p></div>}
      {load.status === "loading" && <StatusBlock kind="loading">Loading the Python engine…</StatusBlock>}
      {load.status === "error" && <>
        <StatusBlock kind="error">The Python engine could not be loaded ({load.message}). Check your connection, then try again.</StatusBlock>
        <Button onClick={start}>Try again</Button></>}
      {load.status === "ready" && (blocked ? <StatusBlock kind="empty">{blocked}</StatusBlock>
        : slots[0].status === "ready" && slots[1].status === "ready" &&
          <Results master={master} engine={load.value} a={slots[0]} b={slots[1]} />)}
    </>
  );
}

function TeamPicker({ title, master, saved, slot, onSlot }: {
  title: string; master: CalcMaster; saved: SavedTeam[]; slot: Slot; onSlot: (slot: Slot) => void;
}) {
  const [picked, setPicked] = useState("");
  const [link, setLink] = useState("");
  return (
    <fieldset className="m-0 min-w-0 rounded-r2 border border-border bg-surface p-4">
      <legend className="px-1 text-sub font-semibold">{title}</legend>
      <SelectField showLabel label="Saved team" value={picked}
        options={[{ value: "", label: saved.length ? "— pick a saved team —" : "— no saved team —" },
          ...saved.map((t) => ({ value: t.id, label: `${t.name || "Unnamed"} (${t.members.length})` }))]}
        onChange={(id) => { setPicked(id); onSlot(fromSaved(master, saved, id)); }} />
      <label className="mt-3 flex min-w-0 flex-col gap-1 text-label text-muted">Or a team link
        <input type="text" value={link} onChange={(e) => setLink(e.target.value)} spellCheck={false} autoComplete="off"
          placeholder="https://…/team.html#team=…"
          className="min-h-10 w-full min-w-0 rounded-r2 border border-control-border bg-surface px-2.5 py-1.5 text-[16px] text-text" /></label>
      <div className="mt-2"><Button onClick={() => { setPicked(""); onSlot(fromLink(master, link)); }}>{`Open link as ${title}`}</Button></div>
      {slot.status === "error" && <StatusBlock kind="error">{slot.message}</StatusBlock>}
      {slot.status === "ready" && <p className="my-2 text-table">{`${slot.source}: ${slot.team.members.length} Pokémon.`}</p>}
      {slot.status === "ready" && slot.notes.map((n) => <p key={n} className={note}>{n}</p>)}
    </fieldset>
  );
}

function Results({ master, engine, a, b }: {
  master: CalcMaster; engine: CompareEngine; a: Extract<Slot, { status: "ready" }>; b: Extract<Slot, { status: "ready" }>;
}) {
  const rows = useMemo(() => {
    try {
      return contrast(engine.teamSummary(buildTeamSummaryRequest(master, a.team)), engine.teamSummary(buildTeamSummaryRequest(master, b.team)));
    } catch (e) {
      return pythonErrorMessage(e);
    }
  }, [master, engine, a.team, b.team]);
  const name = (s: typeof a, fallback: string) => s.team.name || fallback;
  return (
    <section aria-labelledby="compare-results" className="my-6">
      <h2 id="compare-results" className="mb-1 mt-0 text-section font-bold">{`${name(a, "Team A")} and ${name(b, "Team B")}`}</h2>
      <p className={note}>Calculated properties of each team, not a matchup: the page does not say which team would win.</p>
      {typeof rows === "string" ? <StatusBlock kind="error">{`The engine refused a team: ${rows}`}</StatusBlock> :
        <ScrollTable label="Side by side">
          <thead><tr><th scope="col">Property</th><th scope="col">{name(a, "Team A")}</th><th scope="col">{name(b, "Team B")}</th></tr></thead>
          <tbody>{rows.map(([label, x, y]) => <tr key={label}><th scope="row">{label}</th><td>{x}</td><td>{y}</td></tr>)}</tbody>
        </ScrollTable>}
      <div className="mt-4 grid gap-6 lg:grid-cols-2">
        {[{ s: a, t: "Team A" }, { s: b, t: "Team B" }].map(({ s, t }) => (
          <section key={t} aria-label={`${t}: ${name(s, t)}`} className="min-w-0">
            <h3 className="mb-1 mt-0 text-sub font-semibold">{`${t}: ${name(s, t)}`}</h3>
            <TeamAnalysis master={master} team={s.team} engine={engine} />
          </section>
        ))}
      </div>
    </section>
  );
}
