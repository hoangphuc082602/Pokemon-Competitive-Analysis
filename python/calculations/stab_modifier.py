"""STAB (same-type attack bonus), Gen 9 rules with Terastallization (#64).

move["type"] is the type after abilities (-ate, Normalize). attacker["types"] are the original types;
attacker["tera_type"] (optional, None = not Terastallized) is the Tera type. Each source adds to 1x:
    +0.5   the move is one of the original types (kept after Terastallizing)
    +0.5   the move is the Tera type
    Adaptability, when the move is one of the current types (the Tera type alone once Terastallized):
    +0.25  if the Tera type is also an original type, otherwise +0.5
So: 1.5x, 2x (Tera type = original type), Adaptability 2x / 2.25x (Tera type = original type).
Stellar Tera, Protean / Libero and the Tera 60 base-power floor are not modelled.
Reference: @smogon/calc 0.10.0 getStabMod (python/test/test_damage_reference.py).
"""
from python.calculations.type_calc import normalize_ability_name


def get_stab_modifier(attacker, move):
    move_type, tera_type = move["type"], attacker.get("tera_type")
    original = move_type in attacker["types"]
    stab = 1 + 0.5 * original + 0.5 * (tera_type == move_type)
    current = move_type == tera_type if tera_type else original
    if normalize_ability_name(attacker.get("ability")) == "adaptability" and current:
        stab += 0.25 if tera_type in attacker["types"] else 0.5
    return stab
