// Pokémon explorer page (#175, #128 M6): search a form and read its game mechanics (typing, base stats, abilities and the
// damaging moves of the picked regulation's game), from calc_master.json (PokéAPI). Light page: no Python engine.
// The Meta Overview detail is observed, species-level battle data; this page is per form and starts from the mechanics,
// then shows the form's own team usage row of a regulation and band (#176), linking to that detail for the rest.
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { displayName, parseCalcMaster, type CalcForm, type CalcMaster, type CalcRegulation } from "../../../calc";
import { Combobox } from "../../../components/ui/Combobox";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import { SelectField } from "../../../components/ui/SelectField";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import { TypeBadge } from "../../../components/ui/TypeBadge";
import type { FetchJson } from "../../../data";
import { calcFormUrl, speciesIdOf, teamAddUrl } from "../../links";
import { formChoices, profile, readView, writeView } from "./explorer";
import { Observed } from "./Observed";

export interface PokemonPageProps {
  fetchJson: FetchJson;
  base: string;
  /** The address bar's query string; `navigate` writes a new one (a history entry). */
  search: string;
  navigate: (search: string) => void;
  /** Observed figures of the form; default: the team usage block (#176). */
  observed?: (form: CalcForm, regulation: CalcRegulation, band: string) => ReactNode;
}

type Load = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; master: CalcMaster };
const LINK = "text-primary flex min-h-10 items-center";
const note = "my-1.5 text-label text-muted";

export function PokemonPage({ fetchJson: fetchArg, base, search, navigate, observed }: PokemonPageProps) {
  const [fetchJson] = useState(() => fetchArg);
  const [data, setData] = useState<Load>({ status: "loading" });
  useEffect(() => {
    let live = true;
    fetchJson(`${base}calc_master.json`).then((json) => { if (live) setData({ status: "ready", master: parseCalcMaster(json) }); })
      .catch((e: unknown) => { if (live) setData({ status: "error", message: e instanceof Error ? e.message : String(e) }); });
    return () => { live = false; };
  }, [fetchJson, base]);
  return (
    <main className="mx-auto max-w-content px-4 pb-6 pt-8">
      <h1 className="mb-3 mt-0 text-title-sm font-bold md:text-title">Pokémon Explorer</h1>
      <p className="my-1.5 max-w-[70ch]">
        One form at a time: its typing, base stats, abilities and damaging moves from the game data, then what was observed for it in
        a regulation and rating band. Forms are never merged: a Mega or a regional form is its own entry.
      </p>
      {data.status === "loading" && <StatusBlock kind="loading">Loading the game data…</StatusBlock>}
      {data.status === "error" && <StatusBlock kind="error">Could not load the game data ({data.message}). Reload the page to retry.</StatusBlock>}
      {data.status === "ready" && <Explorer master={data.master} search={search} navigate={navigate} observed={observed ?? ((form, regulation, band) =>
        <Observed key={form.poke_id} fetchJson={fetchJson} base={base} pokeId={form.poke_id} name={displayName(form.form)}
          speciesId={speciesIdOf(data.master.forms, form.poke_id)} regulation={regulation} band={band}
          onBand={(b) => navigate(writeView(form.poke_id, regulation.id, b))} />)} />}
    </main>
  );
}

function Explorer({ master, search, navigate, observed }: { master: CalcMaster } & Pick<PokemonPageProps, "search" | "navigate" | "observed">) {
  const view = useMemo(() => readView(search, master), [search, master]);
  const choices = useMemo(() => formChoices(master), [master]);
  const form = typeof view.form === "object" ? view.form : null;
  return (
    <>
      <div className="my-4 grid max-w-[75ch] gap-3 sm:grid-cols-2">
        <Combobox label="Pokémon" value={form ? String(form.poke_id) : ""} options={choices}
          onChange={(v) => navigate(writeView(Number(v), view.regulation.id, view.band))} />
        <SelectField showLabel label="Regulation" value={view.regulation.id} options={master.regulations.map((r) => ({ value: r.id, label: r.label }))}
          onChange={(id) => navigate(writeView(form?.poke_id ?? null, id, "all"))} />
      </div>
      {view.form === null && <StatusBlock kind="empty">Type a Pokémon's name above to see its profile.</StatusBlock>}
      {view.form === "unknown" && <StatusBlock kind="error">
        {`No form “${view.asked}” in the game data: the link may be old or mistyped. Search for the Pokémon above.`}</StatusBlock>}
      {form && <Mechanics master={master} form={form} regulation={view.regulation} />}
      {form && observed?.(form, view.regulation, view.band)}
    </>
  );
}

function Mechanics({ master, form, regulation }: { master: CalcMaster; form: CalcForm; regulation: CalcRegulation }) {
  const p = profile(master, form, regulation);
  return (
    <section aria-labelledby="mechanics-title" className="my-6">
      <h2 id="mechanics-title" className="mb-1 mt-0 text-section font-bold">{p.name}</h2>
      <p className={note}>Game mechanics from PokéAPI, not observed battle data.{form.mega ? " A Mega form: it exists only in battle, after Mega Evolution." : ""}</p>
      <p className="my-2">{p.types.map((t) => <TypeBadge key={t} type={t} />)}</p>
      {!p.listed && <p className="my-1.5 text-table text-down">
        {`${p.name} is ${regulation.allowed_forms ? "not allowed in" : "not seen in the team usage of"} ${regulation.label}.`}</p>}
      <nav aria-label={`${p.name} in the other tools`} className="flex flex-wrap gap-x-4 text-table">
        <a className={LINK} href={calcFormUrl("attacker", form.poke_id)}>Attacker in the damage calc ↗</a>
        <a className={LINK} href={calcFormUrl("defender", form.poke_id)}>Defender in the damage calc ↗</a>
        {form.mega ? <span className="flex min-h-10 items-center text-label text-muted">A team holds the base form and its Mega Stone: no team link.</span>
          : <a className={LINK} href={teamAddUrl(form.poke_id)}>Add to your team ↗</a>}
      </nav>
      <div className="grid gap-6 md:grid-cols-2">   {/* min-w-0: a grid item may shrink below its table, which scrolls in its box (#183, 360 px) */}
        <div className="min-w-0">
          <h3 className="mb-1 mt-4 text-sub font-semibold">Base stats</h3>
          <ScrollTable label="Base stats">
            <thead><tr><th scope="col">Stat</th><th scope="col" className="text-right">Base</th></tr></thead>
            <tbody>
              {p.stats.map((s) => <tr key={s.stat}><th scope="row">{s.label}</th><td className="text-right tabular-nums">{s.value}</td></tr>)}
              <tr><th scope="row">Total</th><td className="text-right font-semibold tabular-nums">{p.total}</td></tr>
            </tbody>
          </ScrollTable>
        </div>
        <div className="min-w-0">
          <h3 className="mb-1 mt-4 text-sub font-semibold">Abilities</h3>
          {p.abilities.length ? <ul className="my-1.5 pl-5">{p.abilities.map((a) => <li key={a}>{a}</li>)}</ul>
            : <p className={note}>No ability in the data.</p>}
          {p.abilitiesNote && <p className={note}>{p.abilitiesNote}</p>}
        </div>
      </div>
      <h3 className="mb-1 mt-4 text-sub font-semibold">{`Damaging moves (${p.moves.length})`}</h3>
      <p className={note}>{`Learnset of ${p.game} (${regulation.label}). Damaging moves only: the data holds the moves the damage calc ` +
        "knows, and those without a fixed power (variable power). Status moves are not listed."}</p>
      {p.movesNote && <p className={note}>{p.movesNote}</p>}
      <ScrollTable label="Damaging moves" stickyHeader>
        <thead><tr><th scope="col">Move</th><th scope="col">Type</th><th scope="col" className="text-right">Power</th><th scope="col">Class</th></tr></thead>
        <tbody>{p.moves.map((m) => <tr key={m.id}><th scope="row">{displayName(m.name)}</th><td>{displayName(m.type)}</td>
          <td className="text-right tabular-nums">{m.power ?? "variable"}</td><td>{m.damage_class}</td></tr>)}</tbody>
      </ScrollTable>
    </section>
  );
}
