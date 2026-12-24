// Damage calc in React (#162, #128 M5 module 3): regulation, two sides, battle conditions, and the answer of the Python
// engine (ADR-014) in a card beside them. The page only shows; the rules are in calc-state.ts and editor-state.ts.
import { useEffect, useMemo, useState } from "react";
import { displayName, type CalcField } from "../../../calc";
import { PokemonEditor } from "../../../components/pokemon-editor/PokemonEditor";
import { useSmogonUsage } from "../../../components/pokemon-editor/smogon-usage";
import { Button } from "../../../components/ui/Button";
import { CaveatStrip } from "../../../components/ui/CaveatStrip";
import { InfoTip } from "../../../components/ui/InfoTip";
import { SelectField } from "../../../components/ui/SelectField";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import type { FetchJson } from "../../../data";
import type { Engine } from "../../../engine";
import { createTeamStore, type CalcSide, type TeamMember } from "../../../team";
import { methodUrl, type QuerySource } from "../../links";
import { calculate, FORM_PARAMS, NOTHING_PARKED, swapSides, initialState, isMemberLink, loadMember, openFormQuery, NO_CONDITIONS, openLink, parseCalcData, pickRegulation, regulationScope, rulesLine, SIDE_RULES,
  type CalcData } from "./calc-state";
import { Conditions } from "./Conditions";
import { ResultBar, ResultDetails, ResultHeadline } from "./ResultCard";

export type CalcEngine = Pick<Engine, "calculate" | "seconds" | "bytes">;
/** The address bar's fragment: a Team builder link arrives there. `clear` drops it, `subscribe` reports a new one. */
export interface HashSource { read(): string; clear(): void; subscribe(onChange: () => void): () => void }

export interface CalcPageProps {
  fetchJson: FetchJson;
  base: string;
  loadEngine: () => Promise<CalcEngine>;
  storage: () => Storage | null;
  hash: HashSource;
  /** `?attacker=<poke_id>` / `?defender=` from the Meta Overview (#171), dropped once read. */
  query?: QuerySource;
}

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));
const SIDES: [CalcSide, string][] = [["attacker", "Attacker"], ["defender", "Defender"]];

type Load<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; value: T };

export function CalcPage(props: CalcPageProps) {
  const [{ fetchJson, base }] = useState(props);   // read once: an inline arrow does not refetch
  const [data, setData] = useState<Load<CalcData>>({ status: "loading" });
  useEffect(() => {
    let live = true;
    fetchJson(`${base}calc_master.json`).then(parseCalcData)
      .then((value) => { if (live) setData({ status: "ready", value }); })
      .catch((e: unknown) => { if (live) setData({ status: "error", message: message(e) }); });
    return () => { live = false; };
  }, [fetchJson, base]);
  return (
    <main className="mx-auto max-w-content px-4 pb-6 pt-8">
      <div className="mb-2 flex flex-wrap items-center gap-x-1">
        <h1 className="m-0 text-title-sm font-bold md:text-title">Damage Calculator</h1>
        <InfoTip label="Damage Calculator" href={methodUrl("damage-calc")}>
          Follows the game's own rounding and order. Terrain, statuses other than burn, the defender's Tera type and some items and abilities are not modelled.
        </InfoTip>
      </div>
      <p className="my-1.5">One attack at level 50, computed in your browser by the project's own Python engine.</p>
      <CaveatStrip className="my-3 w-fit">Calculated from game mechanics, not observed battle data. Some effects are not modelled.</CaveatStrip>
      {data.status === "loading" && <StatusBlock kind="loading">Loading the game data…</StatusBlock>}
      {data.status === "error" && <StatusBlock kind="error">Could not load the game data ({data.message}). Reload the page to retry.</StatusBlock>}
      {data.status === "ready" && <Calculator data={data.value} {...props} />}
    </main>
  );
}

/** The Python engine, loaded when the calculator opens; `retry` after a failure. */
function useEngine(loadEngineArg: () => Promise<CalcEngine>): { engine: Load<CalcEngine>; retry: () => void } {
  const [load] = useState(() => loadEngineArg);
  const [engine, setEngine] = useState<Load<CalcEngine>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let live = true;
    load().then((value) => { if (live) setEngine({ status: "ready", value }); })
      .catch((e: unknown) => { if (live) setEngine({ status: "error", message: message(e) }); });
    return () => { live = false; };
  }, [load, attempt]);
  return { engine, retry: () => { setEngine({ status: "loading" }); setAttempt((n) => n + 1); } };
}

function Calculator({ data, fetchJson, base, loadEngine, storage, hash: hashArg, query: queryArg }: CalcPageProps & { data: CalcData }) {
  const { master } = data;
  const [hash] = useState(hashArg);
  const [query] = useState(queryArg);
  const [state, setState] = useState(() => openFormQuery(data, initialState(data, hash.read()), query?.read() ?? ""));
  useEffect(() => { if (query && FORM_PARAMS.some((p) => new URLSearchParams(query.read()).has(p))) query.clear(FORM_PARAMS); }, [query]);
  const [field, setField] = useState<CalcField>(NO_CONDITIONS);
  const [parked, setParked] = useState(NOTHING_PARKED);
  const swap = () => {
    const next = swapSides(data, state, field, parked);
    setState(next.state);
    setField(next.field);
    setParked(next.parked);
  };
  const { engine, retry } = useEngine(loadEngine);

  useEffect(() => {
    if (isMemberLink(hash.read())) hash.clear();   // already opened by initialState
    return hash.subscribe(() => {
      const opened = hash.read();
      setState((s) => openLink(data, s, opened));
      if (isMemberLink(opened)) hash.clear();
    });
  }, [data, hash]);

  const { sides, regulation } = state;
  const scope = useMemo(() => regulationScope(regulation), [regulation]);
  const smogon = useSmogonUsage(fetchJson, base, regulation.id);
  const ready = engine.status === "ready" ? engine.value : null;
  const outcome = useMemo(() => ready && calculate(data, sides, field, ready), [data, sides, field, ready]);

  const waiting = engine.status === "error" ? "The Python engine could not be loaded." : "Waiting for the Python engine…";
  return (
    <>
      <EngineStatus engine={engine} retry={retry} />
      <div className="my-4">
        <div className="max-w-[75ch]"><SelectField showLabel label="Regulation" value={regulation.id} options={master.regulations.map((r) => ({ value: r.id, label: r.label }))}
          onChange={(id) => setState((s) => pickRegulation(data, s, id))} /></div>
        <p data-testid="rules-line" className="mb-0 mt-1 text-label text-muted">{rulesLine(regulation)}</p>
        <div role="status" data-testid="team-note" className="max-w-[75ch]">{state.note && <p className="my-1 text-table">{state.note}</p>}</div>
      </div>
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
        <div className="grid min-w-0 gap-4 md:grid-cols-2">
          <div className="md:col-span-2"><Button onClick={swap}>⇄ Swap attacker and defender</Button></div>
          {SIDES.map(([side, legend]) => (
            <PokemonEditor key={side} legend={legend} master={master} scope={scope} rules={SIDE_RULES[side]} set={sides[side]} smogon={smogon}
              onChange={(set) => setState((s) => ({ ...s, sides: { ...s.sides, [side]: set } }))}>
              {/* keyed: after another regulation the same member can be picked again */}
              <SavedTeamPicker key={regulation.id} data={data} storage={storage} onPick={(member) => setState((s) => loadMember(data, s, side, member))} />
            </PokemonEditor>
          ))}
          <div className="min-w-0 md:col-span-2"><Conditions field={field} onChange={setField} /></div>
        </div>
        <section id="result" aria-labelledby="result-title" className="min-w-0 rounded-r2 border border-solid border-border bg-surface p-4 shadow-panel lg:sticky lg:top-4 lg:mt-2.5">
          <div className="mb-1 flex items-center gap-x-1">
            <h2 id="result-title" className="m-0 text-section font-bold">Result</h2>
            <InfoTip label="KO chances" href={methodUrl("damage-calc")}>
              KO chances count one use of the move; “2HKO” = it takes at least half the HP, not the sum of two uses.
            </InfoTip>
          </div>
          <div aria-live="polite">
            {!outcome ? <p className="m-0 text-muted">{waiting}</p>
              : "error" in outcome ? <StatusBlock kind="error">{outcome.error}</StatusBlock> : <ResultHeadline {...outcome} />}
          </div>
          {outcome && "result" in outcome && <ResultDetails {...outcome} />}
        </section>
      </div>
      <ResultBar outcome={outcome} waiting={waiting} />
    </>
  );
}

/** One line above the form, as in v1.0; loading and ready take the same room, so nothing jumps. */
function EngineStatus({ engine, retry }: { engine: Load<CalcEngine>; retry: () => void }) {
  if (engine.status === "error") {
    return <>
      <StatusBlock kind="error">The Python engine could not be loaded ({engine.message}). Check your connection or try another browser.</StatusBlock>
      <Button onClick={retry}>Try again</Button>
    </>;
  }
  return <p role="status" className="my-2 text-label text-muted">
    {engine.status === "loading" ? "Loading the Python engine (about 5.6 MB on the first visit, then cached)…" : readyText(engine.value)}</p>;
}

const readyText = ({ seconds, bytes }: CalcEngine) =>
  `Python engine ready (${seconds.toFixed(1)} s${bytes > 0 ? `, ${(bytes / 2 ** 20).toFixed(1)} MiB downloaded` : ""}).`;

/** "From a saved team"; nothing when this browser has no saved team. */
function SavedTeamPicker({ data: { master }, storage, onPick }: {
  data: CalcData; storage: () => Storage | null; onPick: (member: TeamMember) => void;
}) {
  const [teams] = useState(() => createTeamStore(storage).list().filter((t) => t.members.length > 0));
  const [picked, setPicked] = useState("");
  if (teams.length === 0) return null;
  const key = (team: string, i: number) => `${team}:${i}`;
  const name = (id: number) => { const f = master.forms.find((x) => x.poke_id === id); return f ? displayName(f.form) : `Pokémon #${id}`; };
  return (
    <div className="mb-3">
      <SelectField showLabel label="From a saved team" value={picked} options={[{ value: "", label: "—" }]}
        groups={teams.map((t) => ({ label: t.name || "Untitled team", options: t.members.map((m, i) => ({ value: key(t.id, i), label: name(m.poke_id) })) }))}
        onChange={(value) => {
          setPicked(value);
          const member = teams.flatMap((t) => t.members.filter((_, i) => key(t.id, i) === value))[0];
          if (member) onPick(member);
        }} />
    </div>
  );
}
