"""Damage engine: the game's integer damage chain, one explicit modifier per step, in game-rule order.

    1. base damage            floor(floor(floor(2L/5 + 2) * power * A / D) / 50) + 2      (base_damage)
    2. spread move            d * 0.75 when the move hits more than one target (field["multiple_targets"]), game rounding
    3. weather                d * 1.5 / 0.5 for a Fire / Water move in sun, Water / Fire in rain, game rounding
    4. critical hit           floor(d * 1.5) when move["critical_hit"] is true
    5. random roll            floor(d * r / 100) for r = 85..100: the 16 rolls
    6. STAB                   d * 1.5, game rounding (halves round down)
    7. type effectiveness     floor(d * multiplier); the defender's ability resistances / immunities are in it (type_calc)
    8. at least 1 damage      unless the target is immune (multiplier 0)

field: {"multiple_targets": bool, "weather": "sun" | "rain" | None} (both optional). Whether a move hits more than one
target is the caller's input: the engine does not know move targets or how many Pokémon are on the field.

Weather: the move type after abilities (-ate, Normalize) decides it. Only the damage modifier is modelled: no Cloud
Nine / Air Lock, Utility Umbrella, Hydro Steam, Weather Ball, weather-boosted abilities (Chlorophyll, Solar Power,
Protosynthesis...), sand / snow defence boosts, or primal weather (Fire / Water moves failing).

Critical hit: the caller says whether the hit is critical (no crit-rate roll). A critical hit also ignores the
attacker's negative / the defender's positive stat stages and screens; stages and screens are not modelled yet, so
that part has nothing to act on (stat stages: #65).

Reference: @smogon/calc 0.10.0, Gen 9 (python/test/test_damage_reference.py). Modifiers not listed here are not modelled.
"""
import math
import random
from python.calculations.type_calc import (
    calculate_type_multiplier,
    get_actual_move_type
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

ROLLS = range(85, 101)
SPREAD_MODIFIER = 0.75
CRIT_MODIFIER = 1.5
WEATHER_MODIFIERS = {"sun": {"fire": 1.5, "water": 0.5}, "rain": {"water": 1.5, "fire": 0.5}}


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


def crit_modifier(move):
    """1.5 on a critical hit, otherwise 1."""
    return CRIT_MODIFIER if move.get("critical_hit") else 1


def damage_rolls(base_damage, stab_modifier, type_modifier, spread=1, crit=1, weather=1):
    """The 16 damage rolls, lowest first, after base damage (steps 2-8 of the module docstring)."""
    damage = apply_modifier(base_damage, spread)                # 2. spread move
    damage = apply_modifier(damage, weather)                    # 3. weather
    damage = math.floor(damage * crit)                          # 4. critical hit
    rolls = []
    for r in ROLLS:
        roll = math.floor(damage * r / 100)                     # 5. random roll
        roll = apply_modifier(roll, stab_modifier)              # 6. STAB
        roll = math.floor(roll * type_modifier)                 # 7. type effectiveness
        if type_modifier > 0:
            roll = max(1, roll)                                 # 8. at least 1
        rolls.append(roll)
    return rolls


def _ko_chance(rolls, hp):
    return sum(d >= hp for d in rolls) / len(rolls) * 100


# DAMAGE CALC
def calculate_damage(
    attacker,
    defender,
    move,
    type_chart_df,
    field=None
):
    attack_stat, defense_stat = get_battle_stats(attacker, defender, move)
    base_damage = calc_base_damage(attacker=attacker, move=move, attack_stat=attack_stat, defense_stat=defense_stat)
    move_type = get_actual_move_type(attacker, move)
    stab_modifier = get_stab_modifier(attacker, {**move, "type": move_type})
    type_modifier = calculate_type_multiplier(type_chart_df, attacker, defender, move)

    spread, crit, weather = spread_modifier(field), crit_modifier(move), weather_modifier(field, move_type)
    rolls = damage_rolls(base_damage, stab_modifier, type_modifier, spread, crit, weather)
    final_damage = random.choice(rolls)
    hp = defender["stats"]["hp"]

    return {
        "damage": final_damage,
        "damage_percent": round(final_damage / hp * 100, 2),
        "min_damage": rolls[0],
        "max_damage": rolls[-1],
        "rolls": rolls,
        "ohko_chance": round(_ko_chance(rolls, hp), 2),
        "two_hko_chance": round(_ko_chance(rolls, hp / 2), 2),    # the same roll twice
        "spread_modifier": spread,
        "crit_modifier": crit,
        "weather_modifier": weather,
        "type_modifier": type_modifier,
        "stab": stab_modifier,
        "category": move["damage_class"]
    }
