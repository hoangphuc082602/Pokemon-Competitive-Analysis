"""Rules of a VGC regulation from Pokémon Showdown (#147, ADR-024): the Pokémon forms, items, Mega forms and Mega
Stones it allows -> python/analytics/regulation_rules/<regulation>.json (committed; read by regulation_sources).

    python -m python.crawl_data.data_regulation_rules --regulation gen9championsvgc2026regm-a \
        --commit 81c39fb3facd0c82bc6753295b2b079190fa3e6f
    python -m python.crawl_data.data_regulation_rules --regulation gen9championsvgc2026regm-a    # again, same commit

--commit is the full SHA of smogon/pokemon-showdown to read (default: the one in the existing rule file). Showdown
drops a format once its regulation ends: pin the parent of the commit that removed it (docs 04-WORKFLOWS.md). The few
source files are cached under data/showdown/<commit>/, so an interrupted run resumes. Nothing runs on import, nothing
downloaded is executed (python/crawl_data/showdown_ts.py), MySQL is not used.

Legality, as Showdown's team validator decides it for these formats: an entry is out when its isNonstandard is set
after merging the base data with each mod of the format's chain, or when the Flat Rules / format banlist names it or
its tag (Mythical, Restricted Legendary...), unless the format lists that tag in `restricted` (allowed, capped per
team). A Mega needs its base form, its stone and its own entry allowed. `tier` plays no part. Names become PokéAPI
names through regulation_rule_overrides.csv, showdown_overrides.csv, then normalisation.
The run fails, and writes nothing, on a rule, ban or name it does not know: no VGC format bans a move or an ability,
so such a ban (or an unmapped Pokémon / item) stops here instead of being ignored.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import re
import time
from pathlib import Path
from typing import Callable

import pandas as pd
import requests

from python.analytics.regulation_sources import MEGA_FORM, RULES_DIR, RULES_SCHEMA, version_group
from python.crawl_data.showdown_ts import ShowdownDataError, read_table
from python.data_quality.pokemon_name_mapping import load_overrides, normalize_name

log = logging.getLogger(__name__)
REPO = "smogon/pokemon-showdown"
RAW_URL = f"https://raw.githubusercontent.com/{REPO}/{{commit}}/{{path}}"
CACHE = Path("data/showdown")
OVERRIDES = Path(__file__).resolve().parents[1] / "data_quality" / "regulation_rule_overrides.csv"
SHA = re.compile(r"[0-9a-f]{40}")
GEN = 9
TAGS = frozenset({"Mythical", "Restricted Legendary", "Sub-Legendary", "Paradox"})   # species tags a banlist may name
# Rules of the project's formats that ban nothing by themselves (a cap per team, the timer, team sheets, the level).
# Flat Rules is read from the data; any other rule may restrict the Pokémon or items, so it stops the run.
NEUTRAL_RULES = frozenset({"VGC Timer", "Open Team Sheets", "Force Open Team Sheets", "Best of = 3",
                           "!! Adjust Level = 50", "Min Source Gen = 9", "Limit One Restricted", "Limit Two Restricted"})
Read = Callable[[str], "str | None"]     # path in the Showdown repo -> text, None when the commit has no such file


class UnknownNames(ShowdownDataError):
    """Pokémon, Megas or items of the rules (`names`, Showdown's) without a PokéAPI name."""

    def __init__(self, names: list[str]):
        super().__init__(f"{len(names)} names without a PokéAPI name in the crawled data (crawl newer data or "
                         f"add them to {OVERRIDES.name}): {names}")
        self.names = names


def showdown_id(name: str) -> str:
    """Showdown's toID: "Charizard-Mega-X" -> "charizardmegax"."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


# ---------------------------------------------------------------- source files
def cached_reader(commit: str, cache: Path = CACHE, get: Callable = requests.get, retries: int = 4,
                  backoff: float = 1.0) -> Read:
    """Reads files of REPO at `commit`, each downloaded once into cache/<commit>/ (an empty <file>.missing marks a
    404: the mod does not override that table). Server errors and timeouts are retried."""
    def read(path: str) -> str | None:
        target = Path(cache) / commit / path
        missing = target.with_name(target.name + ".missing")
        if target.exists():
            return target.read_text(encoding="utf-8")
        if missing.exists():
            return None
        for attempt in range(retries + 1):
            try:
                res = get(RAW_URL.format(commit=commit, path=path), timeout=60)
                if res.status_code != 404:
                    res.raise_for_status()
                break
            except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as e:
                if attempt == retries or (isinstance(e, requests.HTTPError) and res.status_code < 500 and res.status_code != 429):
                    raise
                log.info("%s: %s, retry", path, e)
                time.sleep(backoff * 2 ** attempt)
        target.parent.mkdir(parents=True, exist_ok=True)
        if res.status_code == 404:
            missing.touch()
            return None
        partial = target.with_name(target.name + ".part")     # an interrupted write is never taken for the file
        partial.write_bytes(res.content)
        partial.replace(target)
        return target.read_text(encoding="utf-8")
    return read


def source_table(read: Read, path: str, name: str, required: bool = False) -> dict:
    text = read(path)
    if text is None:
        if required:
            raise ShowdownDataError(f"{path} not found at this commit")
        return {}
    return read_table(text, name)


def mod_chain(read: Read, mod: str) -> list[str]:
    """Data folders from the base data to the mod of the format. The current generation's mod (gen9) has no folder."""
    chain: list[str] = []
    while mod and mod != f"gen{GEN}":
        folder = f"data/mods/{mod}"
        if folder in chain:
            raise ShowdownDataError(f"mod {mod!r} inherits from itself")
        chain.append(folder)
        mod = source_table(read, f"{folder}/scripts.ts", "Scripts", required=True).get("inherit")
    return ["data", *reversed(chain)]


def merged_table(read: Read, chain: list[str], file: str, name: str) -> dict:
    """A table after every mod: null deletes an entry, `inherit: true` merges over the parent's, else it replaces it."""
    out = source_table(read, f"{chain[0]}/{file}", name, required=True)
    for folder in chain[1:]:
        parent, out = out, dict(out)
        for key, entry in source_table(read, f"{folder}/{file}", name).items():
            if entry is None:
                out.pop(key, None)
            elif entry.get("inherit"):
                if key not in parent:
                    raise ShowdownDataError(f"{folder}/{file}: {key} inherits from no parent entry")
                out[key] = {**parent[key], **{k: v for k, v in entry.items() if k != "inherit"}}
            else:
                out[key] = entry
    return out


def _format(read: Read, regulation: str) -> dict:
    wanted = showdown_id(regulation)
    found = [f for f in source_table(read, "config/formats.ts", "Formats", required=True)
             if isinstance(f, dict) and showdown_id(str(f.get("name", ""))) == wanted]
    if len(found) != 1:
        raise ShowdownDataError(f"{len(found)} formats for {regulation!r} in config/formats.ts at this commit, expected 1 "
                                "(removed? pin the parent of the commit that removed it)")
    return found[0]


# ---------------------------------------------------------------- legality
def extract(read: Read, regulation: str) -> dict:
    """What the regulation's Showdown format allows, in Showdown names. See the module docstring."""
    fmt = _format(read, regulation)
    unknown = set(fmt.get("ruleset", [])) - NEUTRAL_RULES - {"Flat Rules"}
    if unknown or "Flat Rules" not in fmt.get("ruleset", []):
        raise ShowdownDataError(f"{fmt['name']}: rules this job does not know (or no Flat Rules): {sorted(unknown)}")
    if fmt.get("unbanlist"):      # would lift bans one name at a time; no VGC format does, so it is not guessed
        raise ShowdownDataError(f"{fmt['name']}: unbanlist is not modelled: {fmt['unbanlist']}")
    chain = mod_chain(read, fmt["mod"])
    species = merged_table(read, chain, "pokedex.ts", "Pokedex")
    flags = merged_table(read, chain, "formats-data.ts", "FormatsData")
    items = merged_table(read, chain, "items.ts", "Items")
    flat = merged_table(read, chain, "rulesets.ts", "Rulesets")["flatrules"]

    allowed_tags = fmt.get("restricted", [])
    bans = sorted({*flat.get("banlist", []), *fmt.get("banlist", [])} - set(allowed_tags))
    item_ids = {v["name"]: k for k, v in items.items()}
    species_names = {v["name"] for v in species.values()}
    unresolved = [b for b in bans + allowed_tags if b not in TAGS and b not in item_ids and b not in species_names]
    if unresolved:
        raise ShowdownDataError(f"{fmt['name']}: banlist / restricted names that are no known tag, Pokémon or item "
                                f"(moves and abilities are not modelled): {unresolved}")
    banned = set(bans)

    ok_items = {k for k, v in items.items()
                if not v.get("isNonstandard") and v.get("gen", 0) <= GEN and v["name"] not in banned}

    def base(entry: dict) -> dict:
        return species[showdown_id(entry.get("baseSpecies", entry["name"]))]

    def tags(entry: dict) -> set[str]:
        return set(entry.get("tags") or base(entry).get("tags") or [])

    def allowed(key: str) -> bool:
        if key not in species:
            raise ShowdownDataError(f"{key!r} (a battle-only or Mega form) has no Pokédex entry")
        entry = species[key]
        if flags.get(key, {}).get("isNonstandard") or entry.get("isNonstandard"):
            return False
        # a banlist's bare species name bans every form, a form's name that form only
        return not (tags(entry) & banned or entry["name"] in banned or base(entry)["name"] in banned)

    def has_required_item(entry: dict) -> bool:
        required = entry.get("requiredItems") or ([entry["requiredItem"]] if entry.get("requiredItem") else [])
        return not required or any(item_ids.get(name) in ok_items for name in required)

    def is_mega(entry: dict) -> bool:
        return "Mega" in entry.get("forme", "").split("-") or entry.get("forme") == "Primal"

    real = {k: v for k, v in species.items() if v.get("num", 0) > 0 and not is_mega(v)}
    forms = {k for k, v in real.items() if "battleOnly" not in v and not v.get("isCosmeticForme")
             and allowed(k) and has_required_item(v)}
    battle_only = []
    for k, v in real.items():
        if "battleOnly" in v:
            origins = v["battleOnly"] if isinstance(v["battleOnly"], list) else [v["battleOnly"]]
            if any(showdown_id(o) in forms for o in origins) and allowed(k) and has_required_item(v):
                battle_only.append(v["name"])
    cosmetic = {c for k in forms for c in species[k].get("cosmeticFormes", [])
                if showdown_id(c) not in forms and c not in banned}

    megas, stones = {}, set()
    for k in ok_items:
        stone = items[k].get("megaStone")
        if not stone:
            continue
        pairs = stone if isinstance(stone, dict) else {items[k]["megaEvolves"]: stone}   # a string before 2026
        for origin, mega in pairs.items():
            if showdown_id(origin) in forms and allowed(showdown_id(mega)):
                megas[mega] = items[k]["name"]
                stones.add(k)
    restricted = [species[k]["name"] for k in forms if tags(species[k]) & set(fmt.get("restricted", []))]
    return {"format": fmt["name"], "mod": fmt["mod"], "bans": bans,
            "forms": sorted(species[k]["name"] for k in forms), "battle_only": sorted(battle_only),
            "cosmetic": sorted(cosmetic), "restricted": sorted(restricted),
            "items": sorted(items[k]["name"] for k in ok_items), "megas": dict(sorted(megas.items())),
            "mega_stones": sorted(items[k]["name"] for k in stones)}


# ---------------------------------------------------------------- PokéAPI names
def load_rule_overrides(path: Path = OVERRIDES) -> dict[str, dict[str, str]]:
    """CSV kind,showdown_name,name -> {"pokemon": {...}, "item": {...}}: names that only the rules need."""
    out: dict[str, dict[str, str]] = {"pokemon": {}, "item": {}}
    for r in pd.read_csv(path, dtype=str).itertuples(index=False):
        out[r.kind][r.showdown_name] = r.name
    return out


def to_pokeapi(found: dict, pokemon: set[str], items: set[str]) -> tuple[dict, dict[str, list[str]]]:
    """`found` (extract) in PokéAPI names, and the notes of the mapping: "merged" (several Showdown names -> one
    PokéAPI form) and "secondary_unmapped" (battle-only / cosmetic forms PokéAPI does not list apart: their base form
    covers them). A Pokémon, Mega or item without a PokéAPI name raises."""
    overrides = load_rule_overrides()
    species_overrides = {**load_overrides(), **overrides["pokemon"]}

    def form(name: str) -> str | None:
        slug = species_overrides.get(name, normalize_name(name))
        return slug if slug in pokemon else None

    def item(name: str) -> str | None:
        slug = overrides["item"].get(name, normalize_name(name))
        return slug if slug in items else None

    main = [*found["forms"], *found["megas"]]
    missing = [n for n in main if form(n) is None] + [n for n in found["items"] if item(n) is None]
    if missing:
        raise UnknownNames(missing)
    sources: dict[str, list[str]] = {}
    for n in main:
        sources.setdefault(form(n), []).append(n)
    secondary = [*found["battle_only"], *found["cosmetic"]]
    rule = {"forms": sorted({form(n) for n in found["forms"]}),
            "secondary_forms": sorted({form(n) for n in secondary if form(n)} - {form(n) for n in found["forms"]}),
            "restricted_forms": sorted({form(n) for n in found["restricted"]}),
            "items": sorted({item(n) for n in found["items"]}),
            "mega_stones": sorted({item(n) for n in found["mega_stones"]}),
            "mega_forms": {form(m): item(s) for m, s in sorted(found["megas"].items())}}
    odd = [m for m in rule["mega_forms"] if not MEGA_FORM.search(m)]
    if odd:
        raise ShowdownDataError(f"Mega forms mapped to names that are no PokéAPI Mega form: {odd}")
    return rule, {"merged": [f"{' + '.join(v)} -> {k}" for k, v in sorted(sources.items()) if len(v) > 1],
                  "secondary_unmapped": [n for n in secondary if form(n) is None]}


def build(read: Read, regulation: str, commit: str, pokemon: set[str], items: set[str], retrieved: str) -> tuple[dict, dict]:
    """(rule file content, mapping notes) of `regulation` at `commit`; pokemon / items: the crawled PokéAPI names."""
    version_group(regulation)                       # an unmapped regulation family fails here
    found = extract(read, regulation)
    rule, notes = to_pokeapi(found, pokemon, items)
    return {"schema_version": RULES_SCHEMA, "regulation": regulation,
            "source": {"repository": f"https://github.com/{REPO}", "commit": commit, "format": found["format"],
                       "mod": found["mod"], "retrieved": retrieved},
            "bans": found["bans"], **rule}, notes


def rule_text(rule: dict) -> str:
    return json.dumps(rule, ensure_ascii=False, indent=1) + "\n"


# ---------------------------------------------------------------- command line
def _print_checks(rule: dict, notes: dict, before: dict | None) -> None:
    print(f"  {rule['source']['format']} (mod {rule['source']['mod']}) @ {rule['source']['commit'][:12]}; bans {rule['bans']}")
    print(f"  forms {len(rule['forms'])} (+ {len(rule['secondary_forms'])} battle-only / cosmetic), restricted "
          f"{len(rule['restricted_forms'])}, items {len(rule['items'])}, Mega Stones {len(rule['mega_stones'])}, "
          f"Mega forms {len(rule['mega_forms'])}; unmapped: 0 of these, {len(notes['secondary_unmapped'])} battle-only / "
          "cosmetic (below, covered by their base form)")
    print("  not read: moves and abilities (a ban on one in the format's banlist stops the run), caps per team")
    print(f"  checks: every Mega's stone allowed: {set(rule['mega_forms'].values()) <= set(rule['items'])}; "
          f"every stone has a Mega: {set(rule['mega_stones']) == set(rule['mega_forms'].values())}; "
          f"restricted among the forms: {set(rule['restricted_forms']) <= set(rule['forms'])}")
    print(f"  several Showdown names, one PokéAPI form: {notes['merged']}")
    print(f"  battle-only / cosmetic forms PokéAPI does not list apart: {ascii(notes['secondary_unmapped'])}")
    if before is None:
        print("  no previous rule file")
        return
    for key in ("bans", "forms", "secondary_forms", "restricted_forms", "items", "mega_stones", "mega_forms"):
        old, new = set(before[key]), set(rule[key])
        print(f"  {key} vs the previous file: added {sorted(new - old)}, removed {sorted(old - new)}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--regulation", required=True, help="e.g. gen9championsvgc2026regm-a")
    ap.add_argument("--commit", help="full smogon/pokemon-showdown SHA (default: the existing rule file's)")
    ap.add_argument("--master", type=Path, default=Path("data/raw"), help="stats_raw.csv, item_raw.csv")
    ap.add_argument("--cache", type=Path, default=CACHE)
    ap.add_argument("--out", type=Path, default=RULES_DIR)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    target = args.out / f"{args.regulation}.json"
    before = json.loads(target.read_text(encoding="utf-8")) if target.exists() else None
    commit = args.commit or (before["source"]["commit"] if before else "")
    if not SHA.fullmatch(commit):
        ap.error("--commit must be a full 40-character commit SHA (there is no rule file to take it from)"
                 if not commit else f"--commit {commit!r} is not a full 40-character commit SHA")
    pokemon = set(pd.read_csv(args.master / "stats_raw.csv", usecols=["pokemon"])["pokemon"].astype(str))
    items = set(pd.read_csv(args.master / "item_raw.csv", usecols=["item_name"])["item_name"].astype(str))
    rule, notes = build(cached_reader(commit, args.cache), args.regulation, commit, pokemon, items,
                        dt.date.today().isoformat())
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rule_text(rule), encoding="utf-8", newline="\n")
    print(target)
    _print_checks(rule, notes, before)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
