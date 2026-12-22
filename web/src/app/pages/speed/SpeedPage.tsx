// Speed analyzer page (#177, #128 M6): one set's level-50 Speed against every Pokémon of a regulation, under assumed
// spreads the page names. Every Speed comes from the Python engine (speed_facade.speed_compare, ADR-025), downloaded only
// when the visitor asks for the comparison. The set is edited with the calc's Pokémon editor (no move).
import { useEffect, useMemo, useState } from "react";
import { displayName, parseCalcMaster, type CalcMaster, type CalcRegulation } from "../../../calc";
import { PokemonEditor } from "../../../components/pokemon-editor/PokemonEditor";
import { applyScope, initialSet, setSide, type EditorRules, type PokemonSet } from "../../../components/pokemon-editor/editor-state";
import { Button } from "../../../components/ui/Button";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import { SelectField } from "../../../components/ui/SelectField";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import type { FetchJson } from "../../../data";
import { pythonErrorMessage } from "../../../engine";
import type { SpeedEngine } from "../../../speed-engine";
import { buildSpeedRequest, tally, VERDICT_LABEL, type SpeedResult } from "../../../speed";
import { regulationScope } from "../calc/calc-state";

export type { SpeedEngine };

export interface SpeedPageProps {
  fetchJson: FetchJson;
  base: string;
  loadEngine: () => Promise<SpeedEngine>;
}

export const SPEED_RULES: EditorRules = { moveSlots: 0, preferred: "flutter-mane" };
export const NOT_MODELLED = "Not modelled: Tailwind, Trick Room (the order it reverses is shown by the min-Speed spread), paralysis, " +
  "stat stages, Speed abilities (Swift Swim, Chlorophyll, Unburden, Quick Feet…) and the other Pokémon's items.";

type Load<T> = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; value: T };
type EngineLoad = { status: "idle" } | Load<SpeedEngine>;
const message = (e: unknown) => e instanceof Error ? e.message : String(e);
const note = "my-1.5 text-label text-muted";

export function SpeedPage({ fetchJson: fetchArg, base, loadEngine }: SpeedPageProps) {
  const [fetchJson] = useState(() => fetchArg);
  const [data, setData] = useState<Load<CalcMaster>>({ status: "loading" });
  useEffect(() => {
    let live = true;
    fetchJson(`${base}calc_master.json`).then((json) => { if (live) setData({ status: "ready", value: parseCalcMaster(json) }); })
      .catch((e: unknown) => { if (live) setData({ status: "error", message: message(e) }); });
    return () => { live = false; };
  }, [fetchJson, base]);
  return (
    <main className="mx-auto max-w-content px-4 pb-6 pt-8">
      <h1 className="mb-3 mt-0 text-title-sm font-bold md:text-title">Speed Analyzer</h1>
      <p className="my-1.5 max-w-[70ch]">
        Enter a set and see its level-50 Speed against every Pokémon of a regulation: what it outspeeds, ties with and is outsped by,
        under the spreads assumed for the others (named below). The project's own Python speed code runs in your browser.
      </p>
      {data.status === "loading" && <StatusBlock kind="loading">Loading the game data…</StatusBlock>}
      {data.status === "error" && <StatusBlock kind="error">Could not load the game data ({data.message}). Reload the page to retry.</StatusBlock>}
      {data.status === "ready" && <Analyzer master={data.value} loadEngine={loadEngine} />}
    </main>
  );
}

function useEngineOnRequest(loadArg: () => Promise<SpeedEngine>): { load: EngineLoad; start: () => void } {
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

function Analyzer({ master, loadEngine }: { master: CalcMaster; loadEngine: () => Promise<SpeedEngine> }) {
  const [regulation, setRegulation] = useState<CalcRegulation>(master.regulations[0]);
  const scope = useMemo(() => regulationScope(regulation), [regulation]);
  const [set, setSet] = useState<PokemonSet>(() => initialSet(master, regulationScope(master.regulations[0]), SPEED_RULES));
  const { load, start } = useEngineOnRequest(loadEngine);
  const pickRegulation = (id: string) => {
    const next = master.regulations.find((r) => r.id === id) ?? regulation;
    setRegulation(next);
    setSet((s) => applyScope(master, regulationScope(next), SPEED_RULES, s).set);
  };
  const outcome = useMemo((): { result: SpeedResult } | { error: string } | null => {
    if (load.status !== "ready") return null;
    try {
      return { result: load.value.speedCompare(buildSpeedRequest(master, setSide(master, set), set.item, regulation)) };
    } catch (e) {
      return { error: pythonErrorMessage(e) };
    }
  }, [load, master, set, regulation]);
  return (
    <>
      <div className="my-4 max-w-[38ch]">
        <SelectField showLabel label="Regulation" value={regulation.id} onChange={pickRegulation}
          options={master.regulations.map((r) => ({ value: r.id, label: r.label }))} />
      </div>
      <div className="max-w-[75ch]">
        <PokemonEditor legend="Your Pokémon" master={master} scope={scope} rules={SPEED_RULES} set={set} onChange={setSet} />
      </div>
      <p className={note}>Only base Speed, nature, Speed EVs / IVs and the item count: Choice Scarf ×1.5 and Iron Ball ×0.5.</p>
      {load.status === "idle" && <div className="my-4"><Button variant="primary" onClick={start}>Compare Speed</Button>
        <p className={note}>Downloads the Python engine once (about 10 MB, then cached by your browser).</p></div>}
      {load.status === "loading" && <StatusBlock kind="loading">Loading the Python engine…</StatusBlock>}
      {load.status === "error" && <>
        <StatusBlock kind="error">The Python engine could not be loaded ({load.message}). Check your connection, then try again.</StatusBlock>
        <Button onClick={start}>Try again</Button></>}
      {outcome && "error" in outcome && <StatusBlock kind="error">{`The engine refused this set: ${outcome.error}`}</StatusBlock>}
      {outcome && "result" in outcome && <Results result={outcome.result} name={displayName(master.forms.find((f) => f.poke_id === set.formId)?.form ?? "")}
        item={set.item} regulation={regulation.label} />}
    </>
  );
}

function Results({ result, name, item, regulation }: { result: SpeedResult; name: string; item: string; regulation: string }) {
  const [spread, setSpread] = useState(0);
  const [query, setQuery] = useState("");
  const counts = tally(result);
  const key = query.trim().toLowerCase().replace(/[^a-z0-9]/g, "");
  const rows = result.others.filter((o) => !key || o.name.toLowerCase().replace(/[^a-z0-9]/g, "").includes(key))
    .sort((a, b) => b.speeds[spread] - a.speeds[spread] || a.name.localeCompare(b.name));
  return (
    <section aria-labelledby="speed-results" className="my-6">
      <h2 id="speed-results" className="mb-1 mt-0 text-section font-bold">{`${name}: ${result.speed} Speed at level 50`}</h2>
      <p className={note}>{`${item ? `Holding ${displayName(item)}. ` : ""}Compared with the ${result.others.length} Pokémon the calc lists for ${regulation} ` +
        "(Mega forms included), none holding an item."}</p>
      <p className={note}>{NOT_MODELLED}</p>
      <ScrollTable label="Speed against the regulation, by assumed spread">
        <thead><tr><th scope="col">Spread assumed for the others</th><th scope="col" className="text-right!">Outspeeds</th>
          <th scope="col" className="text-right!">Speed tie</th><th scope="col" className="text-right!">Outsped by</th></tr></thead>
        <tbody>{result.spreads.map((sp, i) => <tr key={sp.id}><th scope="row">{sp.label}</th>
          <td className="text-right tabular-nums">{counts[i].faster}</td><td className="text-right tabular-nums">{counts[i].tie}</td>
          <td className="text-right tabular-nums">{counts[i].slower}</td></tr>)}</tbody>
      </ScrollTable>
      <div className="my-3 grid max-w-[75ch] gap-3 sm:grid-cols-2">
        <SelectField showLabel label="Spread of the others" value={String(spread)} onChange={(v) => setSpread(Number(v))}
          options={result.spreads.map((sp, i) => ({ value: String(i), label: sp.label }))} />
        <label className="flex min-w-0 flex-col gap-1 text-label text-muted">Find a Pokémon
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)}
            className="min-h-10 rounded-r2 border border-control-border bg-surface px-2.5 py-1.5 text-[16px] text-text" /></label>
      </div>
      <ScrollTable label="Speed of each Pokémon" stickyHeader>
        <thead><tr><th scope="col">Pokémon</th><th scope="col" className="text-right!">Base Spe</th>
          <th scope="col" className="text-right!">Speed</th><th scope="col">{`${name} (${result.speed})`}</th></tr></thead>
        <tbody>
          {rows.map((o) => <tr key={o.name}><th scope="row">{o.name}</th><td className="text-right tabular-nums">{o.base_spe}</td>
            <td className="text-right tabular-nums">{o.speeds[spread]}</td>
            <td className={o.verdicts[spread] === "faster" ? "text-up" : o.verdicts[spread] === "slower" ? "text-down" : ""}>
              {VERDICT_LABEL[o.verdicts[spread]]}</td></tr>)}
          {!rows.length && <tr><td colSpan={4} className="text-muted">{`No Pokémon matches “${query}”.`}</td></tr>}
        </tbody>
      </ScrollTable>
    </section>
  );
}
