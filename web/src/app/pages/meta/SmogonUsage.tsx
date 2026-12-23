// Smogon usage section of the Meta Overview (#204, ADR-026): Pokémon, items and moves on the Showdown ladder as Smogon
// counts them. A separate population from Team usage, so it has its own regulation, month and n; months are never combined.
import { useState } from "react";
import { latestSmogonUsage, loadSmogonUsage, paginate, title, type FetchJson, type Manifest, type SmogonEntry, type SmogonShare,
  type SmogonUsage as SmogonFile } from "../../../data";
import { Pager } from "../../../components/ui/Pager";
import { ScrollTable } from "../../../components/ui/ScrollTable";
import { SelectField } from "../../../components/ui/SelectField";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import { fmt, pct } from "../insights/format";
import { MethodTip } from "./MethodTip";
import { HeadRow, NUM, type Column } from "./table";
import { useBandFile } from "./useBandFile";

const PAGE_SIZE = 15;
const TOP_ITEMS = 3;
const TOP_MOVES = 4;
const COLUMNS: Column[] = [
  ["#", undefined, true],
  ["Pokémon", "Smogon's name; a Mega is its own row", false],
  ["Usage", "Share of teams with the Pokémon, weighted by Smogon for the cutoff", true],
  ["n", "Smogon's raw count: appearances on the ladder at any rating", true],
  ["Top items", "Weighted share of this Pokémon's appearances with the item", false],
  ["Top moves", "Weighted share of this Pokémon's appearances with the move", false],
];

/** An id without a PokéAPI name is shown as Smogon writes it: no name is guessed. */
const nameOf = (s: SmogonShare) => s.id === "nothing" ? "No item" : s.name === null ? s.id : s.name.split("-").map(title).join("-");
const shares = (list: SmogonShare[], top: number) => list.slice(0, top).map((s) => `${nameOf(s)} ${pct(s.share)}`).join(", ") || "—";

function UsageTable({ file }: { file: SmogonFile }) {
  const [page, setPage] = useState(1);
  const range = paginate(file.rows, page, PAGE_SIZE);
  return (
    <>
      <ScrollTable label="Smogon usage table">
        <HeadRow columns={COLUMNS} />
        <tbody>
          {range.rows.map((r, i) => (
            <tr key={r.name}>
              <td className={`${NUM} text-muted`}>{range.from + i}</td>
              <td className="whitespace-nowrap">{r.name}</td>
              <td className={NUM}>{pct(r.usage)}</td>
              <td className={NUM}>{fmt.format(r.raw_count)}</td>
              <td className="min-w-48">{shares(r.items, TOP_ITEMS)}</td>
              <td className="min-w-64">{shares(r.moves, TOP_MOVES)}</td>
            </tr>
          ))}
        </tbody>
      </ScrollTable>
      <Pager label="Smogon usage pages" unit="Pokémon" total={file.rows.length} range={range} onPage={setPage} />
    </>
  );
}

function MonthView({ entry, manifest, fetcher, base }: { entry: SmogonEntry; manifest: Manifest; fetcher: FetchJson; base: string }) {
  const file = useBandFile(loadSmogonUsage, manifest, entry.regulation, entry.month, fetcher, base);
  const data = file.status === "ready" ? file.data : null;
  return (
    <>
      {/* mounted before the file arrives, so its text is announced */}
      <p aria-live="polite" data-testid="smogon-source" className="my-3 text-table text-muted">
        {data && <>
          <strong className="text-hl">{`Smogon usage ≥${data.cutoff} · ${data.month} · n=${fmt.format(data.battles)} battles (all ratings)`}</strong>
          {" "}— ladder statistics, not the replays above; Pokémon with n &lt; {data.min_raw_count} hidden.
        </>}
      </p>
      {file.status === "loading" && <StatusBlock kind="loading">Loading…</StatusBlock>}
      {file.status === "error" && <StatusBlock kind="error">Could not load Smogon usage: {file.message}</StatusBlock>}
      {data && (data.rows.length ? <UsageTable file={data} />
        : <StatusBlock kind="empty">No Pokémon reaches n ≥ {data.min_raw_count} in this month.</StatusBlock>)}
    </>
  );
}

export function SmogonUsage({ manifest, fetcher, base }: { manifest: Manifest; fetcher: FetchJson; base: string }) {
  const latest = latestSmogonUsage(manifest);
  const [regulation, setRegulation] = useState(latest[0]?.regulation);
  const entry = latest.find((e) => e.regulation === regulation);
  return (
    <section aria-labelledby="smogon-title" className="mt-8">
      <div className="mb-1 flex items-center gap-1">
        <h2 id="smogon-title" className="m-0 text-section font-bold">Smogon usage</h2>
        <MethodTip id="smogon-usage" title="Smogon usage" />
      </div>
      {entry ? (
        <>
          <div className="flex flex-wrap">
            <SelectField showLabel label="Smogon regulation" value={entry.regulation} onChange={setRegulation}
              options={latest.map((e) => ({ value: e.regulation, label: e.label }))} />
          </div>
          <MonthView key={entry.regulation} entry={entry} manifest={manifest} fetcher={fetcher} base={base} />
        </>
      ) : <StatusBlock kind="empty">No Smogon usage has been exported yet.</StatusBlock>}
    </section>
  );
}
