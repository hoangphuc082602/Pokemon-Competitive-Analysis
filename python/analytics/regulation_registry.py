"""Regulation registry (#203, ADR-026): the one list of regulations, read by every crawler, export and the update job.

regulations.json (edit that file to add a regulation; no code change):
    games                 the Games, each with the prefix of its format ids, the PokéAPI version group of its learnsets
                          and the unit of its spreads (ev / sp). Metrics never combine Games.
    evaluation_headline   the regulation the recommendation report opens with
    regulations           in crawl order:
        id                the project's id (MySQL, exports, web); its Game is the one whose prefix it starts with
        label             as dim_tables.parse_regulation names it
        active            false: listed, but its replays are not crawled and it is not on the site; true: crawled, and with a
                          rule file on the site before it has replays (calc_master, #232)
        replay_formats    Pokémon Showdown format ids of its replays (ladder, Bo3)
        rules_format      its name in Pokémon Showdown's format data (source of regulation_rules/<id>.json)
        spread_sources    Smogon format ids and months whose spreads are added up for it (ADR-020); a second ladder of
                          the same rules is listed here too (Reg G 2025 under Reg G 2024)
        usage_format      optional: Smogon format id (ladder) whose monthly usage is published for it (#204, #208,
                          refresh.py); Smogon's name can differ (Reg D 2023 = ...regulationd)
The file is checked when it is read: a mistake raises RegistryError instead of dropping a regulation silently.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import NamedTuple

REGISTRY_PATH = Path(__file__).with_name("regulations.json")
_MONTH = re.compile(r"\d{4}-(0[1-9]|1[0-2])")


class RegistryError(ValueError):
    """regulations.json does not hold together."""


class Game(NamedTuple):
    name: str
    prefix: str
    version_group: str
    spread_unit: str

    def owns(self, regulation: str) -> bool:
        """Whether `regulation` is an id of this Game, listed in the registry or not."""
        return re.fullmatch(re.escape(self.prefix) + r"\d{4}reg[a-z0-9-]+", regulation) is not None


class Regulation(NamedTuple):
    id: str
    label: str
    game: Game
    active: bool
    replay_formats: tuple[str, ...]
    rules_format: str
    spread_sources: tuple[tuple[str, tuple[str, ...]], ...]     # (Smogon format id, months)
    usage_format: str | None = None


class Registry(NamedTuple):
    games: tuple[Game, ...]
    regulations: tuple[Regulation, ...]
    evaluation_headline: str

    def game_of(self, regulation: str) -> Game | None:
        return next((g for g in self.games if g.owns(regulation)), None)

    def crawl_formats(self) -> list[str]:
        """Showdown format ids whose replays are crawled: the active regulations', in registry order."""
        return [f for r in self.regulations if r.active for f in r.replay_formats]


def _unique(what: str, values: list[str]) -> None:
    twice = sorted({v for v in values if values.count(v) > 1})
    if twice:
        raise RegistryError(f"{what} listed twice: {twice}")


def parse_registry(data: dict) -> Registry:
    """The registry of a regulations.json document; RegistryError when it does not hold together."""
    games = tuple(Game(**g) for g in data["games"])
    regulations = []
    for r in data["regulations"]:
        game = next((g for g in games if g.owns(r["id"])), None)
        if game is None or game.name != r["game"]:
            raise RegistryError(f"{r['id']!r}: game {r['game']!r}, but its prefix is of {game.name if game else 'no Game'}")
        sources = tuple((s["format"], tuple(s["months"])) for s in r["spread_sources"])
        usage = r.get("usage_format")
        for fmt in (*r["replay_formats"], *(f for f, _ in sources), *([usage] if usage is not None else [])):
            if not game.owns(fmt):
                raise RegistryError(f"{r['id']!r}: format {fmt!r} is not of {game.name}")
        for fmt, months in sources:
            if not months or not all(_MONTH.fullmatch(m) for m in months):
                raise RegistryError(f"{r['id']!r}: months of {fmt!r} are not YYYY-MM: {months}")
            _unique(f"months of {fmt}", list(months))
        regulations.append(Regulation(r["id"], r["label"], game, r["active"], tuple(r["replay_formats"]),
                                      r["rules_format"], sources, usage))
    _unique("regulation ids", [r.id for r in regulations])
    _unique("replay formats", [f for r in regulations for f in r.replay_formats])
    _unique("Smogon formats", [f for r in regulations for f, _ in r.spread_sources])
    _unique("Smogon usage formats", [r.usage_format for r in regulations if r.usage_format])
    if data["evaluation_headline"] not in {r.id for r in regulations}:
        raise RegistryError(f"evaluation_headline {data['evaluation_headline']!r} is not a listed regulation")
    return Registry(games, tuple(regulations), data["evaluation_headline"])


REGISTRY = parse_registry(json.loads(REGISTRY_PATH.read_text(encoding="utf-8")))
