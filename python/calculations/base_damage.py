import math


def calc_base_damage(attacker, move, attack_stat, defense_stat):
    """Game base damage: floor(floor(floor(2 * level / 5 + 2) * power * attack / defense) / 50) + 2."""
    level_factor = math.floor(2 * attacker["level"] / 5 + 2)
    return math.floor(math.floor(level_factor * move["power"] * attack_stat / defense_stat) / 50) + 2
