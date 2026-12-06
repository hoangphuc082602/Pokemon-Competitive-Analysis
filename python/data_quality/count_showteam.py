"""Diagnostic (#98): how many replays carry |showteam| (declared team sheets), by tier.

Read-only; streams the `log` column of every data/vgc_data/*.parquet in row batches. Per tier
(the log's `|tier|` line) it counts:
  logs              replays scanned (one per game: Bo3 games are counted separately, not as players or teams)
  with_showteam     replays with at least one |showteam| line
  both_sides        ... with a |showteam| line for p1 and for p2
  before_start      ... whose |showteam| lines all come before |start| (team sheet known from turn 0)
  members           declared members (sum over sides)
  empty_item        declared members holding no item
  nicknamed         declared members with a nickname (SPECIES field set: species is a packed id)
  unmatched_preview declared members whose species matches no |poke| team-preview entry of that side
                    (a masked preview name 'Urshifu-*' matches any form whose id starts with 'urshifu';
                    a diagnostic match only, not a species mapping)
  malformed         |showteam| lines that are not a packed team (skipped)
and checks the invariants (each sub-count <= its population).

Run from the repo root:
    venv/Scripts/python -m python.data_quality.count_showteam [--data-dir data/vgc_data] [--limit 0]
Prints counts only, no replay text.
"""
from __future__ import annotations

import argparse
from itertools import islice
from collections import Counter, defaultdict
from pathlib import Path

import pyarrow.parquet as pq

from parser.showteam import parse_showteam_line, to_id
from python.data_quality.pokemon_name_mapping import MASK_SUFFIX

SHEET_KEYS = ("with_showteam", "both_sides", "before_start", "members", "empty_item", "nicknamed",
              "unmatched_preview", "malformed")
# sub-count -> population it must not exceed
INVARIANTS = {"with_showteam": "logs", "both_sides": "with_showteam", "before_start": "with_showteam",
              "empty_item": "members", "nicknamed": "members", "unmatched_preview": "members"}


def _matches_preview(species: str, preview: list[str]) -> bool:
    sid = to_id(species)
    for name in preview:
        if name.endswith(MASK_SUFFIX):
            if sid.startswith(to_id(name[: -len(MASK_SUFFIX)])):
                return True
        elif to_id(name) == sid:
            return True
    return False


def scan_log(log: str) -> tuple[str, Counter]:
    """(tier, counts) of one replay log."""
    tier, started, sheets_after_start = "unknown", False, False
    preview: dict[str, list[str]] = defaultdict(list)
    sheets: dict[str, list] = {}
    malformed = 0
    for line in log.split("\n"):
        if line.startswith("|tier|"):
            tier = line[len("|tier|"):].strip() or "unknown"
        elif line.startswith("|poke|"):
            parts = line.split("|")
            if len(parts) > 3:
                preview[parts[2]].append(parts[3].split(",")[0].strip())
        elif line.startswith("|showteam|"):
            try:
                side, team = parse_showteam_line(line)
            except ValueError:
                malformed += 1
                continue
            sheets[side] = team
            sheets_after_start |= started
        elif line.rstrip("\r") == "|start":
            started = True
    c = Counter(logs=1)
    if malformed:
        c["malformed"] = malformed
    if not sheets:
        return tier, c
    c.update(dict.fromkeys(SHEET_KEYS, 0))
    c["malformed"] = malformed
    c["with_showteam"] = 1
    c["both_sides"] = int({"p1", "p2"} <= sheets.keys())
    c["before_start"] = int(not sheets_after_start)
    for side, team in sheets.items():
        for m in team:
            c["members"] += 1
            c["empty_item"] += not m.item
            c["nicknamed"] += m.nicknamed
            c["unmatched_preview"] += not _matches_preview(m.species, preview.get(side, []))
    return tier, c


def _logs(path: Path):
    for batch in pq.ParquetFile(path).iter_batches(columns=["log"], batch_size=2000):
        yield from batch.column(0).to_pylist()


def count(data_dir: Path, limit: int = 0) -> dict[str, Counter]:
    """Counts per tier over every parquet in data_dir (at most `limit` logs per file; 0 = all)."""
    out: dict[str, Counter] = defaultdict(Counter)
    for path in sorted(Path(data_dir).glob("*.parquet")):
        scanned = 0
        for log in islice(_logs(path), limit or None):
            scanned += 1
            tier, c = scan_log(log or "")
            out[tier].update(c)
        print(f"   {path.name}: {scanned:,} logs", flush=True)
    return dict(out)


def broken_invariants(out: dict[str, Counter]) -> list[str]:
    """'tier: sub > population' for every count above the population it belongs to (expected: none)."""
    return [f"{tier}: {sub} {c[sub]:,} > {pop} {c[pop]:,}"
            for tier, c in out.items() for sub, pop in INVARIANTS.items() if c[sub] > c[pop]]


def _report(out: dict[str, Counter]) -> None:
    cols = ("logs",) + SHEET_KEYS
    print("\n" + " | ".join(["tier"] + list(cols) + ["% with_showteam"]))
    for tier, c in sorted(out.items(), key=lambda kv: -kv[1]["logs"]):
        share = 100 * c["with_showteam"] / c["logs"] if c["logs"] else 0.0
        print(" | ".join([tier] + [f"{c[k]:,}" for k in cols] + [f"{share:.1f}"]))
    total = sum(out.values(), Counter())
    print(f"\nall tiers: {total['logs']:,} logs, {total['with_showteam']:,} with |showteam|, "
          f"{total['members']:,} declared members, {total['malformed']:,} malformed |showteam| lines")
    broken = broken_invariants(out)
    print("invariants (sub-count <= population):", "OK" if not broken else "BROKEN")
    for line in broken:
        print("   ", line)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=Path("data/vgc_data"))
    ap.add_argument("--limit", type=int, default=0, help="max logs scanned per file (0 = all)")
    args = ap.parse_args()
    _report(count(args.data_dir, args.limit))
