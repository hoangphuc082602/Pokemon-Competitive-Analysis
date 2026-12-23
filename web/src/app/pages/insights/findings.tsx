// The four Insights findings (#138, #128 M5), ported from the v1.0 page (#15): same figures, wording, populations,
// regulation, bands, n, baselines, source marks and Meta Overview links (parity test against v1-insights.json).
// Every number comes from the existing helpers of insights.ts on the exported files; the EDA figures are quoted.
import { Fragment, type ReactNode } from "react";
import { speciesEntry, type PairFile, type TeamUsage, type TeraFile } from "../../../data";
import { aboveBaselineByHalf, bandShift, overviewLink, popularityPoints, teraSummary, type ShiftRow } from "../../../insights";
import { MetaList } from "../../../components/ui/MetaList";
import { Disclosure } from "../../../components/ui/Disclosure";
import { Dumbbell, DumbbellTable, LiftBars, LiftTable, Scatter, ScatterTable, TeraStack, TeraTable } from "./charts";
import { fmt, pct, pp, signed } from "./format";
import { REG } from "./regulation";

export { REG };
const MIN_TEAMS = 2000;                    // same threshold as the EDA report's band shift and popularity sections
export const DONDOZO = 977, TATSUGIRI = 978, PELIPPER = 279, ARCHALUDON = 1018;

/** Figures quoted from documents/EDA_FINDINGS.md (species level); not recomputable from the web export. */
const EDA = {
  popularity: { species: 204, rho: 0.61, min: 0.48, max: 0.65 },                 // section 4, first table
  byBand: { species: 68, below_1200: 0.31, "1200_1399": 0.11, "1400_1499": 0.25, "1500_plus": 0.37 },  // section 4
  tera: { min: 0.196, max: 0.214, regulations: 7, medianTopType: 0.57 },         // section 5 (median: Reg F 2026)
  urshifuShift: 0.099,                                                            // section 3, Reg F 2026
};

const BADGE = "ml-0.5 rounded-r1 border border-border px-[3px] text-[0.7rem] text-muted";
/** Source badge of the lede's legend ("export", "EDA report"); a quoted figure carries the same badge ("EDA"). */
export const SrcBadge = ({ children }: { children: ReactNode }) => <span className={BADGE}>{children}</span>;

type Src = "export" | "eda";
/** A highlighted figure with its source: computed from the export, or quoted from the EDA report (marked "EDA"). */
function Fig({ children, src = "export" }: { children: string; src?: Src }) {
  const strong = (
    <strong className="font-bold text-hl"
      title={src === "export" ? "Computed from the exported data (Meta Overview)" : "Quoted from the generated EDA report"}>
      {children}
    </strong>
  );
  if (src === "export") return strong;
  return <span>{strong}<sup className={`${BADGE} align-super leading-none`}>EDA</sup></span>;
}
const fig = (text: string, src: Src = "export") => <Fig src={src}>{text}</Fig>;

/** A run of text and figures, as the v1.0 page assembled it. */
type Pieces = ReactNode[];
const Seq = ({ items }: { items: Pieces }) => <>{items.map((p, i) => <Fragment key={i}>{p}</Fragment>)}</>;

interface CardProps {
  id: string;
  title: string;
  // every finding states these five (BR: population, regulation, band, n, baseline)
  population: Pieces; regulation: string; band: Pieces; n: Pieces; baseline: Pieces;
  chart: ReactNode;
  /** The chart's values as a table (#181, UX-10), under "Table view". */
  table?: ReactNode;
  how: string;
  fact: Pieces; calc: Pieces; interp: Pieces; caution?: Pieces;
  links: [string, string][];
}

const Part = ({ label, items, caution }: { label: string; items: Pieces; caution?: boolean }) => (
  <p className="my-2 max-w-[75ch]">
    <strong className={caution ? "text-down" : "text-primary"}>{label}</strong> <Seq items={items} />
  </p>
);

function Card(c: CardProps) {
  return (
    <section id={c.id} aria-labelledby={`${c.id}-title`} className="mt-7 border-t border-border pt-2">
      <h2 id={`${c.id}-title`} className="mb-3 mt-6 text-section font-bold">{c.title}</h2>
      <MetaList rows={[["Population", <Seq items={c.population} />], ["Regulation", c.regulation], ["Rating band", <Seq items={c.band} />],
        ["n", <Seq items={c.n} />], ["Baseline", <Seq items={c.baseline} />]]} />
      {c.chart}
      {c.table && <Disclosure summary="Table view">{c.table}</Disclosure>}
      <p className="my-3 max-w-[75ch] text-table text-muted"><strong className="text-text">How to read: </strong>{c.how}</p>
      <Part label="Fact." items={c.fact} />
      <Part label="Calculation." items={c.calc} />
      <Part label="Interpretation." items={c.interp} />
      {c.caution && <Part label="Caution." items={c.caution} caution />}
      <p className="my-2">
        {c.links.map(([t, href], i) => (
          <Fragment key={href + t}>{i ? " · " : ""}<a href={href} className="text-primary">{`${t} →`}</a></Fragment>
        ))}
      </p>
    </section>
  );
}

const ALL_PLAYERS: Pieces = ["All players (rated and unrated; no band is summed)"];
const pbCount = (d: TeamUsage): Pieces => [fig(fmt.format(d.player_battles)), " player-battles"];
const regBaseline = (d: TeamUsage): Pieces => ["win rate of all teams in the regulation and band: ", fig(pct(d.baseline_win_rate))];
const names = (xs: ShiftRow[]) => xs.map((r) => r.label).join(", ");

export function ShiftFinding({ reg, low, high }: { reg: string; low: TeamUsage; high: TeamUsage }) {
  const rows = bandShift(low, high, MIN_TEAMS);
  const drops = rows.slice(0, 4);
  const rises = rows.slice(-4).reverse();      // largest rise first
  const shown = rows.length > 8 ? [...drops, ...[...rises].reverse()] : rows;
  const say = (r: ShiftRow): Pieces => [`${r.label} (`, fig(pct(r.low)), " → ", fig(pct(r.high)), ", ", fig(pp(r.shift)), ")"];
  const list = (xs: ShiftRow[]) => xs.flatMap((r, i) => [i ? (i === xs.length - 1 ? " and " : ", ") : "", ...say(r)]);
  return <Card
    id="band-shift"
    title="1. Players rated 1500+ bring different Pokémon from players below 1200"
    population={["completed battles, unit = player-battle (one team in one battle)"]}
    regulation={reg}
    band={["below 1200 (", ...pbCount(low), ") against 1500+ (", ...pbCount(high), "), each measured against its own teams"]}
    n={[fig(String(rows.length)), ` forms with at least ${fmt.format(MIN_TEAMS)} teams in both bands`]}
    baseline={["usage is a share of each band's own teams; band baseline win rates ", fig(pct(low.baseline_win_rate)),
      " below 1200 and ", fig(pct(high.baseline_win_rate)), " at 1500+ (not used in this comparison)"]}
    chart={<Dumbbell rows={shown} lowName="below 1200" highName="1500+" />}
    table={<DumbbellTable rows={shown} lowName="below 1200" highName="1500+" />}
    how={"one row per form; the hollow dot is its share of teams below 1200, the filled dot its share at 1500+. " +
      "The four largest falls and the four largest rises are shown; the value on the right is the difference. " +
      "The two values of a row are in the two Overview links below (one per band)."}
    fact={["the forms that gain most at 1500+ are ", ...list(rises.slice(0, 3)),
      ". The forms that lose most are ", ...list(drops.slice(0, 3)), "."]}
    calc={["usage = teams with the form ÷ player-battles of the band; the difference is in percentage points. Only " +
      "species with exactly one form, listed at team preview, are compared: forms are never summed, so masked or " +
      "multi-form species (Urshifu, Ogerpon, Tatsugiri…) are left out. The EDA report counts them at species level " +
      "(e.g. Urshifu ", fig(pp(EDA.urshifuShift), "eda"), ")."]}
    interp={[`at high rating, usage moves away from ${names(drops.slice(0, 2))} and toward ${names(rises.slice(0, 2))}. ` +
      "This describes what the players who upload replays bring at each rating, not why they bring it, and not that " +
      "a pick makes a player stronger."]}
    links={[["Open “below 1200” in Meta Overview", overviewLink(REG, "below_1200")],
      ["Open “1500+” in Meta Overview", overviewLink(REG, "1500_plus")]]}
  />;
}

export function PartnerFinding({ reg, all, partners }: { reg: string; all: TeamUsage; partners: PairFile }) {
  const dondozo = speciesEntry(partners, DONDOZO)?.partners ?? [];
  const top = [...dondozo].sort((a, b) => b.n - a.n).slice(0, 8);
  const tats = dondozo.find((p) => p.species_id === TATSUGIRI);
  const rain = speciesEntry(partners, PELIPPER)?.partners?.find((p) => p.species_id === ARCHALUDON);
  const own = all.rows.filter((r) => r.species_id === DONDOZO);
  const teams = own.length === 1 && own[0].form_basis === "listed" ? own[0].n : null;   // one listed form: no summing
  return <Card
    id="lift"
    title="2. Lift finds team archetypes; it does not say which pairs win"
    population={["completed battles, unit = player-battle; species level (partners are counted per species)"]}
    regulation={reg}
    band={ALL_PLAYERS}
    n={[...(teams === null ? [] : [fig(fmt.format(teams)), " Dondozo teams; "]), "pairs shown with n ≥ ",
      fig(String(partners.min_n)), " teams together"]}
    baseline={regBaseline(all)}
    chart={top.length ? <LiftBars list={top} /> : <p className="text-muted">Dondozo's partners are not in this export.</p>}
    table={top.length ? <LiftTable list={top} /> : undefined}
    how={"Dondozo's eight most frequent partners. The bar is the lift (how many times more often the two are on " +
      "the same team than if teams were random); the right column is the win rate of teams with both, minus the baseline " +
      "(coloured only when the 95% interval excludes it)."}
    fact={tats ? ["Dondozo and Tatsugiri are on ", fig(fmt.format(tats.n)), " teams together, a lift of ",
      fig(tats.lift.toFixed(1)), "; those teams win ", fig(pct(tats.win_rate)), " (", fig(pp(tats.win_rate_delta)),
      " vs the baseline).", ...(rain ? [" Pelipper and Archaludon also have a high lift (", fig(rain.lift.toFixed(1)),
      ", ", fig(fmt.format(rain.n)), " teams), yet their teams win ", fig(pp(rain.win_rate_delta)), " vs the baseline."] : [])]
      : ["Dondozo and Tatsugiri are not in this export."]}
    calc={["lift = P(both on a team) ÷ (P(A) × P(B)); win rate vs baseline = win rate of teams with both − the " +
      "baseline. The two numbers are computed separately and say different things."]}
    interp={["high lift picks out known archetypes (the Dondozo + Tatsugiri Commander pair, a rain setter and its " +
      "partner): it is co-occurrence, not synergy. A pair's win rate also mixes in the other four Pokémon and who " +
      "plays the team, so even a pair above the baseline is not shown to work better together."]}
    links={[["Dondozo's partners in Meta Overview", overviewLink(REG, "all", DONDOZO)],
      ["Pelipper's partners", overviewLink(REG, "all", PELIPPER)]]}
  />;
}

export function TeraFinding({ reg, tera }: { reg: string; tera: TeraFile }) {
  const s = teraSummary(tera, 5);
  const byTop = [...s.top].sort((a, b) => b.types[0].type_share - a.types[0].type_share);
  const most = byTop[0], least = byTop[byTop.length - 1];
  return <Card
    id="tera"
    title="3. About one sent-out Pokémon in five Terastallizes; the type is only partly predictable"
    population={["completed battles; unit = a species sent out in a player-battle"]}
    regulation={reg}
    band={ALL_PLAYERS}
    n={[fig(fmt.format(s.appearances)), " sent-out appearances of ", fig(String(s.species)),
      ` species (each with n ≥ ${tera.min_n}); `, fig(fmt.format(s.events)), " Tera events"]}
    baseline={["no win-rate comparison here. Reference: Tera per sent-out appearance in the ",
      `${EDA.tera.regulations} regulations with Tera is `, fig(`${pct(EDA.tera.min)}–${pct(EDA.tera.max)}`, "eda")]}
    chart={<TeraStack rows={s.top} />}
    table={<TeraTable rows={s.top} />}
    how={"the five species with the most Tera events; each bar splits that species' Tera events by type (three most " +
      "used types, then the rest). Each species' split is in its Overview detail (links below)."}
    fact={[fig(pct(s.rate)), " of sent-out appearances Terastallize. ",
      ...(most && least ? [`Among these five, ${most.species} uses ${most.types[0].tera_type} in `,
        fig(pct(most.types[0].type_share)), ` of its Tera events, while ${least.species}'s most used type `,
        `(${least.types[0].tera_type}) takes only `, fig(pct(least.types[0].type_share)), "."] : [])]}
    calc={["rate = Σ Tera events ÷ Σ sent-out appearances over the exported species (pooled, not a mean of rates); " +
      "type share = Tera events of that type ÷ the species' Tera events."]}
    interp={["the species narrows down the Tera type but often does not settle it: over the species with at least " +
      "5,000 Tera events, the most used type takes a median of ", fig(pct(EDA.tera.medianTopType), "eda"),
      " of a species' Tera events in this regulation."]}
    caution={["win rates with and without Tera are not compared here: a Pokémon must still be on the field to " +
      "Terastallize, so the games without Tera include early faints (survivorship), and players choose when to Tera."]}
    links={s.top.map((r): [string, string] => [`${r.species}'s Tera`, overviewLink(REG, "all", r.species_id)])}
  />;
}

export function PopularityFinding({ reg, all }: { reg: string; all: TeamUsage }) {
  const pts = popularityPoints(all, MIN_TEAMS);
  const half = aboveBaselineByHalf(pts);
  const b = EDA.byBand;
  return <Card
    id="popularity"
    title="4. Popular Pokémon win more often in every rating band; rating does not explain it"
    population={["completed battles, unit = player-battle"]}
    regulation={reg}
    band={[...ALL_PLAYERS, " for the chart; each rating band separately (its own baseline) for the band correlations"]}
    n={["chart: ", fig(String(pts.length)), ` forms with at least ${fmt.format(MIN_TEAMS)} teams (`, ...pbCount(all),
      "); correlations: ", fig(String(EDA.popularity.species), "eda"), " species (all players) and ",
      fig(String(b.species), "eda"), " species (per band)"]}
    baseline={regBaseline(all)}
    chart={<Scatter points={pts} />}
    table={<ScatterTable points={pts} />}
    how={"one dot per form: how often it is brought (left to right, log scale) against how its teams do compared " +
      "with the baseline (filled dots above it). Hover a dot for its name and n."}
    fact={["in the more used half of these forms ", fig(`${half.upper.above} of ${half.upper.of}`),
      " win above the baseline; in the less used half ", fig(`${half.lower.above} of ${half.lower.of}`),
      ". At species level the rank correlation between usage and win rate vs baseline is ", fig(String(EDA.popularity.rho), "eda"),
      " (", fig(`${EDA.popularity.min}–${EDA.popularity.max}`, "eda"),
      " in the seven Scarlet/Violet regulations). Inside each rating band, against that band's baseline, it is ",
      fig(signed(b.below_1200), "eda"), " below 1200, ", fig(signed(b["1200_1399"]), "eda"),
      " at 1200–1399, ", fig(signed(b["1400_1499"]), "eda"), " at 1400–1499 and ", fig(signed(b["1500_plus"]), "eda"), " at 1500+."]}
    calc={["Spearman rank correlation (EDA report, species level: species with ≥ 2,000 teams; the band view uses the " +
      "species with ≥ 500 teams at 1500+ so every band counts the same species). The half split is over the forms in " +
      "the chart, by usage share. The correlations are not shown in the Overview; its tables hold the usage and " +
      "win rate of each form in each band."]}
    interp={["popularity and win rate move together at every rating, so the link is not just strong players " +
      "picking popular Pokémon. Most of it comes from rarely used Pokémon winning less; whether they are weaker or less " +
      "well played, the data cannot separate. This is correlation, not cause: bringing a popular Pokémon is not shown " +
      "to raise anyone's win rate."]}
    links={[["Open the table in Meta Overview", overviewLink(REG, "all")],
      ["1500+ only", overviewLink(REG, "1500_plus")]]}
  />;
}
