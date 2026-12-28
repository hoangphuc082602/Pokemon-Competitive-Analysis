"""Master data for the browser damage calculator (#16, ADR-014), limited to the species dimension of the web export.

    python -m python.analytics.calc_master --master data/raw --data web/public/data \
        --out web/public/data/calc_master.json

Run after export_web: it reads species_forms.json, manifest.json and team_usage/<regulation>__all.json from --data.
Writes one JSON file (schema 9, #231):
    regulations every manifest regulation, and every active one of the registry that has a rule file but no replays yet
                (#232: `forms` is empty), newest first (season year, then regulation letter; the first is the page
                default): id, label, its game (`version_group`, python/analytics/regulation_sources.py; an unmapped
                regulation fails the export), the poke_ids of the exported forms seen in its team usage (`forms`)
                and what it allows (below: `allowed_forms`, `items`, `mega_forms`, `rules_source`)
    forms       every form of species_forms.json, and every other one the rules of a RULE_FORM_GROUPS game allow (#232;
                battle-only and cosmetic forms excepted), that has typing and base stats: its own types and base stats, its
                abilities, and per version group of the regulations its damaging-move learnset (any learn method)
    moves       the moves in those learnsets with a physical / special damage class: id, name, type, damage_class, power
                (null when PokéAPI lists none, or its placeholder 0 / 1 as for Ruination or Hard Press: weight-, HP- or
                level-based moves such as Low Kick, Super Fang, Seismic Toss, #103; the damage calculator refuses them)
                and fixed_damage (true for FIXED_DAMAGE: damage the
                type chart does not scale, only a type immunity stops it)
    natures     name, increased / decreased stat (null for neutral natures)
    type_chart  [attack_type, defense_type, multiplier] for every pair that is not 1x
    items       (team builder #17) the items a Pokémon can usefully hold in battle, by name: PokéAPI categories
                HELD_CATEGORIES plus every berry (category "berries"), except baking / catching berries.
                Those a regulation allows: regulations[].items (names of this list), null = not checked.
Mechanics only (PokéAPI, BR-16): nothing from Showdown, except which forms are exported and listed (the rule files and a
regulation's team usage; that scopes the page's Pokémon list and never changes a mechanic) and the learnsets
PokéAPI lacks (#231, ADR-028, below). Learnsets come from the crawl of each version group
(data_poke_move --version-group, one CSV per group; a missing CSV fails the export). A learnset is the first of: the
form's rows in that game, its species' default form's (poke_id = species_id) rows in that game, the form's Pokémon Showdown
learnset of that game (showdown_learnsets/<version group>.json), then the PokéAPI rows of both forms in the
other games of VERSION_GROUPS; `{"moves", "version_group", "poke_id", "source"}` names where it came from (`source`:
pokeapi or showdown; all null when no game has one), so the page can say so (BR-05). Two sources are never merged for one
form. `learnset_sources` names the Showdown mod and commit per game. The export fails when a form a rule file of a
SHOWDOWN_LEARNSET_GROUPS game allows would still have another game's learnset or none. Rows that hold only status moves still count as a learnset.
Schema 6 (#119): each learnset also names `field_moves`, the status moves it holds that set a weather or a terrain
(slugs of duo_type.WEATHER_MOVES / TERRAIN_MOVES), from the same source; status moves stay out of `moves`.
Mega forms (#97, schema 5): team preview names the base form, so the team usage holds no Mega. For a regulation of a
game with Mega Evolution (MEGA_GROUPS) the export adds the PokéAPI Mega forms (MEGA_FORM) of the species it lists, with
their own typing, base stats, abilities and learnsets, flagged `mega: true` and listed in the regulation's
`mega_forms`, never in its `forms` (the team builder and recommendation read `forms`).
Rules (#131, #147, schema 8): when a regulation has a rule file (regulation_sources.load_rules, from Pokémon Showdown's
format data: a rule, not a mechanic), `allowed_forms` lists every exported form it allows, seen in its team usage or
not, `items` the items it allows, `mega_forms` only its Megas, and `rules_source` names the source; a form it bans is
dropped from `forms` and printed. Without one, `allowed_forms`, `items` and `rules_source` are null: nothing is checked
and every Mega of the species listed is listed. A rule naming a Pokémon, Mega or item PokéAPI lacks fails the export.
Abilities are not split per game in PokéAPI (regulation_sources.py): a form without ability rows gets its default
form's, and `abilities_from` names that poke_id. Typing and base stats are never borrowed.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import NamedTuple

import pandas as pd

from python.analytics.dim_tables import parse_regulation
from python.analytics.export_web import FORBIDDEN, form_master
from python.analytics.regulation_registry import REGISTRY, Registry
from python.analytics.regulation_sources import (LEARNSETS_DIR, MEGA_FORM, RULES_DIR, RULES_SOURCE,
                                                 SHOWDOWN_LEARNSET_GROUPS, VERSION_GROUPS, RegulationRules,
                                                 ShowdownLearnsets, learnset_name, load_rules, load_showdown_learnsets,
                                                 version_group)
from python.calculations.nature_calc import STAT_MAPPING
from python.recommendation.duo_type import TERRAIN_MOVES, WEATHER_MOVES

RULES_TABLE = Path(__file__).resolve().parents[2] / "web/src/app/pages/method/regulation-rules.json"
SCHEMA_VERSION = 9   # 9: learnsets[].source, learnset_sources (#231); 8: regulations[].allowed_forms, items, rules_source (was mega_forms_source) (#147); 7: regulations[].mega_forms_source, only allowed Megas (#131); 6: learnsets[].field_moves (#119); 5: Mega forms, forms[].mega, regulations[].mega_forms (#97); 4: moves without a base power, fixed_damage (#103); 3: learnsets per version group (#37); 2: items (#17)
STATS = ["hp", "atk", "def", "spatk", "spdef", "spe"]
FILES = ("stats_raw.csv", "pokemon_type_raw.csv", "data_type.csv", "type_effectiveness.csv", "ability_raw.csv", "pokemon_ability.csv",
         "data_damage_class.csv", "move_raw.csv", "pokemon_nature_info.csv", "item_raw.csv")
DAMAGING = ("physical", "special")
HELD_CATEGORIES = ("held-items", "choice", "type-enhancement", "type-protection", "in-a-pinch", "picky-healing",
                   "bad-held-items", "species-specific", "plates", "mega-stones", "jewels")
NOT_HELD_BERRIES = ("baking-only", "catching-bonus")
FIELD_MOVES = frozenset(WEATHER_MOVES) | frozenset(TERRAIN_MOVES)   # status moves named per learnset (#119)
MEGA_GROUPS = frozenset({"champions"})   # games (version groups) with Mega Evolution (#97)
# Games whose allowed forms are all exported, seen in the replays or not (#232). Not Scarlet / Violet: its rules allow
# hundreds of unevolved Pokémon nobody brings.
RULE_FORM_GROUPS = frozenset({"champions"})
MAX_PLACEHOLDER_POWER = 1   # PokéAPI's power for some variable-power moves (Ruination 1, Hard Press 0): no real base power
# Damaging moves whose damage the type chart does not scale beyond an immunity (#103): fixed / level / HP-based damage,
# returned damage and one-hit KOs (Pokemon Showdown data/moves.ts: damage 'level' or a number, damageCallback, ohko).
FIXED_DAMAGE = frozenset({"seismic-toss", "night-shade", "dragon-rage", "sonic-boom", "psywave", "super-fang",
                          "natures-madness", "ruination", "guardian-of-alola", "endeavor", "final-gambit", "counter",
                          "mirror-coat", "metal-burst", "comeuppance", "bide", "guillotine", "horn-drill", "fissure",
                          "sheer-cold"})


class RuleIds(NamedTuple):
    """poke_ids of what a regulation's rule file allows."""
    forms: set[int]
    main_forms: set[int]     # forms without the battle-only and cosmetic ones
    megas: set[int]


class CalcMasterError(RuntimeError):
    """The master data is missing a file / column or holds a forbidden column."""


def _read(master: Path, name: str) -> pd.DataFrame:
    path = Path(master) / name
    if not path.exists():
        raise CalcMasterError(f"{path} not found")
    df = pd.read_csv(path)              # master tables: at most ~46k rows (pokemon_moves), not event data
    bad = [c for c in df.columns if FORBIDDEN.search(str(c))]
    if bad:
        raise CalcMasterError(f"{name} holds forbidden column(s) {bad}")
    return df


def _stat(v) -> str | None:
    return None if pd.isna(v) else STAT_MAPPING[int(v)]


def _newest_first(regulation: dict) -> tuple:
    _, year, letter, _ = parse_regulation(regulation["id"])
    return (-(year or 0), tuple(-ord(c) for c in letter), regulation["id"])


def _learnsets(master: Path, damaging: dict, field: dict) -> dict:
    """Per version group: (poke_ids with any learnset row, poke_id -> damaging move ids, poke_id -> field move slugs);
    field: move id -> slug of the weather / terrain moves (#119)."""
    out = {}
    for group in VERSION_GROUPS:
        pm = _read(master, f"{learnset_name(group)}.csv")
        damaging_of: dict[int, set[int]] = {}
        field_of: dict[int, set[str]] = {}
        for pid, mid in zip(pm["pokemon_id"].astype("int64"), pm["move_id"].astype("int64")):
            if int(mid) in damaging:
                damaging_of.setdefault(int(pid), set()).add(int(mid))
            elif int(mid) in field:
                field_of.setdefault(int(pid), set()).add(field[int(mid)])
        out[group] = (set(pm["pokemon_id"].astype("int64").tolist()), damaging_of, field_of)
    return out


def _showdown_learnsets(found: ShowdownLearnsets, tables: dict, damaging: dict, field: dict) -> dict[int, dict]:
    """poke_id -> learnset record of the forms of `found`; a form or move name PokéAPI lacks fails the export."""
    ids = dict(zip(tables["stats_raw.csv"]["pokemon"].astype(str), tables["stats_raw.csv"]["poke_id"].astype("int64")))
    move_ids = dict(zip(tables["move_raw.csv"]["move_name"].astype(str), tables["move_raw.csv"]["move_id"].astype("int64")))
    unknown = sorted({n for form, (source, _) in found.forms.items() for n in (form, source)} - ids.keys())
    unknown += sorted({m for _, moves in found.forms.values() for m in moves} - move_ids.keys())
    if unknown:
        raise CalcMasterError(f"{found.source}: forms / moves missing from stats_raw.csv / move_raw.csv: {unknown}")
    out = {}
    for form, (source, moves) in found.forms.items():
        known = {int(move_ids[m]) for m in moves}
        out[int(ids[form])] = {"moves": sorted(known & damaging.keys()), "poke_id": int(ids[source]),
                               "field_moves": sorted(field[m] for m in known & field.keys())}
    return out


def _learnset(learnsets: dict, showdown: dict[str, dict[int, dict]], group: str, pid: int, default: int) -> dict:
    """The first learnset found for `pid` in `group` (see the module docstring), with its source."""
    for g in (group, *(x for x in VERSION_GROUPS if x != group)):
        has_rows, damaging_of, field_of = learnsets[g]
        for source in dict.fromkeys((pid, default)):
            if source in has_rows:
                return {"moves": sorted(damaging_of.get(source, ())), "version_group": g, "poke_id": source,
                        "field_moves": sorted(field_of.get(source, ())), "source": "pokeapi"}
        if g == group and pid in showdown.get(g, {}):
            return {**showdown[g][pid], "version_group": g, "source": "showdown"}
    return {"moves": [], "version_group": None, "poke_id": None, "field_moves": [], "source": None}


def _check_learnsets(forms: list[dict], regulations: list[dict]) -> None:
    """#231: a form a regulation allows has a learnset of its own game (games of SHOWDOWN_LEARNSET_GROUPS)."""
    by_id = {f["poke_id"]: f for f in forms}
    for r in regulations:
        g = r["version_group"]
        if g not in SHOWDOWN_LEARNSET_GROUPS or r["allowed_forms"] is None:
            continue
        lacking = [by_id[p]["form"] for p in r["allowed_forms"] + r["mega_forms"] if by_id[p]["learnsets"][g]["version_group"] != g]
        if lacking:
            raise CalcMasterError(f"{r['id']}: no {g} learnset for {lacking} (run python.crawl_data.data_showdown_learnsets)")


def build(master: Path, forms: list[dict], regulations: list[dict], rules_dir: Path = RULES_DIR,
          learnsets_dir: Path = LEARNSETS_DIR) -> dict:
    """Calculator master data for `forms` (species_forms.json records) and `regulations` ({id, label, poke_ids}:
    read_regulations, with the poke_ids of their team usage); rules_dir: the rule files;
    learnsets_dir: the Showdown learnsets. See the module docstring."""
    groups_used = {r["id"]: version_group(r["id"]) for r in regulations}     # an unmapped regulation fails here
    t = {name: _read(master, name) for name in FILES}
    types = dict(zip(t["data_type.csv"]["type_id"].astype("int64"), t["data_type.csv"]["type"].astype(str)))
    classes = dict(zip(t["data_damage_class.csv"]["damage_class_id"].astype("int64"),
                       t["data_damage_class.csv"]["damage_class"].astype(str)))
    species_of = dict(zip(t["stats_raw.csv"]["poke_id"].astype("int64"), t["stats_raw.csv"]["species_id"].astype("int64")))

    ability_names = dict(zip(t["ability_raw.csv"]["ability_id"].astype("int64"), t["ability_raw.csv"]["ability_name"].astype(str)))
    pa = t["pokemon_ability.csv"]
    abilities: dict[int, list[str]] = {}
    for pid, aid in zip(pa["pokemon_id"].astype("int64"), pa["abi_id"].astype("int64")):
        name = ability_names.get(int(aid))
        if name is None:
            raise CalcMasterError(f"pokemon_ability.csv: ability id {aid} missing from ability_raw.csv")
        if name not in abilities.setdefault(int(pid), []):
            abilities[int(pid)].append(name)

    mv = t["move_raw.csv"]
    mv = mv[mv["damage_class_id"].map(classes).isin(DAMAGING)]
    damaging = {int(r.move_id): {"id": int(r.move_id), "name": str(r.move_name), "type": types[int(r.type_id)],
                                 "power": None if pd.isna(r.power) or r.power <= MAX_PLACEHOLDER_POWER else int(r.power),
                                 "damage_class": classes[int(r.damage_class_id)],
                                 "fixed_damage": str(r.move_name) in FIXED_DAMAGE}
                for r in mv.itertuples(index=False)}
    names = t["move_raw.csv"]
    field = {int(i): str(n) for i, n in zip(names["move_id"], names["move_name"]) if str(n) in FIELD_MOVES}
    learnsets = _learnsets(master, damaging, field)
    games = [g for g in VERSION_GROUPS if g in groups_used.values()]
    from_showdown = {g: ls for g in games if g in SHOWDOWN_LEARNSET_GROUPS
                     and (ls := load_showdown_learnsets(g, learnsets_dir)) is not None}
    showdown = {g: _showdown_learnsets(ls, t, damaging, field) for g, ls in from_showdown.items()}
    megas_of = _megas_of_species(t["stats_raw.csv"])
    rules = {r["id"]: load_rules(r["id"], rules_dir) for r in regulations}
    allowed = {rid: _rule_ids(rid, rule, t) for rid, rule in rules.items()}
    given = {int(f["poke_id"]) for f in forms}      # a regulation's forms: only these (team usage), never an added one
    ruled = {p for rid, rule in rules.items() if rule is not None and groups_used[rid] in RULE_FORM_GROUPS
             for p in allowed[rid].main_forms}
    forms = forms + _added_records(master, forms, sorted(ruled - given), species_of)
    listable = {int(f["poke_id"]) for f in forms}
    # the forms a regulation can list: every exported one it allows, or without a rule those seen in its team usage
    scope = {r["id"]: listable & allowed[r["id"]].forms if allowed[r["id"]] else given & {int(p) for p in r["poke_ids"]}
             for r in regulations}
    forms = forms + _mega_records(master, forms, scope, groups_used, species_of, megas_of, allowed)

    out_forms, skipped = [], []
    for f in sorted(forms, key=lambda f: (f["species"], f["form"])):
        pid = int(f["poke_id"])
        if f.get("type_1") is None or any(f.get(s) is None for s in STATS):
            skipped.append(f["form"])
            continue
        default = species_of.get(pid, pid)
        own_abilities = pid in abilities
        out_forms.append({"poke_id": pid, "species": f["species"], "form": f["form"],
                          "types": [x for x in (f["type_1"], f.get("type_2")) if x],
                          "base_stats": {s: int(f[s]) for s in STATS},
                          "abilities": abilities.get(pid if own_abilities else default, []),
                          "abilities_from": None if own_abilities or default == pid else default,
                          "mega": bool(MEGA_FORM.search(f["form"])),
                          "learnsets": {g: _learnset(learnsets, showdown, g, pid, default) for g in games}})
    items = _held_items(t["item_raw.csv"])
    seen = [{**r, "poke_ids": given & {int(p) for p in r["poke_ids"]}} for r in regulations]
    regs = regulation_entries(out_forms, items, seen, rules)
    _check_learnsets(out_forms, regs)
    used = sorted({m for f in out_forms for ls in f["learnsets"].values() for m in ls["moves"]})
    natures = [{"name": str(r.nature_name), "increased": _stat(r.increased_stat), "decreased": _stat(r.decreased_stat)}
               for r in t["pokemon_nature_info.csv"].itertuples(index=False)]
    te = t["type_effectiveness.csv"]
    chart = [[types[int(a)], types[int(d)], float(m)]
             for a, d, m in zip(te["attack_type_id"], te["defense_type_id"], te["multiplier"]) if float(m) != 1.0]
    return {"schema_version": SCHEMA_VERSION, "level": 50, "regulations": regs, "forms": out_forms, "skipped": skipped,
            "learnset_sources": {g: ls.source for g, ls in from_showdown.items()},
            "moves": [damaging[m] for m in used], "natures": natures, "type_chart": chart, "items": items}


def regulation_entries(forms: list[dict], items: list[dict], regulations: list[dict],
                       rules: dict[str, RegulationRules | None]) -> list[dict]:
    """`regulations[]` of the document from its own `forms` and `items`, so the data-update job can rebuild it without the
    PokéAPI crawl (#210). `regulations`: {id, label, poke_ids seen in its team usage}; `rules`: id -> rule or None."""
    by_id = {f["poke_id"]: f for f in forms}
    entries = []
    for r in sorted(regulations, key=_newest_first):
        rule, group = rules[r["id"]], version_group(r["id"])
        seen = {int(p) for p in r["poke_ids"]} & by_id.keys()
        can_list = seen if rule is None else {p for p, f in by_id.items() if f["form"] in rule.forms}
        megas: set[int] = set()
        if group in MEGA_GROUPS:
            species = {by_id[p]["species"] for p in can_list}
            megas = {p for p, f in by_id.items() if f["mega"] and f["species"] in species
                     and (rule is None or f["form"] in rule.mega_forms)} - seen
        if rule is not None:                                    # an allowed Mega in its team usage stays in forms
            seen = {p for p in seen if p in can_list or by_id[p]["form"] in rule.mega_forms}
        entries.append({"id": r["id"], "label": r["label"], "version_group": group, "forms": sorted(seen),
                        "allowed_forms": None if rule is None else sorted(can_list | seen),
                        "mega_forms": sorted(megas),
                        "items": None if rule is None else [i["name"] for i in items if i["name"] in rule.items],
                        "rules_source": None if rule is None else rule.source})
    return entries


def rules_table(regulations: list[dict]) -> str:
    """The Method page's table (RULES_TABLE): [label, Showdown format, commit] of each entry of `regulations[]` with
    rules, so that the page need not load calc_master.json."""
    rows = []
    for r in regulations:
        if r["rules_source"] is not None:
            fmt, _, commit = r["rules_source"].removeprefix(RULES_SOURCE).rpartition(" @ ")
            rows.append([r["label"], fmt, commit])
    return "[\n" + ",\n".join(f"  {json.dumps(row, ensure_ascii=False)}" for row in rows) + "\n]\n"


def _megas_of_species(stats: pd.DataFrame) -> dict[int, list[int]]:
    """species_id -> poke_ids of its PokéAPI Mega forms (MEGA_FORM)."""
    out: dict[int, list[int]] = {}
    for pid, name, sid in zip(stats["poke_id"].astype("int64"), stats["pokemon"].astype(str), stats["species_id"].astype("int64")):
        if MEGA_FORM.search(name):
            out.setdefault(int(sid), []).append(int(pid))
    return out


def _rule_ids(regulation: str, rule: RegulationRules | None, tables: dict) -> RuleIds | None:
    """#131, #147: poke_ids of the (forms, Mega forms) `rule` allows, None without a rule. A name PokéAPI lacks would
    silently drop a legal Pokémon or item: the export fails instead."""
    if rule is None:
        return None
    ids = dict(zip(tables["stats_raw.csv"]["pokemon"].astype(str), tables["stats_raw.csv"]["poke_id"].astype("int64")))
    missing = sorted((rule.forms | rule.mega_forms) - set(ids)) + sorted(rule.items - set(tables["item_raw.csv"]["item_name"].astype(str)))
    if missing:
        raise CalcMasterError(f"the rules of {regulation!r} name forms / items missing from stats_raw.csv / item_raw.csv: "
                              f"{missing} (run python.crawl_data.data_regulation_rules on the current crawl)")
    return RuleIds(*({int(ids[n]) for n in names} for names in (rule.forms, rule.forms - rule.secondary_forms, rule.mega_forms)))


def _mega_records(master: Path, forms: list[dict], scope: dict[str, set[int]], groups_used: dict, species_of: dict,
                  megas_of: dict, allowed: dict) -> list[dict]:
    """#97: species_forms-shaped records (PokéAPI typing and base stats) of the Mega forms of the species a Mega
    Evolution game's regulation lists, other than the forms already given; #131: only the Megas it allows when it has
    a rule (`allowed`, _rule_ids). `scope`: the forms each regulation can list. Team preview names the base form, so the team usage holds no Mega; mechanics
    only (BR-16): which species a regulation lists and which Megas it allows only scope the list."""
    given = {int(f["poke_id"]) for f in forms}
    wanted = sorted({m for rid, listed in scope.items() if groups_used[rid] in MEGA_GROUPS
                     for p in listed for m in megas_of.get(species_of.get(p, p), ())
                     if m not in given and (allowed[rid] is None or m in allowed[rid].megas)})
    return _added_records(master, forms, wanted, species_of)


def _added_records(master: Path, forms: list[dict], wanted: list[int], species_of: dict[int, int]) -> list[dict]:
    """species_forms-shaped records of the poke_ids `wanted`, from PokéAPI. A species of `forms` keeps its name there."""
    if not wanted:
        return []
    species_name = {species_of.get(int(f["poke_id"]), int(f["poke_id"])): f["species"] for f in forms}
    species = pd.read_csv(Path(master) / "pokemon_species.csv", usecols=["species_id", "species"])
    slugs = dict(zip(species["species_id"].astype("int64"), species["species"].astype(str)))
    fm = form_master(master).set_index("poke_id")
    stats = pd.read_csv(Path(master) / "stats_raw.csv")
    names = dict(zip(stats["poke_id"].astype("int64"), stats["pokemon"].astype(str)))
    out = []
    for m in wanted:
        row = fm.loc[m]
        sid = species_of[m]
        name = species_name.get(sid) or "-".join(part.capitalize() for part in slugs[sid].split("-"))
        out.append({"species": name, "form": names[m], "poke_id": m,
                    **{c: None if pd.isna(row[c]) else (str(row[c]) if c.startswith("type") else int(row[c]))
                       for c in ("type_1", "type_2", *STATS)}})
    return out


def _held_items(it: pd.DataFrame) -> list[dict]:
    """Holdable battle items, one row per name (the crawl repeats some names), sorted by name; berries grouped."""
    name, cat = it["item_name"].astype(str), it["category"].astype(str)
    berry = name.str.endswith("-berry") & ~cat.isin(NOT_HELD_BERRIES)
    keep = pd.DataFrame({"name": name, "category": cat.where(~berry, "berries")})[cat.isin(HELD_CATEGORIES) | berry]
    keep = keep.drop_duplicates("name").sort_values("name")
    return [{"name": n, "category": c} for n, c in zip(keep["name"], keep["category"])]


def read_regulations(data: Path, registry: Registry = REGISTRY, rules_dir: Path = RULES_DIR) -> list[dict]:
    """The manifest regulations of a web export with the poke_ids of their team_usage/<id>__all.json. Species-level
    rows (masked / unlisted forms, #24: poke_id null) add no form: none is guessed (BR-05); the forms seen of such a
    species have rows of their own. Then the active regulations of `registry` that have a rule file but are not in the
    web export yet (#232): what they allow is known, nothing was seen."""
    regs = [{"id": r["id"], "label": r["label"], "poke_ids": seen_forms(data, r["id"])} for r in _manifest_regulations(data)]
    listed = {r["id"] for r in regs}
    return regs + [{"id": r.id, "label": r.label, "poke_ids": []} for r in registry.regulations
                   if r.active and r.id not in listed and load_rules(r.id, rules_dir) is not None]


def _manifest_regulations(data: Path) -> list[dict]:
    return json.loads((Path(data) / "manifest.json").read_text(encoding="utf-8"))["regulations"]


def seen_forms(data: Path, regulation: str) -> list[int]:
    """The poke_ids in team_usage/<regulation>__all.json of a web export; none for a regulation it does not hold."""
    path = Path(data) / "team_usage" / f"{regulation}__all.json"
    if not path.exists():
        if regulation not in {r["id"] for r in _manifest_regulations(data)}:
            return []
        raise CalcMasterError(f"{path} not found (run export_web first)")
    rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
    return [int(x["poke_id"]) for x in rows if x["poke_id"] is not None]


def _print_checks(data: dict, forms: list[dict], regulations: list[dict], rules_dir: Path = RULES_DIR) -> None:
    fs = {f["poke_id"]: f for f in data["forms"]}
    added = set(fs) - {f["poke_id"] for f in forms}
    print(f"  checks: forms not in species_forms.json: {sum(fs[p]['mega'] for p in added)} Megas, and from the rules only "
          f"{sorted(fs[p]['form'] for p in added if not fs[p]['mega'])}; "
          f"abilities from the default form: {sum(f['abilities_from'] is not None for f in fs.values())}; "
          f"no ability: {[f['form'] for f in fs.values() if not f['abilities']]}")
    seen = {r["id"]: {int(p) for p in r["poke_ids"]} for r in regulations}
    for r in data["regulations"]:
        if r["rules_source"] is None:
            print(f"  {r['id']}: rules NOT CHECKED (no rule file: run python.crawl_data.data_regulation_rules)")
        else:
            banned = sorted(fs[p]["form"] for p in (seen[r["id"]] & set(fs)) - set(r["allowed_forms"]) - set(r["mega_forms"]))
            stones = {i["name"] for i in data["items"] if i["category"] == "mega-stones"} & set(r["items"])
            print(f"  {r['id']}: allowed forms {len(r['allowed_forms'])}, items {len(r['items'])} of {len(data['items'])} "
                  f"(Mega Stones {len(stones)}); in its team usage but not allowed, left out: {banned}; {r['rules_source']}")
            not_exported = sorted(load_rules(r["id"], rules_dir).forms - {f["form"] for f in fs.values()})
            print(f"  {r['id']}: allowed but not exported, so not listed: {len(not_exported)} {not_exported[:15]}")
        g, by = r["version_group"], {"own": [], "default": [], "showdown": [], "other": [], "none": []}
        if r["mega_forms"]:
            print(f"  {r['id']}: Mega forms {len(r['mega_forms'])} "
                  f"({'allowed' if r['rules_source'] else 'NOT CHECKED'}), "
                  f"abilities from the default form "
                  f"{[fs[p]['form'] for p in r['mega_forms'] if fs[p]['abilities_from'] is not None]}")
        for p in (r["allowed_forms"] or r["forms"]) + r["mega_forms"]:
            s, name = fs[p]["learnsets"][g], fs[p]["form"]
            kind = ("none" if s["version_group"] is None else "other" if s["version_group"] != g
                    else "showdown" if s["source"] == "showdown"
                    else "own" if s["poke_id"] == p else "default")
            by[kind].append(name if kind != "other" else f"{name} ({s['version_group']})")
        print(f"  {r['id']} ({g}): {len(r['allowed_forms'] or r['forms'])} forms listed, {len(r['forms'])} seen; own learnset {len(by['own'])}; default form's "
              f"{len(by['default'])} {by['default'][:10]}; Showdown's {len(by['showdown'])}; other game's {len(by['other'])} {by['other']}; "
              f"none {len(by['none'])} {by['none']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--master", type=Path, default=Path("data/raw"))
    ap.add_argument("--data", type=Path, default=Path("web/public/data"),
                    help="web export: species_forms.json, manifest.json, team_usage/")
    ap.add_argument("--out", type=Path, default=Path("web/public/data/calc_master.json"))
    ap.add_argument("--rules-table", type=Path,
                    help="also write the Method page's rules table (web/src/app/pages/method/regulation-rules.json)")
    args = ap.parse_args(argv)

    forms = json.loads((args.data / "species_forms.json").read_text(encoding="utf-8"))
    regulations = read_regulations(args.data)
    data = build(args.master, forms, regulations)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    args.out.write_text(text, encoding="utf-8")
    if args.rules_table:
        args.rules_table.write_text(rules_table(data["regulations"]), encoding="utf-8", newline="\n")
    print(f"{args.out}: {len(text.encode('utf-8')):,} B; forms {len(data['forms'])} of {len(forms)} in "
          f"species_forms.json; skipped (no typing / base stats): {len(data['skipped'])} {data['skipped'][:10]}; "
          f"default regulation {data['regulations'][0]['id'] if data['regulations'] else None}")
    _print_checks(data, forms, regulations)
    no_power = [m["name"] for m in data["moves"] if m["power"] is None]
    print(f"  moves without a base power {len(no_power)} (fixed damage "
          f"{sum(m['fixed_damage'] for m in data['moves'])}): {no_power}")
    print(f"  moves {len(data['moves'])}, natures {len(data['natures'])}, type chart pairs != 1x {len(data['type_chart'])}, "
          f"items {len(data['items'])} (unique names: {len({i['name'] for i in data['items']}) == len(data['items'])})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
