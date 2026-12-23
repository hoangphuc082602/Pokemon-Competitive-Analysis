// "Against the meta duos" on the team page in React (#170; v1.0 duo-panel.ts, #69): which saved members did best against
// the most frequent opposing on-field duos of a regulation and band. Reads the pre-computed duo counter files
// (python.analytics.export_duo_counters); no Pyodide. A member counts for a duo when it would be one of the top-k counters
// of that duo among the band's candidates of other species (duo-counters.ts memberRank). Same table as v1.0;
// the scope note is on method.html (#213).
import { useEffect, useMemo, useRef, useState } from "react";
import { displayName, type CalcMaster } from "../../../calc";
import { Button } from "../../../components/ui/Button";
import { CaveatStrip } from "../../../components/ui/CaveatStrip";
import { InfoTip } from "../../../components/ui/InfoTip";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import { SelectField } from "../../../components/ui/SelectField";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import { BAND_LABEL, populationName, regulationLabel, type FetchJson, type Manifest } from "../../../data";
import { duoLabel, duoTeam, loadDuoCounters, loadDuoIndex, teamCoverage, type DuoCounterFile, type DuoIndex } from "../../../duo-counters";
import type { Team } from "../../../team";
import { methodUrl } from "../../links";

const pp = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(100 * v).toFixed(1)} pp`;
const fmt = new Intl.NumberFormat("en");
const note = "my-1.5 text-label text-muted";

export interface DuoRow { name: string; top: { text: string; title: string }[]; topCount: number; withData: number }

/** Each member's duos where it ranks in the top k, most first (ties: more duos with data first), and the members whose
 *  species the file does not hold. */
export function duoCoverage(file: DuoCounterFile, master: CalcMaster, team: Team): { rows: DuoRow[]; unseen: string[] } {
  const forms = new Map(master.forms.map((f) => [f.poke_id, f]));
  const { team: members, names, unseen } = duoTeam(file, forms, team.members);
  const rows = teamCoverage(file, members).map((c, i) => ({
    name: displayName(names[i]), topCount: c.top.length, withData: c.withData,
    top: c.top.map((t) => ({
      text: `${duoLabel(file.duos[t.duo])} (#${t.rank}, ${pp(t.counter.win_rate_vs_expected)})`,
      title: `rank ${t.rank} of the candidates; win rate vs expected ${pp(t.counter.win_rate_vs_expected)}, ` +
        `n ${fmt.format(t.counter.n)}${t.counter.band === file.rating_band ? "" : `, from band ${BAND_LABEL[t.counter.band] ?? t.counter.band}`}`,
    })),
  })).sort((a, b) => b.topCount - a.topCount || b.withData - a.withData);
  return { rows, unseen: unseen.map(displayName) };
}

function Coverage({ file, master, team }: { file: DuoCounterFile; master: CalcMaster; team: Team }) {
  const { rows, unseen } = useMemo(() => duoCoverage(file, master, team), [file, master, team]);
  if (team.members.length === 0) return <p className={note}>Add Pokémon to the team to see how they fare against these duos.</p>;
  const of = (n: number) => `${n} of ${file.duos.length}`;
  return <>
    <ScrollTable label="Against the meta duos">
      <thead><tr>{["Member", `Top-${file.top_k} counter of`, "Duos", "Duos with Showdown data"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
      <tbody>{rows.map((r, i) => (
        <tr key={i}><td>{r.name}</td><td>{of(r.topCount)}</td>
          <td>{r.top.length ? r.top.map((t, j) => <span key={j} title={t.title}>{`${j ? "; " : ""}${t.text}`}</span>) : <span className="text-muted">—</span>}</td>
          <td>{of(r.withData)}</td></tr>))}</tbody>
    </ScrollTable>
    <div className="my-1.5 flex items-center gap-x-1">
      <CaveatStrip testId="duos-caveat" className="my-0">Associations, not proof of a counter; on held-out weeks this ranking did worse than popularity.</CaveatStrip>
      <InfoTip label="Duo counter ranking" href={methodUrl("team-duos")}>
        {`Score: win rate vs its log5 expectation × n, shrunk for small n, + ${file.weights.type ?? "?"} × type matchup; weights ${file.weights_version}. ` +
          "No Showdown data means not observed, not a bad matchup."}
      </InfoTip>
    </div>
    {unseen.length > 0 && <p className={note}>{`Not in this regulation and band's duo data: ${unseen.join(", ")}.`}</p>}
  </>;
}

type Index = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; index: DuoIndex; regs: string[] };
type FileLoad = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; file: DuoCounterFile };
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function DuoPanel({ manifest, master, fetchJson, base, team }: {
  manifest: Manifest; master: CalcMaster; fetchJson: FetchJson; base: string; team: Team;
}) {
  const [index, setIndex] = useState<Index>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  const [reg, setReg] = useState("");
  const [band, setBand] = useState("");
  const [checked, setChecked] = useState(false);
  const [file, setFile] = useState<FileLoad | null>(null);
  const cache = useRef(new Map<string, DuoCounterFile>());

  useEffect(() => {
    let live = true;
    loadDuoIndex(fetchJson, base).then((ix) => {
      if (!live) return;
      const has = new Set(ix.files.map((f) => f.regulation));   // newest first, as the suggestions
      const regs = [...master.regulations.map((r) => r.id).filter((r) => has.has(r)), ...[...has].filter((r) => !master.regulations.some((m) => m.id === r))];
      setIndex({ status: "ready", index: ix, regs });
      setReg(regs[0] ?? "");
      setBand(ix.files.find((f) => f.regulation === regs[0])?.rating_band ?? "");
    }).catch((e: unknown) => { if (live) setIndex({ status: "error", message: message(e) }); });
    return () => { live = false; };
  }, [fetchJson, base, master, attempt]);

  useEffect(() => {
    if (!checked || index.status !== "ready" || !reg || !band) return;
    const key = `${reg}__${band}`;
    const hit = cache.current.get(key);
    let live = true;
    (hit ? Promise.resolve(hit) : loadDuoCounters(index.index, reg, band, fetchJson, base)).then((f) => {
      cache.current.set(key, f);
      if (live) setFile({ status: "ready", file: f });
    }).catch((e: unknown) => { if (live) setFile({ status: "error", message: `Could not load the duo data: ${message(e)}` }); });
    return () => { live = false; };
  }, [checked, index, reg, band, fetchJson, base]);

  const bandsOf = (r: string) => (index.status === "ready" ? index.index.files.filter((f) => f.regulation === r).map((f) => f.rating_band) : []);
  const pick = (r: string, b: string) => { setReg(r); setBand(b); if (checked) setFile({ status: "loading" }); };
  const ready = file?.status === "ready" ? file.file : null;
  const shown = ready && ready.regulation === reg && ready.rating_band === band ? ready : null;
  const status = index.status === "loading" || !checked
    ? "Which of your members did best against the most frequent opposing on-field duos of a regulation and rating band."
    : file?.status === "error" ? file.message
    : shown ? `${regulationLabel(manifest, reg)}, ${BAND_LABEL[band] ?? band} · ${shown.duos.length} most frequent opposing duos, ` +
      `n ≥ ${shown.min_n} player-battles each · ${populationName(manifest)} · Showdown replays, snapshot ${manifest.snapshot_date}`
    : "Loading the duo data…";

  if (index.status === "error") {
    return <>
      <StatusBlock kind="error">{`Duo data unavailable: ${index.message}`}</StatusBlock>
      <Button onClick={() => { setIndex({ status: "loading" }); setAttempt((n) => n + 1); }}>Check the team</Button>
    </>;
  }
  if (index.status === "ready" && index.regs.length === 0) return <StatusBlock kind="empty">No duo counter data in this export.</StatusBlock>;
  return (
    <div data-testid="duos">
      <div className="flex flex-wrap gap-3">
        <SelectField showLabel label="Regulation" value={reg} onChange={(r) => pick(r, bandsOf(r)[0] ?? "")}
          options={index.status === "ready" ? index.regs.map((r) => ({ value: r, label: regulationLabel(manifest, r) })) : []} />
        <SelectField showLabel label="Rating band" value={band} onChange={(b) => pick(reg, b)}
          options={bandsOf(reg).map((b) => ({ value: b, label: BAND_LABEL[b] ?? b }))} />
      </div>
      {!checked && <Button className="mt-3" disabled={index.status !== "ready"} onClick={() => setChecked(true)}>Check the team</Button>}
      <p role="status" aria-live="polite" className={file?.status === "error" ? "my-1.5 text-table text-down" : note}>{status}</p>
      {shown && <Coverage file={shown} master={master} team={team} />}
    </div>
  );
}
