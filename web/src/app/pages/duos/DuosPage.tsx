// Duo counters page (#136, #128 M5, UX-14): the duo counter view of v1.0 Insights section 5 (#69) on its own page.
// Reads the same exported files with the existing loaders and ranking helpers (duo-counters.ts), unchanged; the
// method, scope and caution notes are the v1.0 text, word for word (parity test).
import { useEffect, useState, type ReactNode } from "react";
import { BAND_LABEL, regulationLabel, type FetchJson } from "../../../data";
import { duoLabel, loadDuoCounters, loadDuoIndex, topCounters, TYPE_MATCHUP_SCOPE, typeMatchupText, type Duo,
  type DuoCounterFile, type DuoIndex } from "../../../duo-counters";
import { DATA_BASE, fetchJson as realFetch, useManifest } from "../../../services/manifest";
import { MetaList } from "../../../components/ui/MetaList";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import { SelectField } from "../../../components/ui/SelectField";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import { REG } from "../insights/regulation";

/** The Insights regulation: the default view when it has duo files, as in v1.0. */
export const DEFAULT_REG = REG;
export const DEFAULT_BAND = "all";

export interface View { reg: string; band: string }

const fmt = new Intl.NumberFormat("en");
const pct = (v: number) => `${(100 * v).toFixed(1)}%`;
const ppSigned = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(100 * v).toFixed(1)} pp`;
const message = (e: unknown) => e instanceof Error ? e.message : String(e);

/** A band's display name; 1400_plus is the pooled fallback band of the export (never a picker choice). */
export const bandName = (b: string) => b === "1400_plus" ? "1400+ (1400–1499 and 1500+ pooled)" : BAND_LABEL[b] ?? b;

/** Whether the index lists a file for that regulation (and band, when given). */
const hasView = (index: DuoIndex, reg: string, band?: string) =>
  index.files.some((f) => f.regulation === reg && (band === undefined || f.rating_band === band));

/** v1.0 default: the Insights regulation if it has duo files, else the first regulation of the index; band all. */
export function defaultView(index: DuoIndex): View | null {
  const reg = hasView(index, DEFAULT_REG) ? DEFAULT_REG : index.files[0]?.regulation;
  return reg === undefined ? null : { reg, band: DEFAULT_BAND };
}

/**
 * The view a URL names (`?reg=&band=`; reg defaults to the default view's, band to all). `view` is null when the index
 * does not list the regulation (the page then shows the default view) or has no file; a band the regulation lacks is
 * reset to all, keeping the regulation, as the Meta Overview's readFilters. `notice` names the ignored value.
 */
export function readView(search: string, index: DuoIndex): { view: View | null; notice: string | null } {
  const params = new URLSearchParams(search);
  const reg = params.get("reg") ?? defaultView(index)?.reg, band = params.get("band") ?? DEFAULT_BAND;
  if (reg === undefined) return { view: null, notice: null };
  if (!hasView(index, reg)) {
    return { view: null, notice: `This link names a regulation the data does not have (${reg}): showing the default view.` };
  }
  if (!hasView(index, reg, band)) {
    return { view: hasView(index, reg, DEFAULT_BAND) ? { reg, band: DEFAULT_BAND } : null,
      notice: `This link names a rating band the data does not have for ${reg} (${band}): showing all players.` };
  }
  return { view: { reg, band }, notice: null };
}

/** The query string of a view, as the page writes it on each pick. */
export const writeView = (v: View) => `?${new URLSearchParams({ reg: v.reg, band: v.band })}`;

type Load<T> = { status: "loading" } | { status: "ready"; data: T } | { status: "error"; message: string };
const viewKey = (v: View) => `${v.reg}\u0000${v.band}`;

/** v1.0 headers; numbers are right-aligned with tabular digits (M2 §5 DataTable). */
const HEADERS: [string, boolean][] = [["#", true], ["Counter", false], ["Win rate", true], ["Expected (log5)", true],
  ["vs expected", true], ["n", true], ["From band", false]];
const NUM = "text-right tabular-nums";

function CountersTable({ file, duo }: { file: DuoCounterFile; duo: Duo }) {
  return (
    <ScrollTable label={`Top counters of ${duoLabel(duo)}`}>
      <thead>
        <tr>{HEADERS.map(([h, num]) => <th key={h} scope="col" className={num ? NUM : ""}>{h}</th>)}</tr>
      </thead>
      <tbody>
        {topCounters(duo, file.top_k).map((t, i) => t.kind === "type" ? (
          <tr key={`t${t.form.species_id}-${t.form.poke_id}`} className="text-muted">
            <td className={NUM}>{i + 1}</td><td>{t.form.label}</td>
            <td colSpan={5}>{`no Showdown data against this duo (n < ${file.min_n} in every band read); ranked by type matchup ` +
              `only, base typing (${typeMatchupText(t.form)}; a heuristic)`}</td>
          </tr>
        ) : (
          <tr key={`c${t.counter.species_id}-${t.counter.poke_id}`}>
            <td className={NUM}>{i + 1}</td><td>{t.counter.label}</td>
            <td className={NUM}>{pct(t.counter.win_rate)}</td><td className={NUM}>{pct(t.counter.expected_win_rate)}</td>
            <td className={`${NUM} ${t.counter.win_rate_vs_expected >= 0 ? "text-up" : "text-down"}`}>{ppSigned(t.counter.win_rate_vs_expected)}</td>
            <td className={NUM}>{fmt.format(t.counter.n)}</td>
            <td>{t.counter.band === file.rating_band ? "this band" : bandName(t.counter.band)}</td>
          </tr>
        ))}
      </tbody>
    </ScrollTable>
  );
}

function DuoList({ file }: { file: DuoCounterFile }) {
  return (
    <div className="my-3 border-t border-border">
      {file.duos.map((duo, i) => {
        const best = topCounters(duo, 1)[0];
        return (
          <details key={`${duoLabel(duo)}-${i}`} className="border-b border-border py-1">
            <summary className="min-h-10 cursor-pointer rounded-r1 px-1 py-2 text-table">
              <strong>{`${i + 1}. ${duoLabel(duo)}`}</strong>
              {` · ${fmt.format(duo.duo_battles)} player-battles` + (best?.kind === "showdown" ? ` · top: ${best.counter.label}` : "")}
            </summary>
            <div className="pb-3 pt-1"><CountersTable file={file} duo={duo} /></div>
          </details>
        );
      })}
    </div>
  );
}

const MethodNote = ({ label, children, caution }: { label: string; children: ReactNode; caution?: boolean }) => (
  <p className={`my-3 text-table ${caution ? "rounded-r2 border border-warn bg-warn-soft px-3.5 py-2.5" : ""}`}>
    <strong>{label}</strong> {children}
  </p>
);

/** Method notes of v1.0 section 5 that depend on the file shown (weights) and on the index (verdict). */
function MethodNotes({ file, index }: { file: DuoCounterFile; index: DuoIndex }) {
  return (
    <div data-testid="duo-notes">
      <p className="my-3 text-table text-muted"><strong>How to read: </strong>{"open a duo to see its five best-scoring counters: the win rate " +
        "of a Pokémon in the player-battles where it faced that duo, against what its own win rate and the duo's would " +
        "predict (log5). Ranked by that gap times n, shrunk towards 0 for small n, so a large n with a modest gap can " +
        "rank above a small n with a large gap. A Pokémon without Showdown data is ranked by type matchup with its base " +
        "typing; the value when it Terastallizes into its species' most used Tera type (all players, with its n; or the " +
        `only type the game allows, e.g. Ogerpon's masks) is shown beside it, not ranked. ${TYPE_MATCHUP_SCOPE}`}</p>
      <MethodNote label="Calculation.">{`score = (win rate − expected) × n ÷ (n + ${file.weights.shrink_n ?? "?"}) ` +
        `+ ${file.weights.type ?? "?"} × type matchup; weights chosen on held-out weeks (version ${file.weights_version}).`}</MethodNote>
      <MethodNote label="Caution." caution>{`${index.verdict} A Pokémon that faced a duo ` +
        "and won is an association, not proof that it counters it: who brings it and how it is played matter too."}</MethodNote>
    </div>
  );
}

export interface DuosPageProps {
  fetchJson?: FetchJson; base?: string;
  /** The location's query string (`?reg=&band=`): the view shown. */
  search: string;
  /** Called with the query string of a picked view; the host adds a history entry and passes it back as `search`. */
  navigate: (search: string) => void;
}

export function DuosPage({ fetchJson: fetcherArg = realFetch, base = DATA_BASE, search, navigate }: DuosPageProps) {
  const [fetcher] = useState(() => fetcherArg);   // read once, like useManifest: an inline arrow does not refetch
  const manifest = useManifest(fetcher, base);
  const [index, setIndex] = useState<Load<DuoIndex>>({ status: "loading" });
  const [file, setFile] = useState<{ key: string; load: Load<DuoCounterFile> } | null>(null);

  useEffect(() => {
    let live = true;
    loadDuoIndex(fetcher, base)
      .then((data) => { if (live) setIndex({ status: "ready", data }); })
      .catch((e: unknown) => { if (live) setIndex({ status: "error", message: message(e) }); });
    return () => { live = false; };
  }, [fetcher, base]);

  const idx = index.status === "ready" ? index.data : null;
  const fromUrl = idx ? readView(search, idx) : null;
  const view = idx ? fromUrl?.view ?? defaultView(idx) : null;
  const key = view ? viewKey(view) : null;
  const reg = view?.reg, band = view?.band;   // primitives: the effect reruns only when the view changes

  useEffect(() => {
    if (!idx || reg === undefined || band === undefined) return;
    let live = true;   // a late answer for a view no longer shown is dropped
    const k = viewKey({ reg, band });
    loadDuoCounters(idx, reg, band, fetcher, base)
      .then((data) => { if (live) setFile({ key: k, load: { status: "ready", data } }); })
      .catch((e: unknown) => { if (live) setFile({ key: k, load: { status: "error", message: message(e) } }); });
    return () => { live = false; };
  }, [idx, reg, band, fetcher, base]);

  return (
    <main className="mx-auto max-w-content px-4 py-6">
      <h1 className="m-0 text-title-sm font-bold md:text-title">Duo counters</h1>
      <p className="mt-2 text-sub text-muted">Meta duos and the Pokémon that did best against them: the most frequent
        opposing duos of a regulation and rating band, each with its top counters.</p>
      <DuoCounterView
        regLabel={manifest.status === "ready" ? (id) => regulationLabel(manifest.manifest, id)
          : manifest.status === "error" ? (id) => id : null}   // the manifest only names the regulations
        error={index.status === "error" ? index.message : null}
        index={idx} view={view} notice={fromUrl?.notice ?? null} file={file && file.key === key ? file.load : { status: "loading" }}
        onPick={(v) => navigate(writeView(v))} />
    </main>
  );
}

function DuoCounterView({ regLabel, error, index, view, notice, file, onPick }: {
  regLabel: ((id: string) => string) | null; error: string | null; index: DuoIndex | null; view: View | null;
  notice: string | null;
  file: Load<DuoCounterFile>; onPick: (v: View) => void;
}) {
  if (error) return <StatusBlock kind="error">Could not load the duo counters: {error}</StatusBlock>;
  if (!index || !regLabel) return <StatusBlock kind="loading">Loading…</StatusBlock>;
  if (!view) return <StatusBlock kind="empty">No duo counter files are published in this data snapshot.</StatusBlock>;

  const regs = [...new Set(index.files.map((f) => f.regulation))];
  const bands = index.files.filter((f) => f.regulation === view.reg).map((f) => f.rating_band);
  const ready = file.status === "ready" ? file.data : null;
  const rows: [string, ReactNode][] = [
    ["Population", "completed battles; unit = player-battle; a Pokémon faces a duo when it is on the field at ≥ 2 turn " +
      "starts while both duo members are on the field together (counted once per player-battle)"],
    ["Regulation", <SelectField label="Regulation" value={view.reg}
      options={regs.map((r) => ({ value: r, label: regLabel(r) }))}
      onChange={(reg) => onPick({ reg, band: DEFAULT_BAND })} />],
    ["Rating band", <SelectField label="Rating band" value={view.band}
      options={bands.map((b) => ({ value: b, label: bandName(b) }))}
      onChange={(band) => onPick({ reg: view.reg, band })}
      note=" (a high band falls back to 1400+ pooled, then to all players, never summed; each counter names the band it comes from)" />],
  ];
  if (ready) {
    rows.push(["n", `the ${ready.duos.length} most frequent opposing duos with ≥ ${ready.min_n} player-battles; counters with ` +
      `≥ ${ready.min_n} battles against the duo, among the forms used in ≥ ${ready.min_n} teams of the band`]);
  }
  rows.push(["Baseline", "each counter's own log5 expectation from its win rate and the duo's win rate in that band"]);

  return (
    <section aria-label="Duo counters" className="mt-4 rounded-r2 border border-border bg-surface p-4 shadow-panel">
      {notice && <p role="status" data-testid="url-notice"
        className="mb-3 mt-0 rounded-r2 border border-warn bg-warn-soft px-3.5 py-2.5 text-table">{notice}</p>}
      <MetaList rows={rows} />
      {file.status === "loading" && <StatusBlock kind="loading">Loading…</StatusBlock>}
      {file.status === "error" && <StatusBlock kind="error">Could not load the duo counters: {file.message}</StatusBlock>}
      {ready && <><DuoList file={ready} /><MethodNotes file={ready} index={index} /></>}
    </section>
  );
}
