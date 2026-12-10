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
                  Genesect type forms are not in calc_master), Weather Ball / Terrain Pulse (unless field=True),
                  any other move whose type depends on battle state
Weather and terrain (#119, opt-in: duo_type_matchup(..., field=True)): duo_field() reads what the duo sets from its
members' ability (WEATHER_ABILITIES, TERRAIN_ABILITIES) or revealed status moves (Fighter.field_moves: status moves are
not in calc_master; from a common set only those revealed in >= MIN_SETTER_SHARE of appearances and, when the form's
learnset lists its field_moves, that it learns); only the duo's setters count (it is on the field), an ability setter beats a move setter, then the
first member; Cloud Nine / Air Lock on any of the three cancels the weather. field_modifier() multiplies the type
multiplier, on the move type after -ate / Normalize: sun / rain Fire / Water x1.5 or x0.5; Electric / Grassy / Psychic
Terrain x1.3 on the matching move of a grounded user; Misty Terrain x0.5 on Dragon moves against a grounded target
(type_calc.grounded: Iron Ball grounds; else not Flying, Tera type included, not Levitate, no Air Balloon). Weather Ball
and Terrain Pulse (grounded user) take the type of the weather / terrain and their doubled base power as a x2 on the
multiplier (FIELD_POWER_MODIFIER: relative to the move's own listed power; other moves' power is not scored).
Fixed-damage moves unaffected.
Held items (#120, opt-in: duo_type_matchup(..., items=True); without it every Fighter.item is ignored): Fighter.item, a
saved member's or its common set's most used item (#119 set_stats `item` rows). Utility Umbrella (its holder's Weather
Ball ignores sun / rain, and sun / rain do not change hits it takes), Air Balloon / Iron Ball (grounding; their Ground
immunity / hit in type_calc), Ring Target (type_calc: the holder's type immunities x1), resist berries (x0.5 on a hit the
holder takes, damage_calc_v2.resist_berry_acts: super-effective and of the berry's type, Chilan Berry any Normal move; the
type effectiveness before the holder's Thick Fat / Heatproof / Purifying Salt, #126; not
against Unnerve / As One; not on fixed-damage moves). Not modelled: primal weather, other items, Gravity,
Hydro Steam, Grassy Terrain's halved Earthquake, Psychic Terrain's priority block, weather-boosted abilities, sand / snow
defence boosts.
Limits: spread moves are not modelled; a duo member of unknown form
(species only, e.g. masked) falls back to the species' default form. A heuristic from
the mechanics, not a measured effect: it uses no Showdown statistic (no `n`).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

from python.calculations.damage_calc_v2 import WEATHER_MODIFIERS, resist_berry_acts
from python.calculations.type_calc import (calculate_type_multiplier, get_actual_move_type, grounded,
                                           normalize_ability_name)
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
# weather / terrain a duo member sets (#119): by its ability when it switches in, else by a status move it reveals (status
# moves are not in calc_master: read by slug, Fighter.field_moves)
WEATHER_ABILITIES = {"drought": "sun", "orichalcum-pulse": "sun", "drizzle": "rain", "sand-stream": "sand",
                     "snow-warning": "snow"}
WEATHER_MOVES = {"sunny-day": "sun", "rain-dance": "rain", "sandstorm": "sand", "snowscape": "snow"}
WEATHER_NEGATION = frozenset({"cloud-nine", "air-lock"})        # on any Pokemon on the field: no weather effect
UMBRELLA, UMBRELLA_WEATHERS = "utility-umbrella", frozenset({"sun", "rain"})   # its holder ignores sun / rain
WEATHER_BALL = {"sun": "fire", "rain": "water", "sand": "rock", "snow": "ice"}   # its type in each weather
MIN_SETTER_SHARE = 0.2      # a common-set setter move counts when revealed in >= 20% of the species' appearances
TERRAIN_ABILITIES = {"electric-surge": "electric", "hadron-engine": "electric", "grassy-surge": "grassy",
                     "psychic-surge": "psychic", "misty-surge": "misty"}
TERRAIN_MOVES = {"electric-terrain": "electric", "grassy-terrain": "grassy", "psychic-terrain": "psychic",
                 "misty-terrain": "misty"}
TERRAIN_PULSE = {"electric": "electric", "grassy": "grass", "psychic": "psychic", "misty": "fairy"}   # grounded user
TERRAIN_BOOST = {t: ty for t, ty in TERRAIN_PULSE.items() if t != "misty"}   # move type x1.3, grounded user (Gen 8+)
TERRAIN_BOOST_MODIFIER = 1.3
FIELD_POWER_MODIFIER = 2.0       # Weather Ball in a weather, Terrain Pulse of a grounded user on a terrain: base power x2
MISTY_HALVES, MISTY_MODIFIER = "dragon", 0.5                     # Misty Terrain: Dragon moves on a grounded target


@dataclass(frozen=True)
class Fighter:
    species_id: int
    poke_id: int | None              # None: the species' default form (poke_id = species_id)
    ability: str = ""                # slug, "" when unknown
    moves: tuple = ()                # calc_master move ids
    tera: str = ""                   # Tera type, lowercase ("stellar" included); "" when unknown (#104)
    tera_n: int | None = None        # Tera events behind an observed Tera type; None when given or fixed by the game
    field_moves: tuple = ()          # slugs of the weather / terrain moves it reveals, most used first (#119)
    item: str = ""                   # held item slug, "" when unknown (#119, #120: applied with items=True)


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
    weather: str | None = None       # the weather the duo sets (field=True), else None (#119)
    terrain: str | None = None       # the terrain the duo sets (field=True), else None (#119)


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


def _field_moves(names) -> tuple:
    """Slugs of the weather / terrain moves among `names` (Showdown or slug spelling), in order, once each."""
    return tuple(dict.fromkeys(m for m in (move_slug(n) for n in names) if m in WEATHER_MOVES or m in TERRAIN_MOVES))


def fighter(species_id: int, poke_id: int | None, ability: str = "", moves=(), tera: str = "",
            field_moves=(), item: str = "") -> Fighter:
    """A saved team member: its ability (any spelling), its move ids, its Tera type (any case), the names of its
    status moves that set a weather or a terrain and its held item (any spelling) (#119)."""
    return Fighter(int(species_id), None if poke_id is None else int(poke_id), normalize_ability_name(ability),
                   tuple(int(m) for m in moves), str(tera or "").strip().lower(), field_moves=_field_moves(field_moves),
                   item=ability_slug(item or ""))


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
    top_item = next(iter(s.get("items", ())), None)                  # #119: the most used item, when the set has items
    # #119: setter moves revealed often enough and, when the learnset lists them (field_moves), learnable by the form
    setters = _field_moves(m["name"] for m in s.get("moves", ())
                           if m.get("share") is None or float(m["share"]) >= MIN_SETTER_SHARE)
    if ls is not None and ls.get("version_group") == group and "field_moves" in ls:
        setters = tuple(m for m in setters if m in set(ls["field_moves"]))
    return Fighter(int(species_id), None if poke_id is None else int(poke_id), ability, moves, tera, tera_n, setters,
                   ability_slug(top_item["name"]) if top_item is not None else "")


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


def _set_by(duo, abilities: dict, moves: dict) -> str | None:
    """What the duo sets: an ability setter first (it acts on switch-in), else a revealed move; then the first member
    (a simplification: in game, of two setters switched in together the slower one's weather / terrain stays)."""
    for f in duo:
        if f.ability in abilities:
            return abilities[f.ability]
    return next((moves[m] for f in duo for m in f.field_moves if m in moves), None)


def duo_field(duo) -> tuple:
    """(weather, terrain) the duo sets (#119), None each when it sets none. Only the duo's setters count: it is on the
    field, the candidate comes in against it."""
    return _set_by(duo, WEATHER_ABILITIES, WEATHER_MOVES), _set_by(duo, TERRAIN_ABILITIES, TERRAIN_MOVES)


def _typed(m: dict, form: dict, move_types: bool, tera_type: str | None, weather: str | None,
           terrain: str | None, user_grounded: bool) -> dict:
    """{type, type_locked} of move m. #119: in a weather Weather Ball takes its type, on a terrain Terrain Pulse of a
    grounded user takes its type (noModifyType: -ate ignored) and its base power doubles (power, FIELD_POWER_MODIFIER)."""
    if m["name"] == "weather-ball" and weather in WEATHER_BALL:
        return {"type": WEATHER_BALL[weather], "type_locked": True, "power": FIELD_POWER_MODIFIER}
    if m["name"] == "terrain-pulse" and user_grounded and terrain in TERRAIN_PULSE:
        return {"type": TERRAIN_PULSE[terrain], "type_locked": True, "power": FIELD_POWER_MODIFIER}
    return move_type(m, form, tera_type) if move_types else {"type": m["type"]}


def field_modifier(move_type: str, weather: str | None, terrain: str | None, user_grounded: bool,
                   target_grounded: bool) -> float:
    """Damage modifier of the weather and terrain on a move of `move_type` (after -ate / Normalize) (#119)."""
    m = WEATHER_MODIFIERS.get(weather, {}).get(move_type, 1.0)
    if user_grounded and TERRAIN_BOOST.get(terrain) == move_type:
        m *= TERRAIN_BOOST_MODIFIER
    if terrain == "misty" and target_grounded and move_type == MISTY_HALVES:
        m *= MISTY_MODIFIER
    return m


def _attacks(mechanics: Mechanics, f: Fighter, form: dict, move_types: bool = False,
             tera_type: str | None = None, weather: str | None = None, terrain: str | None = None,
             user_grounded: bool = True) -> list:
    """(name, move) of the fighter's damaging moves; its own types as STAB moves when it has none."""
    moves = [mechanics.moves[m] for m in f.moves if m in mechanics.moves]
    if moves:
        return [(m["name"], {**_typed(m, form, move_types, tera_type, weather, terrain, user_grounded),
                             "fixed_damage": bool(m.get("fixed_damage"))}) for m in moves]
    return [(t, {"type": t, "fixed_damage": False}) for t in form["types"] if t]


def _best(mechanics: Mechanics, attacker: Fighter, a_form: dict, defender: Fighter, d_form: dict,
          move_types: bool = False, tera_type: str | None = None, weather: str | None = None,
          terrain: str | None = None, a_types=None) -> Hit:
    """attacker's best Hit on defender. a_types: the attacker's types for grounding when not its form's (Tera)."""
    att = {"ability": attacker.ability}
    dfd = {"types": d_form["types"], "ability": defender.ability, "item": defender.item}
    best = None
    a_grounded = grounded(a_form["types"] if a_types is None else a_types, attacker.ability, attacker.item)
    d_grounded = grounded(d_form["types"], defender.ability, defender.item)
    # Utility Umbrella (#119): sun / rain do not change the holder's Weather Ball, nor the damage of hits it takes
    a_weather = None if attacker.item == UMBRELLA and weather in UMBRELLA_WEATHERS else weather
    d_weather = None if defender.item == UMBRELLA and weather in UMBRELLA_WEATHERS else weather
    for name, move in _attacks(mechanics, attacker, a_form, move_types, tera_type, a_weather, terrain, a_grounded):
        typed = {"type": move["type"], "type_locked": move.get("type_locked", False)}
        m = calculate_type_multiplier(mechanics.chart, att, dfd, typed)
        if move["type"] == STELLAR:                 # Stellar Tera Blast: x1 on every untera type (the duo never is)
            m = 1.0
        if move["fixed_damage"]:
            m = 0.0 if m == 0 else 1.0
        elif defender.item and resist_berry_acts(
                defender.item, get_actual_move_type(att, move),
                calculate_type_multiplier(mechanics.chart, att, dfd, typed, ability_resistances=False), attacker.ability):
            m *= 0.5                                # #120: the defender's resist berry halves this hit (once); #126: it
                                                    # reads the type effectiveness, before Thick Fat / Heatproof
        if not move["fixed_damage"] and (weather or terrain):                    # #119: on the move type after -ate / Normalize
            m *= field_modifier(get_actual_move_type(att, move), d_weather, terrain, a_grounded, d_grounded)
            m *= move.get("power", 1.0)             # Weather Ball / Terrain Pulse doubled (#119)
        if best is None or m > best.multiplier or (m == best.multiplier and name < best.move):
            best = Hit(defender.species_id, name, m)
    return best or Hit(defender.species_id, None, 1.0)


def duo_type_matchup(mechanics: Mechanics, candidate: Fighter, duo, *, tera: bool = False,
                     move_types: bool = False, field: bool = False, items: bool = False) -> DuoTypeMatchup:
    """Type matchup of `candidate` against the two Fighters of `duo` (see the module docstring). tera=True: the
    candidate is Terastallized into its Tera type, if it has one (the duo never is). move_types=True: variable-type
    moves take the type they have (move_type()), else their listed type. field=True: the weather / terrain the duo
    sets (duo_field()) applies. items=True: the fighters' held items apply (Fighter.item, #120), else none."""
    if not items:
        candidate, duo = replace(candidate, item=""), [replace(f, item="") for f in duo]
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
    weather, terrain = duo_field(duo) if field else (None, None)
    if any(f.ability in WEATHER_NEGATION for f in fighters):
        weather = None
    c_defends = {**c_form, "types": [tera_type]} if tera_type and tera_type != STELLAR else c_form   # Stellar keeps its types
    hits = [_best(mechanics, c, c_form, d, d_form, move_types, tera_type, weather, terrain, c_defends["types"])
            for d, d_form in pairs]
    threats = [_best(mechanics, d, d_form, c, c_defends, move_types, weather=weather, terrain=terrain)
               for d, d_form in pairs]
    offense = sum(score_of(h.multiplier) for h in hits) / 2
    defense = -sum(score_of(h.multiplier) for h in threats) / 2
    return DuoTypeMatchup(0.5 * offense + 0.5 * defense, offense, defense, hits, threats, stab_only, [], tera_type,
                          weather, terrain)
