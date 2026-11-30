"""Damage engine: the game's integer damage chain, one explicit modifier per step, in game-rule order.

    1. base damage            floor(floor(floor(2L/5 + 2) * power * A / D) / 50) + 2      (base_damage)
    2. random roll            floor(d * r / 100) for r = 85..100: the 16 rolls
    3. STAB                   d * 1.5, game rounding (halves round down)
    4. type effectiveness     floor(d * multiplier); the defender's ability resistances / immunities are in it (type_calc)
    5. at least 1 damage      unless the target is immune (multiplier 0)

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


def poke_round(value):
    """The game's rounding: to the nearest integer, an exact half rounds down."""
    whole = math.floor(value)
    return whole + 1 if value - whole > 0.5 else whole


def apply_modifier(value, modifier):
    """value * modifier the way the game applies a modifier: as n / 4096, rounded with poke_round."""
    return poke_round(value * round(modifier * 4096) / 4096)


def damage_rolls(base_damage, stab_modifier, type_modifier):
    """The 16 damage rolls, lowest first, after base damage (steps 2-5 of the module docstring)."""
    rolls = []
    for r in ROLLS:
        damage = math.floor(base_damage * r / 100)              # 2. random roll
        damage = apply_modifier(damage, stab_modifier)          # 3. STAB
        damage = math.floor(damage * type_modifier)             # 4. type effectiveness
        if type_modifier > 0:
            damage = max(1, damage)                             # 5. at least 1
        rolls.append(damage)
    return rolls


def _ko_chance(rolls, hp):
    return sum(d >= hp for d in rolls) / len(rolls) * 100


# DAMAGE CALC
def calculate_damage(
    attacker,
    defender,
    move,
    type_chart_df
):
    attack_stat, defense_stat = get_battle_stats(attacker, defender, move)
    base_damage = calc_base_damage(attacker=attacker, move=move, attack_stat=attack_stat, defense_stat=defense_stat)
    stab_modifier = get_stab_modifier(attacker, {**move, "type": get_actual_move_type(attacker, move)})
    type_modifier = calculate_type_multiplier(type_chart_df, attacker, defender, move)

    rolls = damage_rolls(base_damage, stab_modifier, type_modifier)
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
        "type_modifier": type_modifier,
        "stab": stab_modifier,
        "category": move["damage_class"]
    }
