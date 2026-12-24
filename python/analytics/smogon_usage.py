"""Smogon usage (#204, ADR-026): one web file per regulation x month from Smogon's monthly `chaos` statistics.

    python -m python.analytics.refresh                                          # fetches and writes the files
    python -m python.analytics.smogon_usage --write-names --master data/raw     # after a new item / move crawl

smogon_usage/<regulation>__<YYYY-MM>.json: source, regulation, format, month, cutoff, battles and per Pokémon
(Smogon / Showdown name, a Mega is its own row) usage, raw_count, its top items and moves with shares.
    population  the Showdown ladder of that format and month as Smogon counts it: another population than Team usage
                (replays). Never merged with it, months never combined, cutoff 1500 is not one of our rating bands
    usage       share of teams with the Pokémon, weighted by Smogon for the cutoff (about 6 in total)
    share       weighted share of the Pokémon's own appearances with the item / move (moves add up to about 4)
    raw_count   Smogon's Raw count: unweighted ladder appearances at any rating, so not the size of the >= 1500 sample.
                Below MIN_RAW_COUNT the Pokémon is hidden; Smogon gives no count per item or move
    names       items / moves carry Showdown's id and the PokéAPI name from smogon_names.json (committed, so CI needs no
                PokéAPI data); name = null when it is not there: flagged by refresh, never guessed. Its Pokémon names
                serve the rule files (#210)
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

from python.analytics.regulation_registry import Regulation
from python.analytics.smogon_spreads import ATTRIBUTION, MIN_RAW_COUNT, check_chaos, chaos_url

CUTOFF = 1500
TOP_ITEMS = 10
TOP_MOVES = 20
NO_ITEM = "nothing"             # Smogon's id of an empty item slot; an empty move slot is ""
DISCLAIMER = ("Usage on the Pokémon Showdown ladder as published by Smogon, not tournament results. This project is not "
              "affiliated with Smogon, Pokémon Showdown, Nintendo, Game Freak, Creatures or The Pokémon Company.")
FOLDER = "smogon_usage"
NAMES_PATH = Path(__file__).with_name("smogon_names.json")


def load_names(path: Path = NAMES_PATH) -> dict[str, dict[str, str]]:
    """{"items": {Showdown id: PokéAPI name}, "moves": {...}, "pokemon": {...}}"""
    return json.loads(path.read_text(encoding="utf-8"))


def _shares(weights: dict[str, float], total: float, top: int, names: dict[str, str]) -> list[dict]:
    ranked = sorted(((k, v) for k, v in weights.items() if k and v > 0), key=lambda kv: (-kv[1], kv[0]))
    rows = [{"id": k, "name": names.get(k), "share": round(v / total, 4)} for k, v in ranked[:top]]
    return [r for r in rows if r["share"] > 0]


def usage_payload(regulation: Regulation, month: str, chaos: dict, names: dict[str, dict[str, str]]) -> dict:
    """The web file of one regulation x month; SpreadError when `chaos` is of another format or cutoff."""
    fmt = regulation.usage_format
    check_chaos(fmt, month, chaos, CUTOFF)
    rows = []
    for name, mon in chaos["data"].items():
        total = sum(mon["Items"].values())          # every appearance has one item entry ("nothing" included)
        if int(mon["Raw count"]) < MIN_RAW_COUNT or total <= 0:
            continue
        rows.append({"name": name, "raw_count": int(mon["Raw count"]), "usage": round(float(mon["usage"]), 5),
                     "items": _shares(mon["Items"], total, TOP_ITEMS, names["items"]),
                     "moves": _shares(mon["Moves"], total, TOP_MOVES, names["moves"])})
    rows.sort(key=lambda r: (-r["usage"], r["name"]))
    return {"source": ATTRIBUTION, "disclaimer": DISCLAIMER, "url": chaos_url(fmt, month, CUTOFF),
            "regulation": regulation.id, "label": regulation.label, "format": fmt, "month": month, "cutoff": CUTOFF,
            "battles": int(chaos["info"]["number of battles"]), "min_raw_count": MIN_RAW_COUNT, "rows": rows}


def file_name(regulation: str, month: str) -> str:
    return f"{FOLDER}/{regulation}__{month}.json"


def manifest_entries(out: Path) -> list[dict]:
    """datasets.smogon_usage of the manifest: one entry per file under `out`, by regulation and month."""
    entries = []
    for path in sorted((out / FOLDER).glob("*.json")):
        p = json.loads(path.read_text(encoding="utf-8"))
        entries.append({"regulation": p["regulation"], "label": p["label"], "month": p["month"],
                        "path": f"{FOLDER}/{path.name}", "rows": len(p["rows"]), "bytes": path.stat().st_size})
    return entries


def unnamed(payload: dict) -> list[str]:
    """Item and move ids without a PokéAPI name."""
    return sorted({e["id"] for r in payload["rows"] for e in (*r["items"], *r["moves"])
                   if e["name"] is None and e["id"] != NO_ITEM})


def invariants(payload: dict) -> dict[str, bool]:
    """Checks printed on real data; the last three allow for shares rounded to 4 decimals."""
    rows = payload["rows"]
    shares = [e["share"] for r in rows for e in (*r["items"], *r["moves"])]
    return {"raw_count_at_least_100": all(r["raw_count"] >= MIN_RAW_COUNT for r in rows),
            "one_row_per_pokemon": len({r["name"] for r in rows}) == len(rows),
            "shares_in_0_1": all(0 < s <= 1 for s in shares) and all(0 <= r["usage"] <= 1 for r in rows),
            "items_at_most_1": all(sum(e["share"] for e in r["items"]) <= 1.001 for r in rows),
            "moves_at_most_4": all(sum(e["share"] for e in r["moves"]) <= 4.002 for r in rows),
            "usage_at_most_6": sum(r["usage"] for r in rows) <= 6.01}


def names_from_master(master: Path) -> dict[str, dict[str, str]]:
    """Showdown id (letters and digits of the name) -> PokéAPI name, from the crawled item_raw.csv, move_raw.csv
    and stats_raw.csv."""
    def read(file: str, column: str) -> dict[str, str]:
        with open(master / file, encoding="utf-8", newline="") as f:
            return {re.sub(r"[^a-z0-9]", "", n): n for n in sorted(r[column] for r in csv.DictReader(f))}
    return {"items": read("item_raw.csv", "item_name"), "moves": read("move_raw.csv", "move_name"),
            "pokemon": read("stats_raw.csv", "pokemon")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write-names", action="store_true", required=True)
    ap.add_argument("--master", type=Path, default=Path("data/raw"))
    args = ap.parse_args(argv)
    names = names_from_master(args.master)
    NAMES_PATH.write_text(json.dumps(names, indent=0, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {len(names['items'])} items, {len(names['moves'])} moves, {len(names['pokemon'])} Pokémon to {NAMES_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
