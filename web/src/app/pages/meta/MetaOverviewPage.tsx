// Meta Overview page (#150, #128 M5): the usage section of the v1.0 page (src/main.ts) in React (#151). Same exported
// files, loaders and helpers (data.ts, unchanged), same figures, texts and URL contract (reg, band, q, p, sp, #detail).
// Not mounted yet: index.html keeps the v1.0 page until #153; the species detail is #152, header and method notes #153.
import { useEffect, useMemo, useState, type MouseEvent, type ReactNode } from "react";
import { BAND_LABEL, STAT_KEYS, baseStatTotal, filterRows, formMaster, formNote, loadSpeciesForms, loadTeamUsage, paginate,
  readFilters, regulationLabel, typeLabel, unratedNote, writeFilters, type FetchJson, type Filters, type FormBasis,
  type FormMaster, type Manifest, type TeamUsage, type UsageRow } from "../../../data";
import { DATA_BASE, fetchJson as realFetch, useManifest } from "../../../services/manifest";
import { Pager } from "../../../components/ui/Pager";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import { SelectField } from "../../../components/ui/SelectField";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import { TypeBadge } from "../../../components/ui/TypeBadge";
import { fmt, pct, pp } from "../insights/format";

const PAGE_SIZE = 15;
const bandName = (b: string) => BAND_LABEL[b] ?? b;
const message = (e: unknown) => e instanceof Error ? e.message : String(e);

/** v1.0 headers: text, tooltip, right-aligned number. */
const HEADERS: [string, string | undefined, boolean][] = [
  ["#", undefined, true],
  ["Pokémon (form)", undefined, false],
  ["Type", "PokéAPI typing of this form", false],
  ["BST", "Base stat total of this form (hover a value for the six stats)", true],
  ["n", "Player-battles (teams) that brought this form", true],
  ["Usage", "Share of player-battles in this regulation and band", true],
  ["Win rate", undefined, true],
  ["95% CI", "95% Wilson interval", true],
  ["vs band", "Win rate minus the baseline of this rating band, in percentage points", true],
  ["Lead", "Share of its teams where it was one of the two leads", true],
];
const NUM = "text-right tabular-nums";
const NUM_TH = "text-right!";   // over the left alignment ScrollTable gives every header

// "observed" rows already say "(seen in battle)" in their label; the note stays in the tooltip.
const FORM_TAG: Record<FormBasis, string> = { listed: "", observed: "", unobserved: "never sent out",
  species_only: "species level" };
const STAT_LABEL: Record<(typeof STAT_KEYS)[number], string> = { hp: "HP", atk: "Atk", def: "Def", spatk: "SpA",
  spdef: "SpD", spe: "Spe" };

/** Marked only when the 95% interval excludes the band baseline. */
const vsBand = (r: UsageRow, baseline: number) =>
  r.win_ci_low > baseline ? "up" : r.win_ci_high < baseline ? "down" : undefined;
const MARK = { up: "text-up", down: "text-down" };

const Hl = ({ children }: { children: ReactNode }) => <strong className="text-hl">{children}</strong>;

/** Typing and base stat total of the row's own form; unknown ("—") for a row without a form: nothing is guessed (BR-05). */
function FormCells({ row, forms }: { row: UsageRow; forms: Map<number, FormMaster> }) {
  const f = formMaster(forms, row);
  const why = row.poke_id === null ? "Form unknown: no typing or base stats are guessed from the species"
    : "Not in the PokéAPI master data";
  const bst = baseStatTotal(f);
  return (
    <>
      {f && typeLabel(f) ? <td>{[f.type_1, f.type_2].map((t) => t && <TypeBadge key={t} type={t} />)}</td>
        : <td className="text-muted" title={why}>—</td>}
      {f && bst !== null ? <td className={NUM} title={STAT_KEYS.map((k) => `${STAT_LABEL[k]} ${f[k]}`).join(" · ")}>{bst}</td>
        : <td className={`${NUM} text-muted`} title={why}>—</td>}
    </>
  );
}

function UsageTable({ data, rows, forms, filters, onSpecies }: {
  data: TeamUsage; rows: UsageRow[]; forms: Map<number, FormMaster>; filters: Filters; onSpecies: (id: number) => void;
}) {
  const pick = (id: number) => (e: MouseEvent) => { e.preventDefault(); onSpecies(id); };
  return (
    <ScrollTable label="Team usage table" stickyHeader>
      <thead className="whitespace-nowrap">
        <tr>{HEADERS.map(([h, tip, num]) => <th key={h} scope="col" title={tip} className={num ? NUM_TH : undefined}>{h}</th>)}</tr>
      </thead>
      <tbody className="whitespace-nowrap">
        {rows.map((r) => {
          const note = formNote(r), tag = FORM_TAG[r.form_basis], mark = vsBand(r, data.baseline_win_rate);
          const rank = data.rows.indexOf(r) + 1;   // in the whole band, not in the search result
          return (
            <tr key={rank}>
              <td className={`${NUM} text-muted`}>{rank}</td>
              <td title={note || undefined}>
                <a className="text-primary" href={`${writeFilters({ ...filters, species: r.species_id })}#detail`}
                  onClick={pick(r.species_id)}>{r.label}</a>
                {tag && <>{" "}<span title={note} className="rounded-r1 border border-border px-1 text-badge text-muted">{tag}</span></>}
              </td>
              <FormCells row={r} forms={forms} />
              <td className={NUM}>{fmt.format(r.n)}</td>
              <td className={NUM}>{pct(r.usage_share)}</td>
              <td className={NUM}>{pct(r.win_rate)}</td>
              <td className={`${NUM} text-muted`}>{`${pct(r.win_ci_low)}–${pct(r.win_ci_high)}`}</td>
              <td className={`${NUM} ${mark ? MARK[mark] : ""}`} data-vs-band={mark}>{pp(r.win_rate_delta)}</td>
              <td className={NUM}>{pct(r.lead_rate)}</td>
            </tr>
          );
        })}
        {!rows.length && <tr><td colSpan={HEADERS.length} className="text-muted">
          {filters.query ? `No Pokémon matches “${filters.query}”.` : "No form reaches the minimum sample size."}</td></tr>}
      </tbody>
    </ScrollTable>
  );
}

function Population({ data, regulation }: { data: TeamUsage; regulation: string }) {
  return (
    <>
      Population: completed <Hl>{regulation}</Hl> battles, rating band “<Hl>{bandName(data.rating_band)}</Hl>” —{" "}
      <Hl>{fmt.format(data.player_battles)}</Hl> player-battles. Band baseline win rate <Hl>{pct(data.baseline_win_rate)}</Hl>.{" "}
      <Hl>{data.rows.length}</Hl> forms with n ≥ <Hl>{data.min_n}</Hl> shown (smaller samples hidden).
    </>
  );
}

/** BR-11: which player-battles the selected rating band leaves out. */
function UnratedNotice({ manifest, filters }: { manifest: Manifest; filters: Filters }) {
  const unrated = unratedNote(manifest, filters.regulation, filters.band);
  if (!unrated) return null;
  return (
    <p role="status" data-testid="unrated-note" className="my-3 max-w-[75ch] border border-primary bg-surface px-3 py-2 text-label before:text-primary before:content-['ℹ_']">
      <Hl>{pct(unrated.share)}</Hl> of <Hl>{unrated.regulation}</Hl> player-battles have no rating and are not in any rating
      band (they are counted in “All players”).
    </p>
  );
}

export interface MetaOverviewPageProps {
  /** Reads a data file (default: fetch). Pass the header's fetcher so manifest.json is read once. */
  fetchJson?: FetchJson;
  base?: string;
  /** The location's query string when the page opens; afterwards the page owns the filters and writes the URL. */
  search: string;
  /** The location's fragment, kept on every URL write ("#detail": #152). */
  hash?: string;
  /** Replaces the address bar's query string and fragment (history.replaceState: no new history entry, as v1.0). */
  replaceUrl: (url: string) => void;
}

export function MetaOverviewPage({ fetchJson = realFetch, base = DATA_BASE, search, hash = "", replaceUrl }: MetaOverviewPageProps) {
  // read once, like useManifest: an inline arrow does not refetch, and the page's own URL writes are not read back
  const [host] = useState(() => ({ fetcher: fetchJson, search, replaceUrl }));
  const manifest = useManifest(host.fetcher, base);
  return (
    <main className="mx-auto max-w-content px-4 py-6">
      <section aria-labelledby="usage-title">
        <h2 id="usage-title" className="mb-3 mt-0 text-section font-bold">Team usage</h2>
        {manifest.status === "loading" && <StatusBlock kind="loading">Loading…</StatusBlock>}
        {manifest.status === "error" && <StatusBlock kind="error">{manifest.code === "schema-version"
          ? `Data error: ${manifest.message}`
          : "No data has been exported yet. Run: python -m python.analytics.export_web"}</StatusBlock>}
        {manifest.status === "ready" && <UsageSection manifest={manifest.manifest} fetcher={host.fetcher} base={base}
          search={host.search} hash={hash} replaceUrl={host.replaceUrl} />}
      </section>
    </main>
  );
}

type Load<T> = { status: "loading" } | { status: "ready"; data: T } | { status: "error"; message: string };

/** PokéAPI typing / base stats per poke_id; null until settled. When the file fails, the usage table still works and
 *  typing and stats show as unknown (v1.0). */
function useForms(manifest: Manifest, fetcher: FetchJson, base: string): Map<number, FormMaster> | null {
  const [forms, setForms] = useState<Map<number, FormMaster> | null>(null);
  useEffect(() => {
    let live = true;
    loadSpeciesForms(manifest, fetcher, base).catch((e: unknown) => {
      console.warn(`species_forms.json not loaded: ${message(e)}`);
      return new Map<number, FormMaster>();
    }).then((f) => { if (live) setForms(f); });
    return () => { live = false; };
  }, [manifest, fetcher, base]);
  return forms;
}

/** The usage file of exactly this regulation × band; a late answer for a view no longer shown is dropped. */
function useUsage(manifest: Manifest, regulation: string, band: string, fetcher: FetchJson, base: string): Load<TeamUsage> {
  const key = `${regulation}\u0000${band}`;
  const [file, setFile] = useState<{ key: string; load: Load<TeamUsage> } | null>(null);
  useEffect(() => {
    let live = true;
    loadTeamUsage(manifest, regulation, band, fetcher, base)
      .then((data) => { if (live) setFile({ key, load: { status: "ready", data } }); })
      .catch((e: unknown) => { if (live) setFile({ key, load: { status: "error", message: message(e) } }); });
    return () => { live = false; };
  }, [manifest, key, regulation, band, fetcher, base]);
  return file?.key === key ? file.load : { status: "loading" };
}

function UsageSection({ manifest, fetcher, base, search, hash, replaceUrl }: {
  manifest: Manifest; fetcher: FetchJson; base: string; search: string; hash: string; replaceUrl: (url: string) => void;
}) {
  const [filters, setFilters] = useState(() => readFilters(search, manifest));
  const forms = useForms(manifest, fetcher, base);
  const usage = useUsage(manifest, filters.regulation, filters.band, fetcher, base);
  const data = usage.status === "ready" && forms ? usage.data : null;

  const found = useMemo(() => data ? filterRows(data.rows, filters.query) : [], [data, filters.query]);
  const range = paginate(found, filters.page, PAGE_SIZE);
  // a page past the end (e.g. from an old link) is clamped once the rows are known
  const shown: Filters = data ? { ...filters, page: range.page } : filters;

  // the address bar follows the view, so a refresh or a copied link shows the same one
  const url = writeFilters(shown) + hash;
  useEffect(() => { replaceUrl(url); }, [url, replaceUrl]);

  const label = (id: string) => regulationLabel(manifest, id);
  const bands = manifest.regulations.find((r) => r.id === filters.regulation)?.bands ?? [];
  return (
    <>
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <SelectField showLabel label="Regulation" value={filters.regulation}
          options={manifest.regulations.map((r) => ({ value: r.id, label: label(r.id) }))}
          // through the URL reader, so a band the new regulation lacks falls back as it does for a link
          onChange={(regulation) => setFilters(readFilters(writeFilters({ ...filters, regulation, page: 1 }), manifest))} />
        <SelectField showLabel label="Rating band" value={filters.band}
          options={bands.map((b) => ({ value: b, label: bandName(b) }))}
          onChange={(band) => setFilters({ ...filters, band, page: 1 })} />
        <label className="flex flex-col gap-1 text-label text-muted">
          Search
          <input type="search" placeholder="Species or form" autoComplete="off" value={filters.query}
            onChange={(e) => setFilters({ ...filters, query: e.target.value, page: 1 })}
            // 16 px (M2 §3): a smaller input makes iOS zoom in on focus
            className="min-h-10 max-w-full rounded-r2 border border-control-border bg-surface px-2.5 py-1.5 font-sans text-[16px] text-text" />
        </label>
      </div>
      <p aria-live="polite" data-testid="usage-context" className="my-3 text-table text-muted">
        {data ? <Population data={data} regulation={label(data.regulation)} /> : usage.status === "error" ? null : "Loading…"}
      </p>
      <UnratedNotice manifest={manifest} filters={filters} />
      {usage.status === "error" && <StatusBlock kind="error">Could not load data: {usage.message}</StatusBlock>}
      {data && forms && (
        <>
          <UsageTable data={data} rows={range.rows} forms={forms} filters={shown}
            onSpecies={(species) => setFilters({ ...shown, species })} />
          <Pager label="Team usage pages" unit="forms" total={found.length} range={range}
            onPage={(page) => setFilters({ ...filters, page })} />
        </>
      )}
    </>
  );
}
