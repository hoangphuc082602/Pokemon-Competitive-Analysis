// Insights page (#138, #128 M5): the four findings of the v1.0 page (#15) in React and the design system, then a
// teaser for the Duo counters page (UX-14), which replaced the v1.0 interactive duo section (#69). The teaser keeps
// the `duos` id, so an old insights.html#duos link lands next to the way forward. No duo file is read here.
import { useEffect, useState } from "react";
import { loadPairFile, loadTeamUsage, loadTeraFile, regulationLabel, type FetchJson, type PairFile, type TeamUsage,
  type TeraFile } from "../../../data";
import { DATA_BASE, fetchJson as realFetch, useManifest } from "../../../services/manifest";
import { StatusBlock } from "../../../components/ui/StatusBlock";
import { PartnerFinding, PopularityFinding, REG, ShiftFinding, SrcBadge, TeraFinding } from "./findings";

interface Findings { reg: string; snapshot: string; low: TeamUsage; high: TeamUsage; all: TeamUsage; partners: PairFile; tera: TeraFile }
type Load = { status: "loading" } | { status: "ready"; data: Findings } | { status: "error"; message: string };
const message = (e: unknown) => e instanceof Error ? e.message : String(e);

export interface InsightsPageProps {
  /** Reads a data file (default: fetch). Pass the header's fetcher so manifest.json is read once. */
  fetchJson?: FetchJson;
  base?: string;
  /** The location's fragment: "#duos" (an old link to the v1.0 duo section) scrolls to the teaser once loaded. */
  hash?: string;
}

const LINK = "text-primary";

export function InsightsPage({ fetchJson: fetcherArg = realFetch, base = DATA_BASE, hash = "" }: InsightsPageProps) {
  const [fetcher] = useState(() => fetcherArg);   // read once, like useManifest: an inline arrow does not refetch
  const manifest = useManifest(fetcher, base);
  const [files, setFiles] = useState<Load>({ status: "loading" });

  useEffect(() => {
    if (manifest.status !== "ready") return;
    const m = manifest.manifest;
    let live = true;
    Promise.all([
      loadTeamUsage(m, REG, "below_1200", fetcher, base),
      loadTeamUsage(m, REG, "1500_plus", fetcher, base),
      loadTeamUsage(m, REG, "all", fetcher, base),
      loadPairFile(m, "partners", REG, "all", fetcher, base),
      loadTeraFile(m, REG, "all", fetcher, base),
    ]).then(([low, high, all, partners, tera]) => {
      if (live) setFiles({ status: "ready", data: { reg: regulationLabel(m, REG), snapshot: m.snapshot_date, low, high, all, partners, tera } });
    }).catch((e: unknown) => { if (live) setFiles({ status: "error", message: message(e) }); });
    return () => { live = false; };
  }, [manifest, fetcher, base]);

  const state: Load = manifest.status === "error" ? { status: "error", message: manifest.message } : files;
  const settled = state.status !== "loading";
  useEffect(() => {
    // the teaser exists from the first render, but the findings above it arrive later and push it down
    if (settled && hash === "#duos") document.getElementById("duos")?.scrollIntoView?.();
  }, [settled, hash]);

  const data = state.status === "ready" ? state.data : null;
  return (
    <main className="mx-auto max-w-content px-4 pb-6 pt-8">
      <h1 className="mb-3 mt-0 text-title-sm font-bold md:text-title">Insights</h1>
      <p className="my-1.5 max-w-[70ch]">
        Four findings from the exploratory analysis, all on <strong>{data?.reg ?? "one regulation"}</strong>, the largest
        recent Scarlet/Violet format in the data. Each states its population, rating band, <code>n</code> and baseline, and
        keeps three things apart: the <strong>fact</strong> (what was counted), the <strong>calculation</strong> (how the
        figure is made) and the <strong>interpretation</strong> (what it suggests, not what causes it). The duo counters
        (the most frequent opposing duos of any regulation and rating band, with the Pokémon that did best against them)
        have their own page, linked at the end.
      </p>
      <p className="my-1.5 max-w-[75ch] text-table text-muted">
        Figures marked <SrcBadge>export</SrcBadge> are computed in your browser from the same data files the Meta
        Overview shows; the “Open in Meta Overview” links open that view. Figures marked <SrcBadge>EDA report</SrcBadge>{" "}
        are quoted from the generated{" "}
        <a className={LINK} href="https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/blob/main/documents/EDA_FINDINGS.md">EDA findings</a>{" "}
        (species level, all regulations), read in the{" "}
        <a className={LINK} href="https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis/blob/main/documents/eda_insight.md">hand-written insights</a>.
        {data && ` Data snapshot ${data.snapshot}.`}
      </p>

      {state.status === "loading" && <StatusBlock kind="loading">Loading…</StatusBlock>}
      {state.status === "error" && <StatusBlock kind="error">Could not load the insights data: {state.message}</StatusBlock>}
      {data && (
        <div data-testid="findings">
          <ShiftFinding reg={data.reg} low={data.low} high={data.high} />
          <PartnerFinding reg={data.reg} all={data.all} partners={data.partners} />
          <TeraFinding reg={data.reg} tera={data.tera} />
          <PopularityFinding reg={data.reg} all={data.all} />
        </div>
      )}

      <section id="duos" aria-labelledby="duos-title" className="mt-7 rounded-r2 border border-border bg-surface p-4 shadow-panel">
        <h2 id="duos-title" className="mb-2 mt-0 text-section font-bold">Duo counters</h2>
        <p className="my-2 max-w-[75ch]">
          Meta duos and the Pokémon that did best against them: the most frequent opposing duos of a regulation and rating
          band, each with its top counters, their win rate against the log5 expectation and their <code>n</code>. They used
          to be the fifth section of this page and now have their own page, where the regulation and band stay in the link.
        </p>
        <p className="mb-0 mt-2"><a className={`${LINK} font-semibold`} href="./duos.html">Open Duo counters →</a></p>
      </section>
    </main>
  );
}
