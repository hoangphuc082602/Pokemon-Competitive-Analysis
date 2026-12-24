"""Data-update entry point (ADR-026): what can be refreshed without MySQL, the replays or a PokéAPI crawl.

    python -m python.analytics.refresh [--out web/public/data] [--raw data/raw/smogon] [--pr-body FILE]

So far (#204, #208): every month of Smogon usage of every regulation with a `usage_format` in the registry. A month that
is already under --out is never downloaded again (delete its file to rebuild it), and downloads are cached under --raw, so
a stopped backfill continues where it was. Smogon's extra folders 2023-09-DLC1 and 2023-12-DLC2 are not read: by their
battle counts they are part of 2023-09 and 2023-12. Writes
smogon_usage/<regulation>__<YYYY-MM>.json and lists the files in manifest.json (written by export_web, which must have
run). Everything is fetched and checked before the first file is written. The change report says what is new;
--pr-body also writes it as Markdown, only when there is something new (the data-update job, #205, opens a PR from it).
"""
from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple
from urllib.error import HTTPError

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
    gaps: dict[str, list[str]]          # regulation -> months without a file, between two months that have one
    no_statistics: list[str]            # months whose folder is on Smogon without statistics (yet), for any format
    unnamed: list[str]                  # item / move ids of the new months without a PokéAPI name

    @property
    def changed(self) -> bool:
        return bool(self.new_months)

    def summary(self) -> str:
        lines = [f"new Smogon usage month: {reg} {month}" for reg, month in self.new_months] or ["no new Smogon usage month"]
        lines += [f"not published by Smogon at cutoff {CUTOFF}: {reg}" for reg in self.not_published]
        lines += [f"months not published by Smogon at cutoff {CUTOFF}, {reg}: {', '.join(m)}" for reg, m in self.gaps.items()]
        if self.no_statistics:
            lines.append("no statistics on Smogon yet: " + ", ".join(self.no_statistics))
        if self.unnamed:
            lines.append("needs local PokéAPI refresh (item / move ids without a name): " + ", ".join(self.unnamed))
        return "\n".join(lines)

    def pr_body(self) -> str:
        return ("Opened by the data-update job (`.github/workflows/data-update.yml`, ADR-026). Review the change report "
                "and the CI result before merging.\n\n## Change report\n\n"
                + "\n".join(f"- {line}" for line in self.summary().splitlines()) + "\n")


def _links(fetcher: Fetcher, url: str) -> list[str]:
    return re.findall(r'href="([^"]+)"', fetcher(url).decode("utf-8"))


def _published_months(fmt: str, months: list[str], listing: Callable[[str], list[str]]) -> list[str]:
    """The `months` (oldest first) with a file of the format at the cutoff. Looks back to the January before the year in
    its id: a regulation can start in the December before its season (Reg G 2025)."""
    first = f"{int(re.search(r'[0-9]{4}', fmt).group()) - 1}-01"
    return [m for m in months if m >= first and f"{fmt}-{CUTOFF}.json" in listing(m)]


def _write_changed(path: Path, obj) -> None:
    """Writes only a changed file, through a temporary one: a stopped run leaves the old file or the new one."""
    body = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if not path.exists() or path.read_bytes() != body:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(body)
        tmp.replace(path)


def refresh(out: Path, raw: Path, fetcher: Fetcher = download, registry: Registry = REGISTRY) -> ChangeReport:
    """Adds the missing Smogon usage months of each regulation to the web data under `out`; `raw` caches the downloads."""
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    if manifest.get("schema_version") not in EXTENDABLE:
        raise RefreshError(f"{manifest_path}: schema {manifest.get('schema_version')}, expected one of {EXTENDABLE}; "
                           "run python.analytics.export_web first")
    names = load_names()
    months = sorted(m.group(1) for link in _links(fetcher, f"{BASE_URL}/")
                    if (m := re.fullmatch(r"(\d{4}-\d{2})/", link)))
    listings: dict[str, list[str]] = {}
    no_statistics: list[str] = []

    def listing(month: str) -> list[str]:
        if month not in listings:
            try:
                listings[month] = _links(fetcher, f"{BASE_URL}/{month}/chaos/")
            except HTTPError as e:
                if e.code != 404:
                    raise
                listings[month] = []
                no_statistics.append(month)
        return listings[month]

    payloads, not_published, gaps = [], [], {}
    for reg in registry.regulations:
        if reg.usage_format is None:
            continue
        published = _published_months(reg.usage_format, months, listing)
        if not published:
            not_published.append(reg.id)
            continue
        missing = [m for m in months if published[0] < m < published[-1] and m not in published]
        if missing:
            gaps[reg.id] = missing
        for month in published:
            if not (out / file_name(reg.id, month)).exists():
                chaos = fetch_chaos(reg.usage_format, month, CUTOFF, raw, fetcher)
                payloads.append(usage_payload(reg, month, chaos, names))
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
    return ChangeReport([(e["regulation"], e["month"]) for e in new], not_published, gaps, no_statistics,
                        sorted(flagged))


def main(argv=None, fetcher: Fetcher = download) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("web/public/data"))
    ap.add_argument("--raw", type=Path, default=Path("data/raw/smogon"))
    ap.add_argument("--pr-body", type=Path, help="write the change report here as Markdown when something is new")
    args = ap.parse_args(argv)
    report = refresh(args.out, args.raw, fetcher, REGISTRY)
    print(report.summary())
    if args.pr_body and report.changed:
        args.pr_body.write_text(report.pr_body(), encoding="utf-8")
    entries, broken = manifest_entries(args.out), []
    for e in entries:
        p = json.loads((args.out / e["path"]).read_text(encoding="utf-8"))
        print(f"{e['path']}: {p['battles']:,} battles, {e['rows']} Pokémon, {e['bytes']:,} B; "
              f"usage total {sum(r['usage'] for r in p['rows']):.3f}")
        checks = invariants(p)
        print(f"  checks: {checks}")
        broken += [f"{e['path']}: {name}" for name, ok in checks.items() if not ok]
    print(f"{len(entries)} Smogon usage files, {sum(e['bytes'] for e in entries) / 1e6:.1f} MB; "
          f"checks: {'; '.join(broken) or 'all hold'}")
    return 1 if broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
