"""Data-update entry point (ADR-026): what can be refreshed without MySQL, the replays or a PokéAPI crawl.

    python -m python.analytics.refresh [--out web/public/data] [--raw data/raw/smogon]

So far (#204): the latest month of Smogon usage of every regulation with a `usage_format` in the registry. A month that
is already under --out is never downloaded again (delete its file to rebuild it); earlier months stay. Writes
smogon_usage/<regulation>__<YYYY-MM>.json and lists the files in manifest.json (written by export_web, which must have
run). Everything is fetched and checked before the first file is written. The change report says what is new.
"""
from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from python.analytics.export_web import SCHEMA_VERSION
from python.analytics.regulation_registry import REGISTRY, Registry
from python.analytics.smogon_spreads import BASE_URL, download, fetch_chaos
from python.analytics.smogon_usage import (CUTOFF, file_name, invariants, load_names, manifest_entries, unnamed,
                                           usage_payload)

Fetcher = Callable[[str], bytes]
EXTENDABLE = (8, 9)     # schema 9 only adds datasets.smogon_usage to schema 8


class RefreshError(RuntimeError):
    """The output directory is not one refresh can extend."""


class ChangeReport(NamedTuple):
    new_months: list[tuple[str, str]]   # (regulation, YYYY-MM) not in the manifest before this run
    not_published: list[str]            # regulations whose format Smogon has no month of
    unnamed: list[str]                  # item / move ids of the new months without a PokéAPI name

    @property
    def changed(self) -> bool:
        return bool(self.new_months)

    def summary(self) -> str:
        lines = [f"new Smogon usage month: {reg} {month}" for reg, month in self.new_months] or ["no new Smogon usage month"]
        lines += [f"not published by Smogon at cutoff {CUTOFF}: {reg}" for reg in self.not_published]
        if self.unnamed:
            lines.append("needs local PokéAPI refresh (item / move ids without a name): " + ", ".join(self.unnamed))
        return "\n".join(lines)


def _links(fetcher: Fetcher, url: str) -> list[str]:
    return re.findall(r'href="([^"]+)"', fetcher(url).decode("utf-8"))


def _latest_month(fmt: str, months: list[str], listing: Callable[[str], list[str]]) -> str | None:
    """The newest of `months` with a file of the format at the cutoff; None when no month has one. Stops at the
    January before the year in its id: a regulation can start in the December before its season (Reg G 2025)."""
    first = f"{int(re.search(r'[0-9]{4}', fmt).group()) - 1}-01"
    return next((m for m in sorted(months, reverse=True)
                 if m >= first and f"{fmt}-{CUTOFF}.json" in listing(m)), None)


def _write_changed(path: Path, obj) -> None:
    """Writes only a changed file, through a temporary one: a stopped run leaves the old file or the new one."""
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if not path.exists() or path.read_bytes() != body:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(body)
        tmp.replace(path)


def refresh(out: Path, raw: Path, fetcher: Fetcher = download, registry: Registry = REGISTRY) -> ChangeReport:
    """Adds the latest Smogon usage month of each regulation to the web data under `out`; `raw` caches the downloads."""
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    if manifest.get("schema_version") not in EXTENDABLE:
        raise RefreshError(f"{manifest_path}: schema {manifest.get('schema_version')}, expected one of {EXTENDABLE}; "
                           "run python.analytics.export_web first")
    names = load_names()
    months = [m.group(1) for link in _links(fetcher, f"{BASE_URL}/") if (m := re.fullmatch(r"(\d{4}-\d{2})/", link))]
    listings: dict[str, list[str]] = {}

    def listing(month: str) -> list[str]:
        if month not in listings:
            listings[month] = _links(fetcher, f"{BASE_URL}/{month}/chaos/")
        return listings[month]

    payloads, not_published = [], []
    for reg in registry.regulations:
        if reg.usage_format is None:
            continue
        month = _latest_month(reg.usage_format, months, listing)
        if month is None:
            not_published.append(reg.id)
        elif not (out / file_name(reg.id, month)).exists():
            payloads.append(usage_payload(reg, month, fetch_chaos(reg.usage_format, month, CUTOFF, raw, fetcher), names))
    for p in payloads:
        broken = [name for name, ok in invariants(p).items() if not ok]
        if broken:
            raise RefreshError(f"{p['regulation']} {p['month']}: {', '.join(broken)} does not hold; nothing written")
    for p in payloads:
        _write_changed(out / file_name(p["regulation"], p["month"]), p)
    manifest["schema_version"] = SCHEMA_VERSION
    # new = not listed before, so a month whose run stopped before the manifest was written is still reported
    listed = {e["path"] for e in manifest["datasets"].get("smogon_usage", [])}
    manifest["datasets"]["smogon_usage"] = manifest_entries(out)
    new = [e for e in manifest["datasets"]["smogon_usage"] if e["path"] not in listed]
    flagged = {i for e in new for i in unnamed(json.loads((out / e["path"]).read_text(encoding="utf-8")))}
    _write_changed(manifest_path, manifest)
    return ChangeReport([(e["regulation"], e["month"]) for e in new], not_published, sorted(flagged))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("web/public/data"))
    ap.add_argument("--raw", type=Path, default=Path("data/raw/smogon"))
    args = ap.parse_args(argv)
    print(refresh(args.out, args.raw).summary())
    for e in manifest_entries(args.out):
        p = json.loads((args.out / e["path"]).read_text(encoding="utf-8"))
        print(f"{e['path']}: {p['battles']:,} battles, {e['rows']} Pokémon, {e['bytes']:,} B; "
              f"usage total {sum(r['usage'] for r in p['rows']):.3f}")
        print(f"  checks: {invariants(p)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
