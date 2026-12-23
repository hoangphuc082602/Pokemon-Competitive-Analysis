// Species detail of the Meta Overview (#152, UX-03), below the usage table: partners, team-level matchups, monthly usage
// and Tera of one species, with the values, rules and texts of the v1.0 page; tips and caveats in MethodTip.tsx (#153, #212).
import type { ReactNode, Ref } from "react";
import { chartPoints, speciesEntry, teraEntry, type Opponent, type PairFile, type Partner, type TeraFile,
  type TrendFile } from "../../../data";
import { Disclosure } from "../../../components/ui/Disclosure";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import { SelectField } from "../../../components/ui/SelectField";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import { fmt, pct, pp } from "../insights/format";
import { Caveat, MethodTip, type NoteId } from "./MethodTip";
import { bandName, CiCell, ciMark, EmptyRow, follow, GapCell, HeadRow, MarkCell, NUM, type Column, type Mark } from "./table";
import { TrendChart } from "./TrendChart";
import { calcFormUrl, teamAddUrl } from "../../links";

export type Load<T> = { status: "loading" } | { status: "ready"; data: T } | { status: "error"; message: string };

/** The four files of a regulation × band; null data = not exported for this band. */
export interface DetailFiles {
  partners: Load<PairFile | null>; matchups: Load<PairFile | null>; trend: Load<TrendFile | null>; tera: Load<TeraFile | null>;
}

/** The blocks in page order; each id is a link target (Gate 02, Q6). */
const BLOCKS = [["d-partners", "Partners"], ["d-matchups", "Matchups"], ["d-trend", "Monthly usage"], ["d-tera", "Tera"]] as const;
export const isBlockHash = (hash: string) => BLOCKS.some(([id]) => hash === `#${id}`);

const LINK = "text-primary";
const CONTEXT = "my-2 max-w-[75ch] text-table text-muted";

export interface SpeciesLink { href: (id: number) => string; onSelect: (id: number) => void }

function SpeciesName({ id, name, link }: { id: number; name: string; link: SpeciesLink }) {
  return <a className={LINK} href={link.href(id)} onClick={follow(() => link.onSelect(id))}>{name}</a>;
}

const PARTNER_COLUMNS: Column[] = [
  ["Partner", undefined, false],
  ["n teams", "Teams that brought both species", true],
  ["Share", "Share of the selected species' teams that also brought this partner", true],
  ["Lift", "Seen together this many times more often than if teams were picked at random (1 = chance)", true],
  ["Win rate", undefined, true],
  ["95% CI", "95% Wilson interval", true],
  ["vs band", "Win rate of teams with both minus the band baseline, in percentage points", true],
];

function Partners({ file, species, link }: { file: PairFile | null; species: number; link: SpeciesLink }) {
  const list: Partner[] = (file && speciesEntry(file, species)?.partners) ?? [];
  return (
    <ScrollTable label="Partners table">
      <HeadRow columns={PARTNER_COLUMNS} />
      <tbody className="whitespace-nowrap">
        {list.map((p) => (
          <tr key={p.species_id}>
            <td><SpeciesName id={p.species_id} name={p.species} link={link} /></td>
            <td className={NUM}>{fmt.format(p.n)}</td>
            <td className={NUM}>{pct(p.share)}</td>
            <td className={NUM}>{p.lift.toFixed(2)}</td>
            <td className={NUM}>{pct(p.win_rate)}</td>
            <CiCell of={p} />
            <GapCell gap={p.win_rate_delta} mark={ciMark(p, p.win_rate - p.win_rate_delta)} />
          </tr>
        ))}
        {!list.length && <EmptyRow columns={PARTNER_COLUMNS}>{file
          ? `No partner pair reaches n ≥ ${file.min_n} teams in this band.` : "Partners not exported for this band."}</EmptyRow>}
      </tbody>
    </ScrollTable>
  );
}

const MATCHUP_COLUMNS: Column[] = [
  ["Opposing team has", undefined, false],
  ["n battles", "Battles between a team with the selected species and a team with this one", true],
  ["Win rate", undefined, true],
  ["95% CI", "95% Wilson interval", true],
  ["Expected", "log5 of the selected species' teams' win rate in this band and the opponent's teams' win rate over the whole regulation", true],
  ["vs expected", "Win rate minus the log5 expectation, in percentage points", true],
  ["z", "(win rate − expected) ÷ nominal standard error; |z| < 4 is treated as noise", true],
];
/** Matchup z is nominal (Bo3 games and one player's battles are not independent): |z| < 4 is noise (BR-12). */
const Z_NOISE = 4;
const zMark = (o: Opponent): Mark => o.z_vs_expected >= Z_NOISE ? "up" : o.z_vs_expected <= -Z_NOISE ? "down" : undefined;

function Matchups({ file, species, link }: { file: PairFile | null; species: number; link: SpeciesLink }) {
  const list = [...(file && speciesEntry(file, species)?.opponents) ?? []].sort((a, b) => b.win_rate - a.win_rate);
  return (
    <ScrollTable label="Matchups table">
      <HeadRow columns={MATCHUP_COLUMNS} />
      <tbody className="whitespace-nowrap">
        {list.map((o) => (
          <tr key={o.species_id}>
            <td><SpeciesName id={o.species_id} name={o.species} link={link} /></td>
            <td className={NUM}>{fmt.format(o.n)}</td>
            <td className={NUM}>{pct(o.win_rate)}</td>
            <CiCell of={o} />
            <td className={NUM}>{pct(o.expected_win_rate)}</td>
            <GapCell gap={o.win_rate_vs_expected} mark={zMark(o)} />
            <MarkCell mark={zMark(o)} muted>{o.z_vs_expected.toFixed(1)}</MarkCell>
          </tr>
        ))}
        {!list.length && <EmptyRow columns={MATCHUP_COLUMNS}>{file
          ? `No matchup reaches n ≥ ${file.min_n} battles in this band.` : "Matchups not exported for this band."}</EmptyRow>}
      </tbody>
    </ScrollTable>
  );
}

const TREND_COLUMNS: Column[] = [
  ["Month", undefined, false],
  ["n teams", "Teams that brought the species that month", true],
  ["Usage", "Share of that month's player-battles in this regulation and band", true],
  ["Win rate", undefined, true],
  ["95% CI", "95% Wilson interval", true],
  ["vs band", "Win rate minus the band baseline of that month, in percentage points", true],
];

function Trend({ file, species, regulation }: { file: TrendFile | null; species: number; regulation: string }) {
  if (!file) return <p data-testid="trend-context" className={CONTEXT}>Monthly usage not exported for this band.</p>;
  const c = chartPoints(file, species);
  const band = bandName(file.rating_band);
  const tail = new Set(c.tailMonths);
  const thin = c.thinMonths.filter((m) => c.points.some((p) => p.month === m));
  const rows = [...file.rows.find((r) => r.species_id === species)?.points ?? []].sort((a, b) => a.month.localeCompare(b.month));
  const notes = [
    c.tailMonths.length ? `Not charted: ${c.tailMonths.join(", ")} — tail month(s) with fewer than 5% of the busiest ` +
      `month's battles (the format is ending; a different, tiny population)` +
      (c.hiddenTailPoints ? `; ${c.hiddenTailPoints} value(s) of this species there are in the table view.` : ".") : "",
    thin.length ? `Hollow points (${thin.join(", ")}): few battles in this band that month (< 5% of its busiest ` +
      `month); hover for the counts.` : "",
  ].filter(Boolean).join(" ");
  return (
    <>
      <p data-testid="trend-context" className={CONTEXT}>{c.points.length
        ? `Share of teams per upload month, completed ${regulation} battles, rating band “${band}”; ${c.points.length} of ${c.months.length} months with n ≥ ${file.min_n} teams.`
        : `No month reaches n ≥ ${file.min_n} teams for this species in this band.`}</p>
      {c.points.length > 0 && <TrendChart key={species} series={c} band={band} />}
      {notes && <p data-testid="trend-note" className="my-2 max-w-[75ch] text-label text-muted">{notes}</p>}
      <Disclosure summary="Table view">
        <div className="text-text">
          <ScrollTable label="Monthly usage table">
            <HeadRow columns={TREND_COLUMNS} />
            <tbody className="whitespace-nowrap">
              {rows.map((p) => (
                <tr key={p.month}>
                  <td className={tail.has(p.month) ? "text-muted" : undefined}>{tail.has(p.month) ? `${p.month} (tail)` : p.month}</td>
                  <td className={NUM}>{fmt.format(p.n)}</td>
                  <td className={NUM}>{pct(p.usage_share)}</td>
                  <td className={NUM}>{pct(p.win_rate)}</td>
                  <CiCell of={p} />
                  <GapCell gap={p.win_rate_delta} mark={ciMark(p, p.win_rate - p.win_rate_delta)} />
                </tr>
              ))}
              {!rows.length && <EmptyRow columns={TREND_COLUMNS}>{`No month with n ≥ ${file.min_n} teams.`}</EmptyRow>}
            </tbody>
          </ScrollTable>
        </div>
      </Disclosure>
    </>
  );
}

const TERA_COLUMNS: Column[] = [
  ["Tera type", undefined, false],
  ["Tera events", "Times this species Terastallized into this type (once per player-battle)", true],
  ["Share", "Share of this species' Tera events", true],
];

/** The Tera sentence: rate with its n and CI, and the win rates with / without, each against the band only. */
function teraText(file: TeraFile, species: number, regulation: string): string {
  const t = teraEntry(file, species);
  if (!t) return `Fewer than ${file.min_n} sent-out appearances in this band: Tera hidden.`;
  const winRate = (v: number | null, d: number | null) =>
    v === null ? `n < ${file.min_n}, hidden` : d === null ? pct(v) : `${pct(v)} (${pp(d)} vs band)`;
  return `${regulation}, rating band “${bandName(file.rating_band)}”: Terastallized in ${pct(t.tera_rate)} of ` +
    `${fmt.format(t.n)} sent-out appearances ` +
    `(95% CI ${pct(t.tera_rate_ci_low)}–${pct(t.tera_rate_ci_high)}; ${fmt.format(t.tera_events)} Tera events). ` +
    `Win rate with Tera ${winRate(t.win_rate_tera, t.win_rate_tera_delta)}, ` +
    `without ${winRate(t.win_rate_no_tera, t.win_rate_no_tera_delta)} — each against the band, not against each other ` +
    `(see note).` + (file.baseline_win_rate === null ? "" : ` Band baseline win rate ${pct(file.baseline_win_rate)}.`);
}

function Tera({ file, species, regulation }: { file: TeraFile | null; species: number; regulation: string }) {
  const entry = file ? teraEntry(file, species) : undefined;
  return (
    <>
      <p data-testid="tera-context" className={CONTEXT}>
        {file ? teraText(file, species, regulation) : "Tera not exported for this band."}</p>
      <ScrollTable label="Tera types table">
        <HeadRow columns={TERA_COLUMNS} />
        <tbody className="whitespace-nowrap">
          {entry?.types.map((x) => (
            <tr key={x.tera_type}>
              <td>{x.tera_type}</td><td className={NUM}>{fmt.format(x.events)}</td><td className={NUM}>{pct(x.type_share)}</td>
            </tr>
          ))}
          {!entry?.types.length && <EmptyRow columns={TERA_COLUMNS}>{file && entry
            ? `Type split hidden: fewer than ${file.min_n} Tera events.` : "No data."}</EmptyRow>}
        </tbody>
      </ScrollTable>
    </>
  );
}

const failure = (message: string) => `Could not load species detail: ${message}`;

/** One block: its own loading and error state, so a broken file hides only its block. */
function Block<T>({ note, title, file, children }: { note: NoteId; title: string; file: Load<T>; children: (data: T) => ReactNode }) {
  const id = `d-${note}`;   // the link target, as in BLOCKS
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="mt-6 scroll-mt-40 md:scroll-mt-28 lg:scroll-mt-20">
      <div className="mb-0.5 flex items-center gap-1">
        <h3 id={`${id}-title`} tabIndex={-1} className="m-0 text-sub font-bold">{title}</h3>
        <MethodTip id={note} title={title} />
      </div>
      {file.status === "loading" ? <StatusBlock kind="loading">Loading…</StatusBlock>
        : file.status === "error" ? <StatusBlock kind="error">{failure(file.message)}</StatusBlock>
        : children(file.data)}
      <Caveat id={note} />
    </section>
  );
}

/** The form of the row the visitor opened (#171): `poke_id` null = form unknown, so no form is guessed for the links. */
export interface DetailForm { poke_id: number | null; label: string }

/** Links to the damage calc and the team builder for one known form (UX-09); a form-unknown row gets none. */
function FormLinks({ form }: { form: DetailForm }) {
  if (form.poke_id === null) return <p className="m-0 w-full text-label text-muted">{`${form.label}: form unknown, so no calc or team link (no form is guessed).`}</p>;
  return (
    <p data-testid="form-links" className="m-0 flex w-full flex-wrap gap-x-4 text-label">
      <a className={`${LINK} flex min-h-10 items-center`} href={calcFormUrl("attacker", form.poke_id)}>{`${form.label} as attacker in the calc ↗`}</a>
      <a className={`${LINK} flex min-h-10 items-center`} href={calcFormUrl("defender", form.poke_id)}>{`${form.label} as defender in the calc ↗`}</a>
      <a className={`${LINK} flex min-h-10 items-center`} href={teamAddUrl(form.poke_id)}>{`Add ${form.label} to your team ↗`}</a>
    </p>
  );
}

export interface SpeciesDetailProps {
  files: DetailFiles;
  species: number | null;
  /** The species' name in the usage table, for one that no detail file lists. */
  usageName: string | undefined;
  regulation: string;
  band: string;
  minN: number;
  link: SpeciesLink;
  headingRef: Ref<HTMLHeadingElement>;
  onSwitch: (id: number | null) => void;
  onBlock: (hash: string) => void;
  onBack: () => void;
  /** The form whose calc / team links are shown; none = no links (#171). */
  form?: DetailForm | null;
}

export function SpeciesDetail({ files, species, usageName, regulation, band, minN, link, headingRef, onSwitch, onBlock, onBack, form }: SpeciesDetailProps) {
  const all = [files.partners, files.matchups, files.trend, files.tera];
  const loading = all.some((f) => f.status === "loading");
  const notExported = all.every((f) => f.status === "ready" && f.data === null);
  const errors = [...new Set(all.flatMap((f) => f.status === "error" ? [f.message] : []))];

  const names = new Map<number, string>();
  for (const f of all) if (f.status === "ready") for (const r of f.data?.rows ?? []) names.set(r.species_id, r.species);
  const listed = [...names].sort((a, b) => a[1].localeCompare(b[1])).map(([id, name]) => ({ value: String(id), label: name }));
  const known = species === null ? undefined : names.get(species) ?? usageName;
  const name = known ?? `Species #${species}`;
  const unlisted = species !== null && !names.has(species)
    ? [{ value: String(species), label: `${known ?? `#${species}`}${loading || errors.length ? "" : " (no data)"}` }] : [];
  const open = species !== null && !notExported;

  return (
    <section id="detail" aria-labelledby="detail-title" className="mt-8 scroll-mt-4">
      <h2 id="detail-title" ref={headingRef} tabIndex={-1} className="mb-3 mt-0 text-section font-bold">
        Species detail: partners, matchups, monthly usage, Tera</h2>
      {/* sticks to the top of the window while the detail is on screen: the app header scrolls away with the page */}
      <div data-testid="detail-bar" className="sticky top-0 z-10 flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-border bg-bg py-2">
        {species !== null && <p className="m-0 w-full text-label text-muted md:w-auto md:text-table"><strong className="text-text md:text-sub">{name}</strong>{` · ${regulation} · ${bandName(band)}`}</p>}
        <SelectField label="Species" value={species === null ? "" : String(species)}
          options={[{ value: "", label: "Choose a species…" }, ...listed, ...unlisted]}
          onChange={(v) => onSwitch(v ? Number(v) : null)} />
        {open && (
          <nav aria-label="Species detail sections" className="order-last flex flex-wrap gap-x-4 text-label md:order-none">
            {BLOCKS.map(([id, label]) => <a key={id} href={`#${id}`} onClick={follow(() => onBlock(`#${id}`))}
              className={`${LINK} flex min-h-10 items-center`}>{label}</a>)}
          </nav>
        )}
        {species !== null && <a href="#usage-title" onClick={follow(onBack)}
          className={`${LINK} ml-auto flex min-h-10 items-center text-label`}>↑ Back to the table</a>}
      </div>
      {species !== null && form && <div className="mt-2"><FormLinks form={form} /></div>}
      <p aria-live="polite" data-testid="detail-context" className={CONTEXT}>
        {notExported ? `No species detail exported for ${regulation} / ${bandName(band)}.`
          : loading && known === undefined ? "Loading…"
          : species === null ? (errors.length ? null : "Choose a species, or click one in the table above.")
          : `${name} — species level (all forms together), completed ${regulation} battles, ` +
            `rating band “${bandName(band)}”. Pairs with n < ${minN} hidden; bands are never combined.`}
      </p>
      {species === null && errors.map((m) => <StatusBlock key={m} kind="error">{failure(m)}</StatusBlock>)}
      {open && (
        <div data-testid="detail-body">
          <Block note="partners" title="Most frequent partners" file={files.partners}>
            {(file) => <Partners file={file} species={species} link={link} />}</Block>
          <Block note="matchups" title="Team-level matchups" file={files.matchups}>
            {(file) => <Matchups file={file} species={species} link={link} />}</Block>
          <Block note="trend" title="Monthly usage" file={files.trend}>
            {(file) => <Trend file={file} species={species} regulation={regulation} />}</Block>
          <Block note="tera" title="Tera" file={files.tera}>
            {(file) => <Tera file={file} species={species} regulation={regulation} />}</Block>
        </div>
      )}
    </section>
  );
}
