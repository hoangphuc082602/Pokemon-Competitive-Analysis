"""Legality rules and new regulations of the data-update job (#210, ADR-026). Used by python.analytics.refresh; reads only
Pokémon Showdown's repository at the head of its main branch and committed files, writes nothing itself.

rule_updates   the rule file (data_regulation_rules, #147) of every registered regulation whose format is in Showdown's
               config/formats.ts. Showdown removes a format some time after its regulation ends: its rule file then stays
               as it is. A file whose rules are the same keeps the commit it was read from.
               A regulation is flagged, and nothing of it is written, when a name has no PokéAPI name in smogon_names.json,
               when its rules newly allow a form or item that calc_master.json lacks, or when its rules cannot be read.
               Forms already allowed by the committed file but not exported (never seen in the replays) are no flag, nor
               are battle-only and cosmetic forms: their base form stands for them.
proposals      a registry entry (`active`: false) for each "VGC <year> Reg <X>" format the registry lacks, of the newest
               season of its Game or later: older formats were left out on purpose. The owner confirms Game and label by
               reviewing the pull request. A format of no listed Game, or known from Smogon only, is named, never added.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable
from typing import NamedTuple
from urllib.error import HTTPError

from python.analytics.dim_tables import parse_regulation
from python.analytics.regulation_registry import Registry, parse_registry
from python.crawl_data.data_regulation_rules import RAW_URL, REPO, SHA, Read, UnknownNames, build, showdown_id
from python.crawl_data.showdown_ts import ShowdownDataError, read_table

HEAD_URL = f"https://api.github.com/repos/{REPO}/commits/master"
FORMATS_FILE = "config/formats.ts"
BO3 = " (Bo3)"
MAIN = ("forms", "mega_forms", "items")     # not secondary_forms: a battle-only or cosmetic form has its base form
_VGC_NAME = re.compile(r"\[Gen \d+[^\]]*\] VGC (\d{4}) Reg [A-Z0-9-]+")
_VGC_ID = re.compile(r"(gen\d+[a-z]*vgc(\d{4})reg[a-z]+?)(?:bo3)?")


class RuleUpdates(NamedTuple):
    files: dict[str, dict]          # regulation -> content of its new or changed rule file
    flags: dict[str, dict]          # regulation -> {"names": [...]} or {"error": "..."}: not updated
    no_source: list[str]            # regulations without a rule file whose format Showdown no longer has


class Proposals(NamedTuple):
    entries: list[dict]             # regulations.json entries
    no_game: list[str]              # Showdown format names whose Game the registry does not list
    smogon_only: list[str]          # Smogon format ids that match no registered or proposed regulation


def showdown_head(fetcher: Callable[[str], bytes]) -> tuple[str, Read]:
    """(commit, reader of its files): the head of Showdown's main branch, each file downloaded once."""
    commit = json.loads(fetcher(HEAD_URL))["sha"]
    if not SHA.fullmatch(commit):
        raise ShowdownDataError(f"{HEAD_URL}: {commit!r} is no commit")
    texts: dict[str, str | None] = {}

    def read(path: str) -> str | None:
        if path not in texts:
            try:
                texts[path] = fetcher(RAW_URL.format(commit=commit, path=path)).decode("utf-8")
            except HTTPError as e:
                if e.code != 404:
                    raise
                texts[path] = None          # the mod does not override that table
        return texts[path]
    return commit, read


def format_names(read: Read) -> list[str]:
    text = read(FORMATS_FILE)
    if text is None:
        raise ShowdownDataError(f"{FORMATS_FILE} not found")
    return [f["name"] for f in read_table(text, "Formats") if isinstance(f, dict) and "name" in f]


def _content(rule: dict) -> dict:
    return {k: v for k, v in rule.items() if k != "source"}


def rule_updates(read: Read, commit: str, formats: Iterable[str], registry: Registry, committed: dict[str, dict],
                 doc: dict, names: dict[str, dict[str, str]], today: str) -> RuleUpdates:
    """`committed`: regulation -> its rule file; `doc`: calc_master.json; `names`: smogon_names.json. See the module
    docstring."""
    pokemon, items = set(names["pokemon"].values()), set(names["items"].values())
    exported = {f["form"] for f in doc["forms"]} | {i["name"] for i in doc["items"]}
    on_showdown = {showdown_id(n) for n in formats}
    files, flags, no_source = {}, {}, []
    for reg in registry.regulations:
        before = committed.get(reg.id)
        if showdown_id(reg.id) not in on_showdown:
            if before is None:
                no_source.append(reg.id)
            continue
        try:
            rule, _ = build(read, reg.id, commit, pokemon, items, today)
        except UnknownNames as e:
            flags[reg.id] = {"names": sorted(e.names)}
            continue
        except ShowdownDataError as e:
            flags[reg.id] = {"error": str(e)}
            continue
        if before is not None and _content(before) == _content(rule):
            continue
        missing = _allowed(rule, MAIN) - _allowed(before, (*MAIN, "secondary_forms")) - exported
        if missing:
            flags[reg.id] = {"names": sorted(missing)}
        else:
            files[reg.id] = rule
    return RuleUpdates(files, flags, no_source)


def _allowed(rule: dict | None, keys: tuple[str, ...]) -> set[str]:
    """The names under `keys` of a rule file."""
    return set() if rule is None else {name for key in keys for name in rule[key]}


def proposals(formats: list[str], smogon_formats: Iterable[str], registry: Registry) -> Proposals:
    """`smogon_formats`: the format ids in Smogon's listings. See the module docstring."""
    def plain(fmt: str) -> str:                                 # Smogon wrote Reg D 2023 "regulationd"
        return showdown_id(fmt).replace("regulation", "reg")

    def newest_season(rid: str) -> int:
        """Of the Game of `rid`; of every Game when the registry has no regulation of it."""
        years = [(r.game == registry.game_of(rid), parse_regulation(r.id)[1]) for r in registry.regulations]
        return max([y for same, y in years if same] or [y for _, y in years])

    known = {plain(r.id) for r in registry.regulations} | {
        plain(f) for r in registry.regulations for f, _ in r.spread_sources}
    smogon = {}
    for fmt in sorted(smogon_formats):
        if m := _VGC_ID.fullmatch(plain(fmt)):
            smogon.setdefault(m[1], (fmt.removesuffix("bo3"), int(m[2])))
    entries, no_game = [], []
    for name in formats:
        m = _VGC_NAME.fullmatch(name)
        if not m or plain(name) in known:
            continue
        rid = re.sub(r"[^a-z0-9-]", "", name.lower())
        game = registry.game_of(rid)
        if int(m[1]) < newest_season(rid):
            continue
        known.add(plain(name))
        if game is None:
            no_game.append(name)
            continue
        ladder = showdown_id(name)
        entries.append({"id": rid, "label": parse_regulation(rid)[3], "game": game.name, "active": False,
                        "replay_formats": [ladder, ladder + "bo3"] if name + BO3 in formats else [ladder],
                        "rules_format": name, "spread_sources": [],
                        "usage_format": smogon.get(plain(name), (ladder,))[0]})
    only = [fmt for key, (fmt, year) in smogon.items() if key not in known and year >= newest_season(key)]
    return Proposals(entries, no_game, only)


def add_entries(text: str, entries: list[dict]) -> str:
    """regulations.json (`text`) with `entries` at the end of its regulations, one line each, other lines untouched."""
    if not entries:
        return text
    head, end, tail = text.rpartition("}\n ]")
    if not end:
        raise ValueError("regulations.json does not end with one regulation per line")
    lines = "".join(f",\n  {json.dumps(e, ensure_ascii=False)}" for e in entries)
    out = f"{head}}}{lines}\n ]{tail}"
    parse_registry(json.loads(out))                             # RegistryError instead of a file the next run cannot read
    return out


def rule_changes(before: dict, after: dict) -> dict[str, list[str]]:
    """What changed for the dropdowns between the `regulations[]` of two calc_master.json documents:
    regulation -> one line per changed list (none when only the source commit or `forms` changed)."""
    names = {f["poke_id"]: f["form"] for f in after["forms"]}
    old = {r["id"]: r for r in before["regulations"]}
    changes = {}
    for r in after["regulations"]:
        if r == old[r["id"]]:
            continue
        lines = changes[r["id"]] = []
        for key, label in (("allowed_forms", "Pokémon"), ("mega_forms", "Mega forms"), ("items", "items")):
            a, b = ({names.get(x, x) for x in reg.get(key) or []} for reg in (old[r["id"]], r))
            parts = [f"{verb} {', '.join(sorted(s))}" for verb, s in (("added", b - a), ("removed", a - b)) if s]
            if parts:
                lines.append(f"rules of {r['id']}, {label}: {'; '.join(parts)}")
    return changes
