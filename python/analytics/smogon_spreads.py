"""Common spreads from Smogon usage statistics (ADR-020, #101).

    python -m python.analytics.smogon_spreads                      # the ADR-020 sources (SCOPE)
    python -m python.analytics.smogon_spreads --source FORMAT:YYYY-MM [--source ...]

Spreads (nature + EVs / stat points) are not in replays. This build step downloads
https://www.smogon.com/stats/<month>/chaos/<format>-<cutoff>.json (cached under --raw, never downloaded twice; a
failed download leaves no file). The sources of one regulation (several months, or Smogon format ids of the same
regulation) are added up as counts: weighted spread counts, Raw counts and battles. It keeps the TOP_N most common
spreads per species from the `Spreads` field and writes
    spreads/<regulation>.json   source, formats, months [{format, month, battles, url}], cutoff, unit, battles, per
                                species (Smogon / Showdown name): raw_count, spreads [{nature, hp..spe, share}],
                                other_share
    spreads/index.json          one entry per regulation file (merged with the entries already there)
Facts about the data (docs/research/ev-iv-spread-sources.md):
    population  the Showdown ladder of those formats and months, rating cutoff 1760; weights are Smogon's rating weights,
                so shares are shares of the weighted spreads of the species, not player counts
    unit        'ev' (Scarlet / Violet, 0-252 per stat, 510 total) or 'sp' (Champions stat points, 0-32, 66 total);
                never mixed. IVs are not in the source (31 by game rule in Champions, a labelled default in SV)
    n           species with a Smogon Raw count (its appearances on the ladder, not player-battles) < MIN_RAW_COUNT
                are left out, the BR-10 threshold in Smogon's unit; there is no per-spread n
The cutoff is 1760 only (ADR-020). Smogon gave permission to reuse the statistics (USER-REPORTED 2026-12-01); every file carries the attribution.
"""
from __future__ import annotations

import argparse
import json
import re
import urllib.request
from collections.abc import Callable
from pathlib import Path

from python.analytics.regulation_registry import REGISTRY

STATS = ["hp", "atk", "def", "spa", "spd", "spe"]
UNITS = {"ev": (252, 510), "sp": (32, 66)}          # max per stat, max total
# Smogon format -> (web regulation id, unit), and the (format, month) sources of ADR-020 (user decisions 2026-12-01):
# `spread_sources` of the regulation registry (regulations.json, #203). Champions Reg M-C = current (latest month); SV
# Reg G = historical, every month Smogon has at cutoff 1760 under either of its Reg G format ids, added up.
FORMATS = {fmt: (r.id, r.game.spread_unit) for r in REGISTRY.regulations for fmt, _ in r.spread_sources}
SCOPE = [(fmt, month) for r in REGISTRY.regulations for fmt, months in r.spread_sources for month in months]
CUTOFF = 1760
TOP_N = 5
MIN_RAW_COUNT = 100
BASE_URL = "https://www.smogon.com/stats"
ATTRIBUTION = "Smogon usage statistics (smogon.com/stats)"
DISCLAIMER = ("Spreads common on the Pokémon Showdown ladder, not tournament or optimal sets. This project is not "
              "affiliated with Smogon, Pokémon Showdown, Nintendo, Game Freak, Creatures or The Pokémon Company.")
USER_AGENT = "pokemon-analytics-build/1.0"
_SPREAD = re.compile(r"^([A-Za-z]+):(\d+(?:/\d+){5})$")
_MONTH = re.compile(r"^\d{4}-\d{2}$")


class SpreadError(ValueError):
    """A Smogon file or spread that does not match what was asked for."""


def chaos_url(fmt: str, month: str, cutoff: int) -> str:
    return f"{BASE_URL}/{month}/chaos/{fmt}-{cutoff}.json"


def _regulation_and_unit(fmt: str) -> tuple[str, str]:
    if fmt not in FORMATS:
        raise SpreadError(f"unmapped Smogon format {fmt!r} (known: {sorted(FORMATS)})")
    return FORMATS[fmt]


def parse_spread(key: str, unit: str) -> dict:
    """'Timid:4/0/0/252/0/252' -> {nature, hp..spe}; values checked against the unit's limits."""
    m = _SPREAD.match(key)
    if not m:
        raise SpreadError(f"spread {key!r} is not 'Nature:hp/atk/def/spa/spd/spe'")
    values = [int(v) for v in m.group(2).split("/")]
    per_stat, total = UNITS[unit]
    if max(values) > per_stat or sum(values) > total:
        raise SpreadError(f"spread {key!r} is outside the {unit} limits ({per_stat} per stat, {total} total)")
    return {"nature": m.group(1).lower(), **dict(zip(STATS, values))}


def check_chaos(fmt: str, month: str, chaos: dict, cutoff: int) -> None:
    """SpreadError unless the file is of the requested format and cutoff."""
    info = chaos.get("info", {})
    if info.get("metagame") != fmt:
        raise SpreadError(f"{month}: file metagame {info.get('metagame')!r} != requested format {fmt!r}")
    if int(info.get("cutoff", -1)) != cutoff:
        raise SpreadError(f"{month} {fmt}: file cutoff {info.get('cutoff')!r} != requested cutoff {cutoff}")


def spread_payload(sources: list[tuple[str, str, dict]], cutoff: int = CUTOFF, top_n: int = TOP_N) -> dict:
    """The web file of one regulation from its (format, month, chaos JSON) sources: the weighted spread counts and Raw
    counts are added up over the sources (counts, never percentages), then top_n spreads per species with
    Raw count >= MIN_RAW_COUNT."""
    if not sources:
        raise SpreadError("no source")
    keys = [(fmt, month) for fmt, month, _ in sources]
    if len(set(keys)) != len(keys):
        raise SpreadError(f"a format and month is given twice: {sorted(keys)}")
    targets = {_regulation_and_unit(fmt) for fmt, _, _ in sources}
    if len(targets) != 1:
        raise SpreadError(f"sources of different regulations or units: {sorted(targets)}")
    (regulation, unit), = targets
    raw_counts: dict[str, int] = {}
    weights: dict[str, dict[str, float]] = {}
    months = []
    for fmt, month, chaos in sorted(sources, key=lambda s: (s[1], s[0])):
        check_chaos(fmt, month, chaos, cutoff)
        months.append({"format": fmt, "month": month, "battles": int(chaos["info"].get("number of battles", 0)),
                       "url": chaos_url(fmt, month, cutoff)})
        for name, mon in chaos.get("data", {}).items():
            raw_counts[name] = raw_counts.get(name, 0) + int(mon.get("Raw count", 0))
            w = weights.setdefault(name, {})
            for k, v in mon.get("Spreads", {}).items():
                w[k] = w.get(k, 0.0) + float(v)
    species = {}
    for name in sorted(raw_counts):
        w = {k: v for k, v in weights[name].items() if v > 0}
        total = sum(w.values())
        if raw_counts[name] < MIN_RAW_COUNT or total <= 0:
            continue
        top = sorted(w.items(), key=lambda kw: (-kw[1], kw[0]))[:top_n]
        spreads = [{**parse_spread(k, unit), "share": round(v / total, 4)} for k, v in top]
        species[name] = {"raw_count": raw_counts[name], "spreads": spreads,
                         "other_share": round(max(0.0, 1 - sum(v for _, v in top) / total), 4)}
    return {"source": ATTRIBUTION, "disclaimer": DISCLAIMER, "regulation": regulation,
            "formats": sorted({fmt for fmt, _ in keys}), "months": months, "cutoff": cutoff, "unit": unit,
            "battles": sum(m["battles"] for m in months), "min_raw_count": MIN_RAW_COUNT, "top_n": top_n,
            "species": species}


def download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def fetch_chaos(fmt: str, month: str, cutoff: int, raw: Path,
                opener: Callable[[str], bytes] = download) -> dict:
    """The chaos JSON, from raw/<month>/<fmt>-<cutoff>.json when cached, else downloaded and cached."""
    if not _MONTH.match(month):
        raise SpreadError(f"month {month!r} is not YYYY-MM")
    path = raw / month / f"{fmt}-{cutoff}.json"
    if not path.exists():
        url = chaos_url(fmt, month, cutoff)
        print(f"download {url}")
        body = opener(url)
        check_chaos(fmt, month, json.loads(body), cutoff)    # refuse to cache a body that is not the file asked for
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(body)
        tmp.replace(path)
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def write_payloads(out: Path, payloads: list[dict]) -> None:
    """spreads/<regulation>.json per payload, and spreads/index.json merged with its existing entries."""
    index_path = out / "spreads" / "index.json"
    entries = {}
    if index_path.exists():
        entries = {e["regulation"]: e for e in json.loads(index_path.read_text(encoding="utf-8"))["files"]}
    for p in payloads:
        _write_json(out / "spreads" / f"{p['regulation']}.json", p)
        entries[p["regulation"]] = {"regulation": p["regulation"], "file": f"spreads/{p['regulation']}.json",
                                    "formats": p["formats"], "months": sorted({m["month"] for m in p["months"]}),
                                    "cutoff": p["cutoff"], "unit": p["unit"], "battles": p["battles"],
                                    "species": len(p["species"])}
    _write_json(index_path, {"source": ATTRIBUTION, "disclaimer": DISCLAIMER,
                             "files": [entries[k] for k in sorted(entries)]})


def invariants(payload: dict) -> dict:
    """Checks printed on real data: shares in [0, 1], top + other = 1 per species (rounding to 4 decimals)."""
    mons = payload["species"].values()
    return {"shares_in_0_1": all(0 <= s["share"] <= 1 for m in mons for s in m["spreads"]),
            "top_plus_other_is_1": all(abs(sum(s["share"] for s in m["spreads"]) + m["other_share"] - 1) < 1e-3
                                       for m in mons)}


def _source(value: str) -> tuple[str, str]:
    fmt, sep, month = value.partition(":")
    if not sep or not _MONTH.match(month):
        raise argparse.ArgumentTypeError(f"{value!r} is not FORMAT:YYYY-MM")
    _regulation_and_unit(fmt)
    return fmt, month


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", type=_source, action="append",
                    help=f"FORMAT:YYYY-MM, repeatable (default: SCOPE, the ADR-020 sources); formats: {', '.join(FORMATS)}")
    ap.add_argument("--top-n", type=int, default=TOP_N)
    ap.add_argument("--raw", type=Path, default=Path("data/raw/smogon"))
    ap.add_argument("--out", type=Path, default=Path("web/public/data"))
    args = ap.parse_args(argv)
    by_regulation: dict[str, list[tuple[str, str, dict]]] = {}
    for fmt, month in args.source or SCOPE:
        regulation, _ = _regulation_and_unit(fmt)
        by_regulation.setdefault(regulation, []).append((fmt, month, fetch_chaos(fmt, month, CUTOFF, args.raw)))
    payloads = []
    for regulation, sources in sorted(by_regulation.items()):
        p = spread_payload(sources, CUTOFF, args.top_n)
        seen = {name for _, _, chaos in sources for name in chaos.get("data", {})}
        print(f"{regulation} ({', '.join(p['formats'])}; {len(p['months'])} month(s) "
              f"{p['months'][0]['month']}..{p['months'][-1]['month']}; cutoff {p['cutoff']}, unit {p['unit']}): "
              f"battles {p['battles']}, species kept {len(p['species'])} of {len(seen)} (Raw count >= {MIN_RAW_COUNT})")
        print(f"  checks: {invariants(p)}")
        payloads.append(p)
    write_payloads(args.out, payloads)
    print(f"wrote {len(payloads)} file(s) + spreads/index.json to {args.out / 'spreads'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
