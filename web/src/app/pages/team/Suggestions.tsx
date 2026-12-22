// Suggestions for the next slot in React (#169; v1.0 recommend-panel.ts, #56 / #57 / #58): the hybrid scorer's candidates
// for the picked regulation x rating band, each with its usage / lift / meta matchup parts and n, its common set, and an
// "Add to team" button; with a full team, the member swaps. Every score comes from the Python scorer; same notes as v1.0.
import { useEffect, useMemo, useRef, useState } from "react";
import { displayName, type CalcForm, type CalcMaster } from "../../../calc";
import { Button } from "../../../components/ui/Button";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import { SelectField } from "../../../components/ui/SelectField";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import { BAND_LABEL, type FetchJson, type Manifest } from "../../../data";
import { pythonErrorMessage } from "../../../engine";
import {
  candidateLabel, formToAdd, parseRecommendationFile, recommendationBands, recommendationEntry, recommendationRegulations, scorerTeam,
  SET_NOT_AVAILABLE, setInfo, signed, speciesName, SUGGESTIONS, TOP_MOVES, visibleCandidates, weightsNote, type Candidate,
  type RecommendationFile, type SetItem, type SwapResult,
} from "../../../recommend";
import { MAX_MEMBERS, type Team } from "../../../team";
import { metaDetailUrl } from "../../links";
import { MetaAnchor } from "./TeamBuilder";
import type { TeamEngine } from "./useTeamEngine";

const pct = (x: number) => `${(100 * x).toFixed(1)}%`;
const int = (x: number) => x.toLocaleString("en-US");
const note = "my-1.5 text-label text-muted";
const num = "text-right tabular-nums";

/** The component table of a candidate: contribution, value and evidence (with n) of each component. */
function Explanation({ file, c, team, label }: { file: RecommendationFile; c: Candidate; team: Team; label: string }) {
  const name = (id: number) => speciesName(file, id);
  const minN = file.min_n;
  const lifts = c.lift.pairs.filter((p) => p.n >= minN);
  const opponents = c.matchup.pairs.filter((p) => p.n >= minN);
  const liftDetail = lifts.length
    ? lifts.map((p) => `with ${name(p.species_id)}: lift ${p.lift.toFixed(2)} (n = ${int(p.n)} teams)`).join("; ")
    : team.members.length ? `no pair with your members on ≥ ${minN} teams` : "no members yet";
  const total = c.matchup.pairs.length + c.matchup.missing.length;
  const matchupDetail = (opponents.length
    ? `vs ${opponents.length} of the ${total} most-used (n = ${int(Math.min(...opponents.map((p) => p.n)))}–${int(Math.max(...opponents.map((p) => p.n)))} battles each), ` +
      `coverage ${pct(c.matchup.coverage)} of their usage`
    : `no opponent of the ${total} most-used with ≥ ${minN} battles`)
    + (c.matchup.missing.length ? `; missing data: ${c.matchup.missing.map(name).join(", ")}` : "");
  const rows: [string, number, string, string, string][] = [
    ["Usage", c.contributions.usage, pct(c.usage.share), `${int(c.usage.appearances)} of ${int(c.usage.n)} player-battles (n = ${int(c.usage.appearances)})`, ""],
    ["Lift with your members", c.contributions.lift, signed(c.lift.value), liftDetail, ""],
    ["Meta matchup", c.contributions.matchup, c.matchup.value === null ? "no data" : signed(c.matchup.value),
      matchupDetail + (c.matchup.low_coverage ? " — low coverage" : ""), c.matchup.low_coverage ? "text-down" : ""],
  ];
  return (
    <ScrollTable label={label}>
      <thead><tr>{["Component", "Contribution", "Value", "Evidence"].map((h, i) =>
        <th key={h} scope="col" className={i === 1 || i === 2 ? num : undefined}>{h}</th>)}</tr></thead>
      <tbody>{rows.map(([component, contribution, value, detail, tone]) => (
        <tr key={component}><th scope="row">{component}</th><td className={num}>{signed(contribution)}</td>
          <td className={`${num} ${tone}`}>{value}</td><td>{detail}</td></tr>))}</tbody>
    </ScrollTable>
  );
}

/** The common set of a suggestion (#58): Tera types, abilities, top moves with n; information, never a recommendation. */
function CommonSet({ file, c }: { file: RecommendationFile; c: Candidate }) {
  const s = setInfo(file, c.species_id);
  const list = (title: string, items: SetItem[]) => items.length > 0 && <>
    <h4 className="mb-1 mt-2 text-label font-semibold">{title}</h4>
    <ul className="m-0 pl-5">{items.map((i) => <li key={i.name}>{`${i.name} ${pct(i.share)} (n = ${int(i.n)})`}</li>)}</ul>
  </>;
  return (
    <details className="my-2 text-table">
      <summary className="min-h-10 cursor-pointer py-2.5 font-semibold text-primary">Common set: observed usage, not a recommendation</summary>
      <p className={note}>{`What players of ${speciesName(file, c.species_id)} (all forms together) revealed in ${file.regulation}, band ` +
        `${BAND_LABEL[file.rating_band] ?? file.rating_band}, counted once per player-battle; items with n < ${file.min_n} are hidden. ` +
        "A move never used or an ability that never activated is not seen."}</p>
      {s ? <>
        {list(`Tera types (share of ${int(s.tera_events ?? 0)} Tera events)`, s.tera_types)}
        {list(`Abilities (share of ${int(s.sent_out ?? 0)} sent-out appearances)`, s.abilities)}
        {list(`Top ${TOP_MOVES} moves (share of ${int(s.sent_out ?? 0)} sent-out appearances)`, s.moves)}
      </> : <p className={note}>{`No Tera type, ability or move with n ≥ ${file.min_n} in this regulation and band.`}</p>}
      <p className={note}>{SET_NOT_AVAILABLE}</p>
    </details>
  );
}

/** The member swaps of a full team (#57), or "no swap suggested"; members without a score are named. */
function Swaps({ file, result, unseen, team }: { file: RecommendationFile; result: SwapResult; unseen: string[]; team: Team }) {
  const unscored = [...new Set([...result.unscored.map(([s]) => speciesName(file, s)), ...unseen.map(displayName)])];
  const unscoredNote = unscored.length ? `Not scored (n < ${file.min_n} in this regulation and band, or not seen): ${unscored.join(", ")}.` : "";
  if (result.swaps.length === 0) {
    return <p className={note}>{`No swap suggested: no member's best replacement scores more than ${signed(result.threshold)} higher.` +
      (unscoredNote ? ` ${unscoredNote}` : "")}</p>;
  }
  return <div data-testid="swaps">
    {result.swaps.map((s, i) => {
      const out = candidateLabel(file, s.member_out), into = candidateLabel(file, s.candidate_in);
      return (
        <section key={i} className="my-3 rounded-r2 border border-border p-3">
          <h3 className="m-0 text-sub font-semibold">{`Swap ${out} out for ${into}: score ${signed(s.gain)} (threshold ${signed(result.threshold)})`}</h3>
          <h4 className="mb-1 mt-2 text-label font-semibold">{`Out: ${out}, score ${s.member_out.score.toFixed(3)} with the other members`}</h4>
          <Explanation file={file} c={s.member_out} team={team} label={`Why ${out} scores lower`} />
          <h4 className="mb-1 mt-2 text-label font-semibold">{`In: ${into}, score ${s.candidate_in.score.toFixed(3)} in the same slot`}</h4>
          <Explanation file={file} c={s.candidate_in} team={team} label={`Why ${into} scores higher`} />
          <CommonSet file={file} c={s.candidate_in} />
        </section>
      );
    })}
    {unscoredNote && <p className={note}>{unscoredNote}</p>}
  </div>;
}

type Ranked = { swaps: SwapResult | { error: string } | null; candidates: Candidate[] | { error: string }; unseen: string[] };

function rank(engine: TeamEngine, master: CalcMaster, file: RecommendationFile, team: Team): Ranked {
  const { team: members, unseen } = scorerTeam(file, master, team);
  const cell = { regulation: file.regulation, rating_band: file.rating_band, team: members };
  let swaps: Ranked["swaps"] = null;
  if (team.members.length >= MAX_MEMBERS) {
    try {   // a swap error never hides the candidates
      swaps = engine.suggestSwaps(cell);
    } catch (e) {
      swaps = { error: `No member swap for this team: ${pythonErrorMessage(e)}` };
    }
  }
  try {
    return { swaps, unseen, candidates: visibleCandidates(engine.recommend({ ...cell, k: SUGGESTIONS }), file.min_n) };
  } catch (e) {
    return { swaps, unseen, candidates: { error: `The recommender refused this team: ${pythonErrorMessage(e)}` } };
  }
}

export interface SuggestionsProps {
  master: CalcMaster;
  manifest: Manifest;
  fetchJson: FetchJson;
  base: string;
  /** null until the visitor loads the engine. */
  engine: TeamEngine | null;
  team: Team;
  onAdd: (form: CalcForm) => boolean;
}

type FileLoad = { status: "loading"; text: string } | { status: "error"; message: string } | { status: "ready"; file: RecommendationFile; bytes: number };

export function Suggestions({ master, manifest, fetchJson, base, engine, team, onAdd }: SuggestionsProps) {
  const regs = useMemo(() => recommendationRegulations(manifest, master), [manifest, master]);
  const [reg, setReg] = useState(regs[0]?.id ?? "");
  const bands = recommendationBands(manifest, reg);
  const [band, setBand] = useState(bands[0] ?? "");
  const [load, setLoad] = useState<FileLoad | null>(null);
  const [added, setAdded] = useState("");
  const cache = useRef(new Map<string, RecommendationFile>());

  useEffect(() => {
    if (!engine) return;
    const entry = recommendationEntry(manifest, reg, band);
    if (!entry) return;
    const key = `${reg}__${band}`;
    const cached = cache.current.get(key);
    if (cached) { setLoad({ status: "ready", file: cached, bytes: entry.bytes }); return; }
    let live = true;
    setLoad({ status: "loading", text: `Loading the ${band} data of ${reg}…` });
    fetchJson(`${base}${entry.path}`).then((json) => {
      const file = parseRecommendationFile(json, reg, band);
      engine.loadRecommendation(JSON.stringify(json));
      cache.current.set(key, file);
      if (live) setLoad({ status: "ready", file, bytes: entry.bytes });
    }).catch((e: unknown) => {
      if (live) setLoad({ status: "error", message: `The recommendation data could not be loaded (${e instanceof Error ? e.message : String(e)}).` });
    });
    return () => { live = false; };
  }, [engine, manifest, fetchJson, base, reg, band]);

  const file = load?.status === "ready" ? load.file : null;
  const ranked = useMemo(() => (engine && file ? rank(engine, master, file, team) : null), [engine, master, file, team]);

  if (regs.length === 0) return <StatusBlock kind="empty">No recommendation data in this export.</StatusBlock>;
  const regLabel = (id: string) => regs.find((r) => r.id === id)?.label ?? id;
  return (
    <div data-testid="suggestions">
      <div className="flex flex-wrap gap-3">
        <SelectField showLabel label="Regulation" value={reg} options={regs.map((r) => ({ value: r.id, label: r.label }))}
          onChange={(id) => { setReg(id); setBand(recommendationBands(manifest, id)[0] ?? ""); setAdded(""); }} />
        <SelectField showLabel label="Rating band" value={band} options={bands.map((b) => ({ value: b, label: BAND_LABEL[b] ?? b }))}
          onChange={(b) => { setBand(b); setAdded(""); }} />
      </div>
      <div role="status" aria-live="polite">
        {engine && load?.status === "loading" && <p className={note}>{load.text}</p>}
        {engine && load?.status === "ready" && <p className={note}>{`Recommender ready (engine loaded in ${engine.seconds.toFixed(1)} s` +
          (engine.bytes ? `, ${(engine.bytes / 2 ** 20).toFixed(1)} MB transferred` : "") +
          `; data ${(load.bytes / 1024).toFixed(0)} KiB). The list follows every change to the team.`}</p>}
        {added && <p className="my-1.5 text-table">{added}</p>}
      </div>
      {engine && load?.status === "error" && <StatusBlock kind="error">{load.message}</StatusBlock>}
      {file && <p className={note} data-testid="suggestions-context">{`${regLabel(file.regulation)}, ${BAND_LABEL[file.rating_band] ?? file.rating_band}: ` +
        `${int(file.player_battles)} player-battles; snapshot ${manifest.snapshot_date}; population: ${manifest.population}. Candidates and pairs ` +
        `with n < ${file.min_n} are hidden. Score = usage + weighted lift + weighted meta matchup (${weightsNote(file)}). Lift is co-occurrence, not ` +
        "synergy; the matchup is team-level win rate against the log5 expectation, correlational, not proof of a counter."}</p>}
      {file && ranked && <>
        {ranked.swaps && ("error" in ranked.swaps ? <StatusBlock kind="error">{ranked.swaps.error}</StatusBlock>
          : <Swaps file={file} result={ranked.swaps} unseen={ranked.unseen} team={team} />)}
        {"error" in ranked.candidates ? <StatusBlock kind="error">{ranked.candidates.error}</StatusBlock> : <>
          {ranked.unseen.length > 0 && <p className={note}>{`Not seen in this regulation and band (no effect on the scores): ${ranked.unseen.map(displayName).join(", ")}.`}</p>}
          {ranked.candidates.length === 0 ? <StatusBlock kind="empty">{`No candidate left with n ≥ ${file.min_n}.`}</StatusBlock>
            : <ol className="m-0 grid list-none gap-3 p-0" aria-label="Candidates">
              {ranked.candidates.map((c, i) => {
                const pick = formToAdd(master, file.regulation, file, c);
                const label = candidateLabel(file, c);
                const title = !pick ? "This form is not in the game data."
                  : pick.guessed ? `Form not observed: adds ${displayName(pick.form.form)}; check the form.` : undefined;
                return (
                  <li key={`${c.species_id}-${c.poke_id}`} className="rounded-r2 border border-border p-3">
                    <h3 className="m-0 text-sub font-semibold">{`${i + 1}. ${label} `}<span className="text-label font-normal text-muted">{`score ${c.score.toFixed(3)}`}</span></h3>
                    <Explanation file={file} c={c} team={team} label={`Score parts of ${label}`} />
                    <CommonSet file={file} c={c} />
                    <Button title={title} aria-label={`Add ${label} to the team`} disabled={!pick || team.members.length >= MAX_MEMBERS}
                      onClick={() => { if (pick && onAdd(pick.form)) setAdded(`Added ${displayName(pick.form.form)} to the team.`); }}>Add to team</Button>
                    <span className="ml-3"><MetaAnchor link={{ href: metaDetailUrl(file.regulation, file.rating_band, c.species_id),
                      scope: `${regLabel(file.regulation)}, ${BAND_LABEL[file.rating_band] ?? file.rating_band}` }} /></span>
                  </li>
                );
              })}
            </ol>}
        </>}
      </>}
    </div>
  );
}
