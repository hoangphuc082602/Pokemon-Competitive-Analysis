"""Hybrid component 4 (#54): role gap and type-weakness cover, rule-based, from the mechanics only (PokéAPI, BR-16).

Pure (no pandas, no I/O): it reads the calculator master data (python.analytics.calc_master, calc_master.json schema 3:
forms with types, base stats, abilities and damaging-move learnsets per version group; moves; type chart; regulations
with their version group), so it runs in pytest, in the evaluator and in Pyodide. A member's form is its poke_id, or its
species' default form (poke_id = species_id) when the form is unknown.

Role: python.calculations.role_label (the team analysis' labels) on level-50 stats, 31 IVs, neutral nature, with the
legal spread of each role (ROLE_SPREADS, 504 EVs: 252 Atk / 252 Spe, 252 SpA / 252 Spe, 252 HP / 252 Def or SpD); a
form's role is the first of ROLES that one of its spreads reaches, else 'balanced' (the fallback label, not a role to
fill). A member's real spread is unknown here, so this is the role it can be built for, not the one it is built for.
Type multiplier: python.calculations.type_calc (canonical) against a neutral attacker; the defender's ability counts only
when it is the form's only ability (otherwise which one it has is unknown).

    uncovered weakness = an attacking type at least one team member is weak to (> 1x) and no member resists (< 1x)
    role part          = 1 when the candidate's role is one no team member has, else 0
    type part          = (1 per uncovered weakness the candidate resists or is immune to + 0.5 per one it does not resist
                         but hits super effectively with a damaging move it learns) / uncovered weaknesses; 0 with none.
                         A candidate weak to that type itself is not penalised.
    value              = 0.5 x role part + 0.5 x type part, in [0, 1]

Moves come from the learnset of the regulation's version group (`regulations[].version_group` of the master data, from
python.analytics.regulation_sources; a regulation it does not list raises) only: a learnset borrowed from another game is
not used (BR-05), and the explanation names the version group (None when there is none). A candidate not in the master
data has value None (contribution 0); team members not in it are listed in `unknown_members` and left out of the gaps.
Rule-based: a gap is a heuristic, not a measured effect, and it uses no Showdown statistic (no `n`).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from python.calculations.role_label import label_role
from python.calculations.stats_calc import calculate_final_stats
from python.calculations.type_calc import calculate_type_multiplier, get_type_multiplier

ROLES = ("physical_sweeper", "special_sweeper", "wall")          # role_label's labels, 'balanced' left out
ROLE_SPREADS = {"physical_sweeper": ({"atk": 252, "spe": 252},),
                "special_sweeper": ({"spatk": 252, "spe": 252},),
                "wall": ({"hp": 252, "def": 252}, {"hp": 252, "spdef": 252})}
MOVE_COVER = 0.5
STATS = ("hp", "atk", "def", "spatk", "spdef", "spe")
_IVS = {s: 31 for s in STATS}
_NEUTRAL = {s: 1.0 for s in STATS if s != "hp"}


@dataclass(frozen=True)
class TypeCover:
    type: str                 # the attacking type the team is weak to
    by: str                   # "resist", "immune" or "move"
    move: str | None = None   # the strongest damaging move that hits that type super effectively (by == "move")


@dataclass(frozen=True)
class GapCover:
    value: float | None
    role: str | None                                    # the candidate's role label
    role_filled: str | None                             # its role when no team member has it
    roles_missing: list = field(default_factory=list)   # ROLES no team member has
    weaknesses: list = field(default_factory=list)      # the team's uncovered weaknesses
    covered: list = field(default_factory=list)         # TypeCover of the weaknesses the candidate covers
    learnset: str | None = None                         # version group of the learnset used; None when none
    unknown_members: list = field(default_factory=list)  # team species without master data (left out of the gaps)


@dataclass(frozen=True)
class _Profile:
    role: str
    mults: dict               # attacking type -> multiplier against the form
    hits: dict                # defending type -> strongest move name hitting it super effectively
    learnset: str | None


def role_of(base_stats: dict) -> str:
    """The first role of ROLES one of its legal spreads reaches (role_label on level-50 stats), else 'balanced'."""
    for role in ROLES:
        for spread in ROLE_SPREADS[role]:
            evs = {s: spread.get(s, 0) for s in STATS}
            if label_role({"stats": calculate_final_stats(base_stats, _IVS, evs, 50, _NEUTRAL)}) == role:
                return role
    return "balanced"


class Mechanics:
    """The master data indexed once; profiles of a form per version group are computed on first use."""

    def __init__(self, master):
        self.forms = {int(f["poke_id"]): f for f in master["forms"]}
        self.moves = {int(m["id"]): m for m in master["moves"]}
        self.chart = {(str(a).lower(), str(d).lower()): float(m) for a, d, m in master["type_chart"]}
        self.types = sorted({a for a, _ in self.chart} | {d for _, d in self.chart})
        self.groups = {str(r["id"]): str(r["version_group"]) for r in master["regulations"]}
        self._profiles: dict = {}

    def group_of(self, regulation: str) -> str:
        """The regulation's version group as calc_master wrote it (python.analytics.regulation_sources); a regulation
        the master data does not list raises, never falling back to another game's learnsets."""
        if regulation not in self.groups:
            raise ValueError(f"regulation {regulation!r} is not in the calculator master data: run "
                             "python.analytics.calc_master on an export that has it")
        return self.groups[regulation]

    def profile(self, species_id: int, poke_id: int | None, group: str) -> _Profile | None:
        pid = species_id if poke_id is None else poke_id
        key = (pid, group)
        if key not in self._profiles:
            f = self.forms.get(pid)
            self._profiles[key] = None if f is None else self._build(f, group)
        return self._profiles[key]

    def _build(self, f, group) -> _Profile:
        ability = f["abilities"][0] if len(f["abilities"]) == 1 else ""
        defender = {"types": f["types"], "ability": ability}
        mults = {t: calculate_type_multiplier(self.chart, {"ability": ""}, defender, {"type": t}) for t in self.types}
        ls = f.get("learnsets", {}).get(group)
        own = ls is not None and ls.get("version_group") == group
        hits: dict = {}
        # fixed-damage moves are never super effective; moves without a base power (#103) come after the others
        moves = sorted((self.moves[m] for m in (ls["moves"] if own else ())
                        if m in self.moves and not self.moves[m].get("fixed_damage")),
                       key=lambda m: (m["power"] is None, -(m["power"] or 0), m["name"]))
        for t in self.types:
            for m in moves:
                if get_type_multiplier(self.chart, m["type"], t) > 1:
                    hits[t] = m["name"]
                    break
        return _Profile(role_of(f["base_stats"]), mults, hits, group if own else None)


class TeamGaps:
    """The missing roles and uncovered weaknesses of one team in one regulation; cover_of scores a candidate."""

    def __init__(self, mechanics: Mechanics, team, regulation: str):
        self.mechanics = mechanics
        self.group = mechanics.group_of(regulation)      # an unlisted regulation raises: never another game's learnsets
        profiles, self.unknown = [], []
        for s, p in team:
            prof = mechanics.profile(int(s), p, self.group)
            if prof is None:
                self.unknown.append(int(s))
            else:
                profiles.append(prof)
        have = {p.role for p in profiles}
        self.missing = tuple(r for r in ROLES if r not in have)
        self.weak = tuple(t for t in mechanics.types
                          if any(p.mults[t] > 1 for p in profiles) and not any(p.mults[t] < 1 for p in profiles))

    @property
    def key(self) -> tuple:
        """What a candidate's cover depends on: teams with the same key score every candidate the same."""
        return self.missing, self.weak, self.group

    def cover_of(self, species_id: int, poke_id: int | None) -> GapCover:
        prof = self.mechanics.profile(species_id, poke_id, self.group)
        if prof is None:
            return GapCover(None, None, None, list(self.missing), list(self.weak), [], None, list(self.unknown))
        covered = []
        for t in self.weak:
            m = prof.mults[t]
            if m < 1:
                covered.append(TypeCover(t, "immune" if m == 0 else "resist"))
            elif t in prof.hits:
                covered.append(TypeCover(t, "move", prof.hits[t]))
        filled = prof.role if prof.role in self.missing else None
        points = sum(1.0 if c.by != "move" else MOVE_COVER for c in covered)
        type_part = points / len(self.weak) if self.weak else 0.0
        return GapCover(0.5 * (filled is not None) + 0.5 * type_part, prof.role, filled, list(self.missing),
                        list(self.weak), covered, prof.learnset, list(self.unknown))
