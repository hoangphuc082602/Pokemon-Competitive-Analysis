"""Game data source of each regulation (#37): which PokéAPI version group gives the learnsets of a regulation.

    gen9vgc*            -> scarlet-violet   (Scarlet / Violet VGC regulations)
    gen9championsvgc*   -> champions        (Pokémon Champions regulations; PokéAPI version group id 32, learn method train)

A regulation of no listed family raises UnmappedRegulationError: add its family here (and crawl its version group,
docs/ai-onboarding/04-WORKFLOWS.md) instead of falling back silently to another game's learnsets (BR-05).
Abilities are not split per game in PokéAPI: every gen 9 regulation uses the current abilities (past_abilities lists
abilities a Pokémon had up to an earlier generation, e.g. Gengar's Levitate up to generation VI, so none applies).
"""
from __future__ import annotations

import re
from typing import NamedTuple

FAMILIES = ((re.compile(r"gen9vgc\d{4}reg[a-z0-9-]+"), "scarlet-violet"),
            (re.compile(r"gen9championsvgc\d{4}reg[a-z0-9-]+"), "champions"))
VERSION_GROUPS = tuple(dict.fromkeys(g for _, g in FAMILIES))   # every version group a regulation can use


# Mega forms each regulation allows (#131), as PokéAPI form names: regulation -> (source, allowed forms). A rule, not a
# mechanic: PokéAPI has no regulation data and team preview names the base form, so replays only show the Megas used.
# Reg M-A: the Mega species entries of Pokémon Showdown's format data for its "[Gen 9 Champions] VGC 2026 Reg M-A"
# format (mod championsregma) without isNonstandard, at commit 81c39fb3facd (2026-09-09, the last one before Reg M-C
# replaced it); Showdown's Meowstic-M-Mega and Meowstic-F-Mega are PokéAPI's single meowstic-mega. Not allowed there:
# Mega Raichu X / Y, Sceptile, Blaziken, Swampert, Mawile, Metagross ("Past"), the Mega-Z forms and the Megas of
# species Champions added later ("Future"). A Mega Evolution regulation not listed here keeps every PokéAPI Mega of
# the species it lists, and calc_master names no source for it.
class MegaRule(NamedTuple):
    """The Mega forms a regulation allows (#131) and where that list comes from."""
    source: str
    forms: frozenset[str]


MEGA_RULES: dict[str, MegaRule] = {
    "gen9championsvgc2026regm-a": MegaRule(
        "Pokémon Showdown data/mods/championsregma/formats-data.ts @ 81c39fb3facd",
        frozenset({
            "abomasnow-mega", "absol-mega", "aerodactyl-mega", "aggron-mega", "alakazam-mega", "altaria-mega",
            "ampharos-mega", "audino-mega", "banette-mega", "beedrill-mega", "blastoise-mega", "camerupt-mega",
            "chandelure-mega", "charizard-mega-x", "charizard-mega-y", "chesnaught-mega", "chimecho-mega",
            "clefable-mega", "crabominable-mega", "delphox-mega", "dragonite-mega", "drampa-mega", "emboar-mega",
            "excadrill-mega", "feraligatr-mega", "floette-mega", "froslass-mega", "gallade-mega", "garchomp-mega",
            "gardevoir-mega", "gengar-mega", "glalie-mega", "glimmora-mega", "golurk-mega", "greninja-mega",
            "gyarados-mega", "hawlucha-mega", "heracross-mega", "houndoom-mega", "kangaskhan-mega", "lopunny-mega",
            "lucario-mega", "manectric-mega", "medicham-mega", "meganium-mega", "meowstic-mega", "pidgeot-mega",
            "pinsir-mega", "sableye-mega", "scizor-mega", "scovillain-mega", "sharpedo-mega", "skarmory-mega",
            "slowbro-mega", "starmie-mega", "steelix-mega", "tyranitar-mega", "venusaur-mega", "victreebel-mega",
        })),
}


def learnset_name(group: str) -> str:
    """File stem in data/raw and MySQL table of a version group's crawled learnsets (data_poke_move): pokemon_moves for
    scarlet-violet, pokemon_moves_<group> otherwise (e.g. pokemon_moves_champions)."""
    return "pokemon_moves" if group == "scarlet-violet" else f"pokemon_moves_{group.replace('-', '_')}"


class UnmappedRegulationError(ValueError):
    """A regulation of no family in FAMILIES."""


def version_group(regulation: str) -> str:
    """PokéAPI version group of `regulation`'s learnsets; UnmappedRegulationError when its family is not listed."""
    for pattern, group in FAMILIES:
        if pattern.fullmatch(regulation):
            return group
    raise UnmappedRegulationError(f"regulation {regulation!r} has no game data source (version group): "
                                  f"add its family to python/analytics/regulation_sources.py")
