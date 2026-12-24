"""Game data source of each regulation (#37): which PokéAPI version group gives the learnsets of a regulation.

    gen9vgc*            -> scarlet-violet   (Scarlet / Violet VGC regulations)
    gen9championsvgc*   -> champions        (Pokémon Champions regulations; PokéAPI version group id 32, learn method train)

The Games and their version groups are in the regulation registry (regulations.json, #203). A regulation of no listed
Game raises UnmappedRegulationError: add the Game there (and crawl its version group,
docs/ai-onboarding/04-WORKFLOWS.md) instead of falling back silently to another game's learnsets (BR-05).
Abilities are not split per game in PokéAPI: every gen 9 regulation uses the current abilities (past_abilities lists
abilities a Pokémon had up to an earlier generation, e.g. Gengar's Levitate up to generation VI, so none applies).

What a regulation allows (Pokémon, items, Mega forms: #131, #147) is read from regulation_rules/<regulation>.json,
written by python/crawl_data/data_regulation_rules.py from Pokémon Showdown's format data at a pinned commit: PokéAPI
has no regulation data and replays only show what was used (ADR-024).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import NamedTuple

from python.analytics.regulation_registry import REGISTRY

VERSION_GROUPS = tuple(dict.fromkeys(g.version_group for g in REGISTRY.games))   # every version group a regulation can use


RULES_DIR = Path(__file__).with_name("regulation_rules")
RULES_SCHEMA = 1                         # <regulation>.json written by python/crawl_data/data_regulation_rules.py
RULES_SOURCE = "Pokémon Showdown format data, "      # rules_source = this + "<format> @ <commit>"
MEGA_FORM = re.compile(r"-mega(-|$)")    # PokéAPI Mega form names: charizard-mega-x, floette-mega, magearna-original-mega


class RegulationRules(NamedTuple):
    """What a regulation allows (#147), in PokéAPI names, and where that comes from. A rule, not a mechanic."""
    source: str
    forms: frozenset[str]        # allowed Pokémon forms, battle-only and cosmetic ones included, no Mega
    items: frozenset[str]        # allowed items, Mega Stones included
    mega_forms: frozenset[str]


def load_rules(regulation: str, rules_dir: Path = RULES_DIR) -> RegulationRules | None:
    """The committed rule file of `regulation`; None when there is none: what it allows is then not checked."""
    path = Path(rules_dir) / f"{regulation}.json"
    if not path.exists():
        return None
    rule = json.loads(path.read_text(encoding="utf-8"))
    return parse_rules(rule, regulation, str(path))


def parse_rules(rule: dict, regulation: str, where: str = "rule file") -> RegulationRules:
    """The rules in the content of a rule file; ValueError when it is of another schema or regulation."""
    if (rule["schema_version"], rule["regulation"]) != (RULES_SCHEMA, regulation):
        raise ValueError(f"{where}: schema {rule['schema_version']} of {rule['regulation']!r}, expected {RULES_SCHEMA} "
                         f"of {regulation!r}: run python.crawl_data.data_regulation_rules again")
    source = rule["source"]
    return RegulationRules(f"{RULES_SOURCE}{source['format']} @ {source['commit'][:12]}",
                           frozenset(rule["forms"]) | frozenset(rule["secondary_forms"]), frozenset(rule["items"]),
                           frozenset(rule["mega_forms"]))


def learnset_name(group: str) -> str:
    """File stem in data/raw and MySQL table of a version group's crawled learnsets (data_poke_move): pokemon_moves for
    scarlet-violet, pokemon_moves_<group> otherwise (e.g. pokemon_moves_champions)."""
    return "pokemon_moves" if group == "scarlet-violet" else f"pokemon_moves_{group.replace('-', '_')}"


class UnmappedRegulationError(ValueError):
    """A regulation of no Game in the registry."""


def version_group(regulation: str) -> str:
    """PokéAPI version group of `regulation`'s learnsets; UnmappedRegulationError when its Game is not listed."""
    game = REGISTRY.game_of(regulation)
    if game is not None:
        return game.version_group
    raise UnmappedRegulationError(f"regulation {regulation!r} has no game data source (version group): "
                                  f"add its Game to python/analytics/regulations.json")
