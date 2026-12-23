// Observed block of the Pokémon explorer (#176): what was seen for the form in one regulation and rating band, read
// from the team usage export the Meta Overview table reads (same rows, same rounding). Teammates, matchups, Tera and the
// monthly trend stay in the Meta Overview's species detail, linked. Bands are never summed; win rates are compared with
// the band baseline; rows under min_n are not exported, and the block says so.
import { useEffect, useState } from "react";
import { BAND_LABEL, loadTeamUsage, formNote, type Manifest, type TeamUsage, type UsageRow } from "../../../data";
import type { FetchJson } from "../../../data";
import { MetaList } from "../../../components/ui/MetaList";
import { SelectField } from "../../../components/ui/SelectField";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import { useManifest } from "../../../services/manifest";
import { metaDetailUrl } from "../../links";
import { fmt, pct, pp } from "../insights/format";
import { ciMark } from "../meta/table";

/** The usage row of this very form, and the other rows of its species (other forms, or the species when the form was
 * not known): those are listed under their own label, never added to the form's figures. */
export function observedRows(rows: UsageRow[], pokeId: number, speciesId: number | null): { own: UsageRow | undefined; others: UsageRow[] } {
  const own = rows.find((r) => r.poke_id === pokeId);
  const others = rows.filter((r) => r !== own && speciesId !== null && r.species_id === speciesId);
  return { own, others };
}

/** The bands of a regulation in the manifest, "all" first; the asked band when listed, else "all" (or the first). */
export function bandOf(m: Manifest, regulation: string, asked: string): { bands: string[]; band: string } {
  const bands = m.regulations.find((r) => r.id === regulation)?.bands ?? [];
  return { bands, band: bands.includes(asked) ? asked : bands.includes("all") ? "all" : bands[0] ?? "" };
}

type Usage = { status: "loading" } | { status: "error"; message: string } | { status: "ready"; data: TeamUsage };
const note = "my-1.5 text-label text-muted";

export interface ObservedProps {
  fetchJson: FetchJson;
  base: string;
  pokeId: number;
  name: string;
  speciesId: number | null;
  regulation: { id: string; label: string };
  band: string;
  onBand: (band: string) => void;
}

export function Observed(props: ObservedProps) {
  const manifest = useManifest(props.fetchJson, props.base);
  return (
    <section aria-labelledby="observed-title" className="my-6">
      <h2 id="observed-title" className="mb-1 mt-0 text-section font-bold">Observed in battles</h2>
      <p className={note}>From public Showdown replays: completed battles of the regulation, one row per player-battle (team).</p>
      {manifest.status === "loading" && <StatusBlock kind="loading">Loading the data manifest…</StatusBlock>}
      {manifest.status === "error" && <StatusBlock kind="error">Could not load the observed data ({manifest.message}).</StatusBlock>}
      {manifest.status === "ready" && <Band manifest={manifest.manifest} {...props} />}
    </section>
  );
}

function Band({ manifest, fetchJson, base, regulation, band: asked, onBand, ...form }: ObservedProps & { manifest: Manifest }) {
  const { bands, band } = bandOf(manifest, regulation.id, asked);
  const key = `${regulation.id}/${band}`;
  const [loaded, setLoaded] = useState<{ key: string; usage: Usage }>({ key: "", usage: { status: "loading" } });
  useEffect(() => {
    if (!bands.length) return;
    let live = true;
    loadTeamUsage(manifest, regulation.id, band, fetchJson, base)
      .then((data) => { if (live) setLoaded({ key, usage: { status: "ready", data } }); })
      .catch((e: unknown) => { if (live) setLoaded({ key, usage: { status: "error", message: e instanceof Error ? e.message : String(e) } }); });
    return () => { live = false; };
  }, [manifest, regulation.id, band, fetchJson, base, bands.length, key]);
  const usage: Usage = loaded.key === key ? loaded.usage : { status: "loading" };   // another band: loading until its file is in
  if (!bands.length) return <StatusBlock kind="empty">{`No battle data for ${regulation.label}.`}</StatusBlock>;
  return (
    <>
      <div className="my-3 max-w-[38ch]">
        <SelectField showLabel label="Rating band" value={band} options={bands.map((b) => ({ value: b, label: BAND_LABEL[b] ?? b }))} onChange={onBand} />
      </div>
      {usage.status === "loading" && <StatusBlock kind="loading">Loading the team usage…</StatusBlock>}
      {usage.status === "error" && <StatusBlock kind="error">Could not load the team usage ({usage.message}).</StatusBlock>}
      {usage.status === "ready" && <Figures data={usage.data} regulation={regulation} band={band} {...form} />}
    </>
  );
}

function Figures({ data, regulation, band, pokeId, name, speciesId }: {
  data: TeamUsage; regulation: { id: string; label: string }; band: string; pokeId: number; name: string; speciesId: number | null;
}) {
  const { own, others } = observedRows(data.rows, pokeId, speciesId);
  const bandLabel = BAND_LABEL[band] ?? band;
  return (
    <>
      <MetaList rows={[
        ["Population", `Completed ${regulation.label} battles, rating band “${bandLabel}”: ${fmt.format(data.player_battles)} player-battles`],
        ["Band baseline", `${pct(data.baseline_win_rate)} win rate (every team of the band); a win rate is compared with it, never with another band`],
      ]} />
      {own ? <OwnRow row={own} baseline={data.baseline_win_rate} /> : <StatusBlock kind="empty">
        {`${name} has no row in ${regulation.label}, “${bandLabel}”: forms brought by fewer than ${data.min_n} teams (n < ${data.min_n}) are hidden, ` +
          "and a form never seen has no row."}</StatusBlock>}
      {others.length > 0 && <>
        <h3 className="mb-1 mt-4 text-sub font-semibold">Other rows of the same species</h3>
        <p className={note}>Other forms, or the species when its form was not known: their own figures, not added to this form's.</p>
        <ul className="my-1.5 pl-5 text-table">
          {others.map((r) => <li key={r.label}>{`${r.label}: n = ${fmt.format(r.n)}, usage ${pct(r.usage_share)}, win rate ${pct(r.win_rate)}`}
            {formNote(r) && <span className="text-muted">{` — ${formNote(r)}`}</span>}</li>)}
        </ul>
      </>}
      {(own || others.length > 0) && speciesId !== null && <p className="my-2 text-table">
        <a className="text-primary" href={metaDetailUrl(regulation.id, band, speciesId)}>
          Teammates, matchups, Tera and monthly trend of the species in the Meta Overview ↗</a></p>}
    </>
  );
}

function OwnRow({ row, baseline }: { row: UsageRow; baseline: number }) {
  const mark = ciMark(row, baseline);
  const versus = mark === "up" ? "above the baseline (95% interval above it)" : mark === "down" ? "below the baseline (95% interval below it)"
    : "not distinguishable from the baseline (95% interval includes it)";
  return (
    <>
      <MetaList rows={[
        ["n", `${fmt.format(row.n)} player-battles (teams) brought ${row.label}`],
        ["Usage", `${pct(row.usage_share)} of the band's player-battles`],
        ["Win rate", `${pct(row.win_rate)} (95% CI ${pct(row.win_ci_low)}–${pct(row.win_ci_high)}); ${pp(row.win_rate_delta)} vs the band baseline, ${versus}`],
        ["Lead", `${pct(row.lead_rate)} of its teams led with it`],
      ]} />
      {formNote(row) && <p className={note}>{formNote(row)}</p>}
      <p className={note}>Observed association, not causation: a win rate reflects the players and teams that brought it.</p>
    </>
  );
}
