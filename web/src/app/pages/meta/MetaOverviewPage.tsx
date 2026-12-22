// Meta Overview page (#150, #128 M5): the v1.0 page in React: header and method notes (#153), usage section (#151), species detail (#152). Same exported
// files, loaders and helpers (data.ts, unchanged), same figures, texts and URL contract (reg, band, q, p, sp, #detail).
// Mounted on index.html by main.tsx.
import { useEffect, useMemo, useRef, useState, type ReactNode, type Ref } from "react";
import { flushSync } from "react-dom";
import { DataError, STAT_KEYS, baseStatTotal, filterRows, formMaster, formNote, loadPairFile,
  loadSpeciesForms, loadTeamUsage, loadTeraFile, loadTrendFile, paginate, readFilters, regulationLabel, typeLabel, unratedNote, writeFilters, type FetchJson, type Filters, type FormBasis,
  type FormMaster, type Manifest, type TeamUsage, type UsageRow } from "../../../data";
import { DATA_BASE, fetchJson as realFetch, useManifest } from "../../../services/manifest";
import { Pager } from "../../../components/ui/Pager";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import { SelectField } from "../../../components/ui/SelectField";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import { TypeBadge } from "../../../components/ui/TypeBadge";
import { fmt, pct } from "../insights/format";
import { isBlockHash, SpeciesDetail, type DetailFiles, type Load } from "./SpeciesDetail";
import { MethodNote } from "./MethodNote";
import { PageHeader } from "./PageHeader";
import { bandName, CiCell, ciMark, EmptyRow, follow, GapCell, HeadRow, NUM, type Column } from "./table";

const PAGE_SIZE = 15;
const message = (e: unknown) => e instanceof Error ? e.message : String(e);

const COLUMNS: Column[] = [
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

// "observed" rows already say "(seen in battle)" in their label; the note stays in the tooltip.
const FORM_TAG: Record<FormBasis, string> = { listed: "", observed: "", unobserved: "never sent out",
  species_only: "species level" };
const STAT_LABEL: Record<(typeof STAT_KEYS)[number], string> = { hp: "HP", atk: "Atk", def: "Def", spatk: "SpA",
  spdef: "SpD", spe: "Spe" };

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

function UsageTable({ data, rows, forms, filters, onRow }: {
  data: TeamUsage; rows: UsageRow[]; forms: Map<number, FormMaster>; filters: Filters; onRow: (row: UsageRow) => void;
}) {
  return (
    <ScrollTable label="Team usage table" stickyHeader>
      <HeadRow columns={COLUMNS} />
      <tbody className="whitespace-nowrap">
        {rows.map((r) => {
          const note = formNote(r), tag = FORM_TAG[r.form_basis];
          const rank = data.rows.indexOf(r) + 1;   // in the whole band, not in the search result
          return (
            <tr key={rank} data-rank={rank}>
              <td className={`${NUM} text-muted`}>{rank}</td>
              <td title={note || undefined}>
                <a className="text-primary" href={`${writeFilters({ ...filters, species: r.species_id })}#detail`}
                  onClick={follow(() => onRow(r))}>{r.label}</a>
                {tag && <>{" "}<span title={note} className="rounded-r1 border border-border px-1 text-badge text-muted">{tag}</span></>}
              </td>
              <FormCells row={r} forms={forms} />
              <td className={NUM}>{fmt.format(r.n)}</td>
              <td className={NUM}>{pct(r.usage_share)}</td>
              <td className={NUM}>{pct(r.win_rate)}</td>
              <CiCell of={r} />
              <GapCell gap={r.win_rate_delta} mark={ciMark(r, data.baseline_win_rate)} />
              <td className={NUM}>{pct(r.lead_rate)}</td>
            </tr>
          );
        })}
        {!rows.length && <EmptyRow columns={COLUMNS}>
          {filters.query ? `No Pokémon matches “${filters.query}”.` : "No form reaches the minimum sample size."}</EmptyRow>}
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
  /** The location's fragment, kept on every URL write: "#detail" or a block of it ("#d-tera") scrolls there once the data
   *  is in. Pass it again when the visitor changes it; the page then keeps the new one. */
  hash?: string;
  /** Replaces the address bar's query string and fragment (history.replaceState: no new history entry, as v1.0). */
  replaceUrl: (url: string) => void;
}

export function MetaOverviewPage({ fetchJson = realFetch, base = DATA_BASE, search, hash = "", replaceUrl }: MetaOverviewPageProps) {
  // read once, like useManifest: an inline arrow does not refetch, and the page's own URL writes are not read back
  const [host] = useState(() => ({ fetcher: fetchJson, search, replaceUrl }));
  const manifest = useManifest(host.fetcher, base);
  return (
    <main className="mx-auto max-w-content px-4 pb-6 pt-8">
      <PageHeader manifest={manifest} />
      {manifest.status === "ready"
        ? <MetaView manifest={manifest.manifest} fetcher={host.fetcher} base={base} search={host.search} hash={hash}
            replaceUrl={host.replaceUrl} />
        : (
          <UsageFrame>
            {manifest.status === "loading" ? <StatusBlock kind="loading">Loading…</StatusBlock>
              : <StatusBlock kind="error">{manifest.code === "schema-version" ? `Data error: ${manifest.message}`
                : "No data has been exported yet. Run: python -m python.analytics.export_web"}</StatusBlock>}
          </UsageFrame>
        )}
    </main>
  );
}

function UsageFrame({ sectionRef, children }: { sectionRef?: Ref<HTMLElement>; children: ReactNode }) {
  return (
    <section ref={sectionRef} aria-labelledby="usage-title">
      <h2 id="usage-title" className="mb-3 mt-0 text-section font-bold">Team usage</h2>
      {children}
      <MethodNote id="usage" />
    </section>
  );
}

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

type BandLoader<T> = (m: Manifest, regulation: string, band: string, fetchJson: FetchJson, base: string) => Promise<T>;

/** null when the file is not exported for this band; any other failure stays an error. */
const orNull = <T,>(load: BandLoader<T>): BandLoader<T | null> => (...args) => load(...args).catch((e: unknown) => {
  if (e instanceof DataError && e.code === "not-found") return null;
  throw e;
});
// module constants: the loader is a dependency of useBandFile's effect
const loadPartners = orNull((m, reg, band, fetcher, base) => loadPairFile(m, "partners", reg, band, fetcher, base));
const loadMatchups = orNull((m, reg, band, fetcher, base) => loadPairFile(m, "matchups", reg, band, fetcher, base));
const loadTrend = orNull(loadTrendFile);
const loadTera = orNull(loadTeraFile);

/** A file of exactly this regulation × band; a late answer for a view no longer shown is dropped. */
function useBandFile<T>(load: BandLoader<T>, manifest: Manifest, regulation: string, band: string, fetcher: FetchJson, base: string): Load<T> {
  const key = `${regulation}\u0000${band}`;
  const [file, setFile] = useState<{ key: string; load: Load<T> } | null>(null);
  useEffect(() => {
    let live = true;
    load(manifest, regulation, band, fetcher, base)
      .then((data) => { if (live) setFile({ key, load: { status: "ready", data } }); })
      .catch((e: unknown) => { if (live) setFile({ key, load: { status: "error", message: message(e) } }); });
    return () => { live = false; };
  }, [load, manifest, key, regulation, band, fetcher, base]);
  return file?.key === key ? file.load : { status: "loading" };
}

/** The fragment the URL keeps: the host's, until the page or the visitor moves to another one. */
function useFragment(hash: string): [string, (hash: string) => void] {
  const [state, setState] = useState({ host: hash, value: hash });
  if (state.host !== hash) setState({ host: hash, value: hash });
  return [state.host === hash ? state.value : hash, (value) => setState({ host: hash, value })];
}

function MetaView({ manifest, fetcher, base, search, hash, replaceUrl }: {
  manifest: Manifest; fetcher: FetchJson; base: string; search: string; hash: string; replaceUrl: (url: string) => void;
}) {
  const [filters, setFilters] = useState(() => readFilters(search, manifest));
  const [fragment, setFragment] = useFragment(hash);
  const forms = useForms(manifest, fetcher, base);
  const args = [manifest, filters.regulation, filters.band, fetcher, base] as const;
  const usage = useBandFile(loadTeamUsage, ...args);
  const files: DetailFiles = { partners: useBandFile(loadPartners, ...args), matchups: useBandFile(loadMatchups, ...args),
    trend: useBandFile(loadTrend, ...args), tera: useBandFile(loadTera, ...args) };
  const data = usage.status === "ready" && forms ? usage.data : null;

  const found = useMemo(() => data ? filterRows(data.rows, filters.query) : [], [data, filters.query]);
  const range = paginate(found, filters.page, PAGE_SIZE);
  // a page past the end (e.g. from an old link) is clamped once the rows are known
  const shown: Filters = data ? { ...filters, page: range.page } : filters;

  // the address bar follows the view, so a refresh or a copied link shows the same one
  const url = writeFilters(shown) + fragment;
  useEffect(() => { replaceUrl(url); }, [url, replaceUrl]);

  // a link to the detail, or to one of its blocks, lands there once everything above it and in it has its height
  const settled = (data !== null || usage.status === "error") && Object.values(files).every((f: Load<unknown>) => f.status !== "loading");
  const landed = useRef(false);
  useEffect(() => {
    if (landed.current || !settled) return;
    landed.current = true;
    if (filters.species === null || (fragment !== "#detail" && !isBlockHash(fragment))) return;
    (document.getElementById(fragment.slice(1)) ?? document.getElementById("detail"))?.scrollIntoView({ block: "start" });
  }, [settled, filters.species, fragment]);

  const usageRef = useRef<HTMLElement>(null);
  const detailHeading = useRef<HTMLHeadingElement>(null);
  /** The table row the visitor opened: "Back to the table" returns to it, not to another form of the species. */
  const opened = useRef<UsageRow | null>(null);
  /** The same row for the calc / team links (#171): read while rendering, so state, not the ref. */
  const [openedRow, setOpenedRow] = useState<UsageRow | null>(null);

  /** Moves the keyboard focus and the view; from here on a file that arrives late no longer scrolls the page. */
  const goTo = (focus: HTMLElement | null | undefined, view: Element | null | undefined, block: "start" | "center" = "start") => {
    landed.current = true;
    focus?.focus({ preventScroll: true });
    const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    view?.scrollIntoView({ behavior: still ? "auto" : "smooth", block });
  };
  const openSpecies = (species: number, row: UsageRow | null = null) => {
    opened.current = row;
    setOpenedRow(row);
    flushSync(() => {   // the detail has its height before the scroll, so the page is long enough to reach it
      setFilters({ ...shown, species });
      if (isBlockHash(fragment)) setFragment("#detail");
    });
    goTo(detailHeading.current, document.getElementById("detail"));
  };
  const switchSpecies = (species: number | null) => {   // in place: no scroll, and no table row was opened
    landed.current = true;
    opened.current = null;
    setOpenedRow(null);
    setFilters({ ...shown, species });
  };
  const openBlock = (block: string) => {
    setFragment(block);
    const section = document.getElementById(block.slice(1));
    goTo(section?.querySelector("h3"), section);
  };
  const backToTable = () => {
    const from = opened.current;
    const row = from && from.species_id === filters.species && found.includes(from) ? from
      : found.find((r) => r.species_id === filters.species);
    flushSync(() => {
      setFragment("");   // a refresh stays at the table
      if (row) setFilters({ ...shown, page: Math.floor(found.indexOf(row) / PAGE_SIZE) + 1 });
    });
    // without a row (hidden by the search, or not in this band) the visitor lands on the table itself
    const target = (row && data && usageRef.current?.querySelector<HTMLElement>(`[data-rank="${data.rows.indexOf(row) + 1}"] a`))
      ?? usageRef.current?.querySelector<HTMLElement>("[role=region]") ?? usageRef.current;
    goTo(target, target, row ? "center" : "start");
  };

  const label = (id: string) => regulationLabel(manifest, id);
  // the opened row's form, else the species' only row in this band (a single known form is no guess)
  const speciesRows = data?.rows.filter((r) => r.species_id === filters.species) ?? [];
  const formRow = openedRow && openedRow.species_id === filters.species ? openedRow : speciesRows.length === 1 ? speciesRows[0] : null;
  const bands = manifest.regulations.find((r) => r.id === filters.regulation)?.bands ?? [];
  return (
    <>
      <UsageFrame sectionRef={usageRef}>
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
              onRow={(row) => openSpecies(row.species_id, row)} />
            <Pager label="Team usage pages" unit="forms" total={found.length} range={range}
              onPage={(page) => setFilters({ ...filters, page })} />
          </>
        )}
      </UsageFrame>
      <SpeciesDetail files={files} species={filters.species}
        usageName={data?.rows.find((r) => r.species_id === filters.species)?.species}
        regulation={label(filters.regulation)} band={filters.band} minN={manifest.min_n} headingRef={detailHeading}
        link={{ href: (species) => `${writeFilters({ ...shown, species })}#detail`, onSelect: (species) => openSpecies(species) }}
        onSwitch={switchSpecies} onBlock={openBlock} onBack={backToTable}
        form={formRow && { poke_id: formRow.poke_id, label: formRow.label }} />
    </>
  );
}
