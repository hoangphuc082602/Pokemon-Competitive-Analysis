// Header of the Meta Overview (#153): question, data, dataset size and links of the v1.0 page, verbatim.
import type { Manifest } from "../../../data";
import type { ManifestState } from "../../../services/manifest";
import { fmt } from "../insights/format";

const REPO = "https://github.com/hoangphuc082602/Pokemon-Competitive-Analysis";
const LEDE = "my-1.5 max-w-[70ch]";

const datasetSize = (m: Manifest) => `Snapshot ${m.snapshot_date}: ${fmt.format(m.totals.battles)} completed VGC battles ` +
  `(${fmt.format(m.totals.player_battles)} player-battles) across ${m.regulations.length} regulations.`;

export function PageHeader({ manifest }: { manifest: ManifestState }) {
  return (
    <header className="mb-8">
      <h1 className="mb-3 mt-0 text-title-sm font-bold md:text-title">Pokémon VGC Meta Overview</h1>
      <p className={LEDE}>
        <strong>Question:</strong> which Pokémon do VGC players bring, and how do teams with them perform
        compared with other teams at the same rating?
      </p>
      <p className={LEDE}>
        <strong>Data:</strong> public Pokémon Showdown replays (observed behaviour) and PokéAPI (game data), parsed into
        Parquet and aggregated in Python.{" "}
        <span data-testid="dataset-size">{manifest.status === "ready" ? datasetSize(manifest.manifest)
          : manifest.status === "loading" ? "Loading dataset size…" : null}</span>
      </p>
      <p className="my-4">
        <a className="text-primary" href={REPO}>Source code</a> ·{" "}
        <a className="text-primary" href={`${REPO}/blob/main/Metrics.md`}>Metric definitions</a>
      </p>
    </header>
  );
}
