"""Duo counter (#69 step 3): type matchup of a candidate against an opposing on-field duo, rule-based (PokéAPI, BR-16).

Pure (no pandas, no I/O), like python.recommendation.team_gaps, whose Mechanics (calc_master.json indexed once) it reads,
so it runs in pytest, in the evaluator and in Pyodide. Multipliers come from python.calculations.type_calc (canonical):
the attacker's ability changes the move type (Normalize, -ate) or ignores an immunity (Scrappy), the defender's ability
gives an immunity or a resistance unless the attacker has Mold Breaker.

A fighter is one Pokemon with a form, an ability and its damaging moves:
    saved team member  its saved ability and moves (fighter())
    any other form     its species' common set (#58, the `sets` of the recommendation dataset: observed usage, n >= 100):
                       the most revealed ability of this form, else the form's only ability, else none; the revealed
                       moves that are damaging moves of calc_master and, when the form has its own learnset in the
                       regulation's version group, that it learns there (fighter_from_set()). Showdown move names are
                       matched by slug. Forms are never merged (#69): each has its own types, abilities and moves.
    no damaging move   its own types are used as STAB moves, and stab_only flags it.

Score of candidate c against duo (a, b), each multiplier m turned into s(m) = clip(log2 m, -2, 2) / 2 (x4 -> +1,
x2 -> +0.5, x1 -> 0, x0.5 -> -0.5, x0.25 or immune -> -1):
    offense  = mean over d in (a, b) of s(best multiplier of c's moves on d)
    defense  = mean over d in (a, b) of -s(best multiplier of d's moves on c)
    value    = 0.5 x offense + 0.5 x defense, in [-1, 1]
Damaging moves without a base power (#103) count by their type: weight-based ones (Low Kick, Heavy Slam...) as any
move; fixed-damage ones (calc_master fixed_damage: Seismic Toss, Night Shade, Super Fang, one-hit KOs, and Counter /
Mirror Coat / Metal Burst, whose real damage depends on the hit taken) score x1, or x0 against an immunity, since the
type chart does not scale their damage.
Tera (#104, opt-in: duo_type_matchup(..., tera=True)): the candidate is Terastallized into its Fighter's Tera type
(fighter_from_set: the most used Tera type of its species' common set, species level, so applied to each form; a form
locked to one Tera type, Ogerpon's masks and Terapagos, gets that type, FIXED_TERA): it defends with that type alone
(Stellar keeps its types) and keeps its ability; its moves' type multipliers do not change (Tera STAB raises damage, not
a type multiplier). The duo never Terastallizes. Without tera=True the base typing is used.
Variable-type moves (#118, opt-in: duo_type_matchup(..., move_types=True); without it every move has its listed type),
move_type():
    modelled      Tera Blast: the candidate's Tera type when Terastallized (tera=True and known; Stellar: x1 on any
                  untera type, set explicitly), else Normal (the duo never Terastallizes)
                  Ivy Cudgel: the type of Ogerpon's mask; Raging Bull: the type of Tauros-Paldea's breed (FORM_MOVE_TYPES;
                  any other form: listed type)
                  Revelation Dance: the user's first type, its Tera type when Terastallized (Stellar keeps its types)
                  Normalize / -ate change neither Tera Blast of a Terastallized user nor NO_TYPE_CHANGE moves
                  (Showdown noModifyType: Revelation Dance, Judgment, Weather Ball...)
    listed type   Judgment / Multi-Attack / Techno Blast / Natural Gift (need the held item: Arceus, Silvally and
                  Genesect type forms are not in calc_master), Weather Ball / Terrain Pulse (weather, terrain: #104),
                  any other move whose type depends on battle state
Limits: items, weather, terrain and spread moves are not modelled (items, weather, terrain: #104); a duo member of unknown form
(species only, e.g. masked) falls back to the species' default form. A heuristic from
the mechanics, not a measured effect: it uses no Showdown statistic (no `n`).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from python.calculations.type_calc import calculate_type_multiplier, normalize_ability_name
from python.recommendation.team_gaps import Mechanics

MAX_LOG2 = 2.0
STELLAR = "stellar"
# forms that can Terastallize into one type only (game rule): their species' common set is not used
FIXED_TERA = {"ogerpon": "grass", "ogerpon-wellspring-mask": "water", "ogerpon-hearthflame-mask": "fire",
              "ogerpon-cornerstone-mask": "rock", "terapagos": STELLAR, "terapagos-terastal": STELLAR,
              "terapagos-stellar": STELLAR}
# moves whose type the user's form fixes (game rule, #118); another form keeps the listed type
FORM_MOVE_TYPES = {
    "ivy-cudgel": {"ogerpon-wellspring-mask": "water", "ogerpon-hearthflame-mask": "fire",
                   "ogerpon-cornerstone-mask": "rock"},
    "raging-bull": {"tauros-paldea-combat-breed": "fighting", "tauros-paldea-blaze-breed": "fire",
                    "tauros-paldea-aqua-breed": "water"},
}
# moves whose type Normalize / -ate never change (Showdown data/abilities.ts noModifyType); those that need a held item
# (Judgment, Multi-Attack, Techno Blast, Natural Gift) or battle state (Weather Ball, Terrain Pulse) keep the listed type
NO_TYPE_CHANGE = frozenset({"hidden-power", "judgment", "multi-attack", "natural-gift", "revelation-dance", "struggle",
                            "techno-blast", "terrain-pulse", "weather-ball"})


@dataclass(frozen=True)
class Fighter:
    species_id: int
    poke_id: int | None              # None: the species' default form (poke_id = species_id)
    ability: str = ""                # slug, "" when unknown
    moves: tuple = ()                # calc_master move ids
    tera: str = ""                   # Tera type, lowercase ("stellar" included); "" when unknown (#104)
    tera_n: int | None = None        # Tera events behind an observed Tera type; None when given or fixed by the game


@dataclass(frozen=True)
class Hit:
    target: int                      # species_id of the Pokemon hit
    move: str | None                 # move name (calc_master slug) or the STAB type when stab_only; None when no move
    multiplier: float


@dataclass(frozen=True)
class DuoTypeMatchup:
    value: float | None              # None when a form is not in the master data
    offense: float | None
    defense: float | None
    hits: list = field(default_factory=list)       # Hit of c's best move on a and on b
    threats: list = field(default_factory=list)    # Hit of a's and b's best move on c (target = c)
    stab_only: list = field(default_factory=list)  # species_id of the fighters without a known damaging move
    unknown: list = field(default_factory=list)    # species_id of the fighters without master data
    tera: str | None = None          # the candidate's Tera type used (tera=True and it has one), else None: base typing


def move_slug(name: str) -> str:
    """Showdown move name -> PokéAPI slug: 'U-turn' -> 'u-turn', 'Sludge Bomb' -> 'sludge-bomb'."""
    return str(name).strip().lower().replace("'", "").replace(".", "").replace(" ", "-")


def ability_slug(name: str) -> str:
    """Showdown ability name -> PokéAPI slug: 'As One (Spectrier)' -> 'as-one-spectrier'."""
    return normalize_ability_name(str(name).replace("(", "").replace(")", "").replace("'", ""))


def score_of(multiplier: float) -> float:
    """clip(log2 multiplier, -2, 2) / 2; an immunity (0) scores -1."""
    if multiplier <= 0:
        return -1.0
    return max(-MAX_LOG2, min(MAX_LOG2, math.log2(multiplier))) / MAX_LOG2


def fighter(species_id: int, poke_id: int | None, ability: str = "", moves=(), tera: str = "") -> Fighter:
    """A saved team member: its ability (any spelling), its move ids and its Tera type (any case)."""
    return Fighter(int(species_id), None if poke_id is None else int(poke_id), normalize_ability_name(ability),
                   tuple(int(m) for m in moves), str(tera or "").strip().lower())


def fighter_from_set(mechanics: Mechanics, species_id: int, poke_id: int | None, common_set: dict | None,
                     group: str | None = None) -> Fighter:
    """A form fielded as observed: its species' common set (#58, {abilities, moves} items most used first), or
    nothing. The common set is species level, so only the abilities of this form and, when the form has its own
    learnset for `group` (the regulation's version group), only the moves it learns there are kept: Calyrex-Shadow
    never gets Calyrex-Ice's Glacial Lance."""
    s = common_set or {}
    form = mechanics.forms.get(int(species_id if poke_id is None else poke_id))
    own = {ability_slug(a) for a in form["abilities"]} if form is not None else set()
    abilities = [a for a in (ability_slug(x["name"]) for x in s.get("abilities", ())) if not own or a in own]
    ls = (form or {}).get("learnsets", {}).get(group) if group else None
    learnable = set(ls["moves"]) if ls is not None and ls.get("version_group") == group else None
    if abilities:
        ability = abilities[0]
    elif form is not None and len(form["abilities"]) == 1:
        ability = normalize_ability_name(form["abilities"][0])
    else:
        ability = ""
    by_slug = {m["name"]: i for i, m in mechanics.moves.items()}
    moves = tuple(i for i in (by_slug.get(move_slug(m["name"])) for m in s.get("moves", ()))
                  if i is not None and (learnable is None or i in learnable))
    fixed = FIXED_TERA.get(str((form or {}).get("form", "")))
    top = next(iter(s.get("tera_types", ())), None)
    if fixed:
        tera, tera_n = fixed, None
    elif top is not None:
        tera, tera_n = str(top["name"]).strip().lower(), int(top["n"]) if top.get("n") is not None else None
    else:
        tera, tera_n = "", None
    return Fighter(int(species_id), None if poke_id is None else int(poke_id), ability, moves, tera, tera_n)


def move_type(move: dict, form: dict, tera_type: str | None = None) -> dict:
    """The type a variable-type move has, where it is known without battle state (#118), as a type_calc move:
    {type, type_locked}; type_locked: Normalize / -ate do not change it. form: the user's calc_master form;
    tera_type: the user's Tera type when it is Terastallized, else None."""
    name = move["name"]
    if name == "tera-blast" and tera_type:
        return {"type": tera_type, "type_locked": True}         # Stellar: x1 on any untera type (_best)
    if name == "revelation-dance":                           # the user's first type; a Tera type (not Stellar) replaces it
        own = tera_type if tera_type and tera_type != STELLAR else next((t for t in form["types"] if t), move["type"])
        return {"type": own, "type_locked": True}
    by_form = FORM_MOVE_TYPES.get(name, {}).get(str(form.get("form", "")))
    if by_form:
        return {"type": by_form, "type_locked": False}
    return {"type": move["type"], "type_locked": name in NO_TYPE_CHANGE}


def _attacks(mechanics: Mechanics, f: Fighter, form: dict, move_types: bool = False,
             tera_type: str | None = None) -> list:
    """(name, move) of the fighter's damaging moves; its own types as STAB moves when it has none."""
    moves = [mechanics.moves[m] for m in f.moves if m in mechanics.moves]
    if moves:
        return [(m["name"], {**(move_type(m, form, tera_type) if move_types else {"type": m["type"]}),
                             "fixed_damage": bool(m.get("fixed_damage"))}) for m in moves]
    return [(t, {"type": t, "fixed_damage": False}) for t in form["types"] if t]


def _best(mechanics: Mechanics, attacker: Fighter, a_form: dict, defender: Fighter, d_form: dict,
          move_types: bool = False, tera_type: str | None = None) -> Hit:
    att = {"ability": attacker.ability}
    dfd = {"types": d_form["types"], "ability": defender.ability}
    best = None
    for name, move in _attacks(mechanics, attacker, a_form, move_types, tera_type):
        m = calculate_type_multiplier(mechanics.chart, att, dfd,
                                      {"type": move["type"], "type_locked": move.get("type_locked", False)})
        if move["type"] == STELLAR:                 # Stellar Tera Blast: x1 on every untera type (the duo never is)
            m = 1.0
        if move["fixed_damage"]:
            m = 0.0 if m == 0 else 1.0
        if best is None or m > best.multiplier or (m == best.multiplier and name < best.move):
            best = Hit(defender.species_id, name, m)
    return best or Hit(defender.species_id, None, 1.0)


def duo_type_matchup(mechanics: Mechanics, candidate: Fighter, duo, *, tera: bool = False,
                     move_types: bool = False) -> DuoTypeMatchup:
    """Type matchup of `candidate` against the two Fighters of `duo` (see the module docstring). tera=True: the
    candidate is Terastallized into its Tera type, if it has one (the duo never is). move_types=True: variable-type
    moves take the type they have (move_type()), else their listed type."""
    fighters = [candidate, *duo]
    if len(fighters) != 3:
        raise ValueError("a duo is two fighters")
    forms = [mechanics.forms.get(f.species_id if f.poke_id is None else f.poke_id) for f in fighters]
    unknown = [f.species_id for f, form in zip(fighters, forms) if form is None]
    stab_only = [f.species_id for f in fighters if not any(m in mechanics.moves for m in f.moves)]
    if unknown:
        return DuoTypeMatchup(None, None, None, [], [], stab_only, unknown)
    (c, c_form), pairs = (candidate, forms[0]), list(zip(duo, forms[1:]))
    tera_type = c.tera if tera and c.tera else None
    hits = [_best(mechanics, c, c_form, d, d_form, move_types, tera_type) for d, d_form in pairs]
    c_defends = {**c_form, "types": [tera_type]} if tera_type and tera_type != STELLAR else c_form   # Stellar keeps its types
    threats = [_best(mechanics, d, d_form, c, c_defends, move_types) for d, d_form in pairs]
    offense = sum(score_of(h.multiplier) for h in hits) / 2
    defense = -sum(score_of(h.multiplier) for h in threats) / 2
    return DuoTypeMatchup(0.5 * offense + 0.5 * defense, offense, defense, hits, threats, stab_only, [], tera_type)
