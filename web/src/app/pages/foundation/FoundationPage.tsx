// M3 proof page (foundation.html): React + Tailwind on the multi-page build, M2 tokens, data layer.
// Not in the navigation; removed when M4 moves the real pages to React (master plan, M3 decisions).
import type { FetchJson } from "../../../data";
import { Button } from "../../../components/ui/Button";
import { TypeBadge } from "../../../components/ui/TypeBadge";
import { fetchJson as defaultFetch, useManifest } from "../../../services/manifest";

const TYPES = ["normal", "fire", "water", "electric", "grass", "ice", "fighting", "poison", "ground", "flying",
  "psychic", "bug", "rock", "ghost", "dragon", "dark", "steel", "fairy", "stellar"];
const TOKENS = ["bg", "surface", "surface-2", "border", "text", "muted", "primary", "primary-soft", "up", "down", "warn"];

function DataStatus({ fetchJson }: { fetchJson: FetchJson }) {
  const state = useManifest(fetchJson);
  if (state.status === "loading") return <p role="status" className="text-table text-muted">Loading the data manifest…</p>;
  if (state.status === "error") {
    return <p role="alert" className="rounded-r2 border border-down/40 bg-err-soft p-3 text-table">
      <b>Could not load data.</b> {state.message}</p>;
  }
  const m = state.manifest;
  if (m.regulations.length === 0) {
    return <p role="status" className="text-table text-muted">The data manifest lists no regulation: run the web export.</p>;
  }
  return (
    <p role="status" className="text-table text-muted">
      Data snapshot {m.snapshot_date} · {m.totals.battles.toLocaleString("en-US")} battles ·{" "}
      {m.regulations.length} regulations · n ≥ {m.min_n}
    </p>
  );
}

export function FoundationPage({ fetchJson = defaultFetch }: { fetchJson?: FetchJson }) {
  return (
    <main className="mx-auto max-w-content px-4 py-6 font-sans">
      <p className="mb-4 rounded-r1 bg-warn-soft px-3 py-1.5 text-label">
        Internal page: frontend foundation check (React + Tailwind, M3 of the UI redesign). Not part of the site's navigation.
      </p>
      <h1 className="mb-1 text-title-sm md:text-title font-bold tracking-tight">Frontend foundation</h1>
      <DataStatus fetchJson={fetchJson} />
      <section className="mt-4 rounded-r2 border border-border bg-surface p-4 shadow-panel">
        <h2 className="mb-3 text-section font-bold">Buttons</h2>
        <div className="flex flex-wrap gap-2">
          <Button variant="primary">Primary</Button>
          <Button>Secondary</Button>
          <Button variant="ghost">Ghost</Button>
          <Button disabled>Disabled</Button>
        </div>
      </section>
      <section className="mt-4 rounded-r2 border border-border bg-surface p-4 shadow-panel">
        <h2 className="mb-3 text-section font-bold">Type colours</h2>
        <div className="flex flex-wrap gap-y-1.5">{TYPES.map((t) => <TypeBadge key={t} type={t} />)}</div>
      </section>
      <section className="mt-4 rounded-r2 border border-border bg-surface p-4 shadow-panel">
        <h2 className="mb-3 text-section font-bold">Tokens</h2>
        <div className="grid grid-cols-[repeat(auto-fill,minmax(110px,1fr))] gap-1.5">
          {TOKENS.map((t) => (
            <div key={t} className="overflow-hidden rounded-r1 border border-border text-badge">
              <i className="block h-7" style={{ background: `var(--${t})` }} />
              <span className="block px-1.5 py-0.5">--{t}</span>
            </div>
          ))}
        </div>
        <p className="mt-3 text-table"><span className="text-up">+2.5 pp</span> · <span className="text-down">−1.6 pp</span></p>
      </section>
    </main>
  );
}
