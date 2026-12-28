"""Learnsets from Pokémon Showdown for the forms PokéAPI has none of in a game (#231, ADR-028: an exception to "PokéAPI =
mechanics") -> python/analytics/showdown_learnsets/<version group>.json (committed; read by calc_master).

    python -m python.crawl_data.data_showdown_learnsets                 # Pokémon Champions

PokéAPI stays the primary source: only a form that an active regulation of the game allows, and that has no PokéAPI
learnset in that game (its own or its default form's), gets one here. One set per game, read at the commit and mod of
the newest active regulation's rule file (data_regulation_rules, run first); the run fails when an older active
regulation that allows the form teaches it other moves, as one set would then be wrong.
A form without its own Showdown entry takes its base species' only when it is a Mega, a cosmetic form or a form of the
same typing and base stats, and `from` names that form; a regional form never does. The game's mod is read alone: a
form it lacks never gets the learnset of Showdown's base data (Scarlet / Violet and older games).
Prints the forms whose damaging moves differ between the two sources (PokéAPI wins, nothing is written for them). An
unknown form or move name fails the run and nothing is written. Files are cached under data/showdown/<commit>/. Nothing
runs on import, nothing downloaded is executed, MySQL is not used.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
from pathlib import Path
from typing import Callable, NamedTuple

import pandas as pd

from python.analytics.dim_tables import parse_regulation
from python.analytics.regulation_registry import REGISTRY
from python.analytics.regulation_sources import (LEARNSETS_DIR, LEARNSETS_SCHEMA, MEGA_FORM, RULES_DIR,
                                                 SHOWDOWN_LEARNSET_GROUPS, learnset_name, load_rules, version_group)
from python.crawl_data.data_regulation_rules import (CACHE, REPO, Read, cached_reader, load_rule_overrides, merged_table,
                                                     mod_chain, showdown_id, source_table)
from python.crawl_data.showdown_ts import ShowdownDataError
from python.data_quality.pokemon_name_mapping import load_overrides, normalize_name

log = logging.getLogger(__name__)


class Learnset(NamedTuple):
    source: str               # PokéAPI name of the form whose Showdown learnset this is
    moves: frozenset[str]     # PokéAPI move names


class PokeApi(NamedTuple):
    """The crawled PokéAPI names and learnsets this job compares with."""
    default_form: dict[str, str]          # form -> its species' default form
    moves: dict[str, str]                 # Showdown move id -> PokéAPI move name
    status: frozenset[str]                # names of the status moves
    learnsets: dict[str, frozenset[str]]  # form -> moves in the game


class Regulation(NamedTuple):
    id: str
    forms: frozenset[str]                 # allowed forms, Megas included
    learnset: Callable[[str], "Learnset | None"]


def read_pokeapi(master: Path, group: str) -> PokeApi:
    stats = pd.read_csv(master / "stats_raw.csv", usecols=["poke_id", "pokemon", "species_id"])
    names = dict(zip(stats["poke_id"].astype("int64"), stats["pokemon"].astype(str)))
    default = {str(n): names[int(s)] for n, s in zip(stats["pokemon"], stats["species_id"]) if int(s) in names}
    moves = pd.read_csv(master / "move_raw.csv", usecols=["move_id", "move_name", "damage_class_id"])
    classes = pd.read_csv(master / "data_damage_class.csv")
    status = set(classes.loc[classes["damage_class"] == "status", "damage_class_id"])
    move_names = dict(zip(moves["move_id"].astype("int64"), moves["move_name"].astype(str)))
    learned: dict[str, set[str]] = {}
    rows = pd.read_csv(master / f"{learnset_name(group)}.csv", usecols=["pokemon_id", "move_id"])
    unnamed = sorted(set(rows["pokemon_id"].astype("int64")) - names.keys())
    if unnamed:                        # crawled after stats_raw.csv; an allowed form without a name still fails in build
        log.warning("learnset rows of poke_ids missing from stats_raw.csv, skipped: %s", unnamed)
        rows = rows[~rows["pokemon_id"].isin(unnamed)]
    for pid, mid in zip(rows["pokemon_id"].astype("int64"), rows["move_id"].astype("int64")):
        learned.setdefault(names[int(pid)], set()).add(move_names[int(mid)])
    return PokeApi(default, {showdown_id(n): n for n in move_names.values()},
                   frozenset(moves.loc[moves["damage_class_id"].isin(status), "move_name"].astype(str)),
                   {f: frozenset(m) for f, m in learned.items()})


def learnset_reader(read: Read, mod: str, moves: dict[str, str]) -> Callable[[str], "Learnset | None"]:
    """PokéAPI form name -> its learnset in `mod`, None when Showdown has none for it. See the module docstring."""
    chain = mod_chain(read, mod)
    table: dict[str, dict] = {}
    for folder in chain[1:]:                       # never chain[0], the base data: that is another game
        for key, entry in source_table(read, f"{folder}/learnsets.ts", "Learnsets").items():
            table[key] = entry or {}
    if not table:
        raise ShowdownDataError(f"mod {mod!r} has no learnsets of its own")
    dex = merged_table(read, chain, "pokedex.ts", "Pokedex")
    overrides = {**load_overrides(), **load_rule_overrides()["pokemon"]}

    def name(showdown_name: str) -> str:
        return overrides.get(showdown_name, normalize_name(showdown_name))

    entries: dict[str, list[tuple[str, str | None]]] = {}    # form -> (its key, the key it may borrow from)
    for key, entry in dex.items():
        base = showdown_id(entry.get("baseSpecies", entry["name"]))
        same = base != key and base in dex and (
            MEGA_FORM.search(name(entry["name"])) or
            (entry.get("types"), entry.get("baseStats")) == (dex[base].get("types"), dex[base].get("baseStats")))
        entries.setdefault(name(entry["name"]), []).append((key, base if same else None))
        for cosmetic in entry.get("cosmeticFormes", []):
            entries.setdefault(name(cosmetic), []).append((showdown_id(cosmetic), key))

    def moves_of(key: str | None) -> frozenset[str] | None:
        ids = table.get(key, {}).get("learnset")
        if not ids:
            return None
        unknown = sorted(set(ids) - moves.keys())
        if unknown:
            raise ShowdownDataError(f"{key}: moves without a PokéAPI name in move_raw.csv: {unknown}")
        return frozenset(moves[m] for m in ids)

    def learnset(form: str) -> Learnset | None:
        if form not in entries:
            raise ShowdownDataError(f"{form!r} has no Pokédex entry on Showdown (add it to the overrides)")
        found = {Learnset(form, m) for key, _ in entries[form] if (m := moves_of(key))}
        found = found or {Learnset(name(dex[base]["name"]), m) for _, base in entries[form] if (m := moves_of(base))}
        if len(found) > 1:
            raise ShowdownDataError(f"{form!r} stands for several Showdown forms with different learnsets")
        return next(iter(found), None)
    return learnset


def build(regulations: list[Regulation], pokeapi: PokeApi) -> dict[str, Learnset]:
    """The learnsets PokéAPI lacks, by form, for `regulations` of one game, oldest first (the last one is the source)."""
    unknown = sorted({f for r in regulations for f in r.forms} - pokeapi.default_form.keys())
    if unknown:
        raise ShowdownDataError(f"allowed forms missing from stats_raw.csv: {unknown}")
    needed = sorted({f for r in regulations for f in r.forms
                     if f not in pokeapi.learnsets and pokeapi.default_form[f] not in pokeapi.learnsets})
    out = {f: regulations[-1].learnset(f) for f in needed}
    missing = [f for f, found in out.items() if found is None]
    if missing:
        raise ShowdownDataError(f"no learnset on PokéAPI or Showdown for: {missing}")
    changed = [f"{f} ({r.id})" for r in regulations[:-1] for f in needed if f in r.forms and r.learnset(f) != out[f]]
    if changed:
        raise ShowdownDataError(f"learnsets that differ from {regulations[-1].id}'s, so one set per game would be wrong: {changed}")
    return out


def differences(regulation: Regulation, pokeapi: PokeApi) -> tuple[int, dict[str, tuple[list[str], list[str]]]]:
    """(non-Mega forms with a learnset in both sources, form -> damaging moves (only PokéAPI, only Showdown))."""
    n, out = 0, {}
    for form in sorted(regulation.forms & pokeapi.learnsets.keys()):
        found = None if MEGA_FORM.search(form) else regulation.learnset(form)
        if found is None:
            continue
        n += 1
        ours, theirs = pokeapi.learnsets[form] - pokeapi.status, found.moves - pokeapi.status
        if ours != theirs:
            out[form] = (sorted(ours - theirs), sorted(theirs - ours))
    return n, out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version-group", choices=sorted(SHOWDOWN_LEARNSET_GROUPS), default="champions")
    ap.add_argument("--master", type=Path, default=Path("data/raw"), help="the PokéAPI crawl")
    ap.add_argument("--rules", type=Path, default=RULES_DIR)
    ap.add_argument("--cache", type=Path, default=CACHE)
    ap.add_argument("--out", type=Path, default=LEARNSETS_DIR)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    pokeapi = read_pokeapi(args.master, args.version_group)
    ids = sorted((r.id for r in REGISTRY.regulations if r.active and version_group(r.id) == args.version_group),
                 key=lambda i: parse_regulation(i)[1:3])
    regulations, source = [], {}
    for rid in ids:
        rules = load_rules(rid, args.rules)
        if rules is None:
            ap.error(f"{rid} has no rule file: run python.crawl_data.data_regulation_rules first")
        source = json.loads((args.rules / f"{rid}.json").read_text(encoding="utf-8"))["source"]
        regulations.append(Regulation(rid, rules.forms | rules.mega_forms,
                                      learnset_reader(cached_reader(source["commit"], args.cache), source["mod"], pokeapi.moves)))
    found = build(regulations, pokeapi)
    doc = {"schema_version": LEARNSETS_SCHEMA, "version_group": args.version_group,
           "source": {"repository": f"https://github.com/{REPO}", "commit": source["commit"], "mod": source["mod"],
                      "regulation": ids[-1], "retrieved": dt.date.today().isoformat()},
           "forms": {f: {"from": ls.source, "moves": sorted(ls.moves)} for f, ls in found.items()}}
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / f"{args.version_group}.json"
    target.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{target}: {len(found)} forms without a PokéAPI {args.version_group} learnset, mod {source['mod']} @ {source['commit'][:12]}")
    print(f"  from another form: {[f'{f} <- {ls.source}' for f, ls in found.items() if ls.source != f]}")
    for r in regulations:
        n, diff = differences(r, pokeapi)
        print(f"  {r.id}: {len(r.forms & found.keys())} of its forms use Showdown; damaging moves differ for {len(diff)} of "
              f"{n} non-Mega forms with both sources (PokéAPI kept)")
    for form, (ours, theirs) in diff.items():
        print(f"    {form}: only PokéAPI {ours}, only Showdown {theirs}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
