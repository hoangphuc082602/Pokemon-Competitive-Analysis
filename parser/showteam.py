"""Declared sets from |showteam| (#98).

Bo3 / Open Team Sheet replays carry `|showteam|<side>|<packed team>`: Showdown's packed team format
(sim/teams.ts `Teams.pack`), members separated by ']' and fields by '|':

    NAME|SPECIES|ITEM|ABILITY|MOVES|NATURE|EVS|GENDER|IVS|SHINY|LEVEL|HAPPINESS,HPTYPE,POKEBALL,GMAX,DMAXLEVEL,TERA

SPECIES is blank when it equals NAME (Open Team Sheets blank the nickname, so NAME is the species with
its form, e.g. "Urshifu-Rapid-Strike"); when set, it is the packed id ("UrshifuRapidStrike") and NAME is
a nickname. ITEM, ABILITY and MOVES are packed ids too (non-alphanumerics removed: "ChoiceScarf").

These are DECLARED sets, not observed events: keep them apart from battle_item / battle_move.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def to_id(name: str) -> str:
    """Showdown id: lowercase, alphanumerics only ("Choice Scarf" and "ChoiceScarf" -> "choicescarf")."""
    return _NON_ALNUM.sub("", (name or "").lower())


@dataclass(frozen=True)
class DeclaredSet:
    name: str                   # NAME field: nickname, or the species when SPECIES is blank
    species: str                # species as declared: display name, or a packed id when nicknamed
    item: str                   # packed item id as written ("" = no item)
    ability: str
    moves: tuple[str, ...]
    gender: str
    level: Optional[int]
    tera_type: str
    nicknamed: bool             # SPECIES field was set: NAME is a nickname and species a packed id

    @property
    def species_id(self) -> str:
        """Species as a Showdown id, the same for both encodings ("Urshifu-Rapid-Strike" -> "urshifurapidstrike")."""
        return to_id(self.species)

    @property
    def item_id(self) -> str:
        """Item as a Showdown id, comparable with battle_item.item_name through to_id ("" = no item)."""
        return to_id(self.item)


def _member(packed: str) -> DeclaredSet:
    f = packed.split("|")
    f += [""] * (12 - len(f))
    misc = f[11].split(",")
    misc += [""] * (6 - len(misc))
    level = f[10].strip()
    return DeclaredSet(
        name=f[0],
        species=f[1] or f[0],
        item=f[2],
        ability=f[3],
        moves=tuple(m for m in f[4].split(",") if m),
        gender=f[7],
        level=int(level) if level.isdigit() else None,
        tera_type=misc[5],
        nicknamed=bool(f[1]),
    )


def parse_packed_team(packed: str) -> list[DeclaredSet]:
    """Members of one packed team, in team order ('' -> [])."""
    return [_member(m) for m in packed.split("]") if m]


def parse_showteam_line(line: str) -> tuple[str, list[DeclaredSet]]:
    """'|showteam|p1|<packed team>' -> ('p1', members). ValueError on any other line."""
    parts = line.rstrip("\r\n").split("|", 3)
    if len(parts) < 4 or parts[0] != "" or parts[1] != "showteam":
        raise ValueError(f"not a |showteam| line: {line[:60]!r}")
    return parts[2], parse_packed_team(parts[3])
