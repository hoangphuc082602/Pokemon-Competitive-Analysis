"""Damage engine: the game's integer damage chain, one explicit modifier per step, in game-rule order.

    0a. stat stages           floor(stat * (2 + n) / 2), or floor(stat * 2 / (2 - n)) for a drop, on the attack and
                              defence stats the move uses (attack_stat_source, stat_stages: n = -6..+6); a critical
                              hit, then Unaware, ignore stages
    0a'. snow / sand          the defence stat x1.5, game rounding: Snow on an Ice-type defender's Def, Sand on a
                              Rock-type defender's SpD (weather_defense_modifier)
    0b. attack modifiers      chained 4096-based on the attack stat, game rounding, at least 1 (attack_modifiers): a
                              burned attacker's Guts x1.5, then the defender's ability resistance x0.5 (#126)
    0c. base power            power x the chained base-power modifiers (power_modifiers), game rounding, at least 1
    1. base damage            floor(floor(floor(2L/5 + 2) * power * A / D) / 50) + 2      (base_damage)
    2. spread move            d * 0.75 when the move hits more than one target (field["multiple_targets"]), game rounding
    3. weather                d * 1.5 / 0.5 for a Fire / Water move in sun, Water / Fire in rain, game rounding
    4. critical hit           floor(d * 1.5) when move["critical_hit"] is true
    5. random roll            floor(d * r / 100) for r = 85..100: the 16 rolls
    6. STAB                   d * 1.5 / 2 / 2.25, game rounding (halves round down); Tera and Adaptability (stab_modifier)
    7. type effectiveness     floor(d * multiplier); the defender's ability immunities are in it, not its ability
                              resistances (step 0b) (type_calc)
    8. burn                   floor(d * 0.5) for a physical move of a burned attacker, except Guts and Facade
    9. final modifiers        d * the chained final modifiers (final_modifiers), at least 1, game rounding,
                              unless the target is immune (multiplier 0)

field: {"multiple_targets": bool, "weather": "sun" | "rain" | "snow" | "sand" | None, "defender_screens": ["reflect", "light-screen",
"aurora-veil"], "doubles": bool} (all optional; doubles defaults to true, VGC). Whether a move hits more than one target
and whether the battle has more than one Pokémon per side are the caller's input: the engine does not know move targets
or how many Pokémon are on the field.

Weather: the move type after abilities (-ate, Normalize) decides it. Only the damage modifier is modelled: no Cloud
Nine / Air Lock, Utility Umbrella, Hydro Steam, Weather Ball, weather-boosted abilities (Chlorophyll, Solar Power,
Protosynthesis...), or primal weather (Fire / Water moves failing).

Snow / sand (#96): Snow gives an Ice-type defender Def x1.5, Sand a Rock-type defender SpD x1.5, on the defence stat
after its stage (a critical hit keeps it), pokeRound(defense * 3 / 2) as @smogon/calc 0.10.0 (calculateDefenseSMSSSV).
Snow Warning / Sand Stream are not read: the weather is the caller's choice. Not modelled: sandstorm / snow chip damage,
Sand Force / Sand Rush / Slush Rush / Ice Body, a Terastallized defender's type, Cloud Nine / Air Lock.

Critical hit: the caller says whether the hit is critical (no crit-rate roll). A critical hit also ignores the
attacker's negative and the defender's positive stat stage (stat_stages) and the defender's screens (screen_modifier).

Screens (#86): field["defender_screens"], the screens on the defender's side. Reflect (physical), Light Screen (special),
Aurora Veil (both): a final modifier, 2732 / 4096 when field["doubles"] (more than one Pokémon per side), 2048 / 4096 in
singles; Reflect / Light Screen do not stack with Aurora Veil; ignored by a critical hit. Not modelled: Infiltrator,
Brick Break / Psychic Fangs / Raging Bull breaking them, the turns left.

Stat stages: side["boosts"] = {"atk", "def", "spatk", "spdef": -6..+6} (optional, the caller's input: the final stage);
the stage of the attack stat and the defender's defence stat for the move's category are read. Stage-changing
abilities, moves and items (Intimidate, Simple, Contrary, Clear Body, Defiant...) are not modelled: the caller gives
the final stage.

Stage-related abilities and moves (#91), as @smogon/calc 0.10.0: the attack stat is the user's Atk / SpA, the target's
Atk for Foul Play (with the target's Atk stage), the user's Def for Body Press (with its Def stage) (attack_stat_source,
by move["name"]); burn, Guts and the other attack-side effects stay the user's. A defender's Unaware ignores the attack
stage (Foul Play's too), unless the attacker has Mold Breaker (or Teravolt / Turboblaze, #97; Ability Shield not modelled); an attacker's Unaware
ignores the defender's defence stage. A critical hit decides first (ignored_by "critical-hit"). Not modelled: moves
ignoring the defence stage (Sacred Sword, Darkest Lariat), Psyshock / Psystrike / Secret Sword (special, against Def),
Shell Side Arm, Photon Geyser / Tera Blast picking their category, Hustle.

Base-power modifiers (#66), chained 4096-based in this order: Facade x2 (burned), Technician x1.5 (listed power 60 or less)
/ Mega Launcher x1.5 (a pulse move) / Sharpness x1.5 (a slicing move) (#95),
Fairy Aura x1.33 (a Fairy move, the attacker's or the defender's ability; allies and Aura Break not modelled), Tough
Claws x1.3 (5325 / 4096, a contact move, #95), -ate /
Normalize x1.2 (a move whose
type the ability changed; Normalize: every move), type-boosting item x1.2 (TYPE_ITEMS: the attacker's side["item"]
boosts a move of its type).

Move flags (#95): contact / pulse / slicing are read from move["name"] (move_flags.py: PokéAPI slugs, the flags of
@smogon/calc 0.10.0 / Pokémon Showdown); a move without a name has none. Not modelled: Protective Pads, Punching Glove
and Long Reach removing contact, Shell Side Arm (contact only when physical: never boosted),
Strong Jaw, Iron Fist, Punk Rock.

Final modifiers (#66), chained 4096-based in this order: screen (#86), Multiscale x0.5 (the defender is assumed at full HP; Mold
Breaker, Teravolt or Turboblaze ignores it, #97), resist berry x0.5 (RESIST_BERRIES: the defender's side["item"], on a
super-effective move of its type; Chilan Berry on any Normal move, #120; not eaten when the attacker has Unnerve / As One). A berry is assumed uneaten.

Focus Sash (#94): the defender's side["item"]; at full HP (assumed) it survives a hit that would KO it, with 1 HP
(Pokémon Showdown data/items.ts, focussash.onDamage). The rolls are the damage the hit would do and are not changed:
ohko_chance counts no roll, focus_sash_chance = the % of rolls it stops. An item: Mold Breaker does not break it. The 2HKO
estimate is unchanged (a roll that would OHKO also does at least half the HP). A multi-hit move breaks it: the first
hit leaves 1 HP, the next KOs, so with 2+ hits the sash stops nothing. Not modelled: Klutz / Magic Room / Embargo, a sash
already used.

Multi-hit moves (#94): move["hits"] (optional, the caller's input), checked against the move's range (MULTI_HIT_MOVES,
by move["name"]); default: the fixed count, 3 for 2-5 hits (5 with Skill Link), the most for a move that checks
accuracy hit by hit (HIT_BY_HIT_ACCURACY, 1..max allowed). Each hit is a full calculation with its own 16 rolls
(hit_rolls): Triple Axel / Triple Kick hit n has n x the listed power (ESCALATING_POWER); Multiscale and a resist berry
act on the first hit only; Surging Strikes always crits (ALWAYS_CRITICAL). rolls[i] = the sum of roll i of every hit
(as @smogon/calc); the KO chances count every combination of the hits' own rolls. Not modelled: Loaded Dice, Parental
Bond, Beat Up, Dragon Darts hitting two targets, Scale Shot's stat changes, a hit missing.

Ability resistances (#126): the defender's Thick Fat (Fire / Ice), Heatproof (Fire) and Purifying Salt (Ghost) halve
the attack stat (Showdown onSourceModifyAtk / SpA; @smogon/calc 0.10.0 Gen 9 atMods 2048), not the type multiplier: a
resist berry still sees the super-effective hit. Mold Breaker, Teravolt or Turboblaze ignores them. Not modelled: Water
Bubble, Ice Scales (a final modifier), Dry Skin's Fire weakness, Fluffy.

Burn: attacker["burned"] is the caller's input. Guts and Facade react to any status in the game; only burn is
modelled, so they act only on a burned attacker. The move's name (move["name"], optional) is read for Facade only.

Tera: attacker["tera_type"] (optional) changes STAB only (stab_modifier). Not modelled: a Terastallized defender's
type, Tera Blast's type / category, the 60 base-power floor for Tera-type moves, Stellar.

Reference: @smogon/calc 0.10.0, Gen 9 (python/test/test_damage_reference.py). Modifiers not listed here are not modelled.
"""
import math
import random
from python.calculations.type_calc import (
    OFFENSIVE_TYPE_OVERRIDE,
    ability_resistance,
    calculate_type_multiplier,
    get_actual_move_type,
    normalize_ability_name,
    breaks_abilities
)
from python.calculations.get_battle_stats import (
    get_battle_stats
)
from python.calculations.stab_modifier import (
    get_stab_modifier
)
from python.calculations.base_damage import (
    calc_base_damage
)
from python.calculations.move_flags import has_flag, move_slug

ROLLS = range(85, 101)
SPREAD_MODIFIER = 0.75
CRIT_MODIFIER = 1.5
BURN_MODIFIER = 0.5
GUTS_MODIFIER = 1.5
FACADE_MODIFIER = 8192          # 4096-based modifiers, chained (chain_modifiers)
TECHNICIAN_MODIFIER, TECHNICIAN_MAX_POWER = 6144, 60
FLAG_ABILITIES = {"mega-launcher": ("pulse", 6144), "sharpness": ("slicing", 6144)}   # #95, Technician's group
TOUGH_CLAWS_MODIFIER = 5325   # after Fairy Aura, not in FLAG_ABILITIES: the game's order (#95)
AURA_MODIFIER, AURAS = 5448, {"fairy-aura": "fairy"}
ATE_MODIFIER = TYPE_ITEM_MODIFIER = 4915
TYPE_ITEMS = {"fairy-feather": "fairy", "mystic-water": "water", "black-glasses": "dark", "charcoal": "fire",
              "dragon-fang": "dragon", "spell-tag": "ghost", "silk-scarf": "normal"}   # #66: the most used ones
MULTISCALE_MODIFIER = RESIST_BERRY_MODIFIER = 2048
# #66, all 17 since #120: a super-effective move of the berry's type; Chilan Berry: any Normal move (Showdown, @smogon/calc)
RESIST_BERRIES = {"occa-berry": "fire", "passho-berry": "water", "wacan-berry": "electric", "rindo-berry": "grass",
                  "yache-berry": "ice", "chople-berry": "fighting", "kebia-berry": "poison", "shuca-berry": "ground",
                  "coba-berry": "flying", "payapa-berry": "psychic", "tanga-berry": "bug", "charti-berry": "rock",
                  "kasib-berry": "ghost", "haban-berry": "dragon", "colbur-berry": "dark", "babiri-berry": "steel",
                  "roseli-berry": "fairy"}
CHILAN_BERRY = "chilan-berry"
FOCUS_SASH = "focus-sash"
UNNERVE = {"unnerve", "as-one-glastrier", "as-one-spectrier"}   # the defender cannot eat its berry
POWER_CHAIN_BOUNDS, FINAL_CHAIN_BOUNDS, ATTACK_CHAIN_BOUNDS = (41, 2097152), (41, 131072), (410, 131072)
GUTS_ATTACK_MODIFIER, ABILITY_RESISTANCE_MODIFIER = 6144, 2048
SCREENS = {"reflect": "physical", "light-screen": "special", "aurora-veil": None}   # None: both categories
SCREEN_MODIFIER_DOUBLES, SCREEN_MODIFIER_SINGLES = 2732, 2048
# Multi-hit moves (#94): (min, max) hits from PokéAPI move_meta.csv min_hits / max_hits; the Gen 9 moves it lacks
# (population-bomb, tachyon-cutter, triple-dive, twin-beam) from @smogon/calc 0.10.0 move data (multihit). Beat Up (power
# from the party) is not listed.
MULTI_HIT_MOVES = {
    **dict.fromkeys(("double-slap", "comet-punch", "fury-attack", "pin-missile", "spike-cannon", "barrage", "fury-swipes",
                     "bone-rush", "arm-thrust", "bullet-seed", "icicle-spear", "rock-blast", "tail-slap", "water-shuriken",
                     "scale-shot"), (2, 5)),
    **dict.fromkeys(("double-kick", "twineedle", "bonemerang", "double-hit", "dual-chop", "gear-grind", "double-iron-bash",
                     "dragon-darts", "dual-wingbeat", "tachyon-cutter", "twin-beam"), (2, 2)),
    **dict.fromkeys(("triple-kick", "triple-axel", "surging-strikes", "triple-dive"), (3, 3)),
    "population-bomb": (10, 10)}
HIT_BY_HIT_ACCURACY = {"triple-kick", "triple-axel", "population-bomb"}   # stops at a miss: 1..max hits
ESCALATING_POWER = {"triple-kick", "triple-axel"}                          # hit n: n x the listed power
ALWAYS_CRITICAL = {"surging-strikes"}
WEATHER_MODIFIERS = {"sun": {"fire": 1.5, "water": 0.5}, "rain": {"water": 1.5, "fire": 0.5}}
WEATHER_DEFENSE = {"snow": ("ice", "physical"), "sand": ("rock", "special")}   # (defender type, move category) x1.5
WEATHER_DEFENSE_MODIFIER = 1.5
ATTACK_STAT_SOURCE = {"foul-play": ("defender", "atk"), "body-press": ("attacker", "def")}   # #91


def poke_round(value):
    """The game's rounding: to the nearest integer, an exact half rounds down."""
    whole = math.floor(value)
    return whole + 1 if value - whole > 0.5 else whole


def apply_modifier(value, modifier):
    """value * modifier the way the game applies a modifier: as n / 4096, rounded with poke_round."""
    return poke_round(value * round(modifier * 4096) / 4096)


def spread_modifier(field):
    """0.75 when the move hits more than one target, otherwise 1."""
    return SPREAD_MODIFIER if (field or {}).get("multiple_targets") else 1


def weather_modifier(field, move_type):
    """1.5 / 0.5 for a Fire or Water move in sun or rain, otherwise 1."""
    return WEATHER_MODIFIERS.get((field or {}).get("weather"), {}).get(move_type, 1)


def weather_defense_modifier(field, defender, move):
    """1.5 when the weather boosts the defence stat this move uses (Snow: an Ice-type's Def, Sand: a Rock-type's SpD),
    otherwise 1."""
    boosted_type, category = WEATHER_DEFENSE.get((field or {}).get("weather"), (None, None))
    if boosted_type in defender.get("types", ()) and move["damage_class"] == category:
        return WEATHER_DEFENSE_MODIFIER
    return 1


def screen_modifier(field, move):
    """The defender's screen that acts on this move, (name, 4096-based modifier), or None: Aurora Veil over Reflect /
    Light Screen (they do not stack), the screen of the move's category otherwise; none on a critical hit."""
    field = field or {}
    screens = field.get("defender_screens") or ()
    if move.get("critical_hit"):
        return None
    if "aurora-veil" in screens:
        name = "aurora-veil"
    else:
        name = next((s for s in screens if SCREENS.get(s) == move["damage_class"]), None)
    if name is None:
        return None
    return name, SCREEN_MODIFIER_DOUBLES if field.get("doubles", True) else SCREEN_MODIFIER_SINGLES


def chain_modifiers(mods, bounds):
    """Several 4096-based modifiers as one, the game's way: each link rounded, (m * mod + 2048) >> 12, then bounded."""
    m = 4096
    for mod in mods:
        if mod != 4096:
            m = (m * mod + 2048) >> 12
    return max(bounds[0], min(bounds[1], m))


def _item(side):
    """The held item as a PokéAPI slug ('Silk Scarf' -> 'silk-scarf'): the same normalisation as ability names."""
    return normalize_ability_name(side.get("item"))


def power_modifiers(attacker, defender, move, move_type, facade):
    """The base-power modifiers that act, in the game's order: [(name, 4096-based modifier)]."""
    mods = [("facade", FACADE_MODIFIER)] if facade else []
    ability = normalize_ability_name(attacker.get("ability"))
    if ability == "technician" and move["power"] <= TECHNICIAN_MAX_POWER:
        mods.append((ability, TECHNICIAN_MODIFIER))
    elif ability in FLAG_ABILITIES and has_flag(move, FLAG_ABILITIES[ability][0]):
        mods.append((ability, FLAG_ABILITIES[ability][1]))
    for aura, aura_type in AURAS.items():
        if move_type == aura_type and aura in (ability, normalize_ability_name(defender.get("ability"))):
            mods.append((aura, AURA_MODIFIER))
    if ability == "tough-claws" and has_flag(move, "contact"):
        mods.append((ability, TOUGH_CLAWS_MODIFIER))
    if ability in OFFENSIVE_TYPE_OVERRIDE and (ability == "normalize" or move["type"].lower() == "normal"):
        mods.append((ability, ATE_MODIFIER))
    item = _item(attacker)
    if TYPE_ITEMS.get(item) == move_type:
        mods.append((item, TYPE_ITEM_MODIFIER))
    return mods


def attack_modifiers(attacker, defender, move_type, guts):
    """The attack-stat modifiers that act, in @smogon/calc's order: [(name, 4096-based modifier)]. guts: the Guts
    modifier of burn_effects (1: none); the defender's ability resistance (type_calc.ability_resistance, #126)."""
    mods = [("guts", GUTS_ATTACK_MODIFIER)] if guts != 1 else []
    if ability_resistance(attacker, defender, move_type) != 1:
        mods.append((normalize_ability_name(defender.get("ability")), ABILITY_RESISTANCE_MODIFIER))
    return mods


def final_modifiers(attacker, defender, move, move_type, type_modifier, field=None, first_hit=True):
    """The final modifiers that act, in the game's order: [(name, 4096-based modifier)]. Multiscale (full HP) and a
    resist berry (eaten) act on the first hit of a multi-hit move only."""
    screen = screen_modifier(field, move)
    mods = [screen] if screen else []
    if not first_hit:
        return mods
    if (normalize_ability_name(defender.get("ability")) == "multiscale"
            and not breaks_abilities(attacker.get("ability"))):
        mods.append(("multiscale", MULTISCALE_MODIFIER))
    berry = _item(defender)
    if resist_berry_acts(berry, move_type, type_modifier, attacker.get("ability")):
        mods.append((berry, RESIST_BERRY_MODIFIER))
    return mods


def resist_berry_acts(berry, move_type, type_modifier, attacker_ability):
    """True when the defender's `berry` halves a hit (#66, #120): a resist berry on a super-effective move of its type,
    Chilan Berry on any Normal move that hits; not eaten against Unnerve / As One. Read by the duo type matchup too."""
    berry = normalize_ability_name(berry)
    acts = (RESIST_BERRIES.get(berry) == move_type and type_modifier > 1) or (berry == CHILAN_BERRY and type_modifier > 0
                                                                              and move_type == "normal")
    return acts and normalize_ability_name(attacker_ability) not in UNNERVE


def base_power(power, mods):
    """The power after its modifiers: power x chain / 4096, game rounding, at least 1."""
    return max(1, poke_round(power * chain_modifiers([m for _, m in mods], POWER_CHAIN_BOUNDS) / 4096))


def _is_facade(move):
    return move_slug(move) == "facade"


def hit_range(move):
    """(fewest, most) hits the move can land: (1, 1) for a single-hit move; 1..max for a hit-by-hit accuracy move."""
    slug = move_slug(move)
    low, high = MULTI_HIT_MOVES.get(slug, (1, 1))
    return (1, high) if slug in HIT_BY_HIT_ACCURACY else (low, high)


def hit_count(attacker, move):
    """move["hits"] checked against hit_range, or the default: the most for a fixed count, Skill Link or a hit-by-hit
    accuracy move, otherwise the fewest + 1 (3 for 2-5 hits, as @smogon/calc)."""
    low, high = hit_range(move)
    hits = move.get("hits")
    if hits is None:
        fixed = low == high or move_slug(move) in HIT_BY_HIT_ACCURACY
        return high if fixed or normalize_ability_name(attacker.get("ability")) == "skill-link" else low + 1
    if type(hits) is not int or not low <= hits <= high:
        raise ValueError(f"move.hits must be an integer {low}..{high} for {move.get('name') or 'this move'}, got {hits!r}")
    return hits


def _has_guts(attacker):
    return normalize_ability_name(attacker.get("ability")) == "guts"


def burn_effects(attacker, move):
    """What a burn does to this attack: (Facade doubled, Guts attack modifier, burn modifier).

    Not burned: (False, 1, 1). Burned: Facade's power x2 (step 0c) and not halved; Guts x1.5 on the attack of a physical
    move and not halved; any other physical move x0.5 (step 8).
    """
    if not attacker.get("burned"):
        return False, 1, 1
    facade, physical = _is_facade(move), move["damage_class"] == "physical"
    guts = GUTS_MODIFIER if _has_guts(attacker) and physical else 1
    burn = BURN_MODIFIER if physical and guts == 1 and not facade else 1
    return facade, guts, burn


def apply_stage(stat, stage):
    """The stat at a stage: floor(stat * (2 + n) / 2) for a boost, floor(stat * 2 / (2 - n)) for a drop."""
    return stat * (2 + stage) // 2 if stage >= 0 else stat * 2 // (2 - stage)


def attack_stat_source(move):
    """(side, stat) the attack stat comes from: Foul Play the target's Atk, Body Press the user's Def (by move["name"]),
    otherwise the user's Atk / SpA for the move's category (#91)."""
    slug = move_slug(move)
    if slug in ATTACK_STAT_SOURCE:
        return ATTACK_STAT_SOURCE[slug]
    return "attacker", "atk" if move["damage_class"] == "physical" else "spatk"


def _has_unaware(side):
    return normalize_ability_name(side.get("ability")) == "unaware"


def stat_stages(attacker, defender, move):
    """(attack stage, defence stage, ignored stages) applied to the attack stat (attack_stat_source) and the defence
    stat of the move's category. A stage is ignored, in @smogon/calc 0.10.0's order, by a critical hit (the attack
    side's negative, the defender's positive stage), then by Unaware: the defender's ignores the attack stage (Foul
    Play's too), the attacker's the defence stage. ignored: [{"side", "stat", "stage", "ignored_by"}], non-zero stages
    only."""
    critical = move.get("critical_hit")
    source, attack_key = attack_stat_source(move)
    defense_key = "def" if move["damage_class"] == "physical" else "spdef"
    sides = {"attacker": attacker, "defender": defender}
    attack = (sides[source].get("boosts") or {}).get(attack_key, 0)
    defense = (defender.get("boosts") or {}).get(defense_key, 0)
    ignored = []

    def check(side, stat, stage, crit_ignores, unaware):
        if stage == 0:
            return 0
        reason = "critical-hit" if crit_ignores else "unaware" if unaware else None
        if reason is None:
            return stage
        ignored.append({"side": side, "stat": stat, "stage": stage, "ignored_by": reason})
        return 0

    # only the attacker's Mold Breaker (Teravolt / Turboblaze, #97) breaks an ability (the defender's Unaware), as @smogon/calc
    defender_unaware = _has_unaware(defender) and not breaks_abilities(attacker.get("ability"))
    attack = check(source, attack_key, attack, critical and attack < 0, defender_unaware)
    defense = check("defender", defense_key, defense, critical and defense > 0, _has_unaware(attacker))
    return attack, defense, ignored


def crit_modifier(move):
    """1.5 on a critical hit, otherwise 1."""
    return CRIT_MODIFIER if move.get("critical_hit") else 1


def damage_rolls(base_damage, stab_modifier, type_modifier, spread=1, crit=1, weather=1, burn=1, final_4096=4096):
    """The 16 damage rolls, lowest first, after base damage (steps 2-9 of the module docstring). final_4096: the chained
    final modifiers, 4096-based (4096 = none); the other modifiers are plain multipliers."""
    damage = apply_modifier(base_damage, spread)                # 2. spread move
    damage = apply_modifier(damage, weather)                    # 3. weather
    damage = math.floor(damage * crit)                          # 4. critical hit
    rolls = []
    for r in ROLLS:
        roll = math.floor(damage * r / 100)                     # 5. random roll
        roll = apply_modifier(roll, stab_modifier)              # 6. STAB
        roll = math.floor(roll * type_modifier)                 # 7. type effectiveness
        roll = math.floor(roll * burn)                          # 8. burn
        if type_modifier > 0:
            roll = poke_round(max(1, roll * final_4096 / 4096))      # 9. final modifiers, at least 1
        rolls.append(roll)
    return rolls


def total_distribution(hit_rolls):
    """{total damage: number of roll combinations}: every hit rolls on its own (16 ** hits combinations)."""
    totals = {0: 1}
    for rolls in hit_rolls:
        nxt = {}
        for total, count in totals.items():
            for r in rolls:
                nxt[total + r] = nxt.get(total + r, 0) + count
        totals = nxt
    return totals


def _ko_chance(totals, hp):
    return sum(c for t, c in totals.items() if t >= hp) / sum(totals.values()) * 100


def ohko_chances(defender, totals, hits, hp):
    """(OHKO chance, Focus Sash chance), % of the roll combinations: a defender's Focus Sash (full HP assumed) stops a
    single hit that would KO it, so the OHKO chance moves to the sash chance; with 2+ hits the next hit KOs at 1 HP."""
    ko = _ko_chance(totals, hp)
    return (0.0, ko) if _item(defender) == FOCUS_SASH and hits == 1 else (ko, 0.0)


# DAMAGE CALC
def calculate_damage(
    attacker,
    defender,
    move,
    type_chart_df,
    field=None
):
    hits = hit_count(attacker, move)
    if move_slug(move) in ALWAYS_CRITICAL:
        move = {**move, "critical_hit": True}
    source, attack_key = attack_stat_source(move)                # Foul Play / Body Press (#91)
    attack_stat = (attacker if source == "attacker" else defender)["stats"][attack_key]
    _, defense_stat = get_battle_stats(attacker, defender, move)
    attack_stage, defense_stage, ignored_stages = stat_stages(attacker, defender, move)
    attack_stat, defense_stat = apply_stage(attack_stat, attack_stage), apply_stage(defense_stat, defense_stage)  # 0a.
    weather_defense = weather_defense_modifier(field, defender, move)
    defense_stat = poke_round(defense_stat * weather_defense)    # 0a'. snow / sand
    facade, guts, burn = burn_effects(attacker, move)
    move_type = get_actual_move_type(attacker, move)
    attack_mods = attack_modifiers(attacker, defender, move_type, guts)
    attack_chain = chain_modifiers([m for _, m in attack_mods], ATTACK_CHAIN_BOUNDS)
    attack_stat = max(1, poke_round(attack_stat * attack_chain / 4096))   # 0b. Guts, ability resistance
    stab_modifier = get_stab_modifier(attacker, {**move, "type": move_type})
    type_modifier = calculate_type_multiplier(type_chart_df, attacker, defender, move, ability_resistances=False)
    spread, crit, weather = spread_modifier(field), crit_modifier(move), weather_modifier(field, move_type)

    hit_powers, hit_rolls = [], []
    for hit in range(hits):                                      # every hit is a full calculation (multi-hit, #94)
        listed = move["power"] * (hit + 1) if move_slug(move) in ESCALATING_POWER else move["power"]
        hit_power_mods = power_modifiers(attacker, defender, {**move, "power": listed}, move_type, facade)
        power = base_power(listed, hit_power_mods)               # 0c. base power
        base_damage = calc_base_damage(attacker=attacker, move={**move, "power": power}, attack_stat=attack_stat,
                                       defense_stat=defense_stat)
        hit_final_mods = final_modifiers(attacker, defender, move, move_type, type_modifier, field, first_hit=hit == 0)
        final = chain_modifiers([m for _, m in hit_final_mods], FINAL_CHAIN_BOUNDS)
        hit_rolls.append(damage_rolls(base_damage, stab_modifier, type_modifier, spread, crit, weather, burn, final))
        hit_powers.append(power)
        if hit == 0:
            power_mods, final_mods = hit_power_mods, hit_final_mods
    rolls = [sum(r) for r in zip(*hit_rolls)]                   # roll i of every hit, as @smogon/calc
    final_damage = random.choice(rolls)
    hp = defender["stats"]["hp"]
    totals = total_distribution(hit_rolls)
    ohko, sash = ohko_chances(defender, totals, hits, hp)

    return {
        "damage": final_damage,
        "damage_percent": round(final_damage / hp * 100, 2),
        "min_damage": rolls[0],
        "max_damage": rolls[-1],
        "rolls": rolls,
        "ohko_chance": round(ohko, 2),
        "focus_sash_chance": round(sash, 2),
        "two_hko_chance": round(_ko_chance(totals, hp / 2), 2),    # the same damage twice
        "spread_modifier": spread,
        "crit_modifier": crit,
        "weather_modifier": weather,
        "weather_defense_modifier": weather_defense,
        "burn_modifier": burn,
        "guts_modifier": guts,
        "attack_modifiers": [name for name, _ in attack_mods if name != "guts"],
        "attack_stage": attack_stage,
        "defense_stage": defense_stage,
        "ignored_stages": ignored_stages,
        "attack_stat_used": {"side": source, "stat": attack_key},
        "power": hit_powers[0],
        "hits": hits,
        "hit_range": list(hit_range(move)),
        "hit_rolls": hit_rolls,
        "hit_powers": hit_powers,
        "power_modifiers": [name for name, _ in power_mods if name != "facade"],
        "final_modifiers": [name for name, _ in final_mods],
        "type_modifier": type_modifier,
        "stab": stab_modifier,
        "category": move["damage_class"]
    }
