"""Damage rolls checked against a reference calculator (#59).

Source: @smogon/calc 0.10.0 (npm), `calculate(Generations.get(9), ...)`, level 50, IVs 31, no items, abilities that do
not change damage, no field effects; the 16 rolls are copied from `result.damage` (computed 2026-11-30). Base stats
are the ones that calculator uses for the species named. Seam: calc_facade.calculate (what the calc page calls).
"""
import pytest

from python.calculations.calc_facade import calculate

STATS = ("hp", "atk", "def", "spatk", "spdef", "spe")
NATURE = {"adamant": ("atk", "spatk"), "modest": ("spatk", "atk"), "calm": ("spdef", "atk"),
          "careful": ("spdef", "spatk"), "bold": ("def", "atk"), "hardy": (None, None)}
BASE = {"garchomp": (["dragon", "ground"], [108, 130, 95, 80, 85, 102]),
        "heatran": (["fire", "steel"], [91, 90, 106, 130, 106, 77]),
        "flutter-mane": (["ghost", "fairy"], [55, 55, 55, 135, 135, 135]),
        "rillaboom": (["grass"], [100, 125, 90, 60, 70, 85]),
        "incineroar": (["fire", "dark"], [95, 115, 90, 80, 90, 60]),
        "amoonguss": (["grass", "poison"], [114, 85, 70, 85, 80, 30])}
TYPE_CHART = [["ground", "fire", 2.0], ["ground", "steel", 2.0], ["fairy", "dragon", 2.0], ["grass", "fire", 0.5],
              ["rock", "fire", 2.0]]


def side(name, nature, **evs):
    types, base = BASE[name]
    up, down = NATURE[nature]
    return {"types": types, "ability": "", "base_stats": dict(zip(STATS, base)),
            "nature": {"increased": up, "decreased": down}, "evs": {s: evs.get(s, 0) for s in STATS}}


GARCHOMP = side("garchomp", "adamant", atk=252, spe=252)
HEATRAN = side("heatran", "calm", hp=252, spdef=252)
FLUTTER = side("flutter-mane", "modest", spatk=252, spe=252)
GARCHOMP_DEF = side("garchomp", "hardy", hp=4)
RILLABOOM = side("rillaboom", "adamant", hp=252, atk=252)
INCINEROAR_DEF = side("incineroar", "careful", hp=252, **{"def": 100})
INCINEROAR = side("incineroar", "careful", hp=252, atk=4)
AMOONGUSS = side("amoonguss", "bold", hp=252, **{"def": 252})

EARTHQUAKE = {"type": "ground", "power": 100, "damage_class": "physical"}
MOONBLAST = {"type": "fairy", "power": 95, "damage_class": "special"}
WOOD_HAMMER = {"type": "grass", "power": 120, "damage_class": "physical"}
BODY_SLAM = {"type": "normal", "power": 85, "damage_class": "physical"}

SINGLE_TARGET = [
    # id, attacker, defender, move, reference rolls (lowest to highest)
    ("garchomp earthquake vs heatran: stab, 4x", GARCHOMP, HEATRAN, EARTHQUAKE,
     [360, 364, 364, 372, 376, 376, 384, 388, 396, 396, 400, 408, 408, 412, 420, 424]),
    ("flutter mane moonblast vs garchomp: stab, 2x", FLUTTER, GARCHOMP_DEF, MOONBLAST,
     [210, 212, 216, 218, 218, 222, 224, 228, 230, 234, 234, 236, 240, 242, 246, 248]),
    ("rillaboom wood hammer vs incineroar: stab, 0.5x", RILLABOOM, INCINEROAR_DEF, WOOD_HAMMER,
     [54, 54, 54, 55, 56, 57, 57, 58, 59, 59, 60, 60, 61, 62, 63, 63]),
    ("incineroar body slam vs amoonguss: no stab, 1x", INCINEROAR, AMOONGUSS, BODY_SLAM,
     [33, 33, 33, 34, 34, 35, 35, 35, 36, 36, 37, 37, 37, 38, 38, 39]),
]


def run(attacker, defender, move, **extra):
    return calculate({"attacker": attacker, "defender": defender, "move": move, "type_chart": TYPE_CHART, **extra})


def test_level_50_stats_match_the_reference():
    # reference stats: Garchomp 183/200/115/90/105/154, Heatran 198/99/126/150/173/97
    out = run(GARCHOMP, HEATRAN, EARTHQUAKE)
    assert list(out["attacker_stats"].values()) == [183, 200, 115, 90, 105, 154]
    assert list(out["defender_stats"].values()) == [198, 99, 126, 150, 173, 97]


@pytest.mark.parametrize("attacker,defender,move,rolls", [c[1:] for c in SINGLE_TARGET], ids=[c[0] for c in SINGLE_TARGET])
def test_single_target_rolls_match_the_reference(attacker, defender, move, rolls):
    out = run(attacker, defender, move)
    assert out["rolls"] == rolls
    assert (out["min_damage"], out["max_damage"]) == (rolls[0], rolls[-1])


# ---- Spread move modifier (#60): 0.75 when the move hits more than one target, applied right after base damage ----
# Reference: the same calculator with Field({gameType: "Doubles"}), where a move targeting all adjacent Pokémon is
# counted as hitting more than one; with gameType "Singles" the same move is not reduced.
DAZZLING_GLEAM = {"type": "fairy", "power": 80, "damage_class": "special"}
ROCK_SLIDE = {"type": "rock", "power": 75, "damage_class": "physical"}
SPREAD = [
    ("garchomp earthquake vs heatran: stab, 4x", GARCHOMP, HEATRAN, EARTHQUAKE,
     [268, 268, 276, 276, 280, 280, 288, 288, 292, 292, 300, 300, 304, 304, 312, 316]),
    ("flutter mane dazzling gleam vs garchomp: stab, 2x", FLUTTER, GARCHOMP_DEF, DAZZLING_GLEAM,
     [132, 132, 134, 134, 138, 138, 140, 140, 144, 144, 146, 146, 150, 150, 152, 156]),
    ("rillaboom rock slide vs incineroar: no stab, 2x", RILLABOOM, INCINEROAR_DEF, ROCK_SLIDE,
     [68, 68, 68, 70, 70, 72, 72, 72, 74, 74, 76, 76, 76, 78, 78, 80]),
]


@pytest.mark.parametrize("attacker,defender,move,rolls", [c[1:] for c in SPREAD], ids=[c[0] for c in SPREAD])
def test_spread_move_hitting_more_than_one_target_matches_the_reference(attacker, defender, move, rolls):
    out = run(attacker, defender, move, field={"multiple_targets": True})
    assert out["rolls"] == rolls
    assert out["spread_modifier"] == 0.75


def test_a_spread_move_hitting_one_target_is_not_reduced():
    # reference (Singles): Flutter Mane Dazzling Gleam vs Garchomp 176-210
    rolls = [176, 180, 180, 182, 186, 188, 188, 192, 194, 194, 198, 200, 200, 204, 206, 210]
    for extra in ({}, {"field": {}}, {"field": {"multiple_targets": False}}):
        out = run(FLUTTER, GARCHOMP_DEF, DAZZLING_GLEAM, **extra)
        assert out["rolls"] == rolls and out["spread_modifier"] == 1


@pytest.mark.parametrize("value", ["false", 1, None])
def test_a_non_boolean_multiple_targets_is_refused(value):
    with pytest.raises(ValueError, match="multiple_targets"):
        run(FLUTTER, GARCHOMP_DEF, DAZZLING_GLEAM, field={"multiple_targets": value})


def test_the_spread_modifier_is_rounded_before_the_random_roll():
    # Earthquake vs Heatran: base damage 71 -> 71 * 0.75 = 53.25 -> 53; roll 85: 45 -> STAB 67 -> x4 = 268.
    # Applying 0.75 last instead: 71 -> roll 60 -> STAB 90 -> x4 = 360 -> 270.
    out = run(GARCHOMP, HEATRAN, EARTHQUAKE, field={"multiple_targets": True})
    assert out["min_damage"] == 268


# ---- Critical hit (#61): floor(x1.5) after the spread modifier, before the random roll ----
# Reference: the same calculator with Move(..., {isCrit: true}); Singles unless stated.
CRIT = [
    ("garchomp earthquake vs heatran: stab, 4x", GARCHOMP, HEATRAN, EARTHQUAKE,
     [540, 544, 552, 556, 564, 568, 576, 580, 588, 592, 600, 604, 612, 616, 624, 636]),
    ("flutter mane moonblast vs garchomp: stab, 2x", FLUTTER, GARCHOMP_DEF, MOONBLAST,
     [314, 318, 320, 326, 330, 332, 336, 342, 344, 348, 350, 356, 360, 362, 366, 372]),
    ("rillaboom wood hammer vs incineroar: stab, 0.5x", RILLABOOM, INCINEROAR_DEF, WOOD_HAMMER,
     [80, 81, 82, 83, 84, 85, 86, 87, 88, 89, 90, 90, 92, 93, 93, 95]),
    ("incineroar body slam vs amoonguss: no stab, 1x", INCINEROAR, AMOONGUSS, BODY_SLAM,
     [49, 49, 50, 51, 51, 52, 52, 53, 53, 54, 55, 55, 56, 56, 57, 58]),
]


def crit(move):
    return {**move, "critical_hit": True}


@pytest.mark.parametrize("attacker,defender,move,rolls", [c[1:] for c in CRIT], ids=[c[0] for c in CRIT])
def test_a_critical_hit_matches_the_reference(attacker, defender, move, rolls):
    out = run(attacker, defender, crit(move))
    assert out["rolls"] == rolls
    assert out["crit_modifier"] == 1.5


def test_a_critical_spread_move_matches_the_reference():
    # reference (Doubles, isCrit): both modifiers apply, spread first
    cases = [(GARCHOMP, HEATRAN, EARTHQUAKE,
              [400, 400, 408, 412, 420, 424, 424, 432, 436, 444, 448, 448, 456, 460, 468, 472]),
             (FLUTTER, GARCHOMP_DEF, DAZZLING_GLEAM,
              [198, 200, 200, 204, 206, 210, 210, 212, 216, 218, 222, 222, 224, 228, 230, 234])]
    for attacker, defender, move, rolls in cases:
        out = run(attacker, defender, crit(move), field={"multiple_targets": True})
        assert out["rolls"] == rolls
        assert (out["spread_modifier"], out["crit_modifier"]) == (0.75, 1.5)


def test_a_hit_that_is_not_critical_is_not_boosted():
    rolls = SINGLE_TARGET[0][4]
    for move in (EARTHQUAKE, {**EARTHQUAKE, "critical_hit": False}):
        out = run(GARCHOMP, HEATRAN, move)
        assert out["rolls"] == rolls and out["crit_modifier"] == 1


@pytest.mark.parametrize("value", ["true", 1, None])
def test_a_non_boolean_critical_hit_is_refused(value):
    with pytest.raises(ValueError, match="critical_hit"):
        run(GARCHOMP, HEATRAN, {**EARTHQUAKE, "critical_hit": value})


def test_the_crit_modifier_is_rounded_before_the_random_roll():
    # Earthquake vs Heatran: base damage 71 -> crit 106.5 -> 106; roll 87: 92 -> STAB 138 -> x4 = 552.
    # Applying 1.5 after the roll instead: 71 -> roll 61 -> crit 91 -> STAB 136 -> x4 = 544.
    out = run(GARCHOMP, HEATRAN, crit(EARTHQUAKE))
    assert out["rolls"][2] == 552
