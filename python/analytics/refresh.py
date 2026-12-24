"""Data-update entry point (ADR-026): what can be refreshed without MySQL, the replays or a PokéAPI crawl.

    python -m python.analytics.refresh [--out web/public/data] [--raw data/raw/smogon] [--pr-body FILE]

Smogon usage (#204, #208): every month of Smogon usage of every regulation with a `usage_format` in the registry. A month that
is already under --out is never downloaded again (delete its file to rebuild it), and downloads are cached under --raw, so
a stopped backfill continues where it was. Smogon's extra folders 2023-09-DLC1 and 2023-12-DLC2 are not read: by their
battle counts they are part of 2023-09 and 2023-12. Writes
smogon_usage/<regulation>__<YYYY-MM>.json and lists the files in manifest.json (written by export_web, which must have
run).
Legality and the registry (#210, regulation_updates.py), from Pokémon Showdown's current format data: updates the files
under --config (this package's folder): regulation_rules/<regulation>.json, regulations.json (proposed entries, inactive)
and regulation_flags.json (regulations whose rules could not be updated: committed, so a flag opens one pull request and
not one a month). `regulations[]` of calc_master.json is rebuilt from the forms and items already in that file, and the
Method page's table of rule commits (--rules-table) from it.
Everything is fetched and checked before the first file is written. The change report says what is new; --pr-body also
writes it as Markdown, only when there is something new (the data-update job, #205, opens a PR from it).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple
from urllib.error import HTTPError

from python.analytics.calc_master import SCHEMA_VERSION as CALC_SCHEMA
from python.analytics.calc_master import RULES_TABLE, regulation_entries, rules_table, seen_forms
from python.analytics.export_web import SCHEMA_VERSION
from python.analytics.regulation_registry import REGISTRY_PATH, parse_registry
from python.analytics.regulation_sources import RULES_DIR, parse_rules
from python.analytics.regulation_updates import (Proposals, RuleUpdates, add_entries, format_names, proposals,
                                                 rule_changes, rule_updates, showdown_head)
from python.analytics.smogon_spreads import BASE_URL, download, fetch_chaos
from python.analytics.smogon_usage import (CUTOFF, file_name, invariants, load_names, manifest_entries, unnamed,
                                           usage_payload)
from python.crawl_data.data_regulation_rules import rule_text

Fetcher = Callable[[str], bytes]
CONFIG = REGISTRY_PATH.parent
FLAGS = "regulation_flags.json"
EXTENDABLE = (8, 9)     # schema 9 only adds datasets.smogon_usage to schema 8


class RefreshError(RuntimeError):
    """The output directory is not one refresh can extend."""


class ChangeReport(NamedTuple):
    new_months: list[tuple[str, str]]   # (regulation, YYYY-MM) not in the manifest before this run
    not_published: list[str]            # regulations whose format Smogon has no month of
    gaps: dict[str, list[str]]          # regulation -> months without a file, between two months that have one
    no_statistics: list[str]            # months whose folder is on Smogon without statistics (yet), for any format
    unnamed: list[str]                  # item / move ids of the new months without a PokéAPI name
    rules: RuleUpdates
    rule_changes: dict[str, list[str]]  # regulation whose calc_master.json entry changed -> what, one line per list
    proposals: Proposals
    old_flags: dict[str, dict]          # the flags before this run

    @property
    def flags(self) -> dict[str, dict]:
        return self.rules.flags

    @property
    def changed(self) -> bool:
        """Whether a committed file changed."""
        return bool(self.new_months or self.rules.files or self.rule_changes or self.proposals.entries
                    or self.flags != self.old_flags)

    def summary(self) -> str:
        lines = [f"new Smogon usage month: {reg} {month}" for reg, month in self.new_months] or ["no new Smogon usage month"]
        lines += [f"not published by Smogon at cutoff {CUTOFF}: {reg}" for reg in self.not_published]
        lines += [f"months not published by Smogon at cutoff {CUTOFF}, {reg}: {', '.join(m)}" for reg, m in self.gaps.items()]
        if self.no_statistics:
            lines.append("no statistics on Smogon yet: " + ", ".join(self.no_statistics))
        if self.unnamed:
            lines.append("needs local PokéAPI refresh (item / move ids without a name): " + ", ".join(self.unnamed))
        return "\n".join(lines + self._rule_lines() + self._proposal_lines())

    def _rule_lines(self) -> list[str]:
        lines = [line for changes in self.rule_changes.values() for line in changes]
        lines += [f"rule file written, no change in the dropdowns: {reg}" for reg in self.rules.files
                  if not self.rule_changes.get(reg)]
        for reg, flag in self.flags.items():
            lines.append(f"needs local PokéAPI refresh, rules of {reg} not updated (steps: README, Data update job): "
                         + ", ".join(flag["names"])
                         if "names" in flag else f"rules of {reg} not read: {flag['error']}")
        lines += [f"flag resolved: {reg}" for reg in self.old_flags if reg not in self.flags]
        if self.rules.no_source:
            lines.append("no rule file and no longer on Pokémon Showdown: " + ", ".join(self.rules.no_source)
                         + " (run python.crawl_data.data_regulation_rules with an older commit)")
        return lines

    def _proposal_lines(self) -> list[str]:
        lines = [f"new regulation proposed in regulations.json, not active (confirm game, label and Smogon format): "
                 f"{e['id']} = {e['label']}, {e['game']}, {e['usage_format']}" for e in self.proposals.entries]
        lines += [f"new format of a game the registry does not list: {name}" for name in self.proposals.no_game]
        lines += [f"unknown format on Smogon, add it to regulations.json by hand: {f}" for f in self.proposals.smogon_only]
        return lines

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
    _write_text(path, json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False))


def _write_text(path: Path, text: str) -> None:
    """Writes only a changed file, through a temporary one: a stopped run leaves the old file or the new one."""
    body = text.encode("utf-8")
    if not path.exists() or path.read_bytes() != body:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(body)
        tmp.replace(path)


def _json_file(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def refresh(out: Path, raw: Path, fetcher: Fetcher = download, config: Path = CONFIG,
            table: Path = RULES_TABLE) -> ChangeReport:
    """Adds the missing Smogon usage months of each regulation to the web data under `out` (`raw` caches the downloads) and
    brings the rules, `regulations[]` of calc_master.json the registry under `config` and the
    Method page's rules `table` up to date."""
    manifest_path = out / "manifest.json"
    manifest = _json_file(manifest_path)
    if manifest.get("schema_version") not in EXTENDABLE:
        raise RefreshError(f"{manifest_path}: schema {manifest.get('schema_version')}, expected one of {EXTENDABLE}; "
                           "run python.analytics.export_web first")
    calc = _json_file(out / "calc_master.json")
    if calc.get("schema_version") != CALC_SCHEMA:
        raise RefreshError(f"{out / 'calc_master.json'}: schema {calc.get('schema_version')}, expected {CALC_SCHEMA}; "
                           "run python.analytics.calc_master first")
    registry_text = (config / REGISTRY_PATH.name).read_text(encoding="utf-8")
    registry = parse_registry(json.loads(registry_text))
    rules_dir = config / RULES_DIR.name
    committed = {p.stem: _json_file(p) for p in sorted(rules_dir.glob("*.json"))}
    old_flags = _json_file(config / FLAGS)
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
    commit, read = showdown_head(fetcher)
    formats = format_names(read)
    rules = rule_updates(read, commit, formats, registry, committed, calc, names, dt.date.today().isoformat())
    published_ids = {m.group(1) for links in listings.values() for link in links
                     if (m := re.fullmatch(rf"(.+)-{CUTOFF}\.json", link))}
    proposed = proposals(formats, published_ids, registry)
    new_registry_text = add_entries(registry_text, proposed.entries)
    new_calc = _with_rules(calc, out, {**committed, **rules.files})
    for p in payloads:
        broken = [name for name, ok in invariants(p).items() if not ok]
        if broken:
            raise RefreshError(f"{p['regulation']} {p['month']}: {', '.join(broken)} does not hold; nothing written")
    for p in payloads:
        _write_changed(out / file_name(p["regulation"], p["month"]), p)
    for reg, rule in rules.files.items():
        _write_text(rules_dir / f"{reg}.json", rule_text(rule))
    if new_calc != calc:
        _write_changed(out / "calc_master.json", new_calc)
        _write_text(table, rules_table(new_calc["regulations"]))
    if rules.flags != old_flags:
        _write_text(config / FLAGS, json.dumps(rules.flags, ensure_ascii=False, indent=1) + "\n")
    if proposed.entries:
        _write_text(config / REGISTRY_PATH.name, new_registry_text)
    manifest["schema_version"] = SCHEMA_VERSION
    # new = not listed before, so a month whose run stopped before the manifest was written is still reported
    listed = {e["path"] for e in manifest["datasets"].get("smogon_usage", [])}
    manifest["datasets"]["smogon_usage"] = manifest_entries(out)
    new = [e for e in manifest["datasets"]["smogon_usage"] if e["path"] not in listed]
    flagged = {i for e in new for i in unnamed(json.loads((out / e["path"]).read_text(encoding="utf-8")))}
    _write_changed(manifest_path, manifest)
    return ChangeReport([(e["regulation"], e["month"]) for e in new], not_published, gaps, no_statistics,
                        sorted(flagged), rules, rule_changes(calc, new_calc), proposed, old_flags)


def _with_rules(calc: dict, out: Path, rules: dict[str, dict]) -> dict:
    """`calc` (calc_master.json) with `regulations[]` rebuilt from its own forms and items and the rule files `rules`."""
    regulations = [{"id": r["id"], "label": r["label"], "poke_ids": seen_forms(out, r["id"])} for r in calc["regulations"]]
    parsed = {r["id"]: parse_rules(rules[r["id"]], r["id"]) if r["id"] in rules else None for r in regulations}
    return {**calc, "regulations": regulation_entries(calc["forms"], calc["items"], regulations, parsed)}


def main(argv=None, fetcher: Fetcher = download) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("web/public/data"))
    ap.add_argument("--raw", type=Path, default=Path("data/raw/smogon"))
    ap.add_argument("--pr-body", type=Path, help="write the change report here as Markdown when something is new")
    ap.add_argument("--config", type=Path, default=CONFIG,
                    help="folder of regulations.json, regulation_rules/ and regulation_flags.json")
    ap.add_argument("--rules-table", type=Path, default=RULES_TABLE, help="the Method page's rules table")
    args = ap.parse_args(argv)
    report = refresh(args.out, args.raw, fetcher, args.config, args.rules_table)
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
